from __future__ import annotations

from httpx import AsyncClient


async def post_webhook(
    client: AsyncClient,
    webhook_url: str,
    payload: dict,
) -> None:

    resp = await client.post(webhook_url, json=payload)
    resp.raise_for_status()

