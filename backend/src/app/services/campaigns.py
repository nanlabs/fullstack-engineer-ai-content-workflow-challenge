import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import schemas
from app.errors import AppError, ErrorCode
from app.events.notify import notify
from app.models import Campaign, ContentPiece
from app.services.content import summarize

LIST_LIMIT = 100


async def list_campaigns(session: AsyncSession) -> list[schemas.CampaignSummary]:
    campaigns = list(
        await session.scalars(
            select(Campaign).order_by(Campaign.created_at.desc()).limit(LIST_LIMIT)
        )
    )
    counts = await session.execute(
        select(ContentPiece.campaign_id, ContentPiece.review_state, func.count())
        .where(ContentPiece.campaign_id.in_([campaign.id for campaign in campaigns]))
        .group_by(ContentPiece.campaign_id, ContentPiece.review_state)
    )
    by_campaign: dict[uuid.UUID, dict[str, int]] = {}
    for campaign_id, state, count in counts:
        by_campaign.setdefault(campaign_id, {})[state] = count
    return [
        schemas.CampaignSummary.model_validate(
            {
                **schemas.CampaignOut.model_validate(campaign).model_dump(),
                "state_counts": by_campaign.get(campaign.id, {}),
            }
        )
        for campaign in campaigns
    ]


async def create_campaign(
    session: AsyncSession, data: schemas.CampaignIn
) -> schemas.CampaignOut:
    campaign = Campaign(
        id=uuid.uuid4(),
        name=data.name,
        brief=data.brief,
        brand_voice=data.brand_voice or None,
        source_locale=data.source_locale,
    )
    session.add(campaign)
    await session.flush()
    await notify(session, campaign.id)
    await session.commit()
    return schemas.CampaignOut.model_validate(campaign)


async def get_campaign(
    session: AsyncSession, campaign_id: uuid.UUID
) -> schemas.CampaignDetail:
    campaign = await session.get(Campaign, campaign_id)
    if campaign is None:
        raise AppError(ErrorCode.NOT_FOUND, "Campaign not found.")
    pieces = list(
        await session.scalars(
            select(ContentPiece)
            .where(ContentPiece.campaign_id == campaign.id)
            .order_by(ContentPiece.created_at, ContentPiece.locale)
        )
    )
    return schemas.CampaignDetail(
        **schemas.CampaignOut.model_validate(campaign).model_dump(),
        pieces=await summarize(session, pieces),
    )
