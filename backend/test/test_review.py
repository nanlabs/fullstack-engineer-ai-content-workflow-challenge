from itertools import product

import pytest

from app.domain.review import (
    Action,
    InvalidTransition,
    PieceAction,
    ReviewState,
    allowed_actions,
    next_state,
)

S, A = ReviewState, Action

# Every legal move. Any (state, action) pair missing here must be rejected.
LEGAL = {
    (S.DRAFT, A.AI_RESULT): S.AI_SUGGESTED,
    (S.AI_SUGGESTED, A.AI_RESULT): S.AI_SUGGESTED,
    (S.REVIEWED, A.AI_RESULT): S.AI_SUGGESTED,
    (S.REJECTED, A.AI_RESULT): S.AI_SUGGESTED,
    (S.DRAFT, A.EDIT): S.DRAFT,
    (S.AI_SUGGESTED, A.EDIT): S.REVIEWED,
    (S.REVIEWED, A.EDIT): S.REVIEWED,
    (S.REJECTED, A.EDIT): S.REVIEWED,
    (S.DRAFT, A.MARK_REVIEWED): S.REVIEWED,
    (S.AI_SUGGESTED, A.MARK_REVIEWED): S.REVIEWED,
    (S.REVIEWED, A.APPROVE): S.APPROVED,
    (S.AI_SUGGESTED, A.REJECT): S.REJECTED,
    (S.REVIEWED, A.REJECT): S.REJECTED,
    (S.APPROVED, A.REOPEN): S.REVIEWED,
}


@pytest.mark.parametrize(("state", "action"), list(product(ReviewState, Action)))
def test_every_state_and_action_pair(state: ReviewState, action: Action) -> None:
    expected = LEGAL.get((state, action))
    if expected is None:
        with pytest.raises(InvalidTransition):
            next_state(state, action, has_version=True)
    else:
        assert next_state(state, action, has_version=True) is expected


def test_an_empty_draft_cannot_be_marked_reviewed() -> None:
    with pytest.raises(InvalidTransition):
        next_state(S.DRAFT, A.MARK_REVIEWED, has_version=False)


def actions(
    state: ReviewState,
    *,
    has_version: bool = True,
    is_translation: bool = False,
    busy: bool = False,
    analyzing: bool = False,
) -> set[PieceAction]:
    return set(
        allowed_actions(
            state,
            has_version=has_version,
            is_translation=is_translation,
            busy=busy,
            analyzing=analyzing,
        )
    )


P = PieceAction


def test_approved_content_can_only_be_reopened_translated_or_analyzed() -> None:
    assert actions(S.APPROVED) == {P.REOPEN, P.TRANSLATE, P.ANALYZE}


def test_an_empty_draft_can_be_written_or_generated() -> None:
    assert actions(S.DRAFT, has_version=False) == {P.EDIT, P.GENERATE}


def test_a_running_writer_leaves_only_analysis() -> None:
    assert actions(S.REVIEWED, busy=True) == {P.ANALYZE}


def test_translations_cannot_be_generated_or_translated_again() -> None:
    assert actions(S.AI_SUGGESTED, is_translation=True) == {
        P.RETRANSLATE,
        P.EDIT,
        P.MARK_REVIEWED,
        P.REJECT,
        P.ANALYZE,
    }


def test_a_translation_waits_for_its_busy_original() -> None:
    offered = allowed_actions(
        S.AI_SUGGESTED,
        has_version=True,
        is_translation=True,
        busy=False,
        analyzing=False,
        source_busy=True,
    )

    assert P.RETRANSLATE not in offered


def test_analysis_is_not_offered_while_one_is_running() -> None:
    assert P.ANALYZE not in actions(S.REVIEWED, analyzing=True)
