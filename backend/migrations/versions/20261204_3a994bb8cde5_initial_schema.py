"""initial schema

Revision ID: 3a994bb8cde5
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "3a994bb8cde5"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CYCLE_FOREIGN_KEYS = (
    ("fk_content_pieces_current_version", "content_pieces", "current_version_id"),
    ("fk_ai_generations_target_version", "ai_generations", "target_version_id"),
    ("fk_ai_generations_source_version", "ai_generations", "source_version_id"),
)


def upgrade() -> None:
    op.create_table(
        "campaigns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("brief", sa.Text(), nullable=False),
        sa.Column("brand_voice", sa.Text(), nullable=True),
        sa.Column("source_locale", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campaigns")),
    )
    op.create_table(
        "content_pieces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "headline",
                "product_description",
                "ad_copy",
                "social_post",
                name="kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("brief", sa.Text(), nullable=False),
        sa.Column("locale", sa.String(length=16), nullable=False),
        sa.Column("source_piece_id", sa.Uuid(), nullable=True),
        sa.Column(
            "review_state",
            sa.Enum(
                "draft",
                "ai_suggested",
                "reviewed",
                "approved",
                "rejected",
                name="review_state",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("current_version_id", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            ["campaigns.id"],
            name=op.f("fk_content_pieces_campaign_id"),
        ),
        sa.ForeignKeyConstraint(
            ["source_piece_id"],
            ["content_pieces.id"],
            name=op.f("fk_content_pieces_source_piece_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_pieces")),
        sa.UniqueConstraint(
            "source_piece_id",
            "locale",
            name=op.f("uq_content_pieces_source_piece_id_locale"),
        ),
    )
    op.create_index(
        op.f("ix_content_pieces_campaign_id"),
        "content_pieces",
        ["campaign_id"],
        unique=False,
    )
    op.create_table(
        "ai_generations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("piece_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "generate",
                "translate",
                "analyze",
                name="generation_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("target_version_id", sa.Uuid(), nullable=True),
        sa.Column("source_version_id", sa.Uuid(), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("prompt_version", sa.String(length=32), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "running",
                "succeeded",
                "failed",
                name="generation_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("error_code", sa.String(length=32), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["piece_id"], ["content_pieces.id"], name=op.f("fk_ai_generations_piece_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_generations")),
    )
    op.create_index(
        op.f("ix_ai_generations_piece_id"), "ai_generations", ["piece_id"], unique=False
    )
    op.create_index(
        "uq_ai_generations_running_analysis",
        "ai_generations",
        ["target_version_id"],
        unique=True,
        postgresql_where=sa.text("status = 'running' AND kind = 'analyze'"),
    )
    op.create_index(
        "uq_ai_generations_running_writer",
        "ai_generations",
        ["piece_id"],
        unique=True,
        postgresql_where=sa.text("status = 'running' AND kind <> 'analyze'"),
    )
    op.create_table(
        "content_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("piece_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("headline", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "origin",
            sa.Enum(
                "human",
                "ai_generation",
                "ai_translation",
                name="origin",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("generation_id", sa.Uuid(), nullable=True),
        sa.Column("source_version_id", sa.Uuid(), nullable=True),
        sa.Column(
            "analysis",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "localization",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["generation_id"],
            ["ai_generations.id"],
            name=op.f("fk_content_versions_generation_id"),
        ),
        sa.ForeignKeyConstraint(
            ["piece_id"],
            ["content_pieces.id"],
            name=op.f("fk_content_versions_piece_id"),
        ),
        sa.ForeignKeyConstraint(
            ["source_version_id"],
            ["content_versions.id"],
            name=op.f("fk_content_versions_source_version_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_versions")),
        sa.UniqueConstraint(
            "piece_id", "number", name=op.f("uq_content_versions_piece_id_number")
        ),
    )
    op.create_table(
        "review_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("piece_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column(
            "action",
            sa.Enum(
                "ai_result",
                "edit",
                "mark_reviewed",
                "approve",
                "reject",
                "reopen",
                name="action",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "from_state",
            sa.Enum(
                "draft",
                "ai_suggested",
                "reviewed",
                "approved",
                "rejected",
                name="from_state",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "to_state",
            sa.Enum(
                "draft",
                "ai_suggested",
                "reviewed",
                "approved",
                "rejected",
                name="to_state",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("reviewer", sa.String(length=80), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["piece_id"], ["content_pieces.id"], name=op.f("fk_review_events_piece_id")
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["content_versions.id"],
            name=op.f("fk_review_events_version_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_events")),
    )
    op.create_index(
        op.f("ix_review_events_piece_id"), "review_events", ["piece_id"], unique=False
    )
    # These close the two foreign key cycles, so they are added once every table exists.
    for name, table, column in CYCLE_FOREIGN_KEYS:
        op.create_foreign_key(name, table, "content_versions", [column], ["id"])


def downgrade() -> None:
    for name, table, _ in CYCLE_FOREIGN_KEYS:
        op.drop_constraint(name, table, type_="foreignkey")
    op.drop_index(op.f("ix_review_events_piece_id"), table_name="review_events")
    op.drop_table("review_events")
    op.drop_table("content_versions")
    op.drop_index(
        "uq_ai_generations_running_writer",
        table_name="ai_generations",
        postgresql_where=sa.text("status = 'running' AND kind <> 'analyze'"),
    )
    op.drop_index(
        "uq_ai_generations_running_analysis",
        table_name="ai_generations",
        postgresql_where=sa.text("status = 'running' AND kind = 'analyze'"),
    )
    op.drop_index(op.f("ix_ai_generations_piece_id"), table_name="ai_generations")
    op.drop_table("ai_generations")
    op.drop_index(op.f("ix_content_pieces_campaign_id"), table_name="content_pieces")
    op.drop_table("content_pieces")
    op.drop_table("campaigns")
