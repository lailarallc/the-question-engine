"""
q01 once returned "We couldn't compute this verdict" on the live site.

Cause (Fly logs, 2026-12-06): the first verdict after an idle spell ran on a
pooled connection the database had already closed, so psycopg2 raised
"server closed the connection unexpectedly" and the API returned its friendly
503. q01 is usually that first request. The engine is now built with
pool_pre_ping, which tests a pooled connection before handing it out and
replaces it if it is dead.

The test reproduces the failure with a local SQLite file: it kills the pooled
connection behind SQLAlchemy's back, then runs a second query.
"""
import db.connection as connection


def test_query_survives_a_pooled_connection_closed_by_the_server(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'probe.db'}")
    monkeypatch.setattr(connection, "_engine", None)
    try:
        assert connection.query("SELECT 1 AS ok") == [{"ok": 1}]

        # The connection now sits idle in the pool. Close the driver-level
        # connection the way a database restart or idle timeout would.
        pool = connection._engine.pool
        idle = pool._pool.queue[0]
        idle.dbapi_connection.close()

        assert connection.query("SELECT 1 AS ok") == [{"ok": 1}]
    finally:
        if connection._engine is not None:
            connection._engine.dispose()
        connection._engine = None
