import json

import pytest

from gamify.answers import is_correct, within_one_edit


def q(kind, answer, accepted=None):
    return {"kind": kind, "answer": answer, "accepted": json.dumps(accepted) if accepted else None}


@pytest.mark.parametrize("given,ok", [
    ("Running", True), ("  running ", True), ("Blocked", False),
])
def test_mc_is_case_insensitive(given, ok):
    assert is_correct(q("mc", "Running"), given) is ok


@pytest.mark.parametrize("given,ok", [("true", True), ("T", True), ("yes", True), ("false", False)])
def test_tf_aliases(given, ok):
    assert is_correct(q("tf", "true"), given) is ok


@pytest.mark.parametrize("given,ok", [
    ("zombie", True), ("Zombie!", True), ("zombei", True),   # swap
    ("zombi", True), ("zombiee", True),                        # drop / add
    ("zomb", False), ("final", True),                          # too far / synonym
])
def test_typed_forgives_one_typo(given, ok):
    assert is_correct(q("typed", "zombie", ["final"]), given) is ok


def test_short_typed_answers_are_exact():
    assert is_correct(q("typed", "heap"), "heap")
    assert not is_correct(q("typed", "heap"), "heal")


def test_within_one_edit():
    assert within_one_edit("fork", "fokr")
    assert not within_one_edit("fork", "korf")
