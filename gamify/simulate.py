"""Fast fight simulation, used to check enemy scaling (tests, tools/balance_sim.py).

Mirrors the browser's fight loop: the knight and enemy auto-attack, the player answers one
question every `answer_every_s` seconds with a given accuracy and picks sensible buff cards.
"""

import random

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
        if block:
            block -= 1
        elif rng.random() >= s["block_chance"]:
            ones = sum(rng.random() < attacker["one_chance"] for _ in range(attacker["bits_per_attack"]))
            bp -= ones * attacker["bit_damage"] * (1 - s["armor"])

    while t < time_limit_s:
        if t >= next_knight:
            dmg = s["atk"] * (2 if rng.random() < s["crit"] else 1)
            if minion:  # the minion shields the boss
                minion_hp -= dmg
                if minion_hp <= 0:
                    minion = None
            else:
                hp -= dmg
                if since_spawn < enemy["answers_to_kill"]:
                    hp = max(hp, 1)
            next_knight = t + s["attack_every_s"]
        if hp <= 0:
            return t, correct
        if summons and not minion and summons_done < len(summons["at"]) \
                and hp <= summons["at"][summons_done] * enemy["max_hp"]:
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
