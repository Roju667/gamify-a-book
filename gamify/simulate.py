"""Fast fight simulation, used to check enemy scaling (tests, tools/balance_sim.py).

The rules of each swing, burst and summon come from gamify/fight.py, the twin of the browser's
fight.js. This loop is the browser's arena without the animation: the knight and enemy
auto-attack, and the player answers one question every `answer_every_s` seconds with a given
accuracy and picks sensible buff cards.
"""

import random

from gamify import fight as fight_rules
from gamify import rules


def _pick(offers, bp, max_bp):
    order = (["regen", "armor", "heal", "shield", "sharpen", "haste", "crit"] if bp < 0.6 * max_bp
             else ["sharpen", "haste", "regen", "armor", "crit", "shield", "heal"])
    return min(offers, key=lambda c: order.index(c["id"]) if c["id"] in order else 99)


def fight(enemy: dict, player: dict, accuracy: float, rng: random.Random,
          answer_every_s: float = 8, time_limit_s: float = 900, dt: float = 0.1):
    """Returns (seconds to win or None, correct answers given)."""
    max_bp = player["max_bp"]
    t, hp, bp, buffs, block = 0.0, enemy["max_hp"], max_bp, [], 0
    next_knight = next_enemy = 0.0
    next_answer, correct, since_spawn = answer_every_s, 0, 0
    summons = enemy.get("summons")
    minion, minion_hp, summons_done, next_minion = None, 0, 0, 0.0
    s = rules.battle_stats(player, buffs)

    def burst(attacker):
        nonlocal bp, block
        out = fight_rules.burst(attacker, s, block, rng.random)
        block = out["block_left"]
        if not out["blocked"]:
            bp -= sum(out["ones"]) * out["damage_per_one"]

    while t < time_limit_s:
        if t >= next_knight:
            dmg = fight_rules.swing(s, rng.random)["dmg"]
            if minion:  # the minion shields the boss
                minion_hp -= dmg
                if minion_hp <= 0:
                    minion = None
            else:
                hp = fight_rules.hit(hp, dmg, since_spawn < enemy["answers_to_kill"])
            next_knight = t + s["attack_every_s"]
        if hp <= 0:
            return t, correct
        if fight_rules.summon_due(enemy, hp, summons_done, minion is not None):
            minion = rng.choice(summons["minions"])
            minion_hp, summons_done, next_minion = minion["max_hp"], summons_done + 1, t + 0.5
        if t >= next_enemy:
            burst(enemy)
            next_enemy = t + enemy["attack_every_s"]
        if minion and t >= next_minion:
            burst(minion)
            next_minion = t + minion["attack_every_s"]
        bp = min(max_bp, bp + s["regen"] * dt)
        if t >= next_answer:
            if rng.random() < accuracy:
                correct += 1
                since_spawn += 1
                card = _pick(rng.sample(rules.BUFF_CARDS, 3), bp, max_bp)
                buffs.append(card["id"])
                s = rules.battle_stats(player, buffs)
                bp = min(max_bp, bp + max_bp * card["effect"].get("heal", 0))
                block += card["effect"].get("block", 0)
            else:
                bp -= round(max_bp * rules.WRONG_ANSWER_DAMAGE)
                hp = min(enemy["max_hp"], hp + round(enemy["max_hp"] * enemy["wrong_heal"]))
            next_answer = t + answer_every_s
        if bp <= 0:  # knight dies: buffs gone, enemy repairs, summons reset
            bp, buffs, block, hp = max_bp, [], 0, enemy["max_hp"]
            minion, summons_done = None, 0
            s = rules.battle_stats(player, buffs)
        t += dt
    return None, correct


def summary(enemy: dict, player: dict, accuracy: float, fights: int = 60) -> dict:
    results = [fight(enemy, player, accuracy, random.Random(seed)) for seed in range(fights)]
    wins = [r for r in results if r[0] is not None]
    return {
        "win_rate": len(wins) / fights,
        "seconds": sum(r[0] for r in wins) / len(wins) if wins else None,
        "correct": sum(r[1] for r in wins) / len(wins) if wins else None,
    }
