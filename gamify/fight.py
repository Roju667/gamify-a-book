"""The fight's rules, the twin of gamify/static/fight.js, which the browser's arena uses.

The balance simulator (gamify/simulate.py) calls these, so what it measures is the game people
play. tests/test_fight_parity.py runs both on the same dice: change them together. `rand`
returns a number in [0, 1).
"""

import math
from typing import Callable

Rand = Callable[[], float]


def _round1(x: float) -> float:
    return math.floor(x * 10 + 0.5) / 10  # JavaScript's Math.round, not Python's banker's rounding


def swing(stats: dict, rand: Rand) -> dict:
    """The knight's swing: damage, and whether it was a critical hit."""
    crit = rand() < stats["crit"]
    return {"dmg": _round1(stats["atk"] * (stats["crit_multiplier"] if crit else 1)), "crit": crit}


def hit(hp: float, dmg: float, hold: bool) -> float:
    """Enemy HP after a hit. While `hold` (locked, or a boss waiting for its backup) it stops at 1."""
    return 1 if hold and hp - dmg < 1 else hp - dmg


def burst(attacker: dict, stats: dict, block_left: int, rand: Rand) -> dict:
    """A burst of bits at the knight. Oak Shield charges block first, then the gear shield may
    block the whole burst; otherwise each bit is a 1 with one_chance, and each 1 does damage_per_one."""
    if block_left > 0:
        return {"blocked": True, "block_left": block_left - 1, "ones": None, "damage_per_one": 0}
    if rand() < stats["block_chance"]:
        return {"blocked": True, "block_left": block_left, "ones": None, "damage_per_one": 0}
    ones = [rand() < attacker["one_chance"] for _ in range(attacker["bits_per_attack"])]
    return {"blocked": False, "block_left": block_left, "ones": ones,
            "damage_per_one": attacker["bit_damage"] * (1 - stats["armor"])}


def summon_due(enemy: dict, hp: float, summons_done: int, has_minion: bool) -> bool:
    """Whether a boss calls its next minion: once per threshold in its "summons" plan as HP drops."""
    plan = enemy.get("summons")
    return bool(plan) and not has_minion and summons_done < len(plan["at"]) \
        and hp <= plan["at"][summons_done] * enemy["max_hp"]
