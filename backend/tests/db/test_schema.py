import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import session as db_session
from app.db.base import Base
from app.db.models import Attempt, Boss, BossPhase, Game, Move, PhaseMove, User
from scripts.claim_attempts import claim_attempts
from scripts.reset_test_database import alembic_config

APP_TABLES = {"games", "bosses", "boss_phases", "moves", "phase_moves", "attempts", "users", "user_sessions",
              "recordings", "recording_failures", "companion_tokens", "fights", "fight_occurrences", "fight_failures",
              "fight_hits"}
BEFORE_NOT_NULL = "5bc59c89a1b6"  # the revision before attempts.user_id becomes NOT NULL


def make_boss(session: Session, slug: str = "owl-father") -> Boss:
    game = session.query(Game).filter_by(slug="sekiro").one_or_none()
    if game is None:
        game = Game(slug="sekiro", name="Sekiro: Shadows Die Twice")
    boss = Boss(game=game, slug=slug, name=slug.title(), location="Somewhere")
    session.add(boss)
    session.flush()
    return boss


def make_user(session: Session, username: str = "wolf") -> User:
    user = User(username=username, password_hash="not-a-real-hash")
    session.add(user)
    session.flush()
    return user


def remove_mig_rows(engine) -> None:
    """Deletes what the migration tests insert: everything under the 'mig' game, and the 'mig-' users."""
    bosses = "(SELECT id FROM bosses WHERE game_id IN (SELECT id FROM games WHERE slug = 'mig'))"
    with engine.begin() as conn:
        conn.execute(text(f"DELETE FROM attempts WHERE boss_id IN {bosses}"))
        conn.execute(text(f"DELETE FROM moves WHERE boss_id IN {bosses}"))
        conn.execute(text(f"DELETE FROM boss_phases WHERE boss_id IN {bosses}"))
        conn.execute(text(f"DELETE FROM bosses WHERE id IN {bosses}"))
        conn.execute(text("DELETE FROM games WHERE slug = 'mig'"))
        conn.execute(text("DELETE FROM users WHERE username LIKE 'mig-%'"))


def test_migration_creates_expected_tables(engine):
    tables = set(inspect(engine).get_table_names())
    assert APP_TABLES <= tables


def test_models_match_the_migrations(engine):
    """Fails when models.py changes without a matching Alembic migration."""
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert differences == [], (
        "The SQLAlchemy models and the migrations have drifted apart. "
        "Generate a migration with `alembic revision --autogenerate` and review it."
    )


def test_migration_can_downgrade_and_upgrade_again(engine, database_url):
    config = alembic_config(database_url)
    command.downgrade(config, "base")
    assert not APP_TABLES & set(inspect(engine).get_table_names())
    command.upgrade(config, "head")
    assert APP_TABLES <= set(inspect(engine).get_table_names())


def test_adding_attempt_owners_keeps_existing_attempts_as_ownerless(engine, database_url):
    """Upgrading a database that already has V2 attempts must not drop or reassign them."""
    config = alembic_config(database_url)
    command.downgrade(config, "980c7a879ddb")  # the revision before attempts.user_id
    try:
        with engine.begin() as conn:
            game_id = conn.scalar(text("INSERT INTO games (slug, name) VALUES ('mig', 'Mig') RETURNING id"))
            boss_id = conn.scalar(
                text("INSERT INTO bosses (game_id, slug, name, location) VALUES (:g, 'mig-boss', 'M', 'L') RETURNING id"),
                {"g": game_id},
            )
            conn.execute(
                text("INSERT INTO attempts (boss_id, result, phase_reached) VALUES (:b, 'failed', 1)"), {"b": boss_id}
            )

        command.upgrade(config, BEFORE_NOT_NULL)

        with engine.connect() as conn:
            rows = conn.execute(text("SELECT user_id FROM attempts WHERE boss_id = :b"), {"b": boss_id}).all()
        assert rows == [(None,)]
    finally:
        remove_mig_rows(engine)
        command.upgrade(config, "head")


