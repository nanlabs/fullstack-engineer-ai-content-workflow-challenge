"""Publishing side of the real-time channel (the broker is the listening side)."""

import json
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

CHANNEL = "content_events"


async def notify(
    session: AsyncSession, campaign_id: uuid.UUID, piece_id: uuid.UUID | None = None
) -> None:
    """Announce a change. Postgres delivers it only if this transaction commits."""
    payload = json.dumps(
        {
            "campaign_id": str(campaign_id),
            "piece_id": str(piece_id) if piece_id else None,
        }
    )
    await session.execute(select(func.pg_notify(CHANNEL, payload)))
