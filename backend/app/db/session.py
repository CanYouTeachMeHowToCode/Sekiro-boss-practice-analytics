import os
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def get_database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


# Created lazily so the JSON-backed app still starts without a database
# until the services are switched over in Milestone 2.
@lru_cache
def get_engine() -> Engine:
    return create_engine(get_database_url(), pool_pre_ping=True)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()


@lru_cache
def get_read_sessionmaker() -> sessionmaker[Session]:
    """Sessions that read one moment: REPEATABLE READ and read-only, so every query of a request shares the snapshot of
    its first one. Under the default READ COMMITTED each query sees what was committed before it, and a summary read in
    several queries could count a fight the worker finished halfway through (Codex's verification, 2026-12-26)."""
    engine = get_engine().execution_options(isolation_level="REPEATABLE READ", postgresql_readonly=True)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_read_db() -> Iterator[Session]:
    """A session for the endpoints that only read and add up several queries (summaries, reports, M7)."""
    session = get_read_sessionmaker()()
    try:
        yield session
    finally:
        session.close()
