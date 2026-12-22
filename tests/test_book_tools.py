import importlib.util
import json
import zipfile
from pathlib import Path

from conftest import make_book
from gamify import content, scaling

TOOLS = Path(__file__).resolve().parent.parent / "tools"


def tool(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


book_source = tool("book_source")
check_book = tool("check_book")


def test_html_to_text_drops_scripts_and_keeps_blocks():
    text = book_source.html_to_text(
        "<html><head><title>x</title><style>p{}</style></head><body><h1>4 The Process</h1>"
        "<p>A process is a <b>running</b> program &amp; more.</p><script>bad()</script></body></html>")
    assert "4 The Process\n" in text
    assert "A process is a running program & more." in text
    assert "bad()" not in text and "p{}" not in text


def make_epub(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
        z.writestr("OEBPS/content.opf",
                   '<package><manifest><item id="b" href="two.xhtml"/><item id="a" href="one.xhtml"/></manifest>'
                   '<spine><itemref idref="a"/><itemref idref="b"/></spine></package>')
        z.writestr("OEBPS/one.xhtml", "<html><body><h1>Chapter 1 Basics</h1><p>First.</p></body></html>")
        z.writestr("OEBPS/two.xhtml", "<html><body><h1>Chapter 2 More</h1><p>Second.</p></body></html>")


def test_extract_and_split_epub_in_spine_order(tmp_path, capsys):
    make_epub(tmp_path / "b.epub")
    work = tmp_path / "work"
    book_source.extract([str(tmp_path / "b.epub")], work)
    text = (work / "book.txt").read_text()
    assert text.index("First.") < text.index("Second.")
    outline = (work / "outline.txt").read_text().splitlines()
    heads = {line.split(maxsplit=1)[1]: int(line.split()[0]) for line in outline}
    assert "Chapter 1 Basics" in heads and "Chapter 2 More" in heads
    (work / "chapters.json").write_text(json.dumps([
        {"number": 1, "title": "Basics", "start_line": heads["Chapter 1 Basics"]},
        {"number": 2, "title": "More", "start_line": heads["Chapter 2 More"]},
    ]))
    report = book_source.split(work, work / "chapters.json")
    assert [r["file"] for r in report] == ["ch01.txt", "ch02.txt"]
    one = (work / "chapters" / "ch01.txt").read_text()
    assert "First." in one and "Second." not in one
    assert "Second." in (work / "chapters" / "ch02.txt").read_text()


def test_extract_plain_text(tmp_path):
    src = tmp_path / "notes.txt"
    src.write_text("1 Intro\nhello\n2 Next Steps\nbye\n")
    book_source.extract([str(src)], tmp_path / "w")
    assert "1 Intro" in (tmp_path / "w" / "outline.txt").read_text()


def mc(key, answer_slot=0, **extra):
    choices = ["a1", "b1", "c1", "d1"]
    return {"key": key, "kind": "mc", "prompt": f"prompt {key}", "choices": choices,
            "answer": choices[answer_slot], "explanation": "Long enough explanation here.",
            "source_ref": "1.1", **extra}


def test_check_flags_quality_problems(tmp_path):
    qs = [mc(f"c1-{i}") for i in range(8)]
    qs.append({"key": "c1-t", "kind": "typed", "prompt": "p", "answer": "a very long typed answer",
               "explanation": "Long enough explanation here."})
    folder = make_book(tmp_path, [(1, qs)], settings={"questions_per_chapter": 9})
    errors, warnings = check_book.check(folder, out=lambda *_: None)
    assert not errors
    text = "\n".join(warnings)
    assert "8/8 mc answers are choice 1" in text
    assert "typed answer is 5 words" in text
    assert "c1-t: no source_ref" in text
    assert "are tf" in text


def test_check_reports_load_errors(tmp_path):
    folder = make_book(tmp_path, [(1, [mc("x", choices=["no", "match"])])])
    errors, _ = check_book.check(folder, out=lambda *_: None)
    assert errors and "mc needs" in errors[0]


def test_check_passes_a_clean_balanced_book(tmp_path):
    qs = [mc(f"k{i}", i % 4) for i in range(9)]
    qs += [{"key": f"t{i}", "kind": "tf", "prompt": f"tf {i}", "answer": ["true", "false"][i % 2],
            "explanation": "Long enough explanation here.", "source_ref": "1.2"} for i in range(5)]
    qs += [{"key": f"y{i}", "kind": "typed", "prompt": f"typed {i}", "answer": "kernel",
            "explanation": "Long enough explanation here.", "source_ref": "1.3"} for i in range(6)]
    folder = make_book(tmp_path, [(1, qs), (2, [dict(q, key="2" + q["key"]) for q in qs])])
    errors, warnings = check_book.check(folder, sim=True, out=lambda *_: None)
    assert (errors, warnings) == ([], [])


def test_check_after_plans_for_the_knight_from_the_books_before():
    ostep = content.CONTENT_DIR / "ostep"
    lines = []
    errors, _ = check_book.check(ostep, out=lines.append, start=check_book.start_after([ostep]))
    assert errors == []
    assert any(line.startswith("Planned for a knight arriving at level") for line in lines)


def test_finishing_a_book_predicts_a_stronger_knight():
    book = content.load_book(content.CONTENT_DIR / "ostep")
    once = scaling.finish(book["id"], book["chapters"], book["settings"])
    twice = scaling.finish(book["id"], book["chapters"], book["settings"], once)
    assert 1 < once["level"] < twice["level"]
    assert sum(once["gear"].values()) <= sum(twice["gear"].values())
    assert scaling.plan(book["id"], book["chapters"], book["settings"], once)[0]["arrival"]["level"] == once["level"]
