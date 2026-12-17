"""gamify/fight.py and gamify/static/fight.js must be the same rules: the balance simulator runs
the Python twin, the game runs the JavaScript one. Run both on the same dice and compare."""

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from gamify import fight, rules

FIGHT_JS = Path(fight.__file__).parent / "static" / "fight.js"

NODE = """
const fight = require(process.argv[1]);
const cases = JSON.parse(require("fs").readFileSync(0, "utf8"));
const dice = (list) => { let i = 0; return () => list[i++]; };
const out = cases.map((c) => {
  const b = fight.burst(c.attacker, c.stats, c.block_left, dice(c.dice));
  return {
    swing: fight.swing(c.stats, dice(c.dice)),
    hit: [fight.hit(c.hp, c.dmg, false), fight.hit(c.hp, c.dmg, true)],
    burst: { blocked: b.blocked, block_left: b.blockLeft, ones: b.ones, damage_per_one: b.damagePerOne },
    summon_due: fight.summonDue(c.enemy, c.hp, c.summons_done, c.has_minion),
  };
});
process.stdout.write(JSON.stringify(out));
"""


def cases(n=300):
    rng = random.Random(1)
    player = {"atk": 1, "max_bp": 20, "armor": 0.0, "block_chance": 0.0}
    for _ in range(n):
        player.update(atk=rng.randint(1, 40), armor=rng.choice([0, 0.05, 0.15, 0.2]),
                      block_chance=rng.choice([0, 0.08, 0.24]))
        buffs = rng.choices([c["id"] for c in rules.BUFF_CARDS], k=rng.randint(0, 6))
        stats = rules.battle_stats(player, buffs)
        max_hp = rng.randint(10, 900)
        dmg = rng.choice([round(rng.uniform(0.5, 60), 1), rng.randint(1, 60)])  # whole: hp - dmg is exact
        at, done = [0.66, 0.33], rng.randint(0, 2)
        # Edges on purpose: dice equal to a threshold, a hit that leaves exactly 1 HP, HP exactly
        # at a summon threshold. Random values alone almost never land on them.
        edges = [stats["crit"], stats["block_chance"], 0.5, 0.0]
        yield {
            "stats": stats,
            "attacker": {"bits_per_attack": rng.randint(4, 8), "one_chance": 0.5, "bit_damage": rng.randint(1, 9)},
            "block_left": rng.choice([0, 0, 1, 3]),
            "dice": [rng.choice(edges) if rng.random() < 0.4 else rng.random() for _ in range(12)],
            "hp": rng.choice([0.5, 1, dmg + 1, dmg + 0.5, at[min(done, 1)] * max_hp, rng.uniform(1, max_hp)]),
            "dmg": dmg,
            "enemy": {"max_hp": max_hp, "summons": rng.choice([None, {"at": at, "minions": []}])},
            "summons_done": done,
            "has_minion": rng.random() < 0.3,
        }


def python_side(c):
    dice = lambda: iter(c["dice"]).__next__  # noqa: E731
    return {
        "swing": fight.swing(c["stats"], dice()),
        "hit": [fight.hit(c["hp"], c["dmg"], False), fight.hit(c["hp"], c["dmg"], True)],
        "burst": fight.burst(c["attacker"], c["stats"], c["block_left"], dice()),
        "summon_due": fight.summon_due(c["enemy"], c["hp"], c["summons_done"], c["has_minion"]),
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js to run fight.js")
def test_python_and_javascript_rules_agree():
    all_cases = list(cases())
    js = subprocess.run(["node", "-e", NODE, str(FIGHT_JS)], input=json.dumps(all_cases),
                        capture_output=True, text=True, check=True)
    for c, theirs in zip(all_cases, json.loads(js.stdout), strict=True):
        assert python_side(c) == theirs, c
