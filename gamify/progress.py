"""Chapter mastery and unlocking. The first chapter of a skill is open; each later one opens when
the chapter before it is mastered (see rules.MASTERY)."""

import sqlite3

from gamify import rules


def mastery(conn: sqlite3.Connection, chapter_id: int) -> dict:
    n = conn.execute("SELECT COUNT(*) FROM question WHERE chapter_id = ?", (chapter_id,)).fetchone()[0]
    needed = rules.MASTERY["answers_per_question"] * n
    window = rules.MASTERY["window_per_question"] * n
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
        and accuracy >= rules.MASTERY["accuracy"] and unseen == 0
    return {
        "answers": len(log),
        "answers_needed": needed,
        "accuracy": round(accuracy, 3),
        "accuracy_needed": rules.MASTERY["accuracy"],
        "accuracy_window": window,
        "questions_never_right": unseen,
        "mastered": mastered,
    }


def chapters(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, skill_id, number, title, enemy FROM chapter ORDER BY skill_id, number").fetchall()
    out, prev_skill, prev_mastered = [], None, True
    for r in rows:
        m = mastery(conn, r["id"])
        first_of_skill = r["skill_id"] != prev_skill
        out.append({
            **dict(r),
            "enemy_name": rules.ENEMIES[r["enemy"]]["name"],
            "unlocked": first_of_skill or prev_mastered,
            "mastery": m,
        })
        prev_skill, prev_mastered = r["skill_id"], m["mastered"] and (first_of_skill or prev_mastered)
    return out


def is_unlocked(conn: sqlite3.Connection, chapter_id: int) -> bool:
    return any(c["id"] == chapter_id and c["unlocked"] for c in chapters(conn))
