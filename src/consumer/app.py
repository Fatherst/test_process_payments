from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

from faststream import FastStream
from faststream.rabbit import RabbitBroker, RabbitQueue
from sqlalchemy import select

from src.core.config import get_settings
from src.db.models import Payment
from src.db.session import AsyncSessionLocal
from src.services.outbox_relay import outbox_relay_loop
from src.services.payment_processor import (
    process_payment_and_prepare_webhook,
    send_payment_webhook,
)

settings = get_settings()

broker = RabbitBroker(settings.RABBIT_URL)
app = FastStream(broker)

_outbox_task: asyncio.Task[None] | None = None


@app.after_startup
async def start_outbox_relay() -> None:
    global _outbox_task
    if _outbox_task is None:
        await broker.declare_queue(RabbitQueue(name="payments.new", durable=True))
        await broker.declare_queue(RabbitQueue(name="payments.new.dlq", durable=True))

        _outbox_task = asyncio.create_task(
            outbox_relay_loop(
                broker=broker,
                session_factory=AsyncSessionLocal,
                settings=settings,
            )
        )


@app.on_shutdown
async def stop_outbox_relay() -> None:
    global _outbox_task
    if _outbox_task is not None:
        _outbox_task.cancel()
        _outbox_task = None


@broker.subscriber(RabbitQueue(name="payments.new", durable=True))
async def payments_new_handler(event: dict[str, Any]) -> None:

    payment_id = event.get("payment_id")
    attempt = int(event.get("attempt", 0))

    if payment_id is None:
        return

    payment_uuid = UUID(str(payment_id))

    try:
        async with AsyncSessionLocal() as session:
            async with session.begin():
                result = await process_payment_and_prepare_webhook(session, payment_uuid)
            await send_payment_webhook(
                session=session,
                settings=settings,
                payment_id=payment_uuid,
                result_status=result.status,
            )
    except Exception as e:
        last_status = None
        try:
            async with AsyncSessionLocal() as session:
                res = await session.execute(select(Payment).where(Payment.id == payment_uuid))
                payment = res.scalar_one_or_none()
                if payment is not None:
                    last_status = payment.status
        except Exception:
            last_status = None

        if attempt >= 2:
            await broker.publish(
                {
                    "payment_id": str(payment_uuid),
                    "status": last_status,
                    "error": str(e),
                    "attempt": attempt + 1,
                },
                queue="payments.new.dlq",
            )
            return

        delay_seconds = 2**attempt
        await asyncio.sleep(delay_seconds)
        await broker.publish(
            {"payment_id": str(payment_uuid), "attempt": attempt + 1},
            queue="payments.new",
        )

