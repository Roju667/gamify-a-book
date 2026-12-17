"""Load hand-written chapter files (content/**/*.json) into SQLite.

Seeding is idempotent: questions are matched on their `key`, so editing a file and restarting
updates questions in place and keeps your answer history.
"""

import json
import sqlite3
from pathlib import Path

CONTENT_DIR = Path(__file__).resolve().parent.parent / "content"
KINDS = {"mc", "tf", "typed"}


class ContentError(ValueError):
    pass


def validate_question(q: dict) -> None:
    where = q.get("key", "<no key>")
    for field in ("key", "kind", "prompt", "answer", "explanation"):
        if not q.get(field):
            raise ContentError(f"{where}: missing {field}")
    if q["kind"] not in KINDS:
        raise ContentError(f"{where}: kind must be one of {sorted(KINDS)}")
    if q["kind"] == "mc":
        choices = q.get("choices") or []
        if len(choices) < 2 or q["answer"] not in choices:
            raise ContentError(f"{where}: mc needs 2+ choices including the answer")
    if q["kind"] == "tf" and q["answer"] not in ("true", "false"):
        raise ContentError(f"{where}: tf answer must be 'true' or 'false'")


def seed_file(conn: sqlite3.Connection, path: Path) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    skill, chapter = data["skill"], data["chapter"]
    for q in data["questions"]:
        validate_question(q)

    with conn:
        conn.execute(
            "INSERT INTO skill (id, name) VALUES (?, ?) "
            "ON CONFLICT(id) DO UPDATE SET name = excluded.name",
            (skill["id"], skill["name"]),
        )
        conn.execute(
            "INSERT INTO chapter (skill_id, number, title, enemy) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(skill_id, number) DO UPDATE SET title = excluded.title, enemy = excluded.enemy",
            (skill["id"], chapter["number"], chapter["title"], chapter["enemy"]),
        )
        chapter_id = conn.execute(
            "SELECT id FROM chapter WHERE skill_id = ? AND number = ?",
            (skill["id"], chapter["number"]),
        ).fetchone()[0]
        for q in data["questions"]:
            conn.execute(
                """INSERT INTO question
                       (key, chapter_id, kind, prompt, choices, answer, accepted, explanation, source_ref)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(key) DO UPDATE SET
                       chapter_id = excluded.chapter_id, kind = excluded.kind,
                       prompt = excluded.prompt, choices = excluded.choices,
                       answer = excluded.answer, accepted = excluded.accepted,
                       explanation = excluded.explanation, source_ref = excluded.source_ref""",
                (
                    q["key"], chapter_id, q["kind"], q["prompt"],
                    json.dumps(q["choices"]) if q.get("choices") else None,
                    q["answer"],
                    json.dumps(q["accepted"]) if q.get("accepted") else None,
                    q["explanation"], q.get("source_ref"),
                ),
            )
    return len(data["questions"])


def seed_dir(conn: sqlite3.Connection, root: Path) -> int:
    return sum(seed_file(conn, p) for p in sorted(root.rglob("*.json")))
