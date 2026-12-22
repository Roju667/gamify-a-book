"""Load books into SQLite.

A book is a folder under content/ with a manifest and one question file per chapter:

    content/<book>/book.json        title, skill, settings, ordered chapter list
    content/<book>/<chapter>.json   {"questions": [...]}

See docs/ADDING_A_BOOK.md and content/_template/. Seeding is idempotent: questions are matched
on "<book>/<key>", so editing a file and restarting updates questions in place and keeps your
answer history. The database mirrors the files: a question, chapter or book that is gone from
content/ is deleted with its history.
"""

import json
import sqlite3
from pathlib import Path

from gamify import rules, scaling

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


def _manifest(book_dir: Path) -> dict:
    return json.loads((book_dir / "book.json").read_text(encoding="utf-8"))


def load_book(book_dir: Path) -> dict:
    """Read and validate a book folder. Returns the manifest with each chapter's questions."""
    manifest = _manifest(book_dir)
    book_id = manifest.get("id") or book_dir.name
    for field in ("title", "skill", "chapters"):
        if not manifest.get(field):
            raise ContentError(f"{book_id}: book.json is missing {field}")
    if not manifest["chapters"]:
        raise ContentError(f"{book_id}: no chapters")
    seen_keys, numbers = set(), set()
    for ch in manifest["chapters"]:
        for field in ("number", "title", "file"):
            if field not in ch:
                raise ContentError(f"{book_id}: a chapter is missing {field}")
        if ch["number"] in numbers:
            raise ContentError(f"{book_id}: chapter {ch['number']} listed twice")
        numbers.add(ch["number"])
        data = json.loads((book_dir / ch["file"]).read_text(encoding="utf-8"))
        questions = data["questions"] if isinstance(data, dict) else data
        if not questions:
            raise ContentError(f"{book_id}: chapter {ch['number']} has no questions")
        for q in questions:
            validate_question(q)
            if q["key"] in seen_keys:
                raise ContentError(f"{book_id}: duplicate question key {q['key']}")
            seen_keys.add(q["key"])
        ch["questions"] = questions
    manifest["id"] = book_id
    manifest["settings"] = rules.book_settings(manifest.get("settings"))
    es = manifest["settings"]["enemies"]
    unknown = sorted((set(es["models"]) | set(es["names"])) - set(rules.ENEMY_MODELS))
    if unknown or not es["models"]:
        raise ContentError(f"{book_id}: enemy models must be some of {sorted(rules.ENEMY_MODELS)}, "
                           f"not {unknown or 'none'}")
    return manifest


def seed_book(conn: sqlite3.Connection, book_dir: Path) -> int:
    book = load_book(Path(book_dir))
    book_id, skill = book["id"], book["skill"]
    plan = [{"number": ch["number"], "questions": [{"kind": q["kind"]} for q in ch["questions"]],
             **{k: ch[k] for k in ("boss", "enemy") if k in ch}} for ch in book["chapters"]]
    with conn:
        conn.execute(
            "INSERT INTO skill (id, name) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET name = excluded.name",
            (skill["id"], skill["name"]),
        )
        conn.execute(
            """INSERT INTO book (id, title, skill_id, settings, plan) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET title = excluded.title, skill_id = excluded.skill_id,
                                             settings = excluded.settings, plan = excluded.plan""",
            (book_id, book["title"], skill["id"], json.dumps(book["settings"]), json.dumps(plan)),
        )
        # Saves from before books existed: adopt this skill's chapters into the book, which was
        # then played with a fresh knight.
        if conn.execute("UPDATE chapter SET book_id = ? WHERE book_id IS NULL AND skill_id = ?",
                        (book_id, skill["id"])).rowcount:
            conn.execute("UPDATE book SET start = ? WHERE id = ? AND start IS NULL",
                         (json.dumps(scaling.FRESH_START), book_id))
        for position, ch in enumerate(book["chapters"]):
            conn.execute(
                """INSERT INTO chapter (skill_id, book_id, position, number, title, enemy)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(book_id, number) DO UPDATE SET
                       skill_id = excluded.skill_id, position = excluded.position, title = excluded.title""",
                (skill["id"], book_id, position, ch["number"], ch["title"], ""),  # plan_enemies sets enemy
            )
            chapter_id = conn.execute(
                "SELECT id FROM chapter WHERE book_id = ? AND number = ?", (book_id, ch["number"])
            ).fetchone()[0]
            for q in ch["questions"]:
                key = f"{book_id}/{q['key']}"
                # Saves from before books existed used bare keys: rename to keep the history.
                conn.execute(
                    "UPDATE question SET key = ? WHERE key = ? AND NOT EXISTS (SELECT 1 FROM question WHERE key = ?)",
                    (key, q["key"], key),
                )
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
                        key, chapter_id, q["kind"], q["prompt"],
                        json.dumps(q["choices"]) if q.get("choices") else None,
                        q["answer"],
                        json.dumps(q["accepted"]) if q.get("accepted") else None,
                        q["explanation"], q.get("source_ref"),
                    ),
                )
        _prune_book(conn, book_id, {f"{book_id}/{q['key']}" for ch in book["chapters"] for q in ch["questions"]},
                    {ch["number"] for ch in book["chapters"]})
        plan_enemies(conn, book_id)
    return sum(len(ch["questions"]) for ch in book["chapters"])


