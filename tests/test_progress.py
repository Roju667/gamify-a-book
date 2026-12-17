import json

import pytest

from gamify import battle, content, db, progress, rules


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    # Two tiny chapters of the same skill, both fighting the RAM chip.
    for number, n in ((1, 4), (2, 3)):
        path = tmp_path / f"ch{number}.json"
        path.write_text(json.dumps({
            "skill": {"id": "test", "name": "Test"},
            "chapter": {"number": number, "title": f"Ch {number}", "enemy": "ram_chip"},
            "questions": [{"key": f"t{number}-{i}", "kind": "tf", "prompt": f"q{i}", "answer": "true",
                           "explanation": "x"} for i in range(n)],
        }))
        content.seed_file(c, path)
    return c


def ids(conn):
    return [r[0] for r in conn.execute("SELECT id FROM chapter ORDER BY number")]


def answer_all(conn, chapter_id, correct, times):
    qids = [r[0] for r in conn.execute("SELECT id FROM question WHERE chapter_id = ?", (chapter_id,))]
    for _ in range(times):
        for qid in qids:
            conn.execute("INSERT INTO answer_log (question_id, given, correct) VALUES (?, 'x', ?)", (qid, int(correct)))


def test_only_first_chapter_open_at_start(conn):
    flags = [c["unlocked"] for c in progress.chapters(conn)]
    assert flags == [True, False]


def test_mastery_needs_volume_scaled_to_chapter_size(conn):
    first = ids(conn)[0]
    answer_all(conn, first, True, 4)  # 16 answers, needs 5 x 4 = 20
    m = progress.mastery(conn, first)
    assert m["answers_needed"] == 20 and not m["mastered"]
    answer_all(conn, first, True, 1)
    assert progress.mastery(conn, first)["mastered"]
    assert progress.chapters(conn)[1]["unlocked"]


def test_mastery_needs_recent_accuracy(conn):
    first = ids(conn)[0]
    answer_all(conn, first, True, 4)
    answer_all(conn, first, False, 2)  # last 8 answers (window 2 x 4) all wrong
    m = progress.mastery(conn, first)
    assert m["answers"] >= m["answers_needed"] and m["accuracy"] == 0 and not m["mastered"]


def test_mastery_needs_every_question_right_once(conn):
    first = ids(conn)[0]
    qids = [r[0] for r in conn.execute("SELECT id FROM question WHERE chapter_id = ?", (first,))]
    for _ in range(30):
        conn.execute("INSERT INTO answer_log (question_id, given, correct) VALUES (?, 'x', 1)", (qids[0],))
    m = progress.mastery(conn, first)
    assert m["questions_never_right"] == 3 and not m["mastered"]


def test_switching_needs_unlock_and_spawns_fresh_enemy(conn):
    first, second = ids(conn)
    battle.state(conn)
    with pytest.raises(battle.BattleError):
        battle.switch_chapter(conn, second)
    answer_all(conn, first, True, 5)
    conn.execute("UPDATE battle SET enemy_hp = 5, enemy_correct = 2, buffs = '[\"sharpen\"]'")
    s = battle.switch_chapter(conn, second)
    assert s["chapter_id"] == second
    assert s["enemy"]["hp"] == rules.ENEMIES["ram_chip"]["max_hp"] and s["enemy"]["locks_left"] == 3
    assert s["knight"]["buffs"] == ["sharpen"]
    q_chapter = conn.execute("SELECT chapter_id FROM question WHERE id = ?", (s["question"]["id"],)).fetchone()[0]
    assert q_chapter == second


def test_can_go_back_to_earlier_chapter(conn):
    first, second = ids(conn)
    battle.state(conn)
    answer_all(conn, first, True, 5)
    battle.switch_chapter(conn, second)
    assert battle.switch_chapter(conn, first)["chapter_id"] == first
