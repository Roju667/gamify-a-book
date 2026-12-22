"""FastAPI app: serves the game page and a small JSON API backed by SQLite.

FastAPI runs these endpoints on a pool of threads, and they share one SQLite connection, so each
request holds a lock while it reads, checks and writes: two tabs can't both spend the same gold.
"""

import os
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from gamify import battle, content, db, game

STATIC_DIR = Path(__file__).parent / "static"


class AnswerIn(BaseModel):
    given: str


class SnapshotIn(BaseModel):
    knight_bp: int
    enemy_hp: int
    block_left: int
    minion_hp: int | None = None


class BuffIn(BaseModel):
    card_id: str


class BuyIn(BaseModel):
    slot: str


class ChapterIn(BaseModel):
    chapter_id: int


def create_app(db_path: Path | str | None = None) -> FastAPI:
    conn = db.connect(db_path or os.environ.get("GAMIFY_DB", db.DEFAULT_DB_PATH))
    db.init_db(conn)
    content.seed_dir(conn, content.CONTENT_DIR)

    app = FastAPI(title="gamify-a-book")
    app.state.conn = conn
    lock = threading.Lock()

    def guarded(fn, *args):
        """Run one request's game logic alone; a broken rule is a 409."""
        with lock:
            try:
                return fn(*args)
            except battle.BattleError as e:
                raise HTTPException(409, str(e))

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/player")
    def player() -> dict:
        return guarded(game.player, conn)

    @app.get("/api/chapters")
    def chapters() -> list[dict]:
        def rows(conn):
            return [dict(r) for r in conn.execute(
                """SELECT c.id, c.book_id, c.skill_id, c.number, c.title, c.enemy, COUNT(q.id) AS questions
                   FROM chapter c LEFT JOIN question q ON q.chapter_id = c.id
                   GROUP BY c.id ORDER BY c.book_id, c.position, c.number""")]
        return guarded(rows, conn)

    @app.get("/api/battle")
    def battle_state() -> dict:
        return guarded(battle.state, conn)

    @app.put("/api/battle/snapshot")
    def battle_snapshot(body: SnapshotIn) -> dict:
        guarded(battle.snapshot, conn, body.knight_bp, body.enemy_hp, body.block_left, body.minion_hp)
        return {"ok": True}

    @app.post("/api/battle/answer")
    def battle_answer(body: AnswerIn) -> dict:
        return guarded(battle.answer, conn, body.given)

    @app.post("/api/battle/buff")
    def battle_buff(body: BuffIn) -> dict:
        return guarded(battle.pick_buff, conn, body.card_id)

    @app.post("/api/battle/chapter")
    def battle_chapter(body: ChapterIn) -> dict:
        return guarded(battle.switch_chapter, conn, body.chapter_id)

    @app.post("/api/shop/buy")
    def shop_buy(body: BuyIn) -> dict:
        return guarded(battle.buy, conn, body.slot)

    @app.post("/api/battle/summon")
    def battle_summon() -> dict:
        return guarded(battle.summon, conn)

    @app.post("/api/battle/minion_down")
    def battle_minion_down() -> dict:
        return guarded(battle.minion_down, conn)

    @app.post("/api/battle/death")
    def battle_death() -> dict:
        return guarded(battle.death, conn)

    @app.post("/api/battle/win")
    def battle_win() -> dict:
        return guarded(battle.win, conn)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app
