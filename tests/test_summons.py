import json
import random

import pytest

from gamify import battle, content, db, game


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    content.seed_dir(c, content.CONTENT_DIR)
    battle.state(c)
    # Put the player in the boss chapter.
    boss_chapter = c.execute("SELECT id, enemy FROM chapter WHERE number = 8").fetchone()
    c.execute("UPDATE battle SET chapter_id = ?, enemy = ?, enemy_hp = ?, question_id = NULL",
              (boss_chapter[0], boss_chapter[1], game.enemy(c, boss_chapter[1])["max_hp"]))
    c.commit()
    return c


def boss(conn):
    return game.enemy(conn, "ostep-8")


def hurt(conn, fraction):
    battle.snapshot(conn, 20, int(boss(conn)["max_hp"] * fraction), 0)


def test_cannot_summon_before_threshold(conn):
    with pytest.raises(battle.BattleError):
        battle.summon(conn)


def test_summons_a_minion_that_shields_the_boss(conn):
    hurt(conn, 0.6)
    s = battle.summon(conn, random.Random(1))
    assert s["minion"]["name"] in ("Rogue GPU", "Rogue RAM Chip Mk II")
    assert s["enemy"]["summons_done"] == 1
    conn.execute("UPDATE battle SET enemy_correct = 99")
    with pytest.raises(battle.BattleError):
        battle.win(conn)  # shielded
    with pytest.raises(battle.BattleError):
        battle.summon(conn)  # one at a time


def test_minion_down_pays_gold_and_next_summon_needs_next_threshold(conn):
    hurt(conn, 0.6)
    s = battle.summon(conn, random.Random(1))
    gold = s["player"]["gold"]
    s = battle.minion_down(conn)
    assert s["minion"] is None and s["player"]["gold"] > gold
    with pytest.raises(battle.BattleError):
        battle.summon(conn)  # still above 33%
    hurt(conn, 0.3)
    assert battle.summon(conn)["enemy"]["summons_done"] == 2
    battle.minion_down(conn)
    hurt(conn, 0.1)
    with pytest.raises(battle.BattleError):
        battle.summon(conn)  # both used


def test_minion_hp_is_saved_and_clamped(conn):
    hurt(conn, 0.6)
    s = battle.summon(conn)
    battle.snapshot(conn, 20, s["enemy"]["hp"], 0, minion_hp=3)
    assert battle.state(conn)["minion"]["hp"] == 3
    battle.snapshot(conn, 20, s["enemy"]["hp"], 0, minion_hp=10**6)
    assert battle.state(conn)["minion"]["hp"] == s["minion"]["max_hp"]


def test_knight_death_dismisses_minion_and_resets_summons(conn):
    hurt(conn, 0.6)
    battle.summon(conn)
    s = battle.death(conn)
    assert s["minion"] is None and s["enemy"]["summons_done"] == 0
    assert s["enemy"]["hp"] == boss(conn)["max_hp"]


def test_regular_enemies_do_not_summon(conn):
    first = conn.execute("SELECT id FROM chapter WHERE number = 4").fetchone()[0]
    battle.switch_chapter(conn, first)
    battle.snapshot(conn, 20, 1, 0)
    with pytest.raises(battle.BattleError):
        battle.summon(conn)
