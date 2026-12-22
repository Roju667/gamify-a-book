---
name: book-creator
description: Turn a book (PDF, EPUB, HTML, text file or URL) into a playable gamify-a-book content folder, with book.json plus one checked question file per chapter. Use when the user wants to add a book, add chapters to a book, or generate or regenerate quiz questions from a book's text.
---

# Book creator

You turn a book into `content/<book-id>/`: a `book.json` manifest and one `chNN.json` question
file per chapter. The format and every setting are in `docs/ADDING_A_BOOK.md`, and
`content/_template/` is a working example. Read both before you start. Then work through the
steps below in order, and keep the user in the loop at the two checkpoints.

## 0. Ask first (one round, only what you can't infer)

- **Source**: path(s) or URL(s). One PDF per chapter is fine; pass them in order.
- **Chapters**: all of them, or a range (e.g. "4-8"). Skip front matter, prefaces, appendices,
  references and index unless the user asks for them.
- **Questions per chapter**: default 20 (`questions_per_chapter`).
- **Book id** (short, kebab-case, e.g. `ostep`), **skill** (`{"id", "name"}`; reuse an existing
  skill's id if the book trains the same thing).
- **Boss chapters**: default is the last chapter of each part, or every 5th chapter.

Only use sources the user owns or may read. The extracted text is for you to read. It is never
committed and never copied into questions (see the rules in step 3).

## 1. Extract the text

```bash
python tools/book_source.py extract <source> [<source> ...] --out .book-work/<book-id>
```

This writes `.book-work/<book-id>/book.txt`, the full text with PDF page markers, and
`outline.txt`, the lines that look like headings with their line numbers. `.book-work/` is
git-ignored. If the PDF is scanned (almost no words extracted), tell the user it needs OCR first
and stop.

## 2. Find the chapters (checkpoint 1)

Read `outline.txt`, and `book.txt` around candidate lines when it's unclear. Running heads and the
table of contents also look like headings, so use the line where the chapter body really starts.
Write `.book-work/<book-id>/chapters.json`:

```json
[{"number": 4, "title": "The Abstraction: The Process", "start_line": 812},
 {"number": 5, "title": "Interlude: Process API", "start_line": 1340, "end_line": 1702}]
```

Use the book's own chapter numbers. Use `end_line` to cut off a chapter's homework, references or
a following appendix. Then run:

```bash
python tools/book_source.py split .book-work/<book-id>
```

Show the user the printed table (number, title, word count) and the boss choice. Wait for an OK
before writing questions. A chapter far shorter or longer than its neighbours usually means a
wrong boundary.

## 3. Write the questions, one chapter at a time

For each chapter, read the whole of `.book-work/<book-id>/chapters/chNN.txt`. Read it in parts if
it's long, and don't write until you've read it all. Then:

1. List the chapter's 8-15 key ideas: definitions, mechanisms, trade-offs, "why" reasons, worked
   examples. Spread the questions over all of them in proportion to how much the chapter says.
   Leave out asides, history and trivia.
2. Write `content/<book-id>/chNN.json` as `{"questions": [...]}` with `questions_per_chapter`
   questions:
   - **Mix**: about 45% `mc`, 25% `tf`, 30% `typed`.
   - **mc**: exactly 4 `choices`. The `answer` is one of them, character for character. The
     distractors are plausible, the same length and style as the answer, and each one is wrong for
     a reason the chapter gives. No "all/none of the above". Vary which slot holds the answer. The
     game shuffles choices anyway, but the checker flags a lopsided file.
   - **tf**: `answer` is `"true"` or `"false"`, roughly half each. False statements are wrong in
     one specific, instructive way, not by a slipped "not".
   - **typed**: a one- or two-word term from the chapter. Put synonyms, abbreviations and
     plural/spelling variants in `accepted`. Phrase the prompt so only one term fits.
   - **explanation**: 1-2 sentences saying why the answer is right (and, for mc, what the tempting
     wrong choice gets wrong). It's shown after every answer and is the main teaching moment.
   - **source_ref**: the section number and name, e.g. `"4.3 Process Creation"`.
   - **key**: `chNN-01`, `chNN-02`, ... with zero-padded chapter and question numbers.
   - **Difficulty**: about a third recall, a third understanding ("why does X need Y?"), a third
     application (a small scenario, trace or calculation from the chapter's own examples).
3. **Copyright**: paraphrase. Never copy a sentence or more from the book into a prompt,
   choice or explanation. Short technical terms and names are fine. Don't reproduce code
   listings, figures or homework answers; describe them instead.
4. **Accuracy**: every answer must be supported by the chapter text. If the book is ambiguous or
   you aren't sure, drop the question rather than guess.

If the user agrees, independent chapters can be drafted in parallel by subagents. Give each one
this file, its chapter text path and the target count. Review their output against these rules
before you accept it.

## 4. Write book.json

```json
{
  "id": "<book-id>",
  "title": "<full title>",
  "skill": {"id": "<skill-id>", "name": "<Skill Name>"},
  "settings": {"questions_per_chapter": 20},
  "chapters": [
    {"number": 4, "title": "The Abstraction: The Process", "file": "ch04.json"},
    {"number": 8, "title": "...", "file": "ch08.json", "boss": true}
  ]
}
```

Chapters go in play order. Put in `settings` only what differs from the defaults in
`docs/ADDING_A_BOOK.md`. Enemies are generated from the book's shape, so don't add `enemy`
entries unless the user asks for a specific one.

**Adding chapters to an existing book**: append new entries and files, and never rename existing
keys or files. Progress is tied to keys. Editing a question's text in place keeps its history.

## 5. Check and fix (checkpoint 2)

```bash
python tools/check_book.py <book-id> --sim
```

- An **ERROR** means the game won't load the book. Fix it.
- Fix every **warn** line about counts, mix, duplicates, choice count, long typed answers or
  missing `source_ref`/explanations, then run the checker again until it's clean.
- **sim** lines show how many correct answers each enemy takes at 80% accuracy. The target is
  about 5-14, with bosses up to 16. If a chapter is flagged, tune `settings.enemies`
  (`difficulty`, `hp_factor`, `answers_to_kill`) rather than the question count, and explain the
  change to the user.
- If other books exist, also run `python tools/check_book.py <book-id> --sim --after <other-book>`:
  one knight plays every book, so the new book may be played by a stronger knight.

Also run `python -m pytest -q`. The suite loads every book in `content/`.

Then show the user a summary: the chapter table with question counts and kinds, the enemy for each
chapter, and 3-5 sample questions from different chapters. Ask whether to adjust tone, difficulty
or count before anything is committed.

## 6. Hand over

- Commit only `content/<book-id>/`, never `.book-work/`. Commit one chapter (or a few) per commit,
  as the user prefers. The commit message names the chapters.
- Tell the user to restart the server (`uvicorn gamify.app:create_app --factory --reload` picks up
  content on start). The new book's first chapter is open right away.
