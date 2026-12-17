import json

import pytest

from gamify import content, db


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    return c


def test_real_content_is_valid_and_seeds(conn):
    n = content.seed_dir(conn, content.CONTENT_DIR)
    assert n >= 20
    assert conn.execute("SELECT COUNT(*) FROM question").fetchone()[0] == n


def test_seeding_twice_does_not_duplicate(conn):
    content.seed_dir(conn, content.CONTENT_DIR)
    content.seed_dir(conn, content.CONTENT_DIR)
    keys = [r[0] for r in conn.execute("SELECT key FROM question")]
    assert len(keys) == len(set(keys))


def write_chapter(tmp_path, questions):
    path = tmp_path / "ch.json"
    path.write_text(json.dumps({
        "skill": {"id": "os", "name": "Operating Systems"},
        "chapter": {"number": 99, "title": "Test", "enemy": "dummy"},
        "questions": questions,
    }))
    return path


def test_edit_updates_in_place(conn, tmp_path):
    q = {"key": "t-1", "kind": "tf", "prompt": "old", "answer": "true", "explanation": "x"}
    content.seed_file(conn, write_chapter(tmp_path, [q]))
    content.seed_file(conn, write_chapter(tmp_path, [{**q, "prompt": "new"}]))
    rows = conn.execute("SELECT prompt FROM question WHERE key = 't-1'").fetchall()
    assert [r[0] for r in rows] == ["new"]


@pytest.mark.parametrize("bad", [
    {"key": "b", "kind": "mc", "prompt": "p", "answer": "z", "choices": ["a", "b"], "explanation": "x"},
    {"key": "b", "kind": "tf", "prompt": "p", "answer": "yes", "explanation": "x"},
    {"key": "b", "kind": "essay", "prompt": "p", "answer": "a", "explanation": "x"},
    {"key": "b", "kind": "typed", "prompt": "p", "answer": "a"},
])
def test_invalid_questions_rejected(conn, tmp_path, bad):
    with pytest.raises(content.ContentError):
        content.seed_file(conn, write_chapter(tmp_path, [bad]))
