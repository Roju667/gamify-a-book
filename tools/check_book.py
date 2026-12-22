"""Check a book folder before playing it: hard errors, quality warnings and enemy balance.

    python tools/check_book.py <book_id or path> [--sim] [--after <book> ...]

Errors (exit 1) are what the game would refuse to load. Warnings are things that make a worse
quiz: wrong counts, a lopsided mix of kinds, guessable answer positions, long typed answers,
duplicates. --sim also simulates each chapter's enemy at 80% accuracy.

Enemies are planned for the knight you bring into a book. By default that is a fresh knight;
--after plans for the knight predicted after mastering the given books first, in order (the
knight is shared by every book).
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamify import content, scaling, simulate  # noqa: E402

TARGET_MIX = {"mc": 0.45, "tf": 0.25, "typed": 0.30}
WEASEL = ("all of the above", "none of the above", "both a and b")


def chapter_warnings(ch: dict, per_chapter: int) -> list[str]:
    qs, warn = ch["questions"], []
    n = len(qs)
    if abs(n - per_chapter) > max(2, per_chapter // 4):
        warn.append(f"{n} questions, book asks for about {per_chapter}")
    kinds = Counter(q["kind"] for q in qs)
    for kind, share in TARGET_MIX.items():
        if n >= 8 and abs(kinds[kind] / n - share) > 0.20:
            warn.append(f"{kinds[kind]}/{n} are {kind} (aim for about {share:.0%})")
    positions = Counter(q["choices"].index(q["answer"]) for q in qs if q["kind"] == "mc")
    mc = sum(positions.values())
    if mc >= 6 and max(positions.values()) / mc > 0.5:
        slot, count = positions.most_common(1)[0]
        warn.append(f"{count}/{mc} mc answers are choice {slot + 1}: shuffle them")
    tf = Counter(q["answer"] for q in qs if q["kind"] == "tf")
    if sum(tf.values()) >= 4 and min(tf["true"], tf["false"]) == 0:
        warn.append("every tf answer is the same")
    prompts = Counter(q["prompt"].strip().lower() for q in qs)
    for prompt, count in prompts.items():
        if count > 1:
            warn.append(f"prompt repeated {count}x: {prompt[:50]}")
    for q in qs:
        key = q["key"]
        if q["kind"] == "mc":
            choices = [c.strip().lower() for c in q["choices"]]
            if len(choices) != 4:
                warn.append(f"{key}: {len(choices)} choices (use 4)")
            if len(set(choices)) != len(choices):
                warn.append(f"{key}: duplicate choices")
            if any(c in WEASEL for c in choices):
                warn.append(f"{key}: avoid 'all/none of the above'")
        if q["kind"] == "typed" and len(q["answer"].split()) > 3:
            warn.append(f"{key}: typed answer is {len(q['answer'].split())} words (keep to 1-2)")
        if not q.get("source_ref"):
            warn.append(f"{key}: no source_ref")
        if len(q["explanation"]) < 20:
            warn.append(f"{key}: explanation is very short")
    return warn


def start_after(book_dirs: list[Path]) -> dict | None:
    """The knight predicted after mastering these books in order (None: a fresh knight)."""
    start = None
    for d in book_dirs:
        book = content.load_book(d)
        start = scaling.finish(book["id"], book["chapters"], book["settings"], start)
    return start


def check(book_dir: Path, sim: bool = False, out=print, start: dict | None = None) -> tuple[list[str], list[str]]:
    try:
        book = content.load_book(book_dir)
    except (content.ContentError, OSError, ValueError, KeyError) as e:
        out(f"ERROR {e}")
        return [str(e)], []
    per_chapter = book["settings"]["questions_per_chapter"]
    warnings = []
    out(f"== {book['title']} ({book['id']}): {len(book['chapters'])} chapters, "
        f"{sum(len(c['questions']) for c in book['chapters'])} questions ==")
    if start:
        out(f"Planned for a knight arriving at level {start['level']} with {start['gold']} gold, gear {start['gear']}")
    enemies = scaling.plan(book["id"], book["chapters"], book["settings"], start)
    for ch, enemy in zip(book["chapters"], enemies):
        kinds = Counter(q["kind"] for q in ch["questions"])
        out(f"Ch {ch['number']:>3} {ch['title'][:34]:<34} {len(ch['questions']):>3} q "
            f"(mc {kinds['mc']}, tf {kinds['tf']}, typed {kinds['typed']})  vs {enemy['name']}")
        for w in chapter_warnings(ch, per_chapter):
            warnings.append(f"ch {ch['number']}: {w}")
            out(f"      warn: {w}")
        if sim:
            r = simulate.summary(enemy, enemy["arrival"], 0.8, fights=40)
            limit = 16 if enemy["boss"] else 14
            if r["correct"] is None:
                verdict = "never wins at 80%"
            else:
                verdict = f"win {r['win_rate']:.0%} after {r['correct']:.1f} correct at 80%"
            if r["correct"] is None or not 5 <= r["correct"] <= limit:
                warnings.append(f"ch {ch['number']}: balance: {verdict}")
                verdict += "  <- tune book settings"
            out(f"      sim: {verdict}")
    out(f"{len(warnings)} warning(s), no errors")
    return [], warnings


def book_path(name: str) -> Path:
    path = Path(name)
    return path if path.is_dir() else content.CONTENT_DIR / name


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("book")
    parser.add_argument("--sim", action="store_true")
    parser.add_argument("--after", nargs="+", default=[], metavar="BOOK",
                        help="plan for the knight predicted after mastering these books first")
    args = parser.parse_args(argv)
    errors, _ = check(book_path(args.book), args.sim, start=start_after([book_path(b) for b in args.after]))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
