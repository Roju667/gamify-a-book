"""Answer checking. Case-insensitive; typed answers forgive one typo on words of 5+ letters."""

import json
import re

TF_ALIASES = {"t": "true", "yes": "true", "y": "true", "f": "false", "no": "false", "n": "false"}


def normalize(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def within_one_edit(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diffs = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        if len(diffs) <= 1:
            return True
        # one swap of neighbours ("fokr" -> "fork") also counts as a single typo
        i, j = diffs[0], diffs[-1]
        return len(diffs) == 2 and j == i + 1 and a[i] == b[j] and a[j] == b[i]
    short, long_ = sorted((a, b), key=len)
    return any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))


def is_correct(question: dict, given: str) -> bool:
    g = normalize(given)
    kind = question["kind"]
    if kind == "tf":
        return TF_ALIASES.get(g, g) == question["answer"]
    if kind == "mc":
        return g == normalize(question["answer"])
    targets = [question["answer"], *json.loads(question["accepted"] or "[]")]
    for t in map(normalize, targets):
        if g == t or (len(t) >= 5 and within_one_edit(g, t)):
            return True
    return False
