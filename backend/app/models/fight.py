"""The companion app's connection tokens and the fights it uploads (V4 M5, companion/plan.md)."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel

from app.models.recording import FailureEvent, FailureType, MoveCandidate, RecordingsSummary


class CompanionToken(BaseModel):
    """A connection token as the account page lists it: never the token itself."""

    id: str
    created_at: datetime
    last_used_at: datetime | None = None
    revoked: bool


class NewCompanionToken(CompanionToken):
    """A token just created: the only time the token itself is shown."""

    token: str


class CompanionVersion(BaseModel):
    """What the app asks when it starts: the oldest version the site accepts, and where to get the current one."""

    min_version: str
    download_url: str | None = None


class FightStatus(str, Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    REJECTED = "rejected"
    DONE = "done"
    FAILED = "failed"


class Fight(BaseModel):
    id: str
    boss_id: str
    status: FightStatus
    # why it was rejected, as a code the frontend translates
    reject_code: str | None = None
    # when the fight started, by the player's clock
    started_at: datetime | None = None
    duration_s: float | None = None
    won: bool | None = None
    phase_reached: int | None = None
    # the app was started after the fight had begun, so its start is missing from the report
    from_log_start: bool | None = None
    app_version: str
    game_version: str
    analysis_version: str | None = None
    created_at: datetime
    processed_at: datetime | None = None
    # the recording the player attached for clips: uploaded, aligning, attached, rejected (video_reject_code: its
    # format, or not_this_fight / too_few_hits) or failed; None when there is none
    video_status: str | None = None
    video_reject_code: str | None = None


class FightFailure(BaseModel):
    id: str
    time_s: float
    type: FailureType
    phase: int
    # the move is given only when the analysis is sure of it; otherwise the candidates say what it might be
    sure: bool
    move_id: str | None = None
    candidates: list[MoveCandidate] = []
    events: list[FailureEvent] = []
    # a clip cut from the attached recording, and where it starts in fight time
    has_clip: bool = False
    clip_start_s: float | None = None


class FightOccurrence(BaseModel):
    """One time a move came: it reached its damage window. move_id when the move is certain, else candidates."""

    id: str
    start_s: float
    end_s: float
    first_damage_s: float
    phase: int
    move_id: str | None = None
    candidates: list[str] = []
    hit: bool


class MoveCount(BaseModel):
    """How often a move came in the fight and how often it hit the player, from the occurrences whose move is certain,
    and the failures it caused. Both counts are observed in the game's memory, so hit / came is a real rate (CLAUDE.md
    section 40); it is not a success rate of the player's responses, which are not observed yet."""

    move_id: str
    came: int
    hit: int
    damage: int
    posture_break: int
    death: int


class FightReport(BaseModel):
    fight: Fight
    failures: list[FightFailure]
    occurrences: list[FightOccurrence]
    by_move: list[MoveCount]
    # occurrences and failures whose move is not certain
    uncertain_occurrences: int
    uncertain_failures: int


class FailureTypeCounts(BaseModel):
    damage: int
    posture_break: int
    death: int


class FightSummary(BaseModel):
    """All of a user's analysed fights against one boss, added up the way a fight report counts one fight (owner,
    2026-11-30: which moves kill the player most, across fights)."""

    boss_id: str
    fights: int
    won: int
    # when the first and the last of these fights started (the upload time when the app did not say)
    first_at: datetime | None
    last_at: datetime | None
    by_move: list[MoveCount]
    uncertain_occurrences: int
    # failures whose move is not certain, by kind
    uncertain_failures: FailureTypeCounts


class SentLog(BaseModel):
    """What the app gets back for a log it sent: the number the user can give the administrator."""

    id: str


class AdminCompanionLog(BaseModel):
    """A log the companion app sent, as the admin view lists it."""

    id: str
    owner: str
    app_version: str
    size_bytes: int
    created_at: datetime


class UploadedFight(BaseModel):
    """What the app gets back for an upload."""

    id: str
    status: FightStatus
    # the report page on the site, relative to its root
    report_path: str


class AdminFight(Fight):
    """A fight in the read-only admin view (as AdminRecording): whose it is, the worker's error, and the analysis's
    own checks (plays cut before their damage window, lightning reversals that cost HP, chain-check mismatches, a sign
    something was misread)."""

    owner: str
    error: str | None = None
    size_bytes: int
    cut_plays: int | None = None
    reversals: int | None = None
    chain_mismatches: int | None = None
    # the attached recording: where the fight is in it, how many HP drops lined up, the worker's error
    video_offset_s: float | None = None
    video_matched: int | None = None
    video_error: str | None = None


class AdminFightReport(FightReport):
    owner: str
    error: str | None = None
    cut_plays: int | None = None
    reversals: int | None = None
    chain_mismatches: int | None = None
    video_offset_s: float | None = None
    video_matched: int | None = None
    video_error: str | None = None


class AdminUser(BaseModel):
    """A user in the admin view, to pick whose summary to read: how many recordings and fights they sent."""

    id: str
    username: str
    is_admin: bool
    recordings: int
    fights: int


class AdminUserSummary(BaseModel):
    """One user's data as the admin reads it (owner, 2026-12-01): their companion-app fights, summed as on their own
    Summary page, and apart from them their uploaded recordings, which give failure counts only. The two are never
    merged into one per-move number."""

    user_id: str
    username: str
    fights: list[FightSummary]
    recordings: list[RecordingsSummary]
