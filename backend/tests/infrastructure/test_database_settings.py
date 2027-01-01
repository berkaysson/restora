import sqlite3

import database


def test_init_db_enables_wal_persistently(sqlite_db):
    with sqlite3.connect(sqlite_db) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_connection_pragmas(sqlite_db):
    conn = database.get_db_connection()
    try:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 1  # NORMAL
        assert conn.row_factory is sqlite3.Row
    finally:
        conn.close()


def test_init_db_is_idempotent(sqlite_db):
    database.init_db()
    database.init_db()
    with sqlite3.connect(sqlite_db) as conn:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    assert {"documents", "processed_pages"} <= tables


def test_a_database_from_before_the_engine_choice_gets_the_column(sqlite_db):
    with sqlite3.connect(sqlite_db) as conn:
        conn.execute("ALTER TABLE documents DROP COLUMN engine")
        conn.execute("INSERT INTO documents (id, filename, total_pages) VALUES ('old', 'a.pdf', 1)")
    database.init_db()
    conn = database.get_db_connection()
    try:
        assert conn.execute("SELECT engine FROM documents").fetchone()["engine"] is None
    finally:
        conn.close()
