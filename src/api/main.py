from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.core.schemas import PaymentCreateRequest, PaymentCreateResponse, PaymentResponse
from src.core.security import get_api_key
from src.db.models import Outbox, Payment
from src.db.session import AsyncSessionLocal

app = FastAPI(title="Payments API", version="1")


@app.post(
    "/api/v1/payments",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=PaymentCreateResponse,
)
async def create_payment(
    payload: PaymentCreateRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    _api_key: str = Depends(get_api_key),
) -> PaymentCreateResponse:
    async with AsyncSessionLocal() as session:
        try:
            async with session.begin():
                payment = Payment(
                    amount=payload.amount,
                    currency=payload.currency,
                    description=payload.description,
                    payment_metadata=payload.metadata,
                    status="pending",
                    idempotency_key=idempotency_key,
                    webhook_url=str(payload.webhook_url),
                )
                session.add(payment)
                await session.flush()

                outbox = Outbox(
                    topic="payments.new",
                    payload={"payment_id": str(payment.id), "attempt": 0},
                    status="pending",
                )
                session.add(outbox)

            await session.refresh(payment)
        except IntegrityError:
            existing = await session.execute(
                select(Payment).where(Payment.idempotency_key == idempotency_key)
            )
            payment = existing.scalar_one_or_none()
            if payment is None:
                raise HTTPException(status_code=500, detail="Idempotency conflict")

        created_at = payment.created_at
        if created_at is None:
            created_at = datetime.now(timezone.utc)

        return PaymentCreateResponse(
            payment_id=payment.id,
            status=payment.status,
            created_at=created_at,
        )


@app.get(
    "/api/v1/payments/{payment_id}",
    response_model=PaymentResponse,
)
async def get_payment(
    payment_id: UUID,
    _api_key: str = Depends(get_api_key),
) -> PaymentResponse:
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(Payment).where(Payment.id == payment_id))
        payment = res.scalar_one_or_none()
        if payment is None:
            raise HTTPException(status_code=404, detail="Payment not found")

        return PaymentResponse(
            payment_id=payment.id,
            amount=payment.amount,
            currency=payment.currency,
            description=payment.description,
            metadata=payment.payment_metadata,
            status=payment.status,
            idempotency_key=payment.idempotency_key,
            webhook_url=payment.webhook_url,
            created_at=payment.created_at,
            processed_at=payment.processed_at,
        )

