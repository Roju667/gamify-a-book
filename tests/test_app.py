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


def test_answer_round_trip(tmp_path):
    client = make_client(tmp_path)
    ch4 = next(c for c in client.get("/api/chapters").json() if c["number"] == 4)
    q = client.get(f"/api/chapters/{ch4['id']}/next").json()
    r = client.post("/api/answer", json={"question_id": q["id"], "given": "definitely wrong"}).json()
    assert r["correct"] is False and r["damage_fraction"] == 0.2


def test_unknown_question_404(tmp_path):
    r = make_client(tmp_path).post("/api/answer", json={"question_id": 9999, "given": "x"})
    assert r.status_code == 404
