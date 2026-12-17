import pytest

from gamify import battle, content, db, game, rules


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    content.seed_dir(c, content.CONTENT_DIR)
    battle.state(c)
    return c


def give_gold(conn, n):
    conn.execute("UPDATE player SET gold = ?", (n,))


def test_everyone_starts_in_bronze(conn):
    assert game.gear(conn) == {"sword": 0, "helm": 0, "armor": 0, "shield": 0}
    assert [i["tier_name"] for i in game.shop(conn)] == ["Bronze"] * 4


def test_costs_double_per_tier():
    assert [rules.gear_cost(t) for t in (1, 2, 3, 4)] == [100, 200, 400, 800]


def test_buying_spends_gold_and_upgrades(conn):
    give_gold(conn, 150)
    s = battle.buy(conn, "sword")
    assert s["player"]["gold"] == 50
    assert s["player"]["gear"]["sword"] == 1
    assert s["player"]["atk"] == s["player"]["base_atk"] + 1
    assert s["knight"]["stats"]["atk"] == s["player"]["atk"]


def test_cannot_buy_without_gold(conn):
    give_gold(conn, 99)
    with pytest.raises(battle.BattleError):
        battle.buy(conn, "helm")


def test_helm_raises_max_and_current_bp(conn):
    battle.snapshot(conn, 10, 60, 0)
    give_gold(conn, 100)
    s = battle.buy(conn, "helm")
    assert s["player"]["max_bp"] == 24 and s["knight"]["bp"] == 14


def test_armor_and_shield_reach_battle_stats(conn):
    give_gold(conn, 10_000)
    for _ in range(2):
        battle.buy(conn, "armor")
    s = battle.buy(conn, "shield")
    assert s["knight"]["stats"]["armor"] == pytest.approx(0.10)
    assert s["knight"]["stats"]["block_chance"] == pytest.approx(0.08)


def test_tops_out_at_gold(conn):
    give_gold(conn, 10_000)
    for _ in range(4):
        s = battle.buy(conn, "sword")
    assert s["shop"][0]["tier_name"] == "Gold" and s["shop"][0]["next"] is None
    with pytest.raises(battle.BattleError):
        battle.buy(conn, "sword")


def test_unknown_slot(conn):
    with pytest.raises(battle.BattleError):
        battle.buy(conn, "boots")
