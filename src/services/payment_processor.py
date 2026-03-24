from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import Settings
from src.db.models import Payment
from src.services.webhook import post_webhook


@dataclass(frozen=True)
class PaymentResult:
    status: str


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


async def process_payment_and_prepare_webhook(
    session: AsyncSession,
    payment_id: UUID,
) -> PaymentResult:
    res = await session.execute(select(Payment).where(Payment.id == payment_id))
    payment = res.scalar_one_or_none()
    if payment is None:
        raise ValueError(f"payment_id={payment_id} not found")

    if payment.status == "pending":
        await asyncio.sleep(random.uniform(2, 5))
        if random.random() < 0.9:
            payment.status = "succeeded"
        else:
            payment.status = "failed"
        payment.processed_at = _utc_now()

        session.add(payment)

    return PaymentResult(status=payment.status)


async def send_payment_webhook(
    session: AsyncSession,
    settings: Settings,
    payment_id: UUID,
    result_status: str,
) -> None:
    res = await session.execute(select(Payment).where(Payment.id == payment_id))
    payment = res.scalar_one()

    if payment.webhook_status == result_status and payment.webhook_sent_at is not None:
        return

    payload: dict[str, Any] = {
        "payment_id": str(payment_id),
        "status": result_status,
    }

    timeout = httpx.Timeout(settings.WEBHOOK_TIMEOUT_SECONDS)
    async with httpx.AsyncClient(timeout=timeout) as client:
        await post_webhook(
            client=client,
            webhook_url=payment.webhook_url,
            payload=payload,
        )

    payment.webhook_status = result_status
    payment.webhook_sent_at = _utc_now()
    session.add(payment)
    await session.commit()

