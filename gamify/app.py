"""FastAPI app: serves the game page and a small JSON API backed by SQLite."""

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from gamify import content, db, game

STATIC_DIR = Path(__file__).parent / "static"


class AnswerIn(BaseModel):
    question_id: int
    given: str


def create_app(db_path: Path | str | None = None) -> FastAPI:
    conn = db.connect(db_path or os.environ.get("GAMIFY_DB", db.DEFAULT_DB_PATH))
    db.init_db(conn)
    content.seed_dir(conn, content.CONTENT_DIR)

    app = FastAPI(title="gamify-a-book")
    app.state.conn = conn

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/player")
    def player() -> dict:
        return game.player(conn)

    @app.get("/api/chapters")
    def chapters() -> list[dict]:
        rows = conn.execute(
            """SELECT c.id, c.skill_id, c.number, c.title, c.enemy, COUNT(q.id) AS questions
               FROM chapter c LEFT JOIN question q ON q.chapter_id = c.id
               GROUP BY c.id ORDER BY c.skill_id, c.number"""
        )
        return [dict(r) for r in rows]

    @app.get("/api/chapters/{chapter_id}/next")
    def next_question(chapter_id: int) -> dict:
        q = game.next_question(conn, chapter_id)
        if q is None:
            raise HTTPException(404, "no questions for this chapter")
        return q

    @app.post("/api/answer")
    def answer(body: AnswerIn) -> dict:
        result = game.answer(conn, body.question_id, body.given)
        if result is None:
            raise HTTPException(404, "unknown question")
        return result

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app
