"""What the worker needs from the failure attribution pipeline, and the installed pipeline.

An analyzer checks that a video is a castle Genichiro fight (check) and finds the failures in it (analyze), each with
its move when the pipeline is sure of it and its candidates otherwise. The pipeline is the analysis package
(analysis/sekiro_analysis, version 2), installed in the worker's image; it needs a local data folder
(ANALYSIS_DATA_DIR) with the references taken from the owner's recordings and the game's images, which are never in
the repository (research/failure_attribution/scripts/export_analysis_data.py writes it). Without the package or the
folder, or when the image decodes video differently from the research, there is no analyzer, and queued recordings
wait.
"""

import logging
import os
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class FoundFailure:
    time_s: float
    type: str                                   # damage, posture_break or death
    phase: int
    sure: bool
    move: str | None = None                     # the move's slug, given only when sure
    candidates: tuple[tuple[str, float], ...] = ()   # (slug, score), best first
    events: tuple[tuple[str, float], ...] = ()       # (type, time_s) of the events merged into this failure


class Analyzer(Protocol):
    version: str

    def check(self, video: Path) -> str | None:
        """Why the video is not a castle Genichiro fight, as a reject code, or None when it is."""
        ...

    def analyze(self, video: Path, progress: Callable[[float], None]) -> list[FoundFailure]:
        """The failures in the video; calls progress with a fraction from 0 to 1 as it goes."""
        ...


class PipelineAnalyzer:
    """The analysis package. Each analysis runs in a temporary work folder, removed afterwards."""

    def __init__(self, data_dir: str, device: str | None = None):
        from sekiro_analysis import pipeline

        self._pipeline = pipeline
        self.data = pipeline.Data(data_dir)
        self.device = device or pipeline.default_device()
        self.version = pipeline.VERSION

    def check(self, video: Path) -> str | None:
        code, scores = self._pipeline.check(video, self.data, self.device)
        log.info("upload check of %s: %s %s", video.name, code or "castle Genichiro", scores)
        return code

    def analyze(self, video: Path, progress: Callable[[float], None]) -> list[FoundFailure]:
        with tempfile.TemporaryDirectory(prefix="analysis-") as work:
            found = self._pipeline.analyze(video, work, self.data, self.device, progress)
        return [FoundFailure(time_s=f.time_s, type=f.type, phase=f.phase, sure=f.sure, move=f.move,
                             candidates=f.candidates, events=f.events) for f in found]


class LogAnalyzer(Protocol):
    """The analysis of the companion app's fight logs (sekiro_analysis.gamelog, V4 M5): no data folder, no video."""

    version: str

    def analyze(self, log: Path, boss: str) -> list:
        """The fights of the boss (its slug) in the log (gamelog.fights.Fight), in order."""
        ...


class GameLogAnalyzer:
    def __init__(self):
        from sekiro_analysis import gamelog
        from sekiro_analysis.gamelog import fights

        self._fights = fights
        self.version = gamelog.VERSION

    def analyze(self, log: Path, boss: str) -> list:
        return self._fights.analyze(log, boss)


class VideoAligner(Protocol):
    """Lines up a recording with a fight's log (sekiro_analysis.gamelog.align): (the alignment, None), or (None, why it
    is not this fight)."""

    def align(self, log: Path, video: Path, boss: str) -> tuple:
        ...


class GameLogVideoAligner:
    def __init__(self):
        import cv2  # noqa: F401  (the HUD reader's; without it there is no aligner)

        from sekiro_analysis.gamelog import align, fights

        self._align, self._fights = align, fights

    def align(self, log: Path, video: Path, boss: str) -> tuple:
        found = self._fights.analyze(log, boss)
        if len(found) != 1:
            raise ValueError(f"the log holds {len(found)} fights, not one")
        drops = [self._align.Drop(t, a, b) for t, a, b in found[0].hp_drops]
        video_drops, length = self._align.video_drops(video)
        return self._align.match(drops, video_drops, length)


def load_video_aligner() -> VideoAligner | None:
    """The installed aligner of recordings attached to fights, or None (and why, in the log): it reads the HP bar with
    the analysis package's HUD reader and OpenCV, which the worker image has."""
    try:
        return GameLogVideoAligner()
    except ImportError as exc:
        log.warning("OpenCV or the analysis package is not installed (%s): recordings attached to fights wait", exc)
        return None


def load_log_analyzer() -> LogAnalyzer | None:
    """The installed log analysis, or None (and why, in the log) when the analysis package is not installed."""
    try:
        return GameLogAnalyzer()
    except ImportError as exc:
        log.warning("the analysis package's gamelog is not installed (%s): fight logs wait", exc)
        return None


def load_analyzer() -> Analyzer | None:
    """The installed pipeline, or None (and why, in the log) while the package or its data folder is missing or the
    decoding is not the research's."""
    folder = os.environ.get("ANALYSIS_DATA_DIR")
    if not folder:
        log.warning("ANALYSIS_DATA_DIR is not set: no pipeline")
        return None
    try:
        from sekiro_analysis.pipeline import Data
    except ImportError as exc:
        log.warning("the analysis package is not installed (%s): no pipeline", exc)
        return None
    missing = Data(folder).missing()
    if missing:
        log.warning("the analysis data folder %s lacks %s: no pipeline", folder, ", ".join(missing))
        return None
    # The steps read the HUD and the boss from decoded pixels; with another decoding the results would differ from
    # the measured version 2 (sekiro_analysis/decode.py).
    from sekiro_analysis import decode

    if not decode.same_as_research():
        log.error("this image's OpenCV decodes video differently from the research (sekiro_analysis/decode.py): "
                  "no pipeline")
        return None
    return PipelineAnalyzer(folder, os.environ.get("ANALYSIS_DEVICE") or None)