def plan_enemies(conn: sqlite3.Connection, book_id: str) -> None:
    """(Re)generate a book's enemies for the knight stored as its start (a fresh one until you
    first fight in it). Call inside a transaction."""
    book = conn.execute("SELECT settings, plan, start FROM book WHERE id = ?", (book_id,)).fetchone()
    chapters = json.loads(book["plan"])
    start = json.loads(book["start"]) if book["start"] else None
    for ch, enemy in zip(chapters, scaling.plan(book_id, chapters, json.loads(book["settings"]), start)):
        chapter_id = conn.execute(
            "SELECT id FROM chapter WHERE book_id = ? AND number = ?", (book_id, ch["number"])).fetchone()[0]
        conn.execute("UPDATE chapter SET enemy = ? WHERE id = ?", (enemy["id"], chapter_id))
        conn.execute(
            "INSERT INTO enemy (id, chapter_id, spec) VALUES (?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET chapter_id = excluded.chapter_id, spec = excluded.spec",
            (enemy["id"], chapter_id, json.dumps(enemy)))


def _remove_questions(conn: sqlite3.Connection, ids: list[int]) -> None:
    for qid in ids:
        conn.execute("UPDATE battle SET question_id = NULL WHERE question_id = ?", (qid,))  # a new one is picked
        conn.execute("DELETE FROM question_progress WHERE question_id = ?", (qid,))
        conn.execute("DELETE FROM answer_log WHERE question_id = ?", (qid,))
        conn.execute("DELETE FROM question WHERE id = ?", (qid,))


def _remove_chapters(conn: sqlite3.Connection, ids: list[int]) -> None:
    for cid in ids:
        _remove_questions(conn, [r[0] for r in conn.execute("SELECT id FROM question WHERE chapter_id = ?", (cid,))])
        conn.execute("DELETE FROM battle WHERE chapter_id = ?", (cid,))  # the fight restarts in the first chapter
        conn.execute("DELETE FROM enemy WHERE chapter_id = ?", (cid,))
        conn.execute("DELETE FROM chapter WHERE id = ?", (cid,))


def _prune_book(conn: sqlite3.Connection, book_id: str, keys: set[str], numbers: set[int]) -> None:
    """Delete this book's chapters and questions that its files no longer list."""
    rows = conn.execute("SELECT id, number FROM chapter WHERE book_id = ?", (book_id,)).fetchall()
    _remove_chapters(conn, [r["id"] for r in rows if r["number"] not in numbers])
    rows = conn.execute(
        "SELECT q.id, q.key FROM question q JOIN chapter c ON c.id = q.chapter_id WHERE c.book_id = ?", (book_id,))
    _remove_questions(conn, [r["id"] for r in rows if r["key"] not in keys])


def book_dirs(root: Path) -> list[Path]:
    """Every folder with a book.json, skipping ones whose name starts with _ (like _template)."""
    return sorted(p.parent for p in Path(root).glob("*/book.json") if not p.parent.name.startswith("_"))


def seed_dir(conn: sqlite3.Connection, root: Path) -> int:
    """Load every book under root, and delete books whose folder is gone."""
    dirs = book_dirs(root)
    total = sum(seed_book(conn, d) for d in dirs)
    ids = {_manifest(d).get("id") or d.name for d in dirs}
    with conn:
        for (book_id,) in conn.execute("SELECT id FROM book").fetchall():
            if book_id not in ids:
                _remove_chapters(conn, [r[0] for r in conn.execute("SELECT id FROM chapter WHERE book_id = ?", (book_id,))])
                conn.execute("DELETE FROM book WHERE id = ?", (book_id,))
    return total