def test_way_of_tomoe_migration_moves_isshin_attempts_up_one_phase(engine, database_url):
    config = alembic_config(database_url)
    command.downgrade(config, "6849ddf003e3")  # the revision before the shift
    try:
        with engine.begin() as conn:
            game_id = conn.scalar(text("INSERT INTO games (slug, name) VALUES ('mig', 'Mig') RETURNING id"))
            ids = {}
            for slug in ("isshin-sword-saint", "mig-other-boss"):
                ids[slug] = conn.scalar(
                    text("INSERT INTO bosses (game_id, slug, name, location) VALUES (:g, :s, 'B', 'L') RETURNING id"),
                    {"g": game_id, "s": slug},
                )
                conn.execute(
                    text("INSERT INTO attempts (boss_id, result, phase_reached) VALUES (:b, 'failed', 2)"),
                    {"b": ids[slug]},
                )

        command.upgrade(config, BEFORE_NOT_NULL)

        with engine.connect() as conn:
            phases = dict(conn.execute(text("SELECT b.slug, a.phase_reached FROM attempts a JOIN bosses b ON b.id = a.boss_id")).all())
        assert phases == {"isshin-sword-saint": 3, "mig-other-boss": 2}
    finally:
        remove_mig_rows(engine)
        command.upgrade(config, "head")


def test_iaijutsu_migration_moves_its_attempts_to_receding_tide(engine, database_url):
    config = alembic_config(database_url)
    command.downgrade(config, "76532dd774e5")  # the revision before the merge
    try:
        with engine.begin() as conn:
            game_id = conn.scalar(text("INSERT INTO games (slug, name) VALUES ('mig', 'Mig') RETURNING id"))
            boss_id = conn.scalar(
                text("INSERT INTO bosses (game_id, slug, name, location) VALUES (:g, 'genichiro-ashina', 'G', 'L') RETURNING id"),
                {"g": game_id},
            )
            phase_id = conn.scalar(
                text("INSERT INTO boss_phases (boss_id, phase_number, name) VALUES (:b, 1, 'Phase 1') RETURNING id"),
                {"b": boss_id},
            )
            moves = {}
            for slug in ("iaijutsu", "receding-tide", "hawk-shot"):
                moves[slug] = conn.scalar(
                    text("INSERT INTO moves (boss_id, slug, name, move_type) VALUES (:b, :s, :s, 'combo') RETURNING id"),
                    {"b": boss_id, "s": slug},
                )
                conn.execute(
                    text("INSERT INTO phase_moves (boss_phase_id, move_id, position) VALUES (:p, :m, :n)"),
                    {"p": phase_id, "m": moves[slug], "n": len(moves)},
                )
            user_id = conn.scalar(text("INSERT INTO users (username, password_hash) VALUES ('mig-wolf', 'x') RETURNING id"))
            for slug in ("iaijutsu", "iaijutsu", "hawk-shot"):
                conn.execute(
                    text(
                        "INSERT INTO attempts (boss_id, user_id, result, phase_reached, failure_move_id) "
                        "VALUES (:b, :u, 'failed', 1, :m)"
                    ),
                    {"b": boss_id, "u": user_id, "m": moves[slug]},
                )

        command.upgrade(config, "head")

        with engine.connect() as conn:
            failures = conn.execute(
                text(
                    "SELECT m.slug FROM attempts a JOIN moves m ON m.id = a.failure_move_id "
                    "WHERE a.boss_id = :b ORDER BY m.slug"
                ),
                {"b": boss_id},
            ).scalars().all()
            remaining = conn.execute(
                text("SELECT slug FROM moves WHERE boss_id = :b ORDER BY slug"), {"b": boss_id}
            ).scalars().all()
            links = conn.scalar(text("SELECT count(*) FROM phase_moves WHERE boss_phase_id = :p"), {"p": phase_id})
        assert failures == ["hawk-shot", "receding-tide", "receding-tide"]
        assert remaining == ["hawk-shot", "receding-tide"]
        assert links == 2
    finally:
        remove_mig_rows(engine)
        command.upgrade(config, "head")


