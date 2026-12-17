"""SQLite storage: one local file holds the question bank and your progress."""

import sqlite3
from pathlib import Path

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
    settings  TEXT NOT NULL DEFAULT '{}' -- JSON: rules.DEFAULT_BOOK_SETTINGS merged with book.json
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
    kind         TEXT NOT NULL CHECK (kind IN ('mc', 'tf', 'typed')),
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
    atk     INTEGER NOT NULL DEFAULT 1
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
    due_turn     INTEGER NOT NULL            -- answer_log count at which it may come back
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

INSERT OR IGNORE INTO player (id) VALUES (1);
INSERT OR IGNORE INTO gear (slot) VALUES ('sword'), ('helm'), ('armor'), ('shield');
"""


# Columns added after a table first shipped: (table, column, definition). init_db adds any that an
# older save file lacks, so saves keep working across updates.
ADDED_COLUMNS = [
    ("battle", "enemy_correct", "INTEGER NOT NULL DEFAULT 0"),
    ("chapter", "book_id", "TEXT REFERENCES book(id)"),
    ("chapter", "position", "INTEGER NOT NULL DEFAULT 0"),
    ("battle", "minion", "TEXT"),
    ("battle", "minion_hp", "INTEGER NOT NULL DEFAULT 0"),
    ("battle", "summons_done", "INTEGER NOT NULL DEFAULT 0"),
]


def connect(path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    for table, column, definition in ADDED_COLUMNS:
        existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS chapter_book_number ON chapter (book_id, number)")
    conn.commit()
