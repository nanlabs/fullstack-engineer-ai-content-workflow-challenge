"""Content pieces: reading them, and the human side of the workflow.

Every mutation follows the same shape: lock the piece row, check the version
the client saw, check that no AI run is writing to it, apply one transition,
announce it, commit.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app import schemas
from app.domain.review import Action, allowed_actions, next_state
from app.errors import AppError, ErrorCode
from app.events.notify import notify
from app.models import (
    AIGeneration,
    Campaign,
    ContentPiece,
    ContentVersion,
    GenerationKind,
    GenerationStatus,
    ReviewEvent,
    VersionOrigin,
)

HISTORY_LIMIT = 30


async def lock_piece(session: AsyncSession, piece_id: uuid.UUID) -> ContentPiece:
    """`SELECT ... FOR UPDATE`: serializes every writer of this piece."""
    piece = await session.get(
        ContentPiece, piece_id, with_for_update=True, populate_existing=True
    )
    if piece is None:
        raise AppError(ErrorCode.NOT_FOUND, "Content not found.")
    return piece


def check_version(piece: ContentPiece, expected: int) -> None:
    if piece.version != expected:
        raise AppError(
            ErrorCode.VERSION_CONFLICT,
            "This content changed while you were working. Reload and try again.",
        )


async def is_busy(session: AsyncSession, piece_id: uuid.UUID) -> bool:
    """True while a generate or translate run is going to write to the piece."""
    running = await session.scalar(
        select(AIGeneration.id)
        .where(
            AIGeneration.piece_id == piece_id,
            AIGeneration.status == GenerationStatus.RUNNING,
            AIGeneration.kind != GenerationKind.ANALYZE,
        )
        .limit(1)
    )
    return running is not None


async def check_not_busy(session: AsyncSession, piece_id: uuid.UUID) -> None:
    if await is_busy(session, piece_id):
        raise AppError(
            ErrorCode.GENERATION_RUNNING,
            "The AI is still writing this content. Wait for it to finish.",
        )


def touch(piece: ContentPiece) -> None:
    """Force an UPDATE, which makes SQLAlchemy bump `version`."""
    piece.updated_at = datetime.now(UTC)


async def add_version(
    session: AsyncSession,
    piece: ContentPiece,
    *,
    headline: str,
    body: str,
    origin: VersionOrigin,
    generation_id: uuid.UUID | None = None,
    source_version_id: uuid.UUID | None = None,
    localization: dict[str, Any] | None = None,
) -> ContentVersion:
    """Append a version and make it current. The caller holds the piece lock."""
    latest = await session.scalar(
        select(func.max(ContentVersion.number)).where(
            ContentVersion.piece_id == piece.id
        )
    )
    version = ContentVersion(
        id=uuid.uuid4(),
        piece_id=piece.id,
        number=(latest or 0) + 1,
        headline=headline,
        body=body,
        origin=origin,
        generation_id=generation_id,
        source_version_id=source_version_id,
        localization=localization,
    )
    session.add(version)
    # The version row must exist before the piece can point at it.
    await session.flush()
    piece.current_version_id = version.id
    touch(piece)
    return version


def record_event(
    session: AsyncSession,
    piece: ContentPiece,
    action: Action,
    *,
    version_id: uuid.UUID,
    comment: str | None = None,
    reviewer: str | None = None,
) -> None:
    """Apply `action` to the piece's state and keep the audit trail."""
    before = piece.review_state
    piece.review_state = next_state(before, action, has_version=True)
    touch(piece)
    session.add(
        ReviewEvent(
            piece_id=piece.id,
            version_id=version_id,
            action=action,
            from_state=before,
            to_state=piece.review_state,
            comment=comment or None,
            reviewer=reviewer or None,
        )
    )


async def create_piece(
    session: AsyncSession, campaign_id: uuid.UUID, data: schemas.ContentIn
) -> uuid.UUID:
    campaign = await session.get(Campaign, campaign_id)
    if campaign is None:
        raise AppError(ErrorCode.NOT_FOUND, "Campaign not found.")
    piece = ContentPiece(
        id=uuid.uuid4(),
        campaign_id=campaign.id,
        kind=data.kind,
        name=data.name,
        brief=data.brief,
        locale=campaign.source_locale,
    )
    session.add(piece)
    await session.flush()
    if data.initial_text:
        await add_version(
            session,
            piece,
            headline=data.initial_text.headline,
            body=data.initial_text.body,
            origin=VersionOrigin.HUMAN,
        )
    await notify(session, campaign.id, piece.id)
    await session.commit()
    return piece.id


async def edit_text(
    session: AsyncSession, piece_id: uuid.UUID, data: schemas.EditIn
) -> None:
    piece = await lock_piece(session, piece_id)
    check_version(piece, data.expected_version)
    await check_not_busy(session, piece.id)
    # Reject the edit before writing anything.
    next_state(
        piece.review_state,
        Action.EDIT,
        has_version=piece.current_version_id is not None,
    )
    previous = (
        await session.get(ContentVersion, piece.current_version_id)
        if piece.current_version_id
        else None
    )
    # A corrected translation is still a translation of the same source text;
    # one written by hand from scratch is of the original as it is now.
    source_version_id = previous.source_version_id if previous else None
    if previous is None and piece.source_piece_id:
        original = await session.get_one(ContentPiece, piece.source_piece_id)
        source_version_id = original.current_version_id
    version = await add_version(
        session,
        piece,
        headline=data.headline,
        body=data.body,
        origin=VersionOrigin.HUMAN,
        source_version_id=source_version_id,
    )
    record_event(
        session, piece, Action.EDIT, version_id=version.id, reviewer=data.reviewer
    )
    await notify(session, piece.campaign_id, piece.id)
    await session.commit()