def test_owl_migration_keeps_the_attempts_of_the_rebuilt_moves(engine, database_url):
    config = alembic_config(database_url)
    command.downgrade(config, "7c1e5a9d2b40")  # the revision before the rebuilt moveset
    query = text(
        "SELECT m.slug, a.failure_category, count(*) FROM attempts a LEFT JOIN moves m ON m.id = a.failure_move_id "
        "WHERE a.boss_id = :b GROUP BY 1, 2 ORDER BY 1, 2"
    )
    try:
        with engine.begin() as conn:
            game_id = conn.scalar(text("INSERT INTO games (slug, name) VALUES ('mig', 'Mig') RETURNING id"))
            boss_id = conn.scalar(
                text("INSERT INTO bosses (game_id, slug, name, location) VALUES (:g, 'owl-father', 'O', 'L') RETURNING id"),
                {"g": game_id},
            )
            user_id = conn.scalar(text("INSERT INTO users (username, password_hash) VALUES ('mig-wolf', 'x') RETURNING id"))
            for slug in ("shadowfall", "fire-owl-shadowfall", "double-slash-perilous-sweep", "perilous-sweep"):
                move_id = conn.scalar(
                    text("INSERT INTO moves (boss_id, slug, name, move_type) VALUES (:b, :s, :s, 'combo') RETURNING id"),
                    {"b": boss_id, "s": slug},
                )
                conn.execute(
                    text(
                        "INSERT INTO attempts (boss_id, user_id, result, phase_reached, failure_move_id) "
                        "VALUES (:b, :u, 'failed', 1, :m)"
                    ),
                    {"b": boss_id, "u": user_id, "m": move_id},
                )

        command.upgrade(config, "head")

        with engine.connect() as conn:
            failures = conn.execute(query, {"b": boss_id}).all()
            moves = conn.execute(text("SELECT slug FROM moves WHERE boss_id = :b ORDER BY slug"), {"b": boss_id}).scalars().all()
        # the thrust keeps its attempts under its new slug; nothing tells which part of a split move hit
        assert failures == [("perilous-sweep", None, 1), ("shadowrush", None, 1), (None, "not_sure", 2)]
        assert moves == ["perilous-sweep", "shadowrush"]

        # the seed's new shadowfall (the slashes only) and an attempt with it: a downgrade gives both back to the old move
        with engine.begin() as conn:
            slashes = conn.scalar(
                text("INSERT INTO moves (boss_id, slug, name, move_type) VALUES (:b, 'shadowfall', 's', 'combo') RETURNING id"),
                {"b": boss_id},
            )
            conn.execute(
                text(
                    "INSERT INTO attempts (boss_id, user_id, result, phase_reached, failure_move_id) "
                    "VALUES (:b, :u, 'failed', 2, :m)"
                ),
                {"b": boss_id, "u": user_id, "m": slashes},
            )
        command.downgrade(config, "7c1e5a9d2b40")
        with engine.connect() as conn:
            failures = conn.execute(query, {"b": boss_id}).all()
        assert failures == [("perilous-sweep", None, 1), ("shadowfall", None, 2), (None, "not_sure", 2)]
    finally:
        remove_mig_rows(engine)
        command.upgrade(config, "head")


