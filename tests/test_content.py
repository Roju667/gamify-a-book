import json

import pytest

from conftest import make_book, tf_questions
from gamify import content, db, progress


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


def test_edit_updates_in_place(conn, tmp_path):
    q = {"key": "t-1", "kind": "tf", "prompt": "old", "answer": "true", "explanation": "x"}
    content.seed_book(conn, make_book(tmp_path, [(1, [q])]))
    content.seed_book(conn, make_book(tmp_path, [(1, [{**q, "prompt": "new"}])]))
    rows = conn.execute("SELECT key, prompt FROM question").fetchall()
    assert [tuple(r) for r in rows] == [("testbook/t-1", "new")]


@pytest.mark.parametrize("bad", [
    {"key": "b", "kind": "mc", "prompt": "p", "answer": "z", "choices": ["a", "b"], "explanation": "x"},
    {"key": "b", "kind": "tf", "prompt": "p", "answer": "yes", "explanation": "x"},
    {"key": "b", "kind": "essay", "prompt": "p", "answer": "a", "explanation": "x"},
    {"key": "b", "kind": "typed", "prompt": "p", "answer": "a"},
])
def test_invalid_questions_rejected(conn, tmp_path, bad):
    with pytest.raises(content.ContentError):
        content.seed_book(conn, make_book(tmp_path, [(1, [bad])]))


def test_duplicate_keys_rejected(conn, tmp_path):
    with pytest.raises(content.ContentError):
        content.seed_book(conn, make_book(tmp_path, [(1, tf_questions("a", 2)), (2, tf_questions("a", 2))]))


def test_two_books_with_same_keys_coexist(conn, tmp_path):
    content.seed_book(conn, make_book(tmp_path, [(1, tf_questions("a", 3))], book_id="one"))
    content.seed_book(conn, make_book(tmp_path, [(1, tf_questions("a", 3))], book_id="two", skill="other"))
    assert conn.execute("SELECT COUNT(*) FROM question").fetchone()[0] == 6
    firsts = [c for c in progress.chapters(conn) if c["unlocked"]]
    assert len(firsts) == 2  # each book's first chapter is open


def test_template_folder_is_skipped():
    assert all(not d.name.startswith("_") for d in content.book_dirs(content.CONTENT_DIR))


def test_book_settings_override_defaults(conn, tmp_path):
    content.seed_book(conn, make_book(tmp_path, [(1, tf_questions("a", 4))],
                                      settings={"mastery": {"answers_per_question": 2}}))
    m = progress.mastery(conn, conn.execute("SELECT id FROM chapter").fetchone()[0])
    assert m["answers_needed"] == 8 and m["accuracy_needed"] == 0.8


def test_old_bare_keys_are_renamed_keeping_history(conn, tmp_path):
    folder = make_book(tmp_path, [(1, tf_questions("a", 1))])
    content.seed_book(conn, folder)
    conn.execute("UPDATE question SET key = 'a-0'")  # as an old save stored it
    conn.execute("INSERT INTO answer_log (question_id, given, correct) SELECT id, 'x', 1 FROM question")
    content.seed_book(conn, folder)
    rows = conn.execute("SELECT q.key, COUNT(a.id) FROM question q LEFT JOIN answer_log a ON a.question_id = q.id GROUP BY q.id").fetchall()
    assert [tuple(r) for r in rows] == [("testbook/a-0", 1)]


def test_template_is_a_valid_book(conn):
    assert content.seed_book(conn, content.CONTENT_DIR / "_template") == 6