async def transition(
    session: AsyncSession, piece_id: uuid.UUID, data: schemas.TransitionIn
) -> None:
    piece = await lock_piece(session, piece_id)
    check_version(piece, data.expected_version)
    await check_not_busy(session, piece.id)
    next_state(
        piece.review_state,
        data.action,
        has_version=piece.current_version_id is not None,
    )
    # Every state that allows a review action already has text.
    assert piece.current_version_id is not None
    record_event(
        session,
        piece,
        data.action,
        version_id=piece.current_version_id,
        comment=data.comment,
        reviewer=data.reviewer,
    )
    await notify(session, piece.campaign_id, piece.id)
    await session.commit()


async def summarize(
    session: AsyncSession, pieces: Sequence[ContentPiece]
) -> list[schemas.PieceSummary]:
    """Pieces plus the derived fields the UI needs, without a query per piece."""
    ids = [piece.id for piece in pieces]
    source_ids = [piece.source_piece_id for piece in pieces if piece.source_piece_id]
    current = {
        version.piece_id: version
        for version in await session.scalars(
            select(ContentVersion)
            .join(ContentPiece, ContentPiece.current_version_id == ContentVersion.id)
            .where(ContentPiece.id.in_(ids + source_ids))
        )
    }
    # The latest generate or translate run of each piece.
    latest_run = {
        run.piece_id: run
        for run in await session.scalars(
            select(AIGeneration)
            .ext(distinct_on(AIGeneration.piece_id))
            .where(
                AIGeneration.piece_id.in_(ids),
                AIGeneration.kind != GenerationKind.ANALYZE,
            )
            .order_by(AIGeneration.piece_id, AIGeneration.created_at.desc())
        )
    }

    def summary(piece: ContentPiece) -> schemas.PieceSummary:
        version = current.get(piece.id)
        source = current.get(piece.source_piece_id) if piece.source_piece_id else None
        run = latest_run.get(piece.id)
        return schemas.PieceSummary(
            id=piece.id,
            campaign_id=piece.campaign_id,
            kind=piece.kind,
            name=piece.name,
            brief=piece.brief,
            locale=piece.locale,
            source_piece_id=piece.source_piece_id,
            review_state=piece.review_state,
            version=piece.version,
            updated_at=piece.updated_at,
            headline=version.headline if version else None,
            busy=run is not None and run.status is GenerationStatus.RUNNING,
            source_changed=bool(
                version
                and version.source_version_id
                and source
                and version.source_version_id != source.id
            ),
            # A failure stops mattering once someone has written newer text.
            last_error=run.error_message
            if run
            and run.status is GenerationStatus.FAILED
            and (version is None or version.created_at < run.created_at)
            else None,
        )

    return [summary(piece) for piece in pieces]


async def get_detail(
    session: AsyncSession, piece_id: uuid.UUID
) -> schemas.ContentDetail:
    # One fresh snapshot for every query below, so the response is never half old.
    session.expunge_all()
    await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    piece = await session.get(ContentPiece, piece_id)
    if piece is None:
        raise AppError(ErrorCode.NOT_FOUND, "Content not found.")
    campaign = await session.get_one(Campaign, piece.campaign_id)
    versions = list(
        await session.scalars(
            select(ContentVersion)
            .where(ContentVersion.piece_id == piece.id)
            .order_by(ContentVersion.number.desc())
            .limit(HISTORY_LIMIT)
        )
    )
    generations = list(
        await session.scalars(
            select(AIGeneration)
            .where(AIGeneration.piece_id == piece.id)
            .order_by(AIGeneration.created_at.desc())
            .limit(HISTORY_LIMIT)
        )
    )
    events = await session.scalars(
        select(ReviewEvent)
        .where(ReviewEvent.piece_id == piece.id)
        .order_by(ReviewEvent.created_at.desc())
        .limit(HISTORY_LIMIT)
    )
    translations = list(
        await session.scalars(
            select(ContentPiece)
            .where(ContentPiece.source_piece_id == piece.id)
            .order_by(ContentPiece.locale)
        )
    )
    source = None
    source_busy = False
    if piece.source_piece_id:
        source_busy = await is_busy(session, piece.source_piece_id)
        original = await session.get_one(ContentPiece, piece.source_piece_id)
        if original.current_version_id:
            text = await session.get_one(ContentVersion, original.current_version_id)
            source = schemas.SourceText(
                piece_id=original.id,
                version=original.version,
                locale=original.locale,
                headline=text.headline,
                body=text.body,
            )
    summary, *translation_summaries = await summarize(session, [piece, *translations])
    analyzing = any(
        run.kind is GenerationKind.ANALYZE
        and run.status is GenerationStatus.RUNNING
        and run.target_version_id == piece.current_version_id
        for run in generations
    )
    return schemas.ContentDetail(
        **summary.model_dump(),
        campaign=schemas.CampaignOut.model_validate(campaign),
        allowed_actions=allowed_actions(
            piece.review_state,
            has_version=piece.current_version_id is not None,
            is_translation=piece.source_piece_id is not None,
            busy=summary.busy,
            analyzing=analyzing,
            source_busy=source_busy,
        ),
        versions=[schemas.VersionOut.model_validate(version) for version in versions],
        generations=[schemas.GenerationOut.model_validate(run) for run in generations],
        review_events=[
            schemas.ReviewEventOut.model_validate(event) for event in events
        ],
        source=source,
        translations=translation_summaries,
    )
