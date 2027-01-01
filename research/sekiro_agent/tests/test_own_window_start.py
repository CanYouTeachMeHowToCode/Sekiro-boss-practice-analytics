"""The starter of the own-window runs signs tickets and may close a session, so its refusals are tested. No program,
window or key is involved: the state folder is temporary and the start of the program is replaced."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

FOLDER = Path(__file__).resolve().parents[1] / "own_window"
DLL = b"program"
SHA = hashlib.sha256(DLL).hexdigest().upper()


@pytest.fixture
def rig(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("own_window_start", FOLDER / "start.py")
    start = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(start)
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "Window.dll").write_bytes(DLL)
    (tmp_path / "b" / "Window.runtimeconfig.json").write_bytes(b"conf")
    monkeypatch.setattr(start, "ROOT", tmp_path)
    monkeypatch.setattr(start, "CONF_SHA256", hashlib.sha256(b"conf").hexdigest().upper())
    monkeypatch.setattr(start, "layout", lambda: start.ENGLISH)
    monkeypatch.setattr(start, "tasks", lambda name: b"")
    monkeypatch.setenv("COMPUTERNAME", "PC")
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    start.started = []

    def run(cmd, **kw):
        grant = json.loads((tmp_path / "owner.json").read_bytes())
        start.started.append(grant)
        folder = tmp_path / f"{grant['stage']}_{grant['session']}"
        folder.mkdir()
        (folder / "session.json").write_text(json.dumps(record(down=1, up=1, tCount=2)))
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(start.subprocess, "run", run)
    return start


def record(down=0, up=0, **state):
    base = dict(tCount=0, cCount=0, alarm=0, alarmCode=0, stopCode=38, restored=9, status=100_000, second=dict(at=180_000),
                down=dict(enter=down, inserted=down), up=dict(enter=up, inserted=up))
    return dict(Hz=10_000_000, state={**base, **{r: dict(pid=100 + i) for i, r in enumerate(
        ("owner", "target", "control", "executor", "supervisor", "guardian", "restore"))}, **state})


def leave(root, session="old", stage="window_keyboard", report=None, lock=None):
    folder = root / f"{stage}_{session}"
    folder.mkdir()
    if report is not False:
        (folder / "session.json").write_text(json.dumps(report or record()))
    for name in ("SEALED", "LOCKOUT", "owner.json"):
        (root / name).write_text(json.dumps(dict(stage=stage, session=lock if lock and name == "LOCKOUT" else session)))
    return folder


def tree(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("stage", ["window_keyboard", "window_crash"])
def test_a_ticket_says_exactly_what_the_program_accepts(rig, stage):
    source = (FOLDER / "Controller.cs").read_text(encoding="utf-8")
    grant = rig.ticket(stage, SHA, 1000)
    assert len(grant) == 12 and f'"{grant["scope"]}"' in source and f'"{grant["owner"]}"' in source
    assert grant["until"] - grant["from"] <= 900 and grant["budget"] == 1 and grant["assembly"] == SHA
    assert grant["faults"] is False if stage == "window_keyboard" else f'fault="{grant["faults"]}"' in source


def test_a_run_signs_one_ticket_and_starts_once(rig, capsys):
    assert rig.main(["window_crash", "b", SHA]) == 0
    assert len(rig.started) == 1 and rig.started[0]["stage"] == "window_crash"
    assert "8.0 毫秒后 K 被自动松开" in capsys.readouterr().out


def test_a_session_without_a_press_is_closed_unchanged_on_enter(rig):
    folder = leave(rig.ROOT)
    held = {n: (rig.ROOT / n).read_bytes() for n in ("SEALED", "LOCKOUT", "owner.json")}
    assert rig.main(["window_keyboard", "b", SHA]) == 0
    assert {n: (folder / n).read_bytes() for n in held} == held and (folder / "CLOSED.md").is_file()
    assert len(rig.started) == 1


@pytest.mark.parametrize("report", [record(down=1), record(down=1, up=1, tCount=2), record(cCount=1), record(alarm=7),
                                    record(restored=0), False])
def test_a_session_that_pressed_or_is_unclear_is_never_closed_here(rig, report):
    leave(rig.ROOT, report=report)
    before = tree(rig.ROOT)
    assert rig.main(["window_keyboard", "b", SHA]) == 1
    assert tree(rig.ROOT) == before and not rig.started


@pytest.mark.parametrize("block", ["another session's lock", "a role still runs", "game", "stop file", "other program"])
def test_anything_unexpected_stops_the_start_and_changes_nothing(rig, monkeypatch, block):
    leave(rig.ROOT, lock="other" if block == "another session's lock" else None)
    if block == "a role still runs":
        monkeypatch.setattr(rig, "tasks", lambda name: b'"dotnet.exe","105","console"' if name == "dotnet.exe" else b"")
    if block == "game":
        monkeypatch.setattr(rig, "tasks", lambda name: b'"sekiro.exe","9"' if name == "sekiro.exe" else b"")
    if block == "stop file":
        (rig.ROOT / "STOP").touch()
    before = tree(rig.ROOT)
    assert rig.main(["window_keyboard", "b", "0" * 64 if block == "other program" else SHA]) == 1
    assert tree(rig.ROOT) == before and not rig.started


def test_closing_the_console_at_the_prompt_changes_nothing(rig, monkeypatch):
    leave(rig.ROOT)
    before = tree(rig.ROOT)

    def closed(prompt=""):
        raise EOFError
    monkeypatch.setattr("builtins.input", closed)
    with pytest.raises(EOFError):
        rig.main(["window_keyboard", "b", SHA])
    assert tree(rig.ROOT) == before and not rig.started
