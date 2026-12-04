"""The review workflow. Pure functions, so every rule is table-testable.

Nothing else in the code base assigns a review state: services ask
`next_state`, and the UI renders whatever `allowed_actions` returns.
"""

from enum import StrEnum


class ReviewState(StrEnum):
    DRAFT = "draft"
    AI_SUGGESTED = "ai_suggested"
    REVIEWED = "reviewed"
    APPROVED = "approved"
    REJECTED = "rejected"


class Action(StrEnum):
    """Events that can move a content piece through the workflow."""

    AI_RESULT = "ai_result"
    EDIT = "edit"
    MARK_REVIEWED = "mark_reviewed"
    APPROVE = "approve"
    REJECT = "reject"
    REOPEN = "reopen"


class PieceAction(StrEnum):
    """What a user may ask for on a piece right now."""

    EDIT = "edit"
    MARK_REVIEWED = "mark_reviewed"
    APPROVE = "approve"
    REJECT = "reject"
    REOPEN = "reopen"
    GENERATE = "generate"
    TRANSLATE = "translate"
    ANALYZE = "analyze"
    # On a translation: ask for a new one from its original.
    RETRANSLATE = "retranslate"


S = ReviewState

TRANSITIONS: dict[Action, dict[ReviewState, ReviewState]] = {
    Action.AI_RESULT: {
        S.DRAFT: S.AI_SUGGESTED,
        S.AI_SUGGESTED: S.AI_SUGGESTED,
        S.REVIEWED: S.AI_SUGGESTED,
        S.REJECTED: S.AI_SUGGESTED,
    },
    # A human editing AI text has read and changed it, so it counts as reviewed.
    # Approval stays a separate, explicit action.
    Action.EDIT: {
        S.DRAFT: S.DRAFT,
        S.AI_SUGGESTED: S.REVIEWED,
        S.REVIEWED: S.REVIEWED,
        S.REJECTED: S.REVIEWED,
    },
    Action.MARK_REVIEWED: {S.DRAFT: S.REVIEWED, S.AI_SUGGESTED: S.REVIEWED},
    Action.APPROVE: {S.REVIEWED: S.APPROVED},
    Action.REJECT: {S.AI_SUGGESTED: S.REJECTED, S.REVIEWED: S.REJECTED},
    Action.REOPEN: {S.APPROVED: S.REVIEWED},
}


class InvalidTransition(Exception):
    def __init__(self, state: ReviewState, action: Action) -> None:
        super().__init__(
            f"Cannot {action.replace('_', ' ')} content that is {state.replace('_', ' ')}."
        )
        self.state = state
        self.action = action


def next_state(state: ReviewState, action: Action, *, has_version: bool) -> ReviewState:
    target = TRANSITIONS[action].get(state)
    # There is nothing to review in a draft that has no text yet.
    if target is None or (action is Action.MARK_REVIEWED and not has_version):
        raise InvalidTransition(state, action)
    return target


def allowed_actions(
    state: ReviewState,
    *,
    has_version: bool,
    is_translation: bool,
    busy: bool,
    analyzing: bool,
    source_busy: bool = False,
) -> list[PieceAction]:
    """`busy` means a generate or translate run is writing to this piece.

    `source_busy` says the same about a translation's original.
    """
    allowed: list[PieceAction] = []
    if not busy:
        for action in (
            Action.EDIT,
            Action.MARK_REVIEWED,
            Action.APPROVE,
            Action.REJECT,
            Action.REOPEN,
        ):
            try:
                next_state(state, action, has_version=has_version)
            except InvalidTransition:
                continue
            allowed.append(PieceAction(action.value))
        ai_may_write = state in TRANSITIONS[Action.AI_RESULT]
        if is_translation:
            if ai_may_write and not source_busy:
                allowed.append(PieceAction.RETRANSLATE)
        else:
            if ai_may_write:
                allowed.append(PieceAction.GENERATE)
            if has_version:
                allowed.append(PieceAction.TRANSLATE)
    if has_version and not analyzing:
        allowed.append(PieceAction.ANALYZE)
    return allowed
