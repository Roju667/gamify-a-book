import random

import pytest

from gamify import content, db, game, rules


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    content.seed_dir(c, content.CONTENT_DIR)
    return c


def ch4(conn):
    return conn.execute("SELECT id FROM chapter WHERE number = 4").fetchone()[0]


def question(conn, key):
    return dict(conn.execute("SELECT * FROM question WHERE key = ?", (f"ostep/{key}",)).fetchone())


def question_by_id(conn, qid):
    return dict(conn.execute("SELECT * FROM question WHERE id = ?", (qid,)).fetchone())


def test_next_question_hides_answer(conn):
    q = game.next_question(conn, ch4(conn), random.Random(1))
    assert "answer" not in q and "explanation" not in q


def test_correct_answer_rewards_and_offers_three_distinct_buffs(conn):
    q = question(conn, "ch04-13")  # typed: heap
    r = game.answer(conn, q["id"], "Heap", random.Random(1))
    assert r["correct"] and r["damage_fraction"] == 0
    assert r["reward"] == rules.REWARDS["typed"]
    assert len({b["id"] for b in r["buff_offers"]}) == 3
    assert r["player"]["xp"] == rules.REWARDS["typed"]["xp"]


def test_wrong_answer_costs_twenty_percent_and_no_rewards(conn):
    q = question(conn, "ch04-13")
    r = game.answer(conn, q["id"], "stack")
    assert not r["correct"]
    assert r["damage_fraction"] == 0.20
    assert r["buff_offers"] == [] and r["player"]["xp"] == 0
    assert r["explanation"]


def test_level_up_is_permanent(conn):
    q = question(conn, "ch04-13")
    for _ in range(3):  # 3 x 20 xp crosses the 50 xp threshold
        r = game.answer(conn, q["id"], "heap")
    p = r["player"]
    assert p["level"] == 2 and p["xp"] == 10
    assert p["max_bp"] == 20 + rules.LEVEL_UP_MAX_BP
    assert p["atk"] == 1 + rules.LEVEL_UP_ATK


def test_missed_question_returns_within_a_few_turns(conn):
    cid, rng = ch4(conn), random.Random(5)
    missed = game.next_question(conn, cid, rng)
    game.answer(conn, missed["id"], "wrong on purpose")
    upcoming = []
    for _ in range(3):
        q = game.next_question(conn, cid, rng)
        upcoming.append(q["id"])
        game.answer(conn, q["id"], question_by_id(conn, q["id"])["answer"])
    assert missed["id"] in upcoming


def test_never_same_question_twice_in_a_row(conn):
    cid, rng = ch4(conn), random.Random(7)
    prev = None
    for _ in range(40):
        q = game.next_question(conn, cid, rng)
        assert q["id"] != prev
        game.answer(conn, q["id"], "wrong on purpose")
        prev = q["id"]


def test_sees_every_question_before_repeating_when_all_right(conn):
    cid, rng = ch4(conn), random.Random(3)
    seen = []
    for _ in range(20):
        q = game.next_question(conn, cid, rng)
        seen.append(q["id"])
        game.answer(conn, q["id"], question_by_id(conn, q["id"])["answer"])
    assert len(set(seen)) == 20


def test_choices_are_shuffled_stably_and_reshuffled_when_asked_again(conn):
    rows = conn.execute("SELECT * FROM question WHERE kind = 'mc' AND key LIKE 'ostep/ch08-%'").fetchall()
    first = [game.public_question(conn, r)["choices"] for r in rows]
    assert first == [game.public_question(conn, r)["choices"] for r in rows]  # same on reload
    positions = {c.index(r["answer"]) for c, r in zip(first, rows)}
    assert len(positions) > 1  # the file puts every answer first; the player doesn't see that
    for r in rows:
        game.answer(conn, r["id"], r["answer"], random.Random(0))
    again = [game.public_question(conn, r)["choices"] for r in rows]
    assert again != first
    assert all(sorted(a) == sorted(b) for a, b in zip(again, first))


def test_repetition_turns_count_per_book(tmp_path):
    from conftest import make_book, tf_questions
    c = db.connect(tmp_path / "two.db")
    db.init_db(c)
    content.seed_book(c, make_book(tmp_path, [(1, tf_questions("a", 2))], book_id="one"))
    content.seed_book(c, make_book(tmp_path, [(1, tf_questions("a", 2))], book_id="two", skill="other"))
    one, two = [r[0] for r in c.execute("SELECT id FROM chapter ORDER BY book_id")]
    q = c.execute("SELECT id FROM question WHERE chapter_id = ?", (two,)).fetchone()[0]
    for _ in range(3):
        game.answer(c, q, "true")
    assert game.current_turn(c, two) == 3
    assert game.current_turn(c, one) == 0
