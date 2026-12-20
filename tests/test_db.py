import sqlite3

import pytest

from gamify import db


def test_new_save_is_at_the_latest_version(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.init_db(conn)
    assert db.schema_version(conn) == len(db.MIGRATIONS)
    db.init_db(conn)  # reopening changes nothing
    assert db.schema_version(conn) == len(db.MIGRATIONS)


def test_old_question_table_loses_its_kind_check_and_keeps_rows(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE skill (id TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE chapter (id INTEGER PRIMARY KEY, skill_id TEXT NOT NULL, number INTEGER NOT NULL,
                              title TEXT NOT NULL, enemy TEXT NOT NULL);
        CREATE TABLE question (id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE,
            chapter_id INTEGER NOT NULL REFERENCES chapter(id),
            kind TEXT NOT NULL CHECK (kind IN ('mc', 'tf', 'typed')), prompt TEXT NOT NULL, choices TEXT,
            answer TEXT NOT NULL, accepted TEXT, explanation TEXT NOT NULL, source_ref TEXT);
        CREATE TABLE answer_log (id INTEGER PRIMARY KEY, question_id INTEGER NOT NULL REFERENCES question(id),
            given TEXT NOT NULL, correct INTEGER NOT NULL, answered_at TEXT NOT NULL DEFAULT (datetime('now')));
        INSERT INTO skill VALUES ('os', 'OS');
        INSERT INTO chapter VALUES (1, 'os', 4, 'Ch', 'chip');
        INSERT INTO question (id, key, chapter_id, kind, prompt, answer, explanation)
            VALUES (7, 'ch04-01', 1, 'tf', 'p', 'true', 'x');
        INSERT INTO answer_log (question_id, given, correct) VALUES (7, 'true', 1);
    """)
    old.close()

    conn = db.connect(path)
    db.init_db(conn)
    assert db.schema_version(conn) == len(db.MIGRATIONS)
    assert "CHECK" not in conn.execute("SELECT sql FROM sqlite_master WHERE name = 'question'").fetchone()[0]
    assert "question_new" not in conn.execute("SELECT sql FROM sqlite_master WHERE name = 'answer_log'").fetchone()[0]
    assert conn.execute("SELECT key FROM question WHERE id = 7").fetchone()[0] == "ch04-01"
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.execute("UPDATE question SET kind = 'cloze' WHERE id = 7")  # a future kind fits
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO answer_log (question_id, given, correct) VALUES (999, 'x', 0)")


def test_save_from_newer_code_is_refused(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.init_db(conn)
    conn.execute(f"PRAGMA user_version = {len(db.MIGRATIONS) + 1}")
    with pytest.raises(RuntimeError):
        db.init_db(conn)
