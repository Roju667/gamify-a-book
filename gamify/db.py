"""SQLite storage: one local file holds the question bank and your progress."""

import json
import sqlite3
from pathlib import Path

from gamify import rules, scaling

DEFAULT_DB_PATH = Path("gamify.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS skill (
    id    TEXT PRIMARY KEY,          -- e.g. 'os'
    name  TEXT NOT NULL              -- e.g. 'Operating Systems'
);

CREATE TABLE IF NOT EXISTS book (
    id        TEXT PRIMARY KEY,          -- folder name under content/, e.g. 'ostep'
    title     TEXT NOT NULL,
    skill_id  TEXT NOT NULL REFERENCES skill(id),
    settings  TEXT NOT NULL DEFAULT '{}', -- JSON: rules.DEFAULT_BOOK_SETTINGS merged with book.json
    plan      TEXT,                       -- JSON: the chapters as scaling.plan takes them
    start     TEXT                        -- JSON: the knight its enemies are planned for, set when
                                          -- you first fight in the book (NULL: a fresh knight)
);

CREATE TABLE IF NOT EXISTS chapter (
    id        INTEGER PRIMARY KEY,
    skill_id  TEXT NOT NULL REFERENCES skill(id),
    book_id   TEXT REFERENCES book(id),
    position  INTEGER NOT NULL DEFAULT 0, -- order within the book, from 0
    number    INTEGER NOT NULL,      -- chapter number in the book
    title     TEXT NOT NULL,
    enemy     TEXT NOT NULL          -- enemy you fight with this chapter's questions
);

-- Generated enemies, one per chapter (gamify/scaling.py), rebuilt whenever books are loaded.
CREATE TABLE IF NOT EXISTS enemy (
    id          TEXT PRIMARY KEY,       -- '<book>-<chapter number>'
    chapter_id  INTEGER NOT NULL REFERENCES chapter(id),
    spec        TEXT NOT NULL           -- JSON: name, model, stats, ...
);

CREATE TABLE IF NOT EXISTS question (
    id           INTEGER PRIMARY KEY,
    key          TEXT NOT NULL UNIQUE,  -- stable id from the content file, e.g. 'ch04-01'
    chapter_id   INTEGER NOT NULL REFERENCES chapter(id),
    kind         TEXT NOT NULL,      -- 'mc', 'tf', 'typed' (content.KINDS checks it)
    prompt       TEXT NOT NULL,
    choices      TEXT,               -- JSON list, only for 'mc'
    answer       TEXT NOT NULL,      -- canonical answer
    accepted     TEXT,               -- JSON list of extra accepted spellings, for 'typed'
    explanation  TEXT NOT NULL,      -- shown after every answer
    source_ref   TEXT                -- book section, e.g. 'OSTEP 4.3'
);

CREATE TABLE IF NOT EXISTS player (
    id      INTEGER PRIMARY KEY CHECK (id = 1),   -- single-player save
    level   INTEGER NOT NULL DEFAULT 1,
    xp      INTEGER NOT NULL DEFAULT 0,
    gold    INTEGER NOT NULL DEFAULT 0,
    max_bp  INTEGER NOT NULL DEFAULT 20,          -- Brain Power: the knight's one health bar
    atk     INTEGER NOT NULL DEFAULT 1            -- (a new save starts at rules.START_*)
);

