import uuid

from fastapi import APIRouter, Depends

from app import schemas
from app.api.deps import Runner
from app.db import Session
from app.services import content, generation

# Every route first releases the piece from runs that can no longer finish.
router = APIRouter(
    prefix="/content",
    tags=["content"],
    dependencies=[Depends(generation.expire_stale_runs)],
)


@router.get("/{piece_id}")
async def get_content(piece_id: uuid.UUID, session: Session) -> schemas.ContentDetail:
    return await content.get_detail(session, piece_id)


@router.put("/{piece_id}/text")
async def edit_text(
    piece_id: uuid.UUID, data: schemas.EditIn, session: Session
) -> schemas.ContentDetail:
    await content.edit_text(session, piece_id, data)
    return await content.get_detail(session, piece_id)


@router.post("/{piece_id}/transitions")
async def transition(
    piece_id: uuid.UUID, data: schemas.TransitionIn, session: Session
) -> schemas.ContentDetail:
    await content.transition(session, piece_id, data)
    return await content.get_detail(session, piece_id)


@router.post("/{piece_id}/generations", status_code=202)
async def start_generation(
    piece_id: uuid.UUID, data: schemas.GenerationIn, session: Session, runner: Runner
) -> schemas.GenerationOut:
    """Accepted, not done: the result arrives as a change to the content."""
    run = await generation.request_run(session, runner.providers, piece_id, data)
    runner.start(run.id)
    return schemas.GenerationOut.model_validate(run)
