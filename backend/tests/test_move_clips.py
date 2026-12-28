"""Move clips (owner, 2026-12-27): a short clip of each move on the moveset, game footage kept out of the repository, for
logged-in users only. The database holds each move's file hash from seed/move_clips.json; the files are in
MOVE_CLIPS_DIR."""
import json

import pytest
from pydantic import ValidationError

from app.seed import CLIPS_FILE, MoveClipData, SeedError, load_move_clips, sync_move_clips

CASTLE_COMBO = "genichiro-ashina/slash-combo"


@pytest.fixture()
def clipped(seeded_session):
    sync_move_clips(seeded_session, load_move_clips())
    return seeded_session


def _sha(clips, key):
    return next(c.sha256 for c in clips if f"{c.boss}/{c.move}" == key)


def _move(client, boss, move):
    data = client.get(f"/api/bosses/{boss}").json()
    return next(m for p in data["phases"] for m in p["moves"] if m["id"] == move)


def test_the_manifest_lists_hashes_only_and_shares_castle_clips_with_tomoe():
    clips = load_move_clips()
    keys = [f"{c.boss}/{c.move}" for c in clips]
    assert len(keys) == len(set(keys)) == 78
    own = [c for c in clips if c.sha256]
    assert len(own) == 63 and all(len(c.sha256) == 64 for c in own)
    shared = [c for c in clips if c.same_as]
    # every Tomoe move but the Mortal Blade shows its castle move's clip (owner, 2026-12-27)
    assert {c.boss for c in shared} == {"genichiro-way-of-tomoe"} and len(shared) == 15
    assert all(c.same_as.startswith("genichiro-ashina/") for c in shared)
    assert "genichiro-way-of-tomoe/mortal-blade" in {f"{c.boss}/{c.move}" for c in own}
    # nothing but these fields: no recording names, no times (the sources stay on the owner's computer)
    assert {k for entry in json.loads(CLIPS_FILE.read_text(encoding="utf-8")) for k in entry} <= {"boss", "move", "sha256", "same_as"}


def test_the_boss_api_says_which_moves_have_a_clip_and_which_share_one(clipped, anon_client):
    tomoe = _move(anon_client, "genichiro-way-of-tomoe", "slash-combo")
    assert tomoe["has_clip"] is True and tomoe["clip_same_as"] == CASTLE_COMBO
    blade = _move(anon_client, "genichiro-way-of-tomoe", "mortal-blade")         # Tomoe's own clip
    assert blade["has_clip"] is True and blade["clip_same_as"] is None
    castle = _move(anon_client, "genichiro-ashina", "slash-combo")
    assert castle["has_clip"] is True and castle["clip_same_as"] is None
    owl = anon_client.get("/api/bosses/owl-father").json()
    assert not any(m["has_clip"] for p in owl["phases"] for m in p["moves"])


def test_a_move_without_the_sync_has_no_clip(seeded_session, anon_client):
    assert _move(anon_client, "genichiro-ashina", "slash-combo")["has_clip"] is False


def test_the_clip_is_for_logged_in_users_only(clipped, anon_client, tmp_path, monkeypatch):
    sha = _sha(load_move_clips(), CASTLE_COMBO)
    (tmp_path / f"{sha}.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 4)
    monkeypatch.setenv("MOVE_CLIPS_DIR", str(tmp_path))
    assert anon_client.get("/api/bosses/genichiro-ashina/moves/slash-combo/clip").status_code == 401


def test_a_logged_in_user_gets_the_clip_and_can_seek(clipped, client, tmp_path, monkeypatch):
    sha = _sha(load_move_clips(), CASTLE_COMBO)
    body = b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 4
    (tmp_path / f"{sha}.mp4").write_bytes(body)
    monkeypatch.setenv("MOVE_CLIPS_DIR", str(tmp_path))
    resp = client.get("/api/bosses/genichiro-ashina/moves/slash-combo/clip")
    assert resp.status_code == 200 and resp.content == body
    assert resp.headers["content-type"] == "video/mp4" and resp.headers["cache-control"] == "private, no-cache"
    part = client.get("/api/bosses/genichiro-ashina/moves/slash-combo/clip", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and part.content == body[:100]
    # a Tomoe move plays the castle move's file
    shared = client.get("/api/bosses/genichiro-way-of-tomoe/moves/slash-combo/clip")
    assert shared.status_code == 200 and shared.content == body


def test_no_clip_no_file_no_such_move_are_all_not_found(clipped, client, tmp_path, monkeypatch):
    monkeypatch.setenv("MOVE_CLIPS_DIR", str(tmp_path))
    assert client.get("/api/bosses/genichiro-ashina/moves/slash-combo/clip").status_code == 404     # file missing
    assert client.get("/api/bosses/owl-father/moves/firecrackers/clip").status_code == 404           # no clip
    assert client.get("/api/bosses/genichiro-ashina/moves/no-such-move/clip").status_code == 404
    assert client.get("/api/bosses/no-such-boss/moves/slash-combo/clip").status_code == 404
    # the path comes from the database's hash, never from the request
    assert client.get("/api/bosses/genichiro-ashina/moves/..%2F..%2Fetc%2Fpasswd/clip").status_code == 404


def test_a_move_dropped_from_the_manifest_loses_its_clip(clipped, anon_client):
    kept = [c for c in load_move_clips() if f"{c.boss}/{c.move}" != "genichiro-ashina/advance"
            and c.same_as != "genichiro-ashina/advance"]
    sync_move_clips(clipped, kept)
    assert _move(anon_client, "genichiro-ashina", "advance")["has_clip"] is False
    assert _move(anon_client, "genichiro-way-of-tomoe", "advance")["has_clip"] is False
    assert _move(anon_client, "genichiro-ashina", "slash-combo")["has_clip"] is True


@pytest.mark.parametrize("entries, message", [
    ([{"boss": "genichiro-ashina", "move": "no-such-move", "sha256": "a" * 64}], "no such move"),
    ([{"boss": "genichiro-ashina", "move": "advance", "sha256": "A" * 64}], "64 lowercase"),
    ([{"boss": "genichiro-ashina", "move": "advance", "sha256": "a" * 64},
      {"boss": "genichiro-ashina", "move": "advance", "sha256": "b" * 64}], "more than once"),
    ([{"boss": "genichiro-way-of-tomoe", "move": "advance", "same_as": "genichiro-ashina/advance"}], "no clip of its own"),
    ([{"boss": "isshin-sword-saint", "move": "slash-combo", "sha256": "a" * 64},
      {"boss": "genichiro-ashina", "move": "slash-combo", "same_as": "isshin-sword-saint/slash-combo"}], "can be shared"),
])
def test_an_invalid_manifest_is_refused(seeded_session, entries, message):
    with pytest.raises(SeedError, match=message):
        sync_move_clips(seeded_session, [MoveClipData.model_validate(e) for e in entries])


def test_an_entry_needs_exactly_one_of_hash_and_shared_move():
    with pytest.raises(ValidationError):
        MoveClipData(boss="genichiro-ashina", move="advance")
    with pytest.raises(ValidationError):
        MoveClipData(boss="genichiro-ashina", move="advance", sha256="a" * 64, same_as="genichiro-ashina/slash-combo")
