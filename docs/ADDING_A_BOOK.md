# Adding a book

A book is a folder in `content/`. Copy `content/_template/` to `content/<your-book>/`, edit it,
and restart the server. Folders whose name starts with `_` are ignored.

```
content/<your-book>/
  book.json     title, skill, settings, chapter list (in play order)
  ch01.json     {"questions": [...]}
  ch02.json
  ...
```

## The quick way: the book-creator skill

In Claude Code, in this repository, ask for it: "make a book from ~/books/networking.pdf,
chapters 1-6". The `book-creator` skill (`.claude/skills/book-creator/SKILL.md`) extracts the text,
finds the chapters, writes the questions, checks them and shows you the result before
committing. It uses two tools you can also run yourself:

```bash
python tools/book_source.py extract book.pdf --out .book-work/my-book   # PDF, EPUB, HTML, text or URL
python tools/book_source.py split .book-work/my-book                    # after writing chapters.json
python tools/check_book.py my-book --sim                                # errors, quality warnings, balance
```

`.book-work/` holds the book's text and is git-ignored: commit only `content/<book>/`.

## book.json

| Field | Meaning |
|---|---|
| `id` | Short id, defaults to the folder name. Prefixes question keys and enemy ids. |
| `title` | Shown in the game. |
| `skill` | `{"id", "name"}`: the skill this book trains. Two books can share a skill. |
| `chapters` | In play order: `number`, `title`, `file`, optional `boss: true`, optional `enemy` overrides. |
| `settings` | Any of the defaults below; leave out what you don't change. |

The first chapter of every book is open; each later one opens when the one before it is mastered.

## Settings (defaults in `gamify/rules.py`, `DEFAULT_BOOK_SETTINGS`)

| Setting | Default | Meaning |
|---|---|---|
| `questions_per_chapter` | 20 | Guideline for writing or generating chapter files. Any count works: mastery and enemies scale to the real number. |
| `mastery.answers_per_question` | 5 | A chapter of n questions needs at least 5n answers... |
| `mastery.window_per_question` | 2 | ...with `accuracy` over your last 2n answers... |
| `mastery.accuracy` | 0.8 | ...and every question answered right at least once. |
| `enemies.models` | chip, cpu, gpu | Enemy models in rotation; each full rotation returns as Mk II, Mk III... |
| `enemies.names` | {} | Rename models to fit the book, e.g. `{"chip": "Rogue Neuron", "gpu": "Plague Cell"}`. The art stays. |
| `enemies.boss_names` | [] | Boss names, rotated (empty: the AI-CEO names in `gamify/rules.py`). |
| `enemies.boss_every` | 5 | Every 5th chapter is a boss, unless some chapter sets `"boss"` (then only those are). |
| `enemies.difficulty` | 1.0 | Multiplies enemy HP. |
| `enemies.seconds_to_ko` | 15 | An unbuffed knight that answers nothing survives about this long. |
| `enemies.hp_factor` | 65 | Enemy HP = knight's damage per second × this. |
| `enemies.boss_hp_multiplier` | 1.2 | Extra HP for bosses (they also summon minions). |
| `enemies.boss_summon_at` | [0.66, 0.33] | A boss summons a minion (one of the two latest regular enemies) at these HP fractions; it is immune while the minion lives. |
| `enemies.minion_hp_fraction` | 0.12 | Minion HP as a fraction of the boss's. |
| `enemies.answers_to_kill` | [3, 6] | The lock (correct answers needed before an enemy can die) grows from 3 to 6 across the book. Bosses +1. |
| `enemies.gold`, `gold_growth` | 10, 1.5 | Gold per kill in the first chapter, multiplied by 1.5 each chapter. Bosses ×3. |
| `enemies.wrong_heal` | 0.2 | A wrong answer repairs the enemy by 20% of max HP. |

### How enemies scale

`gamify/scaling.py` predicts the knight you will have on reaching each chapter: it assumes you
mastered every chapter before it (so it knows how many answers you gave, the XP and gold they
earned by question type, your level, and the gear you bought with the cheapest-first habit),
then builds the chapter's enemy against that knight. Longer chapters mean more answers, a
stronger knight, and stronger enemies after them.

One knight plays every book. The prediction starts from the knight you bring into the book: the
first time you fight in a book, its enemies are re-planned from your real level, XP, gold and
gear, and the book remembers that starting knight. Later level-ups don't re-plan it (the book
already expects them), so a second book is as hard for a veteran as the first was for a beginner.
The tools below plan for a fresh knight; to check a book as played after others, add
`--after`: `python tools/check_book.py my-book --sim --after ostep`.

Check a book with the simulator; at 80% accuracy an enemy should take about 5-14 correct answers
(bosses up to 16), the range `tools/check_book.py --sim` accepts:

```bash
python tools/balance_sim.py <your-book>
```

To override an enemy, add fields to its chapter entry, e.g.
`"enemy": {"name": "Packet Storm", "model": "gpu", "max_hp": 900}`.

## Question files

Each question needs a `key` unique within the book (e.g. `ch03-07`), a `kind`, a `prompt`,
an `answer` and an `explanation`; `source_ref` (a section) is optional but helps. Kinds:

- `mc`: four `choices`, `answer` must be one of them exactly.
- `tf`: `answer` is `"true"` or `"false"`.
- `typed`: a short answer; add synonyms in `accepted`. Case is ignored and one typo is forgiven
  on words of 5+ letters, so keep answers to a word or two.

Keep keys stable: your progress per question is tied to them. Editing a question's text keeps
its history; changing its key starts it fresh.

The save mirrors `content/` at every start: a question, chapter or whole book that is gone from
the files is deleted from the save, with its answer history. Renaming a book's folder (or its
`id`) counts as removing it and adding a new one.

## Drafting a chapter with an AI assistant

Paste the chapter text (or your notes) after this prompt, then review every question before
adding the file; the game will teach you whatever the file says.

> Write {N} quiz questions on the chapter below as JSON: `{"questions": [...]}`. Mix about 45%
> multiple choice (`"kind": "mc"`, 4 `choices`, `answer` exactly one of them), 25% true/false
> (`"kind": "tf"`, `answer` `"true"` or `"false"`) and 30% short typed answers (`"kind": "typed"`,
> a one- or two-word `answer`, synonyms in `accepted`). Give each a `key` like `ch{NN}-01`, a
> one- or two-sentence `explanation` and a `source_ref` naming the section. Test understanding
> of the chapter's key ideas, not trivia; paraphrase rather than quote. Output only the JSON.
