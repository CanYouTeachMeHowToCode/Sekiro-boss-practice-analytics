from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Game(Base):
    __tablename__ = "games"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(200))

    bosses: Mapped[list["Boss"]] = relationship(back_populates="game")


class Boss(Base):
    __tablename__ = "bosses"

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="RESTRICT"))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    name_zh: Mapped[str | None] = mapped_column(String(200))
    location: Mapped[str] = mapped_column(String(200))
    location_zh: Mapped[str | None] = mapped_column(String(200))
    # Where this boss's phase and move data came from; moves share their boss's source.
    source_name: Mapped[str | None] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(Text)
    # The one character in the boss's gold crest, which marks the boss on the site instead of a picture (visual style
    # B); None until the owner picks it.
    crest: Mapped[str | None] = mapped_column(String(1))
    # Where the boss is listed: its place in the seed file, written by seed sync (2026-12-07).
    position: Mapped[int] = mapped_column(Integer, server_default="0")

    game: Mapped[Game] = relationship(back_populates="bosses")
    phases: Mapped[list["BossPhase"]] = relationship(
        back_populates="boss", order_by="BossPhase.phase_number", cascade="all, delete-orphan"
    )
    moves: Mapped[list["Move"]] = relationship(back_populates="boss", cascade="all, delete-orphan")