def test_way_of_tomoe_split_moves_the_isshin_attempts(engine, database_url):
    config = alembic_config(database_url)
    command.downgrade(config, "d2f7a9c41e68")  # the revision before the split
    query = text(
        "SELECT b.slug, a.notes, a.phase_reached, a.result, COALESCE(m.slug, a.failure_category) FROM attempts a "
        "JOIN bosses b ON b.id = a.boss_id LEFT JOIN moves m ON m.id = a.failure_move_id "
        "WHERE b.game_id = :g ORDER BY a.notes"
    )
    # (note, phase reached, result, move) in the old layout: phase 1 the Way of Tomoe, Isshin phases 2-4
    old = [
        ("a01", 1, "failed", "tomoe-mortal-blade-slash"),
        ("a02", 1, "failed", "dragon-flash"),                    # an Isshin move in the Tomoe phase
        ("a03", 2, "failed", "thrust"),
        ("a04", 3, "failed", "ichimonji-double"),
        ("a05", 2, "failed", "long-range-wind-attack"),
        ("a06", 4, "failed", "lightning-slash"),
        ("a07", 4, "victory", None),
        ("a08", 4, "failed", "dragon-flash"),
        ("a09", 3, "failed", "ashina-cross"),
        ("a10", 1, "failed", "tomoe-perilous-grab"),
    ]
    try:
        with engine.begin() as conn:
            game_id = conn.scalar(text("INSERT INTO games (slug, name) VALUES ('mig', 'Mig') RETURNING id"))
            boss_id = conn.scalar(
                text("INSERT INTO bosses (game_id, slug, name, location) VALUES (:g, 'isshin-sword-saint', 'I', 'L') RETURNING id"),
                {"g": game_id},
            )
            for n in (1, 2, 3, 4):
                conn.execute(text("INSERT INTO boss_phases (boss_id, phase_number, name) VALUES (:b, :n, 'P')"), {"b": boss_id, "n": n})
            user_id = conn.scalar(text("INSERT INTO users (username, password_hash) VALUES ('mig-wolf', 'x') RETURNING id"))
            moves = {}
            for slug in ("tomoe-mortal-blade-slash", "tomoe-perilous-grab", "dragon-flash", "thrust", "ichimonji-double",
                         "long-range-wind-attack", "lightning-slash", "ashina-cross", "charged-double-projected-force"):
                moves[slug] = conn.scalar(
                    text("INSERT INTO moves (boss_id, slug, name, move_type) VALUES (:b, :s, :s, 'combo') RETURNING id"),
                    {"b": boss_id, "s": slug},
                )
            for note, phase, result, slug in old:
                conn.execute(
                    text(
                        "INSERT INTO attempts (boss_id, user_id, result, phase_reached, failure_move_id, notes) "
                        "VALUES (:b, :u, :r, :p, :m, :n)"
                    ),
                    {"b": boss_id, "u": user_id, "r": result, "p": phase, "m": moves.get(slug), "n": note},
                )

        command.upgrade(config, "head")

        with engine.connect() as conn:
            attempts = [tuple(r) for r in conn.execute(query, {"g": game_id}).all()]
            slugs = conn.execute(
                text("SELECT b.slug, m.slug FROM moves m JOIN bosses b ON b.id = m.boss_id WHERE b.game_id = :g ORDER BY 1, 2"),
                {"g": game_id},
            ).all()
            phases = conn.execute(text("SELECT phase_number FROM boss_phases WHERE boss_id = :b ORDER BY 1"), {"b": boss_id}).scalars().all()
        tomoe, isshin = "genichiro-way-of-tomoe", "isshin-sword-saint"
        assert attempts == [
            (tomoe, "a01", 1, "failed", "mortal-blade"),            # the Tomoe phase is the new boss, his moves go with it
            (tomoe, "a02", 1, "failed", "not_sure"),
            (isshin, "a03", 1, "failed", "perilous-thrust"),        # renamed, one phase down
            (isshin, "a04", 2, "failed", "ichimonji-double-phases-2-3"),
            (isshin, "a05", 1, "failed", "dragon-flash"),           # the same move as Dragon Flash
            (isshin, "a06", 3, "failed", "not_sure"),               # cannot be told apart
            (isshin, "a07", 3, "victory", None),
            (isshin, "a08", 3, "failed", "dragon-flash-two-shockwaves"),
            (isshin, "a09", 2, "failed", "not_sure"),               # Ashina Cross is phase 1 only
            (tomoe, "a10", 1, "failed", "perilous-grab"),
        ]
        later = ["ichimonji-double-phases-2-3", "mangetsu-phases-2-3", "perilous-thrust-phases-2-3", "pursuing-slash",
                 "slash-combo-phases-2-3"]
        assert [s for b, s in slugs if b == isshin] == sorted(
            ["ashina-cross", "dragon-flash", "dragon-flash-two-shockwaves", "ichimonji-double", "perilous-thrust", *later])
        assert [s for b, s in slugs if b == tomoe] == ["mortal-blade", "perilous-grab"]
        assert phases == [1, 2, 3]

        command.downgrade(config, "d2f7a9c41e68")
        with engine.connect() as conn:
            attempts = [tuple(r) for r in conn.execute(query, {"g": game_id}).all()]
            bosses = conn.execute(text("SELECT slug FROM bosses WHERE game_id = :g"), {"g": game_id}).scalars().all()
        assert bosses == [isshin]
        assert attempts == [
            (isshin, "a01", 1, "failed", "tomoe-mortal-blade-slash"),
            (isshin, "a02", 1, "failed", "not_sure"),
            (isshin, "a03", 2, "failed", "thrust"),
            (isshin, "a04", 3, "failed", "ichimonji-double"),
            (isshin, "a05", 2, "failed", "dragon-flash"),
            (isshin, "a06", 4, "failed", "not_sure"),
            (isshin, "a07", 4, "victory", None),
            (isshin, "a08", 4, "failed", "charged-double-projected-force"),
            (isshin, "a09", 3, "failed", "not_sure"),
            (isshin, "a10", 1, "failed", "tomoe-perilous-grab"),
        ]
    finally:
        remove_mig_rows(engine)
        command.upgrade(config, "head")


