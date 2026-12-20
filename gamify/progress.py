"""Chapter mastery and unlocking. The first chapter of each book is open; each later one opens
when the chapter before it is mastered (the book's "mastery" setting).

Every chapter is computed in two grouped queries, whatever the number of chapters or answers:
the battle state carries the whole chapter list.
"""

import json
import sqlite3
from collections import defaultdict

from gamify import game, rules

ORDER = "ORDER BY c.book_id, c.position, c.number"


def _masteries(conn: sqlite3.Connection, chapter_id: int | None = None) -> dict[int, dict]:
    """Mastery of every chapter, or of one, keyed by chapter id."""
    where, args = ("WHERE c.id = ?", (chapter_id,)) if chapter_id is not None else ("", ())
    chapters = conn.execute(
        f"""SELECT c.id, b.settings,
                   (SELECT COUNT(*) FROM question q WHERE q.chapter_id = c.id) AS n,
                   (SELECT COUNT(*) FROM question q WHERE q.chapter_id = c.id AND NOT EXISTS
                       (SELECT 1 FROM answer_log a WHERE a.question_id = q.id AND a.correct = 1)) AS never_right,
                   (SELECT COUNT(*) FROM answer_log a JOIN question q ON q.id = a.question_id
                       WHERE q.chapter_id = c.id) AS answers
            FROM chapter c LEFT JOIN book b ON b.id = c.book_id {where}""", args).fetchall()
    rules_of = {c["id"]: rules.book_settings(json.loads(c["settings"]) if c["settings"] else None)["mastery"]
                for c in chapters}
    windows = {c["id"]: rules_of[c["id"]]["window_per_question"] * c["n"] for c in chapters}

    # The last `window` answers of each chapter: fetch up to the widest window, cut each in Python.
    recent = defaultdict(list)
    for r in conn.execute(
        f"""SELECT chapter_id, correct FROM (
                SELECT q.chapter_id, a.correct,
                       ROW_NUMBER() OVER (PARTITION BY q.chapter_id ORDER BY a.id DESC) AS rn
                FROM answer_log a JOIN question q ON q.id = a.question_id
                {"WHERE q.chapter_id = ?" if chapter_id is not None else ""})
            WHERE rn <= ? ORDER BY chapter_id, rn""", (*args, max(windows.values(), default=0))):
        if len(recent[r["chapter_id"]]) < windows[r["chapter_id"]]:
            recent[r["chapter_id"]].append(r["correct"])

    out = {}
    for c in chapters:
        rule, window, last = rules_of[c["id"]], windows[c["id"]], recent[c["id"]]
        needed = rule["answers_per_question"] * c["n"]
        accuracy = sum(last) / len(last) if last else 0.0
        out[c["id"]] = {
            "answers": c["answers"],
            "answers_needed": needed,
            "accuracy": round(accuracy, 3),
            "accuracy_needed": rule["accuracy"],
            "accuracy_window": window,
            "questions_never_right": c["never_right"],
            "mastered": c["n"] > 0 and c["answers"] >= needed and len(last) >= window
                        and accuracy >= rule["accuracy"] and c["never_right"] == 0,
        }
    return out


def mastery(conn: sqlite3.Connection, chapter_id: int) -> dict:
    return _masteries(conn, chapter_id)[chapter_id]


def chapters(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        f"SELECT c.id, c.book_id, c.number, c.title, c.enemy FROM chapter c {ORDER}").fetchall()
    masteries = _masteries(conn)
    out, prev_book, prev_mastered = [], object(), True
    for r in rows:
        m = masteries[r["id"]]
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
