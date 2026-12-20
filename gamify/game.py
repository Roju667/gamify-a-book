"""Questions and the player: pick the next question, grade answers, hand out XP and gold, and
apply gear. The fight in progress lives in gamify/battle.py.
"""

import json
import random
import sqlite3

from gamify import rules
from gamify.answers import is_correct


def current_turn(conn: sqlite3.Connection, chapter_id: int) -> int:
    """Answers given so far in this chapter's book: the clock for spaced repetition, so studying
    one book doesn't bring another book's questions due."""
    return conn.execute(
        """SELECT COUNT(*) FROM answer_log a JOIN question q ON q.id = a.question_id
           JOIN chapter c ON c.id = q.chapter_id
           WHERE c.book_id IS (SELECT book_id FROM chapter WHERE id = ?)""", (chapter_id,)).fetchone()[0]


def last_question_id(conn: sqlite3.Connection) -> int | None:
    row = conn.execute("SELECT question_id FROM answer_log ORDER BY id DESC LIMIT 1").fetchone()
    return row[0] if row else None


def public_question(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    """What the browser may see: no answer, no explanation. Choices are shuffled so the right
    one's position teaches nothing; the order is stable across reloads and changes each time
    the question comes back."""
    choices = json.loads(row["choices"]) if row["choices"] else None
    if choices:
        asked = conn.execute("SELECT COUNT(*) FROM answer_log WHERE question_id = ?", (row["id"],)).fetchone()[0]
        random.Random(f"{row['id']}:{asked}").shuffle(choices)
    return {
        "id": row["id"],
        "kind": row["kind"],
        "prompt": row["prompt"],
        "choices": choices,
        "source_ref": row["source_ref"],
    }


def next_question(conn: sqlite3.Connection, chapter_id: int, rng: random.Random = random) -> dict | None:
    """Pick by priority: missed questions that are due, then unseen ones, then correctly answered
    ones that are due, then whichever comes due soonest. Never the same question twice in a row
    when the chapter has another."""
    rows = conn.execute(
        """SELECT q.*, p.streak, p.due_turn
           FROM question q LEFT JOIN question_progress p ON p.question_id = q.id
           WHERE q.chapter_id = ?""",
        (chapter_id,),
    ).fetchall()
    if not rows:
        return None
    last = last_question_id(conn)
    if len(rows) > 1:
        rows = [r for r in rows if r["id"] != last]
    now = current_turn(conn, chapter_id)

    def rank(r: sqlite3.Row) -> tuple:
        if r["due_turn"] is None:
            return (0, 1, 0)                      # unseen
        if r["due_turn"] > now:
            return (1, 0, r["due_turn"])          # resting
        return (0, 0 if r["streak"] == 0 else 2, r["due_turn"])

    best = min(rank(r) for r in rows)
    return public_question(conn, rng.choice([r for r in rows if rank(r) == best]))


def _schedule(conn: sqlite3.Connection, question_id: int, correct: bool, turn: int) -> None:
    row = conn.execute(
        "SELECT streak FROM question_progress WHERE question_id = ?", (question_id,)
    ).fetchone()
    streak = (row["streak"] + 1 if row else 1) if correct else 0
    rest = rules.REST_TURNS[min(streak, len(rules.REST_TURNS)) - 1] if correct else rules.WRONG_RETRY_TURNS
    conn.execute(
        """INSERT INTO question_progress (question_id, streak, due_turn) VALUES (?, ?, ?)
           ON CONFLICT(question_id) DO UPDATE SET streak = excluded.streak, due_turn = excluded.due_turn""",
        (question_id, streak, turn + rest),
    )


def _grant(conn: sqlite3.Connection, xp: int, gold: int) -> int:
    """Add XP and gold, apply any level-ups. Returns how many levels were gained."""
    p = conn.execute("SELECT level, xp FROM player WHERE id = 1").fetchone()
    level, total = p["level"], p["xp"] + xp
    gained = 0
    while total >= rules.xp_to_next_level(level):
        total -= rules.xp_to_next_level(level)
        level += 1
        gained += 1
    conn.execute(
        """UPDATE player SET level = ?, xp = ?, gold = gold + ?,
               max_bp = max_bp + ?, atk = atk + ? WHERE id = 1""",
        (level, total, gold, gained * rules.LEVEL_UP_MAX_BP, gained * rules.LEVEL_UP_ATK),
    )
    return gained


def enemy(conn: sqlite3.Connection, enemy_id: str) -> dict | None:
    row = conn.execute("SELECT spec FROM enemy WHERE id = ?", (enemy_id,)).fetchone()
    return json.loads(row[0]) if row else None


def gear(conn: sqlite3.Connection) -> dict[str, int]:
    return {r["slot"]: r["tier"] for r in conn.execute("SELECT slot, tier FROM gear")}


def player(conn: sqlite3.Connection) -> dict:
    """The player with gear applied: atk and max_bp include gear; base_* are from levels alone."""
    p = dict(conn.execute("SELECT * FROM player WHERE id = 1").fetchone())
    g = gear(conn)
    p["xp_to_next"] = rules.xp_to_next_level(p["level"])
    p["gear"] = g
    p["base_atk"], p["base_max_bp"] = p["atk"], p["max_bp"]
    p["atk"] += int(rules.gear_bonus("sword", g["sword"]))
    p["max_bp"] += int(rules.gear_bonus("helm", g["helm"]))
    p["armor"] = rules.gear_bonus("armor", g["armor"])
    p["block_chance"] = rules.gear_bonus("shield", g["shield"])
    return p


def shop(conn: sqlite3.Connection) -> list[dict]:
    g, gold = gear(conn), player(conn)["gold"]
    items = []
    for slot, spec in rules.GEAR_SLOTS.items():
        tier = g[slot]
        nxt = tier + 1 if tier + 1 < len(rules.GEAR_TIERS) else None
        items.append({
            "slot": slot,
            "name": spec["name"],
            "tier": tier,
            "tier_name": rules.GEAR_TIERS[tier]["name"],
            "effect": spec["text"].format(rules.gear_bonus(slot, tier)) if tier else "no bonus",
            "next": None if nxt is None else {
                "tier": nxt,
                "tier_name": rules.GEAR_TIERS[nxt]["name"],
                "effect": spec["text"].format(rules.gear_bonus(slot, nxt)),
                "cost": rules.gear_cost(nxt),
                "affordable": gold >= rules.gear_cost(nxt),
            },
        })
    return items


def answer(conn: sqlite3.Connection, question_id: int, given: str, rng: random.Random = random) -> dict:
    q = conn.execute("SELECT * FROM question WHERE id = ?", (question_id,)).fetchone()
    correct = is_correct(dict(q), given)
    with conn:
        turn = current_turn(conn, q["chapter_id"])
        conn.execute(
            "INSERT INTO answer_log (question_id, given, correct) VALUES (?, ?, ?)",
            (question_id, given, int(correct)),
        )
        _schedule(conn, question_id, correct, turn + 1)
        reward = rules.REWARDS[q["kind"]] if correct else {"xp": 0, "gold": 0}
        levels = _grant(conn, **reward) if correct else 0

    return {
        "correct": correct,
        "answer": q["answer"],
        "explanation": q["explanation"],
        "source_ref": q["source_ref"],
        "reward": reward,
        "levels_gained": levels,
        "damage_fraction": 0 if correct else rules.WRONG_ANSWER_DAMAGE,
        "buff_offers": rng.sample(rules.BUFF_CARDS, 3) if correct else [],
        "player": player(conn),
    }
