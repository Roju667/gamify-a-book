"""FastAPI app: serves the game page and a small JSON API backed by SQLite."""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from gamify import content, db

STATIC_DIR = Path(__file__).parent / "static"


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
        return dict(conn.execute("SELECT * FROM player WHERE id = 1").fetchone())

    @app.get("/api/chapters")
    def chapters() -> list[dict]:
        rows = conn.execute(
            """SELECT c.id, c.skill_id, c.number, c.title, c.enemy, COUNT(q.id) AS questions
               FROM chapter c LEFT JOIN question q ON q.chapter_id = c.id
               GROUP BY c.id ORDER BY c.skill_id, c.number"""
        )
        return [dict(r) for r in rows]

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app
