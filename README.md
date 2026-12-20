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

## Play

Fight on the left, quiz on the right. Keys: `1`-`4` pick a choice or a buff card, `T`/`F` for
true/false, `Enter` submits a typed answer, `S` toggles the Forge (gear shop), `C` the Chapters tab.

The knight fights on his own; every correct answer lets you pick a buff. If he dies he gets back
up without buffs, the enemy repairs, and your question is still there. Enemies (RAM chips, CPUs,
GPUs, and a CEO boss every few chapters) shoot bursts of bits: a `0` does nothing, a `1` hurts.
Each enemy is locked until you answer a few questions correctly (3 at the start of a book, up to 6
by its end; its HP stops at 1), and a wrong answer repairs it by 20%. Bosses summon a minion as
they weaken and can't be hurt while it lives. Beat an enemy, it drops gold, and a new one spawns.

Chapters unlock in order. Master one to open the next: for a chapter of n questions, give at least
5n answers, get 80% of your last 2n right, and answer every question right at least once. The
Chapters tab shows your progress and lets you go back to any open chapter.

Gold buys permanent gear in the Forge: sword (+attack), helm (+max BP), armor (less damage), shield
(chance to block a burst), each Bronze -> Iron -> Steel -> Mithril -> Gold for 100/200/400/800
gold. The knight's pixels take the colour of each piece's tier.

Art: sprites are palette-indexed pixel grids in `gamify/static/sprites.json`; the browser builds
textures from them. `python tools/preview_sprites.py` renders them to a PNG sheet for review. The
San Francisco backdrop is drawn in code in `gamify/static/background.js`.

Tuning: change a book's settings or `gamify/rules.py`, then `python tools/balance_sim.py` to see
how many correct answers each enemy takes. The rules of a swing, a burst and a summon are in
`gamify/static/fight.js` (the game) and its twin `gamify/fight.py` (the simulator); change both,
and `tests/test_fight_parity.py` checks they agree.

Saves: `gamify/db.py` holds the schema and numbered migrations. To change it, edit `SCHEMA` and
append a migration that brings an old save to the same shape.

## Test

```bash
pytest
```

## Content

Each book is a folder in `content/`: a `book.json` manifest (title, skill, settings, chapter list)
and one question file per chapter, loaded into SQLite at startup (what you delete from the files is
deleted from the save too). Enemies are generated for each
chapter and scale to the book's shape and to the knight you bring: your one knight plays every
book, and a book's enemies are planned from your real level the first time you fight in it.

To add a book, copy `content/_template/` and follow [docs/ADDING_A_BOOK.md](docs/ADDING_A_BOOK.md),
or ask Claude Code to use the `book-creator` skill to build one from a PDF, EPUB or web page. Check any book with
`python tools/check_book.py <book> --sim`.

## Rules

All balance numbers live in `gamify/rules.py`. A correct answer gives XP and gold (typed > multiple
choice > true/false) and lets you pick 1 of 3 buff cards, which stack until the knight dies. XP
levels are permanent (+max Brain Power, +attack). A wrong answer smacks the knight for 20% of max
Brain Power. Missed questions come back within a few turns; ones you know rest longer each time.

The fight in progress is saved in the database too (BP, enemy HP, buffs, the question on screen,
unpicked cards), so a reload or a closed tab picks up exactly where you left off.
