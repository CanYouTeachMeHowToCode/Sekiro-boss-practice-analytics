"""The offline command: the public recording in, his attacks with the answers and keys out, and a live run against its own keys."""
import csv
import json
from pathlib import Path

from research.sekiro_agent import defend, demo
from sekiro_analysis.gamelog import fights


def shown(readme):
    """The output a README shows; what it shows is what the command prints."""
    lines = Path(demo.__file__).with_name(readme).read_text(encoding="utf-8").split("```text\n")[1].split("```")[0].splitlines()
    assert len(lines) == 6
    return set(lines)


def test_the_public_recording_shows_every_kind_of_answer(capsys):
    demo.main([])
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if " s  " in line]
    assert out.isascii() and "Isshin, the Sword Saint, 150 s of a fight that a person played" in out and shown("README.md") <= set(out.splitlines())
    assert len(lines) == 41 and "41 blows answered. Of the other 72, he broke off 54" in out
    assert {line.split()[-1] for line in lines} == {"K", "L", "J", "W+L", "K+U"}
    for words in ("Perilous Sweep  ", "Mikiri", "Lightning Sweep", "blow 4 of 4"):
        assert words in out


def test_it_says_the_same_in_chinese(capsys):
    demo.main(["--zh"])
    out = capsys.readouterr().out
    assert out.count(" s  ") == 41 and "后撤横扫" in out and "用樱舞接住" in out and "deflect" not in out
    assert shown("README.zh-CN.md") <= set(out.splitlines())


def test_a_live_run_is_compared_with_the_keys_it_pressed(tmp_path, capsys):
    with fights.open_log(demo.SAMPLE) as f:
        rows = list(csv.DictReader(f))
    half = rows[:len(rows) // 3]
    with open(tmp_path / "session.csv", "w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, rows[0])
        out.writeheader()
        out.writerows(half)
    _, _, _, keys = demo.decide(tmp_path / "session.csv")
    presses = [{"asked": t + .001, "key": key, "threat": list(b.key) if isinstance(b, defend.Blow) else [], "branch": "" if isinstance(b, defend.Blow) else b}
               for t, key, b, _ in keys]
    presses[3]["key"] = "jump"                                  # one that this version would not press
    (tmp_path / "record.json").write_text(json.dumps({"version": "abc1234", "presses": [*presses, {"asked": 1.0, "key": "forward", "threat": [], "branch": ""}]}))
    demo.main([str(tmp_path)])
    n = len(keys)
    out = capsys.readouterr().out
    assert n > 20 and f"(version abc1234) pressed {n} keys" in out and f"{n - 1} come out at the same" in out and "1 do not, and 1 are new" in out
