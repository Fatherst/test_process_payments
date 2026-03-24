from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.core.config import Settings
from src.db.models import Outbox


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


async def outbox_relay_loop(
    *,
    broker: Any,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> None:
    while True:
        now = _utc_now()
        async with session_factory() as session:
            async with session.begin():
                lease_expired_at = now - timedelta(seconds=settings.OUTBOX_LOCK_LEASE_SECONDS)
                stmt = (
                    select(Outbox)
                    .where(
                        Outbox.available_at <= now,
                        or_(
                            Outbox.status == "pending",
                            and_(
                                Outbox.status == "processing",
                                Outbox.locked_at.is_not(None),
                                Outbox.locked_at <= lease_expired_at,
                            ),
                        ),
                    )
                    .order_by(Outbox.available_at)
                    .limit(settings.OUTBOX_BATCH_SIZE)
                    .with_for_update(skip_locked=True)
                )
                result = await session.execute(stmt)
                rows = list(result.scalars().all())

                if not rows:
                    pass
                else:
                    for row in rows:
                        row.status = "processing"
                        row.locked_at = now

        if not rows:
            await asyncio.sleep(settings.OUTBOX_POLL_INTERVAL_SECONDS)
            continue

        for row in rows:
            publish_at = _utc_now()
            try:
                await broker.publish(row.payload, queue=row.topic)
            except Exception as e:
                async with session_factory() as session:
                    async with session.begin():
                        attempts = row.attempts + 1
                        delay = settings.OUTBOX_RETRY_BASE_DELAY_SECONDS * (2 ** (attempts - 1))
                        next_available_at = (
                            _utc_now() + timedelta(seconds=delay)
                            if attempts < settings.OUTBOX_PUBLISH_MAX_ATTEMPTS
                            else _utc_now()
                        )

                        if attempts >= settings.OUTBOX_PUBLISH_MAX_ATTEMPTS:
                            new_status = "failed"
                        else:
                            new_status = "pending"

                        await session.execute(
                            update(Outbox)
                            .where(Outbox.id == row.id)
                            .values(
                                status=new_status,
                                attempts=attempts,
                                last_error=str(e),
                                available_at=next_available_at,
                                locked_at=None,
                            )
                        )
            else:
                async with session_factory() as session:
                    async with session.begin():
                        await session.execute(
                            update(Outbox)
                            .where(Outbox.id == row.id)
                            .values(
                                status="sent",
                                published_at=publish_at,
                                locked_at=None,
                            )
                        )

