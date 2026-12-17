"""Simulate every generated enemy of a book against the knight you'd have on arrival.

    python tools/balance_sim.py [book_id]     (default: every book in content/)

For each chapter: the predicted knight, the enemy, and how many correct answers a win takes at
50%, 80% and 100% accuracy (one answer every 8 s). Tune a book's "enemies" settings with this.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamify import content, scaling, simulate  # noqa: E402


def main():
    dirs = [content.CONTENT_DIR / b for b in sys.argv[1:]] or content.book_dirs(content.CONTENT_DIR)
    for d in dirs:
        book = content.load_book(d)
        print(f"== {book['title']} ==")
        for ch, enemy in zip(book["chapters"], scaling.plan(book["id"], book["chapters"], book["settings"])):
            k = enemy["arrival"]
            print(f"Ch {ch['number']:>3} {enemy['name']:<28} HP {enemy['max_hp']:>6}  "
                  f"knight L{k['level']} atk {k['atk']} BP {k['max_bp']}")
            for acc in (0.5, 0.8, 1.0):
                r = simulate.summary(enemy, k, acc, fights=80)
                if r["correct"] is None:
                    print(f"      {acc:.0%}: never wins")
                else:
                    print(f"      {acc:.0%}: wins {r['win_rate']:.0%} in {r['seconds']:.0f}s "
                          f"after {r['correct']:.1f} correct")


if __name__ == "__main__":
    main()
