import json


def make_book(root, chapters, book_id="testbook", settings=None, skill="test"):
    """Write a book folder. chapters: list of (number, questions) or (number, questions, extra)."""
    folder = root / book_id
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    for item in chapters:
        number, questions = item[0], item[1]
        extra = item[2] if len(item) > 2 else {}
        name = f"ch{number}.json"
        (folder / name).write_text(json.dumps({"questions": questions}))
        entries.append({"number": number, "title": f"Ch {number}", "file": name, **extra})
    (folder / "book.json").write_text(json.dumps({
        "title": f"Book {book_id}", "skill": {"id": skill, "name": skill.title()},
        "settings": settings or {}, "chapters": entries,
    }))
    return folder


def tf_questions(prefix, n):
    return [{"key": f"{prefix}-{i}", "kind": "tf", "prompt": f"q{i}", "answer": "true", "explanation": "x"}
            for i in range(n)]