def user_id_is_nullable(engine) -> bool:
    with engine.connect() as conn:
        return conn.scalar(
            text(
                "SELECT is_nullable FROM information_schema.columns "
                "WHERE table_name = 'attempts' AND column_name = 'user_id'"
            )
        ) == "YES"


def test_not_null_owner_migration_waits_until_every_attempt_is_claimed(engine, database_url):
    config = alembic_config(database_url)
    command.downgrade(config, BEFORE_NOT_NULL)
    try:
        with engine.begin() as conn:
            game_id = conn.scalar(text("INSERT INTO games (slug, name) VALUES ('mig', 'Mig') RETURNING id"))
            boss_id = conn.scalar(
                text("INSERT INTO bosses (game_id, slug, name, location) VALUES (:g, 'mig-boss', 'M', 'L') RETURNING id"),
                {"g": game_id},
            )
            owner_id = conn.scalar(text("INSERT INTO users (username, password_hash) VALUES ('mig-owner', 'x') RETURNING id"))
            other_id = conn.scalar(text("INSERT INTO users (username, password_hash) VALUES ('mig-other', 'x') RETURNING id"))
            conn.execute(
                text(
                    "INSERT INTO attempts (boss_id, user_id, result, phase_reached) "
                    "VALUES (:b, NULL, 'failed', 1), (:b, NULL, 'failed', 2), (:b, :o, 'failed', 1)"
                ),
                {"b": boss_id, "o": other_id},
            )

        with pytest.raises(RuntimeError, match="2 attempt"):
            command.upgrade(config, "head")
        assert user_id_is_nullable(engine)

        with Session(engine) as session:
            assert claim_attempts(session, "mig-owner") == 2
        command.upgrade(config, "head")

        with engine.connect() as conn:
            owners = conn.execute(text("SELECT user_id FROM attempts WHERE boss_id = :b"), {"b": boss_id}).scalars().all()
        assert sorted(owners) == sorted([owner_id, owner_id, other_id])
        assert not user_id_is_nullable(engine)
    finally:
        remove_mig_rows(engine)
        command.upgrade(config, "head")


def test_move_source_name_and_url_go_together(session):
    boss = make_boss(session)
    session.add(Move(boss=boss, slug="half-source", name="X", move_type="thrust", source_name="Somewhere"))
    with pytest.raises(IntegrityError):
        session.flush()


def test_move_is_stored_once_and_shared_across_phases(session):
    boss = make_boss(session)
    phase_1 = BossPhase(boss=boss, phase_number=1, name="Phase 1")
    phase_2 = BossPhase(boss=boss, phase_number=2, name="Phase 2")
    shadowfall = Move(boss=boss, slug="shadowfall", name="Shadowfall", move_type="thrust")
    teleport = Move(boss=boss, slug="owl-teleport", name="Owl Teleport", move_type="teleport")
    phase_1.move_links.append(PhaseMove(move=shadowfall, position=0))
    # Added out of order to check that position, not insertion order, decides the order.
    phase_2.move_links.extend([PhaseMove(move=teleport, position=1), PhaseMove(move=shadowfall, position=0)])
    session.add_all([phase_1, phase_2])
    session.flush()
    session.expire_all()

    reloaded = session.get(Boss, boss.id)
    assert [p.phase_number for p in reloaded.phases] == [1, 2]
    assert [link.move.slug for link in reloaded.phases[0].move_links] == ["shadowfall"]
    assert [link.move.slug for link in reloaded.phases[1].move_links] == ["shadowfall", "owl-teleport"]
    assert session.query(Move).filter_by(boss_id=boss.id, slug="shadowfall").count() == 1


