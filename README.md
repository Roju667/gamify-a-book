# gamify-a-book

Turn a book into an idle pixel-art battle game. Your medieval knight auto-fights the forces of the
AI Giga-Computer (RAM chips, GPUs, AI CEOs...) and loses, until you buff him by answering questions
from the book. Wrong answers drain Brain Power.

First skill: **Operating Systems**, from *Operating Systems: Three Easy Pieces* (OSTEP).

## Run

```bash
pip install -e '.[dev]'
uvicorn gamify.app:create_app --factory --reload
```

Open http://127.0.0.1:8000. Your progress lives in `gamify.db` (SQLite) in the current directory;
set `GAMIFY_DB=/path/to/save.db` to keep it elsewhere.

## Test

```bash
pytest
```
