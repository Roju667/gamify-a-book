"""One knight plays every book: a book's enemies are planned for the knight you bring into it."""

import json

import pytest

from conftest import make_book, tf_questions
from gamify import battle, content, db, game, scaling


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    make_book(tmp_path / "books", [(1, tf_questions("a", 10)), (2, tf_questions("b", 10))], book_id="first")
    make_book(tmp_path / "books", [(1, tf_questions("a", 10)), (2, tf_questions("b", 10))], book_id="second",
              skill="other")
    content.seed_dir(c, tmp_path / "books")
    return c


def start_of(conn, book_id):
    row = conn.execute("SELECT start FROM book WHERE id = ?", (book_id,)).fetchone()[0]
    return json.loads(row) if row else None


def first_chapter(conn, book_id):
    return conn.execute("SELECT id FROM chapter WHERE book_id = ? ORDER BY position", (book_id,)).fetchone()[0]


def test_first_fight_plans_its_book_for_a_fresh_knight(conn):
    before = game.enemy(conn, "first-1")
    s = battle.state(conn)
    assert start_of(conn, "first") == scaling.FRESH_START
    assert start_of(conn, "second") is None  # not entered yet
    assert game.enemy(conn, "first-1") == before and s["enemy"]["hp"] == before["max_hp"]


def test_second_book_is_planned_for_the_knight_you_bring(conn):
    battle.state(conn)
    conn.execute("UPDATE player SET level = 10, gold = 250")
    conn.execute("UPDATE gear SET tier = 2 WHERE slot = 'sword'")
    fresh = game.enemy(conn, "second-1")
    s = battle.switch_chapter(conn, first_chapter(conn, "second"))
    planned = game.enemy(conn, "second-1")
    assert start_of(conn, "second") == {"level": 10, "xp": 0, "gold": 250,
                                        "gear": {"sword": 2, "helm": 0, "armor": 0, "shield": 0}}
    assert planned["arrival"]["level"] == 10 and planned["max_hp"] > fresh["max_hp"]
    assert s["enemy"]["hp"] == planned["max_hp"]
    assert game.enemy(conn, "first-1")["arrival"]["level"] == 1  # the first book keeps its plan


def test_a_book_keeps_its_plan_through_level_ups_and_restarts(conn, tmp_path):
    battle.state(conn)
    conn.execute("UPDATE player SET level = 10")
    battle.switch_chapter(conn, first_chapter(conn, "second"))
    planned = game.enemy(conn, "second-1")
    conn.execute("UPDATE player SET level = 20")
    conn.commit()
    content.seed_dir(conn, tmp_path / "books")  # a restart reloads every book
    battle.switch_chapter(conn, first_chapter(conn, "first"))
    battle.switch_chapter(conn, first_chapter(conn, "second"))
    assert game.enemy(conn, "second-1") == planned


def test_saves_from_before_planning_starts_stay_planned_for_a_fresh_knight(tmp_path):
    make_book(tmp_path / "books", [(1, tf_questions("a", 4))], book_id="played")
    make_book(tmp_path / "books", [(1, tf_questions("a", 4))], book_id="untouched", skill="other")
    conn = db.connect(tmp_path / "old.db")
    db.init_db(conn)
    content.seed_dir(conn, tmp_path / "books")
    conn.execute("INSERT INTO answer_log (question_id, given, correct) "
                 "SELECT q.id, 'x', 1 FROM question q JOIN chapter c ON c.id = q.chapter_id WHERE c.book_id = 'played'")
    conn.execute("PRAGMA user_version = 2")  # as the save was before books remembered their start
    conn.commit()
    db.init_db(conn)
    assert start_of(conn, "played") == scaling.FRESH_START
    assert start_of(conn, "untouched") is None
