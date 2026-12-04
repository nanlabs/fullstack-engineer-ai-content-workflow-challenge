import uuid

from fastapi import APIRouter

from app import schemas
from app.db import Session
from app.services import campaigns, content

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("")
async def list_campaigns(session: Session) -> list[schemas.CampaignSummary]:
    return await campaigns.list_campaigns(session)


@router.post("", status_code=201)
async def create_campaign(
    data: schemas.CampaignIn, session: Session
) -> schemas.CampaignOut:
    return await campaigns.create_campaign(session, data)


@router.get("/{campaign_id}")
async def get_campaign(
    campaign_id: uuid.UUID, session: Session
) -> schemas.CampaignDetail:
    return await campaigns.get_campaign(session, campaign_id)


@router.post("/{campaign_id}/content", status_code=201)
async def create_content(
    campaign_id: uuid.UUID, data: schemas.ContentIn, session: Session
) -> schemas.ContentDetail:
    piece_id = await content.create_piece(session, campaign_id, data)
    return await content.get_detail(session, piece_id)
