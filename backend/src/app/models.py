"""Database tables.

There are two foreign key cycles (piece <-> current version, version <-> the
run that produced it). Both are broken with `use_alter`, and services flush in
dependency order instead of relying on ORM relationships.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.domain.review import Action, ReviewState


class ContentKind(StrEnum):
    HEADLINE = "headline"
    PRODUCT_DESCRIPTION = "product_description"
    AD_COPY = "ad_copy"
    SOCIAL_POST = "social_post"


class VersionOrigin(StrEnum):
    HUMAN = "human"
    AI_GENERATION = "ai_generation"
    AI_TRANSLATION = "ai_translation"


class GenerationKind(StrEnum):
    GENERATE = "generate"
    TRANSLATE = "translate"
    ANALYZE = "analyze"


class GenerationStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


def _enum(enum: type[StrEnum], name: str) -> Enum:
    """Stored as text with a CHECK constraint: easier to migrate than a PG enum."""
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda members: [member.value for member in members],
    )


def _primary_key() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _timestamp() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[uuid.UUID] = _primary_key()
    name: Mapped[str] = mapped_column(String(120))
    brief: Mapped[str] = mapped_column(Text)
    brand_voice: Mapped[str | None] = mapped_column(Text)
    source_locale: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = _timestamp()
    updated_at: Mapped[datetime] = _timestamp()


class ContentPiece(Base):
    __tablename__ = "content_pieces"
    __table_args__ = (UniqueConstraint("source_piece_id", "locale"),)

    id: Mapped[uuid.UUID] = _primary_key()
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaigns.id"), index=True
    )
    kind: Mapped[ContentKind] = mapped_column(_enum(ContentKind, "kind"))
    name: Mapped[str] = mapped_column(String(120))
    brief: Mapped[str] = mapped_column(Text)
    locale: Mapped[str] = mapped_column(String(16))
    # Set on translations: the original piece they were translated from.
    source_piece_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content_pieces.id")
    )
    review_state: Mapped[ReviewState] = mapped_column(
        _enum(ReviewState, "review_state"), default=ReviewState.DRAFT
    )
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "content_versions.id",
            name="fk_content_pieces_current_version",
            use_alter=True,
        )
    )
    # Optimistic lock: clients send the version they saw with every change.
    version: Mapped[int] = mapped_column()
    created_at: Mapped[datetime] = _timestamp()
    updated_at: Mapped[datetime] = _timestamp()

    __mapper_args__ = {"version_id_col": version}


class ContentVersion(Base):
    """Text is append-only. Only `analysis` is written after insert."""

    __tablename__ = "content_versions"
    __table_args__ = (UniqueConstraint("piece_id", "number"),)

    id: Mapped[uuid.UUID] = _primary_key()
    piece_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_pieces.id"))
    number: Mapped[int] = mapped_column()
    headline: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    origin: Mapped[VersionOrigin] = mapped_column(_enum(VersionOrigin, "origin"))
    generation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ai_generations.id")
    )
    # For translations: the source text this was translated from.
    source_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content_versions.id")
    )
    analysis: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    localization: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB(none_as_null=True)
    )
    created_at: Mapped[datetime] = _timestamp()


class AIGeneration(Base):
    """One call to a model: its inputs, outcome and cost."""

    __tablename__ = "ai_generations"
    __table_args__ = (
        # Database backstop for the locking rules in services/generation.py.
        Index(
            "uq_ai_generations_running_writer",
            "piece_id",
            unique=True,
            postgresql_where=text("status = 'running' AND kind <> 'analyze'"),
        ),
        Index(
            "uq_ai_generations_running_analysis",
            "target_version_id",
            unique=True,
            postgresql_where=text("status = 'running' AND kind = 'analyze'"),
        ),
    )

    id: Mapped[uuid.UUID] = _primary_key()
    piece_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("content_pieces.id"), index=True
    )
    kind: Mapped[GenerationKind] = mapped_column(
        _enum(GenerationKind, "generation_kind")
    )
    target_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "content_versions.id",
            name="fk_ai_generations_target_version",
            use_alter=True,
        )
    )
    source_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "content_versions.id",
            name="fk_ai_generations_source_version",
            use_alter=True,
        )
    )
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(32))
    instructions: Mapped[str | None] = mapped_column(Text)
    status: Mapped[GenerationStatus] = mapped_column(
        _enum(GenerationStatus, "generation_status"), default=GenerationStatus.RUNNING
    )
    error_code: Mapped[str | None] = mapped_column(String(32))
    error_message: Mapped[str | None] = mapped_column(Text)
    input_tokens: Mapped[int | None] = mapped_column()
    output_tokens: Mapped[int | None] = mapped_column()
    latency_ms: Mapped[int | None] = mapped_column()
    created_at: Mapped[datetime] = _timestamp()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReviewEvent(Base):
    """Append-only audit trail of workflow changes."""

    __tablename__ = "review_events"

    id: Mapped[uuid.UUID] = _primary_key()
    piece_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("content_pieces.id"), index=True
    )
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_versions.id"))
    action: Mapped[Action] = mapped_column(_enum(Action, "action"))
    from_state: Mapped[ReviewState] = mapped_column(_enum(ReviewState, "from_state"))
    to_state: Mapped[ReviewState] = mapped_column(_enum(ReviewState, "to_state"))
    comment: Mapped[str | None] = mapped_column(Text)
    reviewer: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = _timestamp()
