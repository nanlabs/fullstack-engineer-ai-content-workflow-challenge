"""Request and response bodies, used by routes and services.

`frontend/src/api/types.ts` mirrors this file.
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    StringConstraints,
    model_validator,
)

from app.domain.review import Action, PieceAction, ReviewState
from app.models import ContentKind, GenerationKind, GenerationStatus, VersionOrigin


def _no_nul(value: str) -> str:
    # Postgres text columns reject NUL; refuse it here instead of failing there.
    if "\x00" in value:
        raise ValueError("must not contain NUL characters")
    return value


def _text(
    max_length: int, *, min_length: int = 1
) -> tuple[StringConstraints, AfterValidator]:
    constraints = StringConstraints(
        strip_whitespace=True, min_length=min_length, max_length=max_length
    )
    return constraints, AfterValidator(_no_nul)


Name = Annotated[str, *_text(120)]
Brief = Annotated[str, *_text(4000)]
BrandVoice = Annotated[str, *_text(1000, min_length=0)]
Headline = Annotated[str, *_text(300)]
Body = Annotated[str, *_text(10_000)]
Note = Annotated[str, *_text(1000, min_length=0)]
Reviewer = Annotated[str, *_text(80, min_length=0)]
Locale = Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}(-([A-Z]{2}|\d{3}))?$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TextIn(Input):
    headline: Headline
    body: Body


class CampaignIn(Input):
    name: Name
    brief: Brief
    brand_voice: BrandVoice | None = None
    source_locale: Locale = "en-US"


class ContentIn(Input):
    kind: ContentKind
    name: Name
    brief: Brief
    initial_text: TextIn | None = None


class EditIn(TextIn):
    expected_version: int
    reviewer: Reviewer | None = None


ReviewAction = Literal[
    Action.MARK_REVIEWED, Action.APPROVE, Action.REJECT, Action.REOPEN
]


class TransitionIn(Input):
    expected_version: int
    action: ReviewAction
    comment: Note | None = None
    reviewer: Reviewer | None = None

    @model_validator(mode="after")
    def rejection_needs_a_reason(self) -> "TransitionIn":
        if self.action is Action.REJECT and not self.comment:
            raise ValueError("a comment is required to reject content")
        return self


class GenerationIn(Input):
    expected_version: int
    kind: GenerationKind
    instructions: Note | None = None
    provider: Annotated[str, StringConstraints(pattern=r"^[a-z]{1,32}$")] | None = None
    target_locale: Locale | None = None
    # Translations only: the version of the existing translation, or null if none.
    expected_target_version: int | None = None

    @model_validator(mode="after")
    def translation_needs_a_locale(self) -> "GenerationIn":
        if (self.kind is GenerationKind.TRANSLATE) != (self.target_locale is not None):
            raise ValueError(
                "target_locale is required for translations, and only for them"
            )
        return self


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CampaignOut(Output):
    id: uuid.UUID
    name: str
    brief: str
    brand_voice: str | None
    source_locale: str
    created_at: datetime


class CampaignSummary(CampaignOut):
    state_counts: dict[ReviewState, int]


class PieceSummary(Output):
    id: uuid.UUID
    campaign_id: uuid.UUID
    kind: ContentKind
    name: str
    brief: str
    locale: str
    source_piece_id: uuid.UUID | None
    review_state: ReviewState
    version: int
    updated_at: datetime
    headline: str | None
    busy: bool
    source_changed: bool
    last_error: str | None


class CampaignDetail(CampaignOut):
    pieces: list[PieceSummary]


class Analysis(BaseModel):
    keywords: list[str]
    tone: str
    sentiment: str


class Localization(BaseModel):
    notes: list[str]
    back_translation: str


class VersionOut(Output):
    id: uuid.UUID
    number: int
    headline: str
    body: str
    origin: VersionOrigin
    generation_id: uuid.UUID | None
    source_version_id: uuid.UUID | None
    analysis: Analysis | None
    localization: Localization | None
    created_at: datetime


class GenerationOut(Output):
    id: uuid.UUID
    piece_id: uuid.UUID
    kind: GenerationKind
    target_version_id: uuid.UUID | None
    provider: str
    model: str
    prompt_version: str
    instructions: str | None
    status: GenerationStatus
    error_code: str | None
    error_message: str | None
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int | None
    created_at: datetime
    finished_at: datetime | None


class ReviewEventOut(Output):
    id: uuid.UUID
    version_id: uuid.UUID
    action: Action
    from_state: ReviewState
    to_state: ReviewState
    comment: str | None
    reviewer: str | None
    created_at: datetime


class SourceText(BaseModel):
    piece_id: uuid.UUID
    # Sent back when asking to translate the original again.
    version: int
    locale: str
    headline: str
    body: str


class ContentDetail(PieceSummary):
    campaign: CampaignOut
    allowed_actions: list[PieceAction]
    # Newest first; the current version is the first one.
    versions: list[VersionOut]
    generations: list[GenerationOut]
    review_events: list[ReviewEventOut]
    source: SourceText | None
    translations: list[PieceSummary]


class ProviderOut(BaseModel):
    name: str
    model: str
    is_fake: bool


class ProvidersOut(BaseModel):
    default: str
    providers: list[ProviderOut]