class BossPhase(Base):
    __tablename__ = "boss_phases"
    __table_args__ = (UniqueConstraint("boss_id", "phase_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    boss_id: Mapped[int] = mapped_column(ForeignKey("bosses.id", ondelete="CASCADE"))
    phase_number: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(100))
    name_zh: Mapped[str | None] = mapped_column(String(100))

    boss: Mapped[Boss] = relationship(back_populates="phases")
    move_links: Mapped[list["PhaseMove"]] = relationship(
        back_populates="phase", order_by="PhaseMove.position", cascade="all, delete-orphan"
    )


class Move(Base):
    __tablename__ = "moves"
    __table_args__ = (
        UniqueConstraint("boss_id", "slug"),
        CheckConstraint(
            "name_zh_source IS NULL OR name_zh_source IN ('wiki', 'translation')",
            name="ck_moves_name_zh_source",
        ),
        CheckConstraint("(name_zh IS NULL) = (name_zh_source IS NULL)", name="ck_moves_name_zh_has_source"),
        # A name taken from a Chinese wiki must say which page; a translation has no page.
        CheckConstraint(
            "(name_zh_source = 'wiki') = (name_zh_source_url IS NOT NULL)", name="ck_moves_name_zh_source_url"
        ),
        CheckConstraint("(source_name IS NULL) = (source_url IS NULL)", name="ck_moves_source_complete"),
        # the clip's file is named by its SHA-256; a move that shares another's clip has that clip's hash too
        CheckConstraint("clip_sha256 IS NULL OR clip_sha256 ~ '^[0-9a-f]{64}$'", name="ck_moves_clip_sha256"),
        CheckConstraint("clip_same_as_id IS NULL OR clip_sha256 IS NOT NULL", name="ck_moves_clip_same_as_has_clip"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    boss_id: Mapped[int] = mapped_column(ForeignKey("bosses.id", ondelete="CASCADE"))
    slug: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200))
    move_type: Mapped[str] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(Text)
    telegraph: Mapped[str | None] = mapped_column(Text)
    counter: Mapped[str | None] = mapped_column(Text)
    common_mistakes: Mapped[str | None] = mapped_column(Text)
    # Chinese versions of the text fields above: translations of the sourced English text.
    description_zh: Mapped[str | None] = mapped_column(Text)
    telegraph_zh: Mapped[str | None] = mapped_column(Text)
    counter_zh: Mapped[str | None] = mapped_column(Text)
    common_mistakes_zh: Mapped[str | None] = mapped_column(Text)
    # Only for a move whose data comes from a different page than its boss's;
    # null means the move uses the boss's source_name / source_url.
    source_name: Mapped[str | None] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(Text)
    # Chinese name: either the name used by a Chinese wiki ('wiki', with the page in
    # name_zh_source_url) or a translation ('translation'), never presented as official.
    name_zh: Mapped[str | None] = mapped_column(String(200))
    name_zh_source: Mapped[str | None] = mapped_column(String(20))
    name_zh_source_url: Mapped[str | None] = mapped_column(Text)
    # The move's clip (move clips, owner 2026-12-27): only the SHA-256 of its file in MOVE_CLIPS_DIR, never the video.
    # Set from seed/move_clips.json. A move that shows another move's clip names it: Tomoe Genichiro's moves show castle
    # Genichiro's (owner, 2026-12-27), and the moveset says so.
    clip_sha256: Mapped[str | None] = mapped_column(String(64))
    clip_same_as_id: Mapped[int | None] = mapped_column(ForeignKey("moves.id", ondelete="SET NULL"))

    boss: Mapped[Boss] = relationship(back_populates="moves")
    clip_same_as: Mapped["Move | None"] = relationship(remote_side=[id])
    phase_links: Mapped[list["PhaseMove"]] = relationship(back_populates="move", cascade="all, delete-orphan")


class PhaseMove(Base):
    """Which moves appear in which phase, and in what order."""

    __tablename__ = "phase_moves"

    boss_phase_id: Mapped[int] = mapped_column(ForeignKey("boss_phases.id", ondelete="CASCADE"), primary_key=True)
    move_id: Mapped[int] = mapped_column(ForeignKey("moves.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)

    phase: Mapped[BossPhase] = relationship(back_populates="move_links")
    move: Mapped[Move] = relationship(back_populates="phase_links")


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        CheckConstraint("result IN ('failed', 'victory')", name="ck_attempts_result"),
        CheckConstraint(
            "failure_category IS NULL OR failure_category IN ('other', 'not_sure')",
            name="ck_attempts_failure_category",
        ),
        CheckConstraint(
            "result = 'failed' OR (failure_move_id IS NULL AND failure_category IS NULL)",
            name="ck_attempts_victory_has_no_failure",
        ),
        CheckConstraint(
            "failure_move_id IS NULL OR failure_category IS NULL",
            name="ck_attempts_single_failure_cause",
        ),
        # Every attempt query filters by user and boss.
        Index("ix_attempts_user_id_boss_id", "user_id", "boss_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    boss_id: Mapped[int] = mapped_column(ForeignKey("bosses.id", ondelete="RESTRICT"), index=True)
    # NOT NULL since V3.1: attempts recorded before accounts existed had to be claimed with
    # `python -m scripts.claim_attempts <username>` before that migration.
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    result: Mapped[str] = mapped_column(String(20))
    phase_reached: Mapped[int] = mapped_column(Integer)
    failure_move_id: Mapped[int | None] = mapped_column(ForeignKey("moves.id", ondelete="RESTRICT"))
    failure_category: Mapped[str | None] = mapped_column(String(20))
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    boss: Mapped[Boss] = relationship()
    user: Mapped["User"] = relationship()
    failure_move: Mapped[Move | None] = relationship()



RECORDING_STATUSES = ("uploaded", "checking", "rejected", "queued", "processing", "done", "failed")
FAILURE_TYPES = ("damage", "posture_break", "death")


class Recording(Base):
    """A fight recording a user uploaded for the failure report (V4 Milestone 3).

    The video stays on disk under RECORDINGS_DIR; only its metadata and path are stored here. The worker moves it
    through the statuses: uploaded -> checking -> rejected (reject_code says why) or queued -> processing -> done
    (or failed).
    """

    __tablename__ = "recordings"
    __table_args__ = (
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in RECORDING_STATUSES) + ")", name="ck_recordings_status"
        ),
        CheckConstraint("progress >= 0 AND progress <= 1", name="ck_recordings_progress"),
        CheckConstraint("status = 'rejected' OR reject_code IS NULL", name="ck_recordings_reject_code_only_if_rejected"),
        # The list shows one user's recordings, newest first; the worker looks for work by status.
        Index("ix_recordings_user_id_created_at", "user_id", "created_at"),
        Index("ix_recordings_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    boss_id: Mapped[int] = mapped_column(ForeignKey("bosses.id", ondelete="RESTRICT"))
    original_filename: Mapped[str] = mapped_column(String(255))
    # relative to RECORDINGS_DIR
    storage_path: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="uploaded", server_default="uploaded")
    # why a recording was rejected, as a code the frontend translates (e.g. too_long, not_genichiro)
    reject_code: Mapped[str | None] = mapped_column(String(40))
    # processing progress, 0 to 1, and an error for the logs when processing failed
    progress: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    # filled in by the worker's check
    duration_s: Mapped[float | None] = mapped_column(Float)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    fps: Mapped[float | None] = mapped_column(Float)
    # the frozen pipeline version that produced the failures
    pipeline_version: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship()
    boss: Mapped[Boss] = relationship()
    failures: Mapped[list["RecordingFailure"]] = relationship(
        back_populates="recording", cascade="all, delete-orphan", order_by="RecordingFailure.time_s"
    )


class RecordingFailure(Base):
    """One failure found in a recording: damage, a posture break or a death, with the move behind it.

    move_id is set only when the system is sure of the move (sure); otherwise candidates holds the moves it could be,
    best first, and the report says the move is uncertain.
    """

    __tablename__ = "recording_failures"
    __table_args__ = (
        CheckConstraint("type IN (" + ", ".join(f"'{t}'" for t in FAILURE_TYPES) + ")", name="ck_recording_failures_type"),
        CheckConstraint("sure OR move_id IS NULL", name="ck_recording_failures_move_only_if_sure"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"), index=True)
    time_s: Mapped[float] = mapped_column(Float)
    type: Mapped[str] = mapped_column(String(20))
    phase: Mapped[int] = mapped_column(Integer)
    sure: Mapped[bool] = mapped_column(Boolean)
    move_id: Mapped[int | None] = mapped_column(ForeignKey("moves.id", ondelete="RESTRICT"))
    # [{"move": slug, "score": float}, ...], best first
    candidates: Mapped[list] = mapped_column(JSON, default=list)
    # the events merged into this failure: [{"type": ..., "time_s": ...}, ...]
    events: Mapped[list] = mapped_column(JSON, default=list)
    # relative to RECORDINGS_DIR; null until the clip is cut
    clip_path: Mapped[str | None] = mapped_column(Text)

    recording: Mapped[Recording] = relationship(back_populates="failures")
    move: Mapped[Move | None] = relationship()

FIGHT_STATUSES = ("queued", "processing", "rejected", "done", "failed")
# a recording attached to a fight for clips (owner decision, 2026-11-30): uploaded -> aligning -> attached (clips cut,
# the video deleted) or rejected (video_reject_code: its format, or not this fight) or failed
FIGHT_VIDEO_STATUSES = ("uploaded", "aligning", "attached", "rejected", "failed")
# a hit's kind (the log analysis, gamelog.fights.Hit): a melee window, or a shot of the boss's
HIT_KINDS = ("attack", "bullet")


class CompanionToken(Base):
    """A connection token of the companion app (V4 M5, companion/plan.md): the user creates it on the account page,
    pastes it into the app once, and the app sends it with every upload. It is shown only when created; only a
    SHA-256 hash of it is stored, as for sessions. It can upload fights and list the user's own fights, nothing else,
    and the user can revoke it at any time."""

    __tablename__ = "companion_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship()


class Fight(Base):
    """One fight the companion app logged from the game's memory and uploaded (V4 M5): one attempt at castle
    Genichiro, from his appearance until he is defeated or the player finally dies.

    The log (gzip-compressed CSV of the game's numbers) stays on disk under RECORDINGS_DIR, never in the database. The
    worker moves it through: queued -> processing -> done (or rejected: not a castle Genichiro fight; or failed).
    """

    __tablename__ = "fights"
    __table_args__ = (
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in FIGHT_STATUSES) + ")", name="ck_fights_status"
        ),
        CheckConstraint("status = 'rejected' OR reject_code IS NULL", name="ck_fights_reject_code_only_if_rejected"),
        CheckConstraint("phase_reached IS NULL OR phase_reached BETWEEN 1 AND 3", name="ck_fights_phase_reached"),
        CheckConstraint(
            "video_status IS NULL OR video_status IN (" + ", ".join(f"'{s}'" for s in FIGHT_VIDEO_STATUSES) + ")",
            name="ck_fights_video_status",
        ),
        CheckConstraint("video_status = 'rejected' OR video_reject_code IS NULL",
                        name="ck_fights_video_reject_code_only_if_rejected"),
        # the app retries an upload that did not get through: the same fight is stored once
        UniqueConstraint("user_id", "client_fight_id", name="uq_fights_user_id_client_fight_id"),
        Index("ix_fights_user_id_created_at", "user_id", "created_at"),
        Index("ix_fights_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    boss_id: Mapped[int] = mapped_column(ForeignKey("bosses.id", ondelete="RESTRICT"))
    # the connection that uploaded it; kept when the token is revoked or deleted
    token_id: Mapped[int | None] = mapped_column(ForeignKey("companion_tokens.id", ondelete="SET NULL"))
    # the app's own id for the fight, so a retried upload is recognised
    client_fight_id: Mapped[str] = mapped_column(String(64))
    app_version: Mapped[str] = mapped_column(String(20))
    # the SHA-256 of the player's sekiro.exe and the version it is (only 1.06 is supported)
    game_sha256: Mapped[str] = mapped_column(String(64))
    game_version: Mapped[str] = mapped_column(String(20))
    # when the fight started, by the player's clock, as the app reports it
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # relative to RECORDINGS_DIR
    storage_path: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="queued", server_default="queued")
    reject_code: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str | None] = mapped_column(Text)
    # filled in by the analysis
    duration_s: Mapped[float | None] = mapped_column(Float)
    won: Mapped[bool | None] = mapped_column(Boolean)
    phase_reached: Mapped[int | None] = mapped_column(Integer)
    # the boss was already there when the log began, so the start of the fight is missing
    from_log_start: Mapped[bool | None] = mapped_column(Boolean)
    # plays stopped before their first damage window (not counted as occurrences), lightning reversals that cost HP
    # (not failures), and chain-check mismatches (a sign something was misread)
    cut_plays: Mapped[int | None] = mapped_column(Integer)
    reversals: Mapped[int | None] = mapped_column(Integer)
    chain_mismatches: Mapped[int | None] = mapped_column(Integer)
    analysis_version: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # the recording the player attached for clips: kept only until its clips are cut (video_path, relative to
    # RECORDINGS_DIR); video time = fight time + video_offset_s, found by lining up video_matched of Wolf's HP drops
    video_status: Mapped[str | None] = mapped_column(String(20))
    video_reject_code: Mapped[str | None] = mapped_column(String(40))
    video_path: Mapped[str | None] = mapped_column(Text)
    video_offset_s: Mapped[float | None] = mapped_column(Float)
    video_matched: Mapped[int | None] = mapped_column(Integer)
    video_error: Mapped[str | None] = mapped_column(Text)
    # the per-hit analysis (M8, research/failure_attribution/plan_m8_product.md): the analysis version that wrote the
    # fight's hits, set in the same transaction as them. None: no per-hit analysis (analysed before it, or not yet);
    # set with no hits: none reached Wolf. The analysis version alone cannot tell (plan item 1, review 2)
    hits_version: Mapped[str | None] = mapped_column(String(40))
    # Wolf's verdicts (deflect, guard, Mikiri, lightning) that fell to no hit, a sign of a hit the occurrences missed:
    # [{"time_s", "animation", "kind"}, ...]; None without the per-hit analysis
    unmatched_responses: Mapped[list | None] = mapped_column(JSON)

    user: Mapped["User"] = relationship()
    boss: Mapped[Boss] = relationship()
    failures: Mapped[list["FightFailure"]] = relationship(
        back_populates="fight", cascade="all, delete-orphan", order_by="FightFailure.time_s"
    )
    occurrences: Mapped[list["FightOccurrence"]] = relationship(
        back_populates="fight", cascade="all, delete-orphan", order_by="FightOccurrence.start_s"
    )
    hits: Mapped[list["FightHit"]] = relationship(
        back_populates="fight", cascade="all, delete-orphan", order_by=lambda: [FightHit.start_s, FightHit.id]
    )


class FightOccurrence(Base):
    """One time the boss's move came during a fight (it reached its damage window), read from the game's memory.

    move_id is set when the move is certain; when the AI chain leaves two moves possible, candidates holds both slugs.
    """

    __tablename__ = "fight_occurrences"

    id: Mapped[int] = mapped_column(primary_key=True)
    fight_id: Mapped[int] = mapped_column(ForeignKey("fights.id", ondelete="CASCADE"), index=True)
    start_s: Mapped[float] = mapped_column(Float)
    end_s: Mapped[float] = mapped_column(Float)
    first_damage_s: Mapped[float] = mapped_column(Float)
    phase: Mapped[int] = mapped_column(Integer)
    move_id: Mapped[int | None] = mapped_column(ForeignKey("moves.id", ondelete="RESTRICT"))
    # [slug, ...] when the move is not certain; empty otherwise
    candidates: Mapped[list] = mapped_column(JSON, default=list)
    # the boss's animation IDs in it
    animations: Mapped[list] = mapped_column(JSON, default=list)
    # one of the fight's failures fell inside it with the same move
    hit: Mapped[bool] = mapped_column(Boolean)

    fight: Mapped[Fight] = relationship(back_populates="occurrences")
    move: Mapped[Move | None] = relationship()


class FightFailure(Base):
    """One failure in a fight: damage, a posture break or a death, with the move behind it (as RecordingFailure, but
    from the game's memory and without a clip)."""

    __tablename__ = "fight_failures"
    __table_args__ = (
        CheckConstraint("type IN (" + ", ".join(f"'{t}'" for t in FAILURE_TYPES) + ")", name="ck_fight_failures_type"),
        CheckConstraint("sure OR move_id IS NULL", name="ck_fight_failures_move_only_if_sure"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    fight_id: Mapped[int] = mapped_column(ForeignKey("fights.id", ondelete="CASCADE"), index=True)
    time_s: Mapped[float] = mapped_column(Float)
    type: Mapped[str] = mapped_column(String(20))
    phase: Mapped[int] = mapped_column(Integer)
    sure: Mapped[bool] = mapped_column(Boolean)
    move_id: Mapped[int | None] = mapped_column(ForeignKey("moves.id", ondelete="RESTRICT"))
    # [{"move": slug, "score": float}, ...]
    candidates: Mapped[list] = mapped_column(JSON, default=list)
    # the events merged into this failure: [{"type": ..., "time_s": ...}, ...]
    events: Mapped[list] = mapped_column(JSON, default=list)
    # the clip cut from the attached recording (relative to RECORDINGS_DIR) and where it starts, in fight time
    clip_path: Mapped[str | None] = mapped_column(Text)
    clip_start_s: Mapped[float | None] = mapped_column(Float)
    # its events that fall to no hit: [{"type", "time_s", "why"}, ...]; None without the per-hit analysis (M8)
    unmatched: Mapped[list | None] = mapped_column(JSON)

    fight: Mapped[Fight] = relationship(back_populates="failures")
    move: Mapped[Move | None] = relationship()


class FightHit(Base):
    """One hit of a fight (M8, research/failure_attribution/plan_m8_product.md section 3.3): a damage window a move
    occurrence reached, with Wolf's response and its outcomes, as the log analysis gives it (gamelog.fights.Hit).

    The worker links a hit to the occurrence and the failure rows it made from them, never by their place in the stored
    lists, which are sorted by time (plan item 1, review 1). Written in the same transaction as Fight.hits_version and
    removed with the fight's other results when it is analysed again."""

    __tablename__ = "fight_hits"
    __table_args__ = (
        CheckConstraint("kind IN (" + ", ".join(f"'{k}'" for k in HIT_KINDS) + ")", name="ck_fight_hits_kind"),
        # the analysis counts a hit number of one play once: a retried write cannot store it twice
        UniqueConstraint("fight_id", "occurrence_id", "animation", "number", "start_s", name="uq_fight_hits_hit"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    fight_id: Mapped[int] = mapped_column(ForeignKey("fights.id", ondelete="CASCADE"), index=True)
    occurrence_id: Mapped[int] = mapped_column(ForeignKey("fight_occurrences.id", ondelete="CASCADE"), index=True)
    # the failure its events fall to; None when it caused none
    failure_id: Mapped[int | None] = mapped_column(ForeignKey("fight_failures.id", ondelete="SET NULL"), index=True)
    # its place among the hits of its animation, from 1
    number: Mapped[int] = mapped_column(Integer)
    animation: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10))
    phase: Mapped[int] = mapped_column(Integer)
    # its window, in fight time; a shot's start_s is when it was fired
    start_s: Mapped[float] = mapped_column(Float)
    end_s: Mapped[float] = mapped_column(Float)
    # when it met Wolf; None: it did not
    contact_s: Mapped[float | None] = mapped_column(Float)
    # deflect, guard, mikiri, lightning (the game's verdicts); dodge, jump, prosthetic, combat_art, attack, guard_up,
    # none (inferred from what Wolf was doing); unclear
    response: Mapped[str] = mapped_column(String(20))
    # the prosthetic tool or the combat art, for those two responses
    tool: Mapped[int | None] = mapped_column(Integer)
    # damage, posture_break, death, both_recoil; or contact; or no_contact
    outcomes: Mapped[list] = mapped_column(JSON, default=list)
    # Wolf's guard behind it (for M7's timing): the guard-raise animation of his latest press, seconds from that press
    # to the contact (or the window's opening), whether a perfect-deflect window it opened was still open; None: he was
    # not guarding
    press_anim: Mapped[int | None] = mapped_column(Integer)
    press_s: Mapped[float | None] = mapped_column(Float)
    press_window: Mapped[bool | None] = mapped_column(Boolean)
    # a deflect pressed again in the frame of the hit: how it was settled (posture, hp, unsettled, other); None otherwise
    repress: Mapped[str | None] = mapped_column(String(20))
    flags: Mapped[list] = mapped_column(JSON, default=list)

    fight: Mapped[Fight] = relationship(back_populates="hits")
    occurrence: Mapped[FightOccurrence] = relationship()
    failure: Mapped[FightFailure | None] = relationship()


class CompanionLog(Base):
    """The companion app's own log, sent by the user from the app for the private test's administrator (app 0.2.1;
    owner, 2026-12-01). The app leaves out the connection token, the shared password and the login cookie, and masks
    the Windows user name. The gzip file stays on disk under RECORDINGS_DIR, like the fight logs, and goes with them
    when the private test ends; only the admin view reads it."""

    __tablename__ = "companion_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_id: Mapped[int | None] = mapped_column(ForeignKey("companion_tokens.id", ondelete="SET NULL"))
    app_version: Mapped[str] = mapped_column(String(20))
    # the text's size once decompressed
    size_bytes: Mapped[int] = mapped_column(Integer)
    # relative to RECORDINGS_DIR
    storage_path: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("username = lower(username)", name="ck_users_username_lowercase"),
        CheckConstraint(
            "preferred_language IS NULL OR preferred_language IN ('en', 'zh')", name="ck_users_preferred_language"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Stored lowercase so usernames are unique regardless of case.
    username: Mapped[str] = mapped_column(String(30), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    # Interface language chosen in the app; null until the user picks one.
    preferred_language: Mapped[str | None] = mapped_column(String(5))
    # An admin may open every user's recordings and reports, read-only (owner decision, 2026-11-18; an exception to
    # per-user isolation, CLAUDE.md 7.3). Set only from the server's command line (scripts/set_admin.py), never
    # through the API.
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class UserSession(Base):
    """A login session. Only a SHA-256 hash of the cookie token is stored."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="sessions")