def test_move_slug_is_unique_within_a_boss_but_not_across_bosses(session):
    owl = make_boss(session, "owl-father")
    monk = make_boss(session, "corrupted-monk")
    session.add_all(
        [
            Move(boss=owl, slug="thrust-attack", name="Thrust", move_type="thrust"),
            Move(boss=monk, slug="thrust-attack", name="Thrust", move_type="thrust"),
        ]
    )
    session.flush()

    session.add(Move(boss=owl, slug="thrust-attack", name="Duplicate", move_type="thrust"))
    with pytest.raises(IntegrityError):
        session.flush()


def test_phase_number_is_unique_within_a_boss(session):
    boss = make_boss(session)
    session.add_all(
        [
            BossPhase(boss=boss, phase_number=1, name="Phase 1"),
            BossPhase(boss=boss, phase_number=1, name="Phase 1 again"),
        ]
    )
    with pytest.raises(IntegrityError):
        session.flush()


def test_attempt_persists_with_nullable_failure_move(session):
    boss = make_boss(session)
    attempt = Attempt(boss=boss, user=make_user(session), result="failed", phase_reached=1, failure_category="not_sure")
    session.add(attempt)
    session.flush()
    session.refresh(attempt)

    assert isinstance(attempt.id, int)
    assert attempt.failure_move_id is None
    assert attempt.notes == ""
    assert attempt.created_at is not None


def test_attempt_can_reference_a_known_move(session):
    boss, user = make_boss(session), make_user(session)
    move = Move(boss=boss, slug="shadowfall", name="Shadowfall", move_type="thrust")
    session.add(Attempt(boss=boss, user=user, result="failed", phase_reached=2, failure_move=move))
    session.flush()

    attempt = session.query(Attempt).one()
    assert attempt.failure_move.slug == "shadowfall"


def test_attempt_must_reference_an_existing_boss(session):
    session.add(Attempt(boss_id=999_999, user=make_user(session), result="victory", phase_reached=1))
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.parametrize(
    "fields",
    [
        {"result": "draw"},
        {"result": "failed", "failure_category": "unknown"},
        {"result": "victory", "failure_category": "not_sure"},
    ],
    ids=["invalid-result", "invalid-category", "victory-with-failure-cause"],
)
def test_attempt_check_constraints(session, fields):
    boss = make_boss(session)
    session.add(Attempt(boss=boss, user=make_user(session), phase_reached=1, **fields))
    with pytest.raises(IntegrityError):
        session.flush()


def test_attempt_cannot_have_both_a_failure_move_and_a_category(session):
    boss, user = make_boss(session), make_user(session)
    move = Move(boss=boss, slug="shadowfall", name="Shadowfall", move_type="thrust")
    session.add(Attempt(boss=boss, user=user, result="failed", phase_reached=1, failure_move=move, failure_category="other"))
    with pytest.raises(IntegrityError):
        session.flush()


