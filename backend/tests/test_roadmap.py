"""The roadmap: one vote per person (changeable, removable), tallies, admin-only status."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.anyio


async def test_votes_tallies_and_status(app, household):
    admin = await household.person("Dana", "admin")
    sam = await household.person("Sam", "captain")
    ivy = await household.person("Ivy", "member")

    async with await household.client_for(sam) as c:
        r = await c.post("/api/v1/roadmap", json={"title": "  "})
        assert r.status_code == 422 and r.json()["message"] == "Title is required"
        dark = (await c.post("/api/v1/roadmap", json={"title": "Dark mode"})).json()["id"]
        board = (
            await c.post("/api/v1/roadmap", json={"title": "Leaderboard", "description": " fun "})
        ).json()["id"]
        assert (await c.put(f"/api/v1/roadmap/{dark}/vote", json={"vote": 1})).status_code == 200
        r = await c.put(f"/api/v1/roadmap/{dark}/vote", json={"vote": 2})
        assert r.status_code == 422
        assert (await c.put("/api/v1/roadmap/nope/vote", json={"vote": 1})).status_code == 404
        # Members can't move items through the roadmap.
        r = await c.patch(f"/api/v1/roadmap/{dark}", json={"status": "planned"})
        assert r.status_code == 403

    async with await household.client_for(ivy) as c:
        await c.put(f"/api/v1/roadmap/{dark}/vote", json={"vote": -1})
        await c.put(f"/api/v1/roadmap/{dark}/vote", json={"vote": 1})  # changed her mind
        await c.put(f"/api/v1/roadmap/{board}/vote", json={"vote": -1})
        items = {i["id"]: i for i in (await c.get("/api/v1/roadmap")).json()}
        assert (items[dark]["up"], items[dark]["down"], items[dark]["score"]) == (2, 0, 2)
        assert items[dark]["myVote"] == 1
        assert items[board]["score"] == -1 and items[board]["description"] == "fun"
        await c.put(f"/api/v1/roadmap/{board}/vote", json={"vote": 0})  # taken back
        items = {i["id"]: i for i in (await c.get("/api/v1/roadmap")).json()}
        assert items[board]["myVote"] == 0 and items[board]["score"] == 0

    async with await household.client_for(admin) as c:
        r = await c.patch(f"/api/v1/roadmap/{board}", json={"status": "nope"})
        assert r.json()["message"] == "Invalid status"
        assert (
            await c.patch(f"/api/v1/roadmap/{board}", json={"status": "building"})
        ).status_code == 200
        listed = (await c.get("/api/v1/roadmap")).json()
        # What's being built comes first, then proposals by score.
        assert [(i["title"], i["status"]) for i in listed] == [
            ("Leaderboard", "building"),
            ("Dark mode", "proposed"),
        ]
        assert listed[1]["myVote"] == 0
