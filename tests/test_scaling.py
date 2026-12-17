"""Enemy scaling must hold for any book shape, not just OSTEP."""

import itertools

import pytest

from gamify import content, rules, scaling, simulate

KINDS = itertools.cycle(["mc", "tf", "typed", "mc"])


def fake_book(chapters: int, questions: int, **settings):
    chs = [{"number": i + 1, "questions": [{"kind": next(KINDS)} for _ in range(questions)]}
           for i in range(chapters)]
    return chs, rules.book_settings(settings)


SHAPES = {
    "ostep": None,
    "12 short chapters": (12, 10),
    "6 long chapters": (6, 40),
    "25 chapters": (25, 15),
}


def plan_for(shape):
    if SHAPES[shape] is None:
        book = content.load_book(content.CONTENT_DIR / "ostep")
        return scaling.plan("ostep", book["chapters"], book["settings"])
    return scaling.plan("fake", *fake_book(*SHAPES[shape]))


@pytest.mark.parametrize("shape", SHAPES)
def test_every_enemy_takes_a_sensible_number_of_answers(shape):
    """At 80% accuracy: regular enemies 6-14 correct answers, bosses (with summons) up to 16."""
    for enemy in plan_for(shape):
        r = simulate.summary(enemy, enemy["arrival"], 0.8, fights=40)
        assert r["win_rate"] >= 0.9, enemy["name"]
        assert 6 <= r["correct"] <= (16 if enemy["boss"] else 14), (enemy["name"], r)


@pytest.mark.parametrize("shape", SHAPES)
def test_enemies_get_stronger_and_knight_too(shape):
    specs = plan_for(shape)
    regular = [s for s in specs if not s["boss"]]
    assert all(a["max_hp"] <= b["max_hp"] for a, b in zip(regular, regular[1:]))
    assert all(a["arrival"]["level"] <= b["arrival"]["level"] for a, b in zip(specs, specs[1:]))


def test_no_answers_never_wins():
    for enemy in plan_for("ostep"):
        assert simulate.summary(enemy, enemy["arrival"], 0.0, fights=5)["win_rate"] == 0


def test_models_rotate_then_come_back_as_mark_two():
    names = [s["name"] for s in plan_for("12 short chapters") if not s["boss"]]
    assert names[:4] == ["Rogue RAM Chip", "Overclocked CPU", "Rogue GPU", "Rogue RAM Chip Mk II"]


def test_boss_every_fifth_chapter_unless_marked():
    flags = [s["boss"] for s in plan_for("12 short chapters")]
    assert [i + 1 for i, b in enumerate(flags) if b] == [5, 10]
    assert [s["boss"] for s in plan_for("ostep")] == [False, False, False, False, True]


def test_difficulty_setting_scales_hp():
    easy = scaling.plan("f", *fake_book(3, 20, enemies={"difficulty": 0.5}))
    normal = scaling.plan("f", *fake_book(3, 20))
    assert easy[1]["max_hp"] < normal[1]["max_hp"]


def test_more_questions_per_chapter_means_stronger_later_enemies():
    small = scaling.plan("f", *fake_book(4, 10))
    big = scaling.plan("f", *fake_book(4, 40))
    assert big[3]["arrival"]["level"] > small[3]["arrival"]["level"]
    assert big[3]["max_hp"] > small[3]["max_hp"]


def test_bosses_summon_the_latest_regular_enemies():
    specs = plan_for("ostep")
    boss = specs[-1]
    assert [m["name"] for m in boss["summons"]["minions"]] == ["Rogue GPU", "Rogue RAM Chip Mk II"]
    assert all(m["max_hp"] < boss["max_hp"] for m in boss["summons"]["minions"])
