"""Chapter mastery and unlocking. The first chapter of each book is open; each later one opens
when the chapter before it is mastered (the book's "mastery" setting)."""

import json
import sqlite3

from gamify import game, rules

ORDER = "ORDER BY c.book_id, c.position, c.number"


def settings_for_chapter(conn: sqlite3.Connection, chapter_id: int) -> dict:
    row = conn.execute(
        "SELECT b.settings FROM chapter c LEFT JOIN book b ON b.id = c.book_id WHERE c.id = ?", (chapter_id,)
    ).fetchone()
    return rules.book_settings(json.loads(row[0]) if row and row[0] else None)


def mastery(conn: sqlite3.Connection, chapter_id: int) -> dict:
    rule = settings_for_chapter(conn, chapter_id)["mastery"]
    n = conn.execute("SELECT COUNT(*) FROM question WHERE chapter_id = ?", (chapter_id,)).fetchone()[0]
    needed = rule["answers_per_question"] * n
    window = rule["window_per_question"] * n
    log = [r[0] for r in conn.execute(
        """SELECT a.correct FROM answer_log a JOIN question q ON q.id = a.question_id
           WHERE q.chapter_id = ? ORDER BY a.id DESC""", (chapter_id,))]
    recent = log[:window]
    accuracy = sum(recent) / len(recent) if recent else 0.0
    unseen = conn.execute(
        """SELECT COUNT(*) FROM question q WHERE q.chapter_id = ? AND NOT EXISTS
               (SELECT 1 FROM answer_log a WHERE a.question_id = q.id AND a.correct = 1)""",
        (chapter_id,),
    ).fetchone()[0]
    mastered = n > 0 and len(log) >= needed and len(recent) >= window \
        and accuracy >= rule["accuracy"] and unseen == 0
    return {
        "answers": len(log),
        "answers_needed": needed,
        "accuracy": round(accuracy, 3),
        "accuracy_needed": rule["accuracy"],
        "accuracy_window": window,
        "questions_never_right": unseen,
        "mastered": mastered,
    }


def chapters(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        f"SELECT c.id, c.book_id, c.number, c.title, c.enemy FROM chapter c {ORDER}").fetchall()
    out, prev_book, prev_mastered = [], object(), True
    for r in rows:
        m = mastery(conn, r["id"])
        first_of_book = r["book_id"] != prev_book
        out.append({
            **dict(r),
            "enemy_name": (game.enemy(conn, r["enemy"]) or {}).get("name", "?"),
            "unlocked": first_of_book or prev_mastered,
            "mastery": m,
        })
        prev_book, prev_mastered = r["book_id"], m["mastered"] and (first_of_book or prev_mastered)
    return out


def is_unlocked(conn: sqlite3.Connection, chapter_id: int) -> bool:
    return any(c["id"] == chapter_id and c["unlocked"] for c in chapters(conn))
