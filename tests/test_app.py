from fastapi.testclient import TestClient

from gamify.app import create_app


def make_client(tmp_path):
    return TestClient(create_app(tmp_path / "test.db"))


def test_health(tmp_path):
    assert make_client(tmp_path).get("/api/health").json() == {"ok": True}


def test_fresh_save_has_starting_player(tmp_path):
    p = make_client(tmp_path).get("/api/player").json()
    assert p["level"] == 1
    assert p["max_bp"] == 20
    assert p["xp_to_next"] == 50


def test_index_served(tmp_path):
    r = make_client(tmp_path).get("/")
    assert r.status_code == 200
    assert "gamify-a-book" in r.text


def test_init_is_idempotent(tmp_path):
    path = tmp_path / "test.db"
    create_app(path)
    client = TestClient(create_app(path))
    assert client.get("/api/player").json()["xp"] == 0


def test_chapter_four_is_seeded(tmp_path):
    chapters = make_client(tmp_path).get("/api/chapters").json()
    ch4 = next(c for c in chapters if c["number"] == 4)
    assert ch4["enemy"] == "ram_chip"
    assert ch4["questions"] == 20


def test_battle_survives_restart(tmp_path):
    path = tmp_path / "save.db"
    client = TestClient(create_app(path))
    first = client.get("/api/battle").json()
    client.put("/api/battle/snapshot", json={"knight_bp": 7, "enemy_hp": 33, "block_left": 0})

    reopened = TestClient(create_app(path)).get("/api/battle").json()
    assert reopened["knight"]["bp"] == 7
    assert reopened["enemy"]["hp"] == 33
    assert reopened["question"]["id"] == first["question"]["id"]


def test_answer_then_buff_round_trip(tmp_path):
    client = make_client(tmp_path)
    s = client.post("/api/battle/answer", json={"given": "definitely wrong"}).json()
    assert s["last_result"]["correct"] is False
    assert s["knight"]["bp"] == 16  # 20 - 20%


def test_bad_buff_pick_is_409(tmp_path):
    r = make_client(tmp_path).post("/api/battle/buff", json={"card_id": "heal"})
    assert r.status_code == 409


def test_old_save_gets_new_columns(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE battle (id INTEGER PRIMARY KEY, chapter_id INTEGER NOT NULL, enemy TEXT NOT NULL,"
                " enemy_hp INTEGER NOT NULL, knight_bp INTEGER NOT NULL, block_left INTEGER NOT NULL DEFAULT 0,"
                " buffs TEXT NOT NULL DEFAULT '[]', buff_offers TEXT NOT NULL DEFAULT '[]', question_id INTEGER,"
                " last_result TEXT, deaths INTEGER NOT NULL DEFAULT 0, wins INTEGER NOT NULL DEFAULT 0,"
                " updated_at TEXT NOT NULL DEFAULT (datetime('now')))")
    old.commit()
    old.close()
    s = TestClient(create_app(path)).get("/api/battle").json()
    assert s["enemy"]["locks_left"] == 3
