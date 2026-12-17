from fastapi.testclient import TestClient

from gamify.app import create_app


def make_client(tmp_path):
    return TestClient(create_app(tmp_path / "test.db"))


def test_health(tmp_path):
    assert make_client(tmp_path).get("/api/health").json() == {"ok": True}


def test_fresh_save_has_starting_player(tmp_path):
    p = make_client(tmp_path).get("/api/player").json()
    assert p["level"] == 1
    assert p["bp"] == p["max_bp"] == 20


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
