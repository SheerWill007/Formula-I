"""Practice purge must clear every table that references a session.

The database test runs only against an explicit TEST_DATABASE_URL so it can
never touch the DATABASE_URL in a local .env (which may be production).
"""

import os

import pytest
from sqlalchemy import create_engine, inspect, text

from ingestion import auto_ingest

TEST_DB = os.environ.get("TEST_DATABASE_URL", "")


def test_purge_is_opt_in(monkeypatch):
    monkeypatch.delenv("PURGE_OLD_PRACTICE_SESSIONS", raising=False)
    assert auto_ingest.purge_enabled() is False
    monkeypatch.setenv("PURGE_OLD_PRACTICE_SESSIONS", "true")
    assert auto_ingest.purge_enabled() is True


@pytest.mark.skipif(not TEST_DB, reason="set TEST_DATABASE_URL to a migrated throwaway Postgres")
def test_delete_sessions_clears_newer_child_tables():
    key = 990001
    engine = create_engine(TEST_DB)
    try:
        with engine.begin() as conn:
            if not inspect(conn).has_table("race_control_events"):
                pytest.skip("TEST_DATABASE_URL is not migrated")
            conn.execute(text("DELETE FROM race_control_events WHERE session_key = :k"), {"k": key})
            conn.execute(text("DELETE FROM sessions WHERE session_key = :k"), {"k": key})
            conn.execute(
                text(
                    "INSERT INTO sessions (session_key, year, gp_name, session_type, session_name) "
                    "VALUES (:k, 2025, 'Purge Test Grand Prix', 'FP1', 'Practice 1')"
                ),
                {"k": key},
            )
            conn.execute(
                text("INSERT INTO race_control_events (session_key, message) VALUES (:k, 'GREEN FLAG')"),
                {"k": key},
            )

        with engine.connect() as conn:
            auto_ingest.delete_sessions(conn, [key])
            conn.commit()

        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM sessions WHERE session_key = :k"), {"k": key}).scalar() == 0
            assert conn.execute(
                text("SELECT count(*) FROM race_control_events WHERE session_key = :k"), {"k": key}
            ).scalar() == 0
    finally:
        engine.dispose()