def test_fastapi_dependency_reaches_postgres(engine, database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", database_url)
    db_session.get_engine.cache_clear()
    db_session.get_sessionmaker.cache_clear()

    app = FastAPI()

    @app.get("/db-check")
    def db_check(db: Session = Depends(db_session.get_db)):
        return {"tables": db.execute(text("SELECT count(*) FROM games")).scalar_one() >= 0}

    try:
        resp = TestClient(app).get("/db-check")
    finally:
        db_session.get_engine().dispose()
        db_session.get_engine.cache_clear()
        db_session.get_sessionmaker.cache_clear()

    assert resp.status_code == 200
    assert resp.json() == {"tables": True}


def test_existing_bosses_have_no_crest_after_the_crest_migration(engine, database_url):
    config = alembic_config(database_url)
    command.downgrade(config, "e5b2c8d41f07")  # the revision before bosses.crest
    try:
        command.upgrade(config, "head")
        with engine.connect() as conn:
            crests = conn.scalars(text("SELECT crest FROM bosses")).all()
        assert all(c is None for c in crests)
    finally:
        command.upgrade(config, "head")


def test_existing_users_are_not_admins_after_the_admin_migration(engine, database_url):
    config = alembic_config(database_url)
    command.downgrade(config, "a7c3e19d5b42")  # the revision before users.is_admin
    try:
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO users (username, password_hash) VALUES ('mig-before-admin', 'x')"))

        command.upgrade(config, "head")

        with engine.connect() as conn:
            is_admin = conn.scalar(text("SELECT is_admin FROM users WHERE username = 'mig-before-admin'"))
        assert is_admin is False
    finally:
        remove_mig_rows(engine)
        command.upgrade(config, "head")


BEFORE_HITS = "a6d0c4e81f93"  # the revision before fight_hits (M8 item 2)


def test_fights_analysed_before_the_hits_keep_their_rows_and_get_none(engine, database_url):
    """The per-hit migration adds nothing to existing fights: their failures and occurrences stay, the markers are NULL
    and they have no hits, so their reports read as before. A downgrade takes the hits away and keeps the rest."""
    config = alembic_config(database_url)
    command.downgrade(config, BEFORE_HITS)
    counts = text("SELECT (SELECT count(*) FROM fight_failures WHERE fight_id = :f), "
                  "(SELECT count(*) FROM fight_occurrences WHERE fight_id = :f)")
    try:
        with engine.begin() as conn:
            game_id = conn.scalar(text("INSERT INTO games (slug, name) VALUES ('mig', 'Mig') RETURNING id"))
            boss_id = conn.scalar(text("INSERT INTO bosses (game_id, slug, name, location) "
                                       "VALUES (:g, 'mig-boss', 'B', 'L') RETURNING id"), {"g": game_id})
            user_id = conn.scalar(text("INSERT INTO users (username, password_hash) VALUES ('mig-wolf', 'x') RETURNING id"))
            fight_id = conn.scalar(text(
                "INSERT INTO fights (user_id, boss_id, client_fight_id, app_version, game_sha256, game_version, "
                "storage_path, size_bytes, sha256, status, analysis_version, phase_reached) VALUES (:u, :b, 'fight-mig', "
                "'0.4.0', :h, '1.06', 'fights/x.csv.gz', 1, :h, 'done', 'log-v2', 1) RETURNING id"),
                {"u": user_id, "b": boss_id, "h": "0" * 64})
            failure_id = conn.scalar(text(
                "INSERT INTO fight_failures (fight_id, time_s, type, phase, sure, candidates, events) "
                "VALUES (:f, 5.0, 'damage', 1, false, '[]'::json, '[]'::json) RETURNING id"), {"f": fight_id})
            occurrence_id = conn.scalar(text(
                "INSERT INTO fight_occurrences (fight_id, start_s, end_s, first_damage_s, phase, candidates, animations, hit) "
                "VALUES (:f, 4.0, 6.0, 4.5, 1, '[]'::json, '[3000]'::json, true) RETURNING id"), {"f": fight_id})

        command.upgrade(config, "head")

        with engine.connect() as conn:
            assert conn.execute(text("SELECT hits_version, unmatched_responses FROM fights WHERE id = :f"),
                                {"f": fight_id}).one() == (None, None)
            assert conn.scalar(text("SELECT unmatched FROM fight_failures WHERE id = :i"), {"i": failure_id}) is None
            assert conn.scalar(text("SELECT count(*) FROM fight_hits WHERE fight_id = :f"), {"f": fight_id}) == 0
            assert tuple(conn.execute(counts, {"f": fight_id}).one()) == (1, 1)

        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO fight_hits (fight_id, occurrence_id, failure_id, number, animation, kind, phase, start_s, end_s, "
                "contact_s, response, outcomes, flags) VALUES (:f, :o, :i, 1, 3000, 'attack', 1, 4.5, 4.6, 5.0, 'none', "
                "'[\"damage\"]'::json, '[]'::json)"), {"f": fight_id, "o": occurrence_id, "i": failure_id})
        command.downgrade(config, BEFORE_HITS)
        assert "fight_hits" not in set(inspect(engine).get_table_names())
        with engine.connect() as conn:
            assert tuple(conn.execute(counts, {"f": fight_id}).one()) == (1, 1)
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM fights WHERE user_id IN (SELECT id FROM users WHERE username LIKE 'mig-%')"))
        remove_mig_rows(engine)
        command.upgrade(config, "head")