CREATE TABLE IF NOT EXISTS answer_log (
    id           INTEGER PRIMARY KEY,
    question_id  INTEGER NOT NULL REFERENCES question(id),
    given        TEXT NOT NULL,
    correct      INTEGER NOT NULL CHECK (correct IN (0, 1)),
    answered_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Spaced repetition state, one row per question you have seen.
CREATE TABLE IF NOT EXISTS question_progress (
    question_id  INTEGER PRIMARY KEY REFERENCES question(id),
    streak       INTEGER NOT NULL DEFAULT 0,  -- correct answers in a row
    due_turn     INTEGER NOT NULL            -- the book's answer count at which it may come back
);

-- The fight in progress, so a reload or a closed tab loses nothing. One row: single player.
CREATE TABLE IF NOT EXISTS battle (
    id            INTEGER PRIMARY KEY CHECK (id = 1),
    chapter_id    INTEGER NOT NULL REFERENCES chapter(id),
    enemy         TEXT NOT NULL,
    enemy_hp      INTEGER NOT NULL,
    knight_bp     INTEGER NOT NULL,
    block_left    INTEGER NOT NULL DEFAULT 0,      -- Oak Shield bursts still to block
    buffs         TEXT NOT NULL DEFAULT '[]',      -- JSON list of buff card ids, cleared on death
    buff_offers   TEXT NOT NULL DEFAULT '[]',      -- JSON list of card ids waiting to be picked
    question_id   INTEGER REFERENCES question(id), -- the question on screen; survives death
    last_result   TEXT,                            -- JSON of the last answer, to re-show its explanation
    enemy_correct INTEGER NOT NULL DEFAULT 0,      -- correct answers since this enemy spawned
    minion        TEXT,                            -- JSON spec of a boss's summoned minion, if any
    minion_hp     INTEGER NOT NULL DEFAULT 0,
    summons_done  INTEGER NOT NULL DEFAULT 0,      -- how many of the boss's summons happened
    deaths        INTEGER NOT NULL DEFAULT 0,
    wins          INTEGER NOT NULL DEFAULT 0,
    updated_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Permanent gear: one row per slot, tier 0 = Bronze.
CREATE TABLE IF NOT EXISTS gear (
    slot  TEXT PRIMARY KEY,
    tier  INTEGER NOT NULL DEFAULT 0
);

INSERT OR IGNORE INTO gear (slot) VALUES ('sword'), ('helm'), ('armor'), ('shield');
"""

# Created after migrations, since an old save may lack the columns they cover.
INDEXES = """
CREATE UNIQUE INDEX IF NOT EXISTS chapter_book_number ON chapter (book_id, number);
CREATE INDEX IF NOT EXISTS question_chapter ON question (chapter_id);
CREATE INDEX IF NOT EXISTS answer_log_question ON answer_log (question_id, correct);
"""


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def _v1_added_columns(conn: sqlite3.Connection) -> None:
    """Saves from before versioning: add the columns that came after their tables first shipped."""
    for table, column, definition in [
        ("battle", "enemy_correct", "INTEGER NOT NULL DEFAULT 0"),
        ("chapter", "book_id", "TEXT REFERENCES book(id)"),
        ("chapter", "position", "INTEGER NOT NULL DEFAULT 0"),
        ("battle", "minion", "TEXT"),
        ("battle", "minion_hp", "INTEGER NOT NULL DEFAULT 0"),
        ("battle", "summons_done", "INTEGER NOT NULL DEFAULT 0"),
    ]:
        if column not in _columns(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _v2_question_kind_unchecked(conn: sqlite3.Connection) -> None:
    """Drop the CHECK on question.kind, so a new kind of question needs no table rebuild.
    SQLite can't alter a CHECK: build the new table, copy, drop the old one, rename."""
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'question'").fetchone()[0]
    if "CHECK" not in sql:
        return
    conn.execute(_table_sql("question").replace("IF NOT EXISTS question (", "question_new ("))
    cols = ", ".join(sorted(_columns(conn, "question_new") & _columns(conn, "question")))
    conn.execute(f"INSERT INTO question_new ({cols}) SELECT {cols} FROM question")
    conn.execute("DROP TABLE question")
    conn.execute("ALTER TABLE question_new RENAME TO question")


def _v3_book_start(conn: sqlite3.Connection) -> None:
    """Books remember the knight their enemies are planned for. A book already played in was
    planned for a fresh knight: keep it that way, so its enemies don't change under you."""
    for column in ("plan", "start"):
        if column not in _columns(conn, "book"):
            conn.execute(f"ALTER TABLE book ADD COLUMN {column} TEXT")
    conn.execute(
        """UPDATE book SET start = ? WHERE start IS NULL AND EXISTS (
               SELECT 1 FROM answer_log a JOIN question q ON q.id = a.question_id
               JOIN chapter c ON c.id = q.chapter_id WHERE c.book_id = book.id)""",
        (json.dumps(scaling.FRESH_START),))


def _table_sql(table: str) -> str:
    start = SCHEMA.index(f"CREATE TABLE IF NOT EXISTS {table} (")
    return SCHEMA[start:SCHEMA.index(");", start) + 1]


# MIGRATIONS[i] upgrades a save at schema version i (PRAGMA user_version) to i + 1. SCHEMA is the
# latest shape: a new save gets it whole and skips every migration. To change the schema, edit
# SCHEMA and append a migration that brings an old save to the same shape.
MIGRATIONS = [_v1_added_columns, _v2_question_kind_unchecked, _v3_book_start]


def connect(path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def schema_version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def init_db(conn: sqlite3.Connection) -> None:
    fresh = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0] == 0
    version = len(MIGRATIONS) if fresh else schema_version(conn)
    if version > len(MIGRATIONS):
        raise RuntimeError(f"this save is schema v{version}, newer than this code (v{len(MIGRATIONS)})")
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")  # a table rebuild drops a table others reference
    try:
        conn.executescript(SCHEMA)  # tables a save lacks, and the starting gear
        conn.execute("INSERT OR IGNORE INTO player (id, max_bp, atk) VALUES (1, ?, ?)",
                     (rules.START_MAX_BP, rules.START_ATK))
        with conn:
            for migrate in MIGRATIONS[version:]:
                migrate(conn)
            conn.execute(f"PRAGMA user_version = {len(MIGRATIONS)}")
        conn.executescript(INDEXES)
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("the save's foreign keys are broken after migrating")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
