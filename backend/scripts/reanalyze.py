"""Analyse a recording, or a fight the companion app sent, again: after a new pipeline or analysis version, or a fix to
the checks.

A recording keeps its video; its failures and clips are removed and it goes back to "uploaded", so the worker checks it
again (format and content) and analyses it with the version it runs now. A fight keeps its log; its failures, move
occurrences and results are removed and it goes back to "queued" (a change of the action table, such as Sword Saint
Isshin's of 2026-12-10). The owner sees it waiting and then the new report.

    python -m scripts.reanalyze <recording id>
    python -m scripts.reanalyze --fight <fight id>
    docker compose exec backend python -m scripts.reanalyze ...   # with Docker Compose

What the worker is on right now is left alone: wait until it is done. A fight with a recording attached is left alone
too: its clips belong to its failures and its video is gone once attached, so they could not be cut again.
"""

import argparse
import shutil
import sys

from sqlalchemy.orm import Session

from app.db import models as db
from app.db.session import get_sessionmaker
from app.services.recording_service import clips_dir, recordings_dir

BUSY = ("checking", "processing")
FIGHT_BUSY = ("processing",)


class ReanalyzeError(Exception):
    pass


def reanalyze(session: Session, recording_id: int) -> db.Recording:
    """Puts the recording back to "uploaded" without its failures, clips or results; the video stays."""
    row = session.get(db.Recording, recording_id)
    if row is None:
        raise ReanalyzeError(f"No recording {recording_id}.")
    if row.status in BUSY:
        raise ReanalyzeError(f"Recording {recording_id} is {row.status} right now: try again when it is done.")
    row.failures.clear()
    row.status, row.reject_code, row.progress, row.error = "uploaded", None, 0.0, None
    row.processed_at, row.pipeline_version = None, None
    session.commit()
    shutil.rmtree(clips_dir(recordings_dir() / row.storage_path), ignore_errors=True)
    return row


def reanalyze_fight(session: Session, fight_id: int) -> db.Fight:
    """Puts a fight back to "queued" without its failures, move occurrences or results; the log stays."""
    row = session.get(db.Fight, fight_id)
    if row is None:
        raise ReanalyzeError(f"No fight {fight_id}.")
    if row.status in FIGHT_BUSY:
        raise ReanalyzeError(f"Fight {fight_id} is {row.status} right now: try again when it is done.")
    if row.video_status is not None:
        raise ReanalyzeError(f"Fight {fight_id} has a recording attached ({row.video_status}): its clips would be lost.")
    row.failures.clear()
    row.occurrences.clear()
    row.status, row.reject_code, row.error = "queued", None, None
    row.duration_s = row.won = row.phase_reached = None
    row.from_log_start = row.cut_plays = row.reversals = row.chain_mismatches = None
    row.analysis_version = row.processed_at = None
    session.commit()
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("id", type=int, help="the recording's id, or with --fight the fight's (the admin lists and the URLs show it)")
    parser.add_argument("--fight", action="store_true", help="a fight the companion app sent, not a recording")
    args = parser.parse_args(argv)

    with get_sessionmaker()() as session:
        try:
            if args.fight:
                fight = reanalyze_fight(session, args.id)
                print(f"Fight {fight.id} ({fight.boss.slug}) is waiting to be analysed again.")
            else:
                row = reanalyze(session, args.id)
                print(f"Recording {row.id} ({row.original_filename}) is waiting to be checked and analysed again.")
        except ReanalyzeError as exc:
            print(exc, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
