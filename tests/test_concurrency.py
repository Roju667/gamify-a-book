"""The server shares one SQLite connection across FastAPI's worker threads. Requests must not
interleave: each one reads, checks and writes as a whole."""

import threading
import time

from fastapi.testclient import TestClient

from gamify import game
from gamify.app import create_app


def test_two_tabs_cannot_both_spend_the_same_gold(tmp_path, monkeypatch):
    client = TestClient(create_app(tmp_path / "t.db"))
    client.get("/api/battle")
    client.app.state.conn.execute("UPDATE player SET gold = 100")
    client.app.state.conn.commit()

    real_player = game.player

    def slow_player(conn):  # widen the gap between reading the gold and spending it
        p = real_player(conn)
        time.sleep(0.05)
        return p

    monkeypatch.setattr(game, "player", slow_player)
    codes = []
    threads = [threading.Thread(target=lambda: codes.append(client.post("/api/shop/buy", json={"slot": "sword"}).status_code))
               for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(codes) == [200, 409]  # one buys, the other is told there's not enough gold
    gold = client.app.state.conn.execute("SELECT gold FROM player").fetchone()[0]
    assert gold == 0
