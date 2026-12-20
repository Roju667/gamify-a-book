import json
import random

import pytest

from gamify import battle, content, db, game, rules


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    content.seed_dir(c, content.CONTENT_DIR)
    return c


def right_answer(conn, s):
    return conn.execute("SELECT answer FROM question WHERE id = ?", (s["question"]["id"],)).fetchone()[0]


def test_new_battle_starts_at_full_strength(conn):
    s = battle.state(conn)
    assert s["enemy"]["id"] == "ostep-4" and s["enemy"]["name"] == "Rogue RAM Chip"
    assert s["enemy"]["hp"] == game.enemy(conn, "ostep-4")["max_hp"]
    assert s["knight"]["bp"] == 20 and s["knight"]["buffs"] == []
    assert s["question"] is not None


def test_state_is_stable_across_reads(conn):
    assert battle.state(conn)["question"] == battle.state(conn)["question"]


def test_correct_answer_offers_cards_and_blocks_next_answer(conn):
    s = battle.state(conn)
    s = battle.answer(conn, right_answer(conn, s), random.Random(1))
    assert len(s["buff_offers"]) == 3
    with pytest.raises(battle.BattleError):
        battle.answer(conn, "anything")


def test_picked_buffs_stack_and_change_stats(conn):
    for _ in range(2):
        s = battle.state(conn)
        s = battle.answer(conn, right_answer(conn, s), random.Random(2))
        conn.execute("UPDATE battle SET buff_offers = ?", (json.dumps(["sharpen", "heal", "shield"]),))
        s = battle.pick_buff(conn, "sharpen")
    assert s["knight"]["buffs"] == ["sharpen", "sharpen"]
    assert s["knight"]["stats"]["atk"] == s["player"]["atk"] * 2  # +50% twice
    assert s["buff_offers"] == []


def test_shield_adds_blocks_and_heal_restores(conn):
    battle.state(conn)
    battle.snapshot(conn, 5, 60, 0)
    conn.execute("UPDATE battle SET buff_offers = ?", (json.dumps(["heal", "shield", "haste"]),))
    s = battle.pick_buff(conn, "heal")
    assert s["knight"]["bp"] == 5 + 6  # 30% of 20
    conn.execute("UPDATE battle SET buff_offers = ?", (json.dumps(["heal", "shield", "haste"]),))
    assert battle.pick_buff(conn, "shield")["knight"]["block_left"] == 3


def test_death_clears_buffs_but_keeps_question(conn):
    s = battle.state(conn)
    battle.snapshot(conn, 5, 10, 0)
    conn.execute("UPDATE battle SET buffs = ?", (json.dumps(["sharpen"]),))
    after = battle.death(conn)
    assert after["enemy"]["hp"] == game.enemy(conn, "ostep-4")["max_hp"]
    assert after["knight"]["buffs"] == [] and after["knight"]["bp"] == 20
    assert after["deaths"] == 1
    assert after["question"]["id"] == s["question"]["id"]


def test_wrong_answer_at_low_bp_kills(conn):
    battle.state(conn)
    battle.snapshot(conn, 3, 60, 0)
    s = battle.answer(conn, "definitely wrong")
    assert s["deaths"] == 1 and s["knight"]["bp"] == 20


def test_snapshot_is_clamped(conn):
    battle.state(conn)
    battle.snapshot(conn, 999, -5, 10)
    s = battle.state(conn)
    assert s["knight"]["bp"] == 20 and s["enemy"]["hp"] == 1 and s["knight"]["block_left"] == 0


def unlock(conn):
    conn.execute("UPDATE battle SET enemy_correct = ?", (game.enemy(conn, "ostep-4")["answers_to_kill"],))


def test_win_spawns_fresh_enemy_and_drops_gold(conn):
    battle.state(conn)
    battle.snapshot(conn, 10, 4, 0)
    unlock(conn)
    s = battle.win(conn)
    assert s["wins"] == 1 and s["enemy"]["hp"] == game.enemy(conn, "ostep-4")["max_hp"]
    assert s["player"]["gold"] == game.enemy(conn, "ostep-4")["gold"]


def test_regen_scales_with_max_bp():
    assert rules.battle_stats({"atk": 1, "max_bp": 40}, ["regen"])["regen"] == 2


def test_armor_is_capped():
    stats = rules.battle_stats({"atk": 1, "max_bp": 20}, ["armor"] * 10)
    assert stats["armor"] == 0.8


def test_enemy_cannot_die_before_enough_correct_answers(conn):
    s = battle.state(conn)
    assert s["enemy"]["locks_left"] == 3
    with pytest.raises(battle.BattleError):
        battle.win(conn)
    for _ in range(3):
        s = battle.answer(conn, right_answer(conn, s), random.Random(4))
        s = battle.pick_buff(conn, s["buff_offers"][0]["id"])
    assert s["enemy"]["locks_left"] == 0
    s = battle.win(conn)
    assert s["wins"] == 1 and s["enemy"]["locks_left"] == 3


def test_correct_answers_count_across_knight_deaths(conn):
    s = battle.state(conn)
    s = battle.answer(conn, right_answer(conn, s), random.Random(4))
    battle.death(conn)
    assert battle.state(conn)["enemy"]["locks_left"] == 2


def test_wrong_answer_repairs_enemy(conn):
    battle.state(conn)
    max_hp = game.enemy(conn, "ostep-4")["max_hp"]
    battle.snapshot(conn, 20, 20, 0)
    s = battle.answer(conn, "definitely wrong")
    assert s["enemy"]["hp"] == 20 + round(max_hp * 0.2)
    battle.snapshot(conn, 20, max_hp - 1, 0)
    assert battle.answer(conn, "still wrong")["enemy"]["hp"] == max_hp
