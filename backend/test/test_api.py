import asyncio
import uuid
from typing import Any

from httpx import AsyncClient, Response
from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import ContentPiece
from conftest import create_campaign, create_piece


async def transition(
    client: AsyncClient, piece: dict[str, Any], action: str, **extra: Any
) -> Response:
    return await client.post(
        f"/api/content/{piece['id']}/transitions",
        json={"expected_version": piece["version"], "action": action, **extra},
    )


async def edit(client: AsyncClient, piece: dict[str, Any], headline: str) -> Response:
    return await client.put(
        f"/api/content/{piece['id']}/text",
        json={
            "expected_version": piece["version"],
            "headline": headline,
            "body": "Body.",
        },
    )


async def test_campaign_lists_its_pieces_and_state_counts(client: AsyncClient) -> None:
    piece = await create_piece(client)

    listed = (await client.get("/api/campaigns")).json()
    detail = (await client.get(f"/api/campaigns/{piece['campaign_id']}")).json()

    assert listed[0]["state_counts"] == {"draft": 1}
    assert [item["id"] for item in detail["pieces"]] == [piece["id"]]
    assert detail["pieces"][0]["headline"] is None


async def test_review_flow_from_human_draft_to_approved_and_back(
    client: AsyncClient,
) -> None:
    piece = await create_piece(client, with_text=True)
    assert piece["review_state"] == "draft"

    piece = (await transition(client, piece, "mark_reviewed", reviewer="Sam")).json()
    piece = (await transition(client, piece, "approve")).json()
    assert piece["review_state"] == "approved"
    assert "edit" not in piece["allowed_actions"]

    refused = await edit(client, piece, "Changed")
    assert (refused.status_code, refused.json()["code"]) == (409, "invalid_transition")

    piece = (await transition(client, piece, "reopen")).json()
    piece = (await transition(client, piece, "reject", comment="Too flat")).json()
    assert piece["review_state"] == "rejected"
    assert [event["action"] for event in piece["review_events"]] == [
        "reject",
        "reopen",
        "approve",
        "mark_reviewed",
    ]
    assert piece["review_events"][0]["comment"] == "Too flat"
    assert piece["review_events"][-1]["reviewer"] == "Sam"


async def test_edits_append_versions(client: AsyncClient) -> None:
    piece = await create_piece(client, with_text=True)

    updated = (await edit(client, piece, "Colder")).json()

    assert updated["headline"] == "Colder"
    assert [version["number"] for version in updated["versions"]] == [2, 1]
    assert updated["version"] > piece["version"]


async def test_a_stale_version_is_a_conflict_and_changes_nothing(
    client: AsyncClient,
) -> None:
    piece = await create_piece(client, with_text=True)
    assert (await edit(client, piece, "First")).status_code == 200

    stale = await edit(client, piece, "Second")

    assert (stale.status_code, stale.json()["code"]) == (409, "version_conflict")
    current = (await client.get(f"/api/content/{piece['id']}")).json()
    assert current["headline"] == "First"


async def test_two_writers_with_the_same_version_cannot_both_win(
    client: AsyncClient,
) -> None:
    piece = await create_piece(client, with_text=True)

    # Hold the row lock so both requests are in flight before either can proceed.
    async with get_sessionmaker()() as blocker:
        await blocker.execute(
            select(ContentPiece)
            .where(ContentPiece.id == uuid.UUID(piece["id"]))
            .with_for_update()
        )
        writers = [
            asyncio.create_task(edit(client, piece, name)) for name in ("A", "B")
        ]
        await asyncio.sleep(0.2)
        assert not any(writer.done() for writer in writers)
        await blocker.rollback()
    responses = await asyncio.gather(*writers)

    assert sorted(response.status_code for response in responses) == [200, 409]


async def test_errors_share_one_shape(client: AsyncClient) -> None:
    piece = await create_piece(client, with_text=True)
    campaign = await create_campaign(client)

    missing = await client.get(f"/api/content/{uuid.uuid4()}")
    no_comment = await transition(client, piece, "reject")
    nul = await client.post(
        f"/api/campaigns/{campaign['id']}/content",
        json={"kind": "headline", "name": "a\u0000b", "brief": "x"},
    )
    illegal = await transition(client, piece, "approve")

    assert (missing.status_code, missing.json()["code"]) == (404, "not_found")
    assert (no_comment.status_code, no_comment.json()["code"]) == (
        422,
        "validation_error",
    )
    assert (nul.status_code, nul.json()["code"]) == (422, "validation_error")
    assert (illegal.status_code, illegal.json()["code"]) == (409, "invalid_transition")
    assert set(illegal.json()) == {"code", "detail"}
