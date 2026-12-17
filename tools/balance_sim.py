"""Simulate fights to tune gamify/rules.py: how many correct answers does a win take?

    python tools/balance_sim.py [enemy_id]

Assumes one answer every ANSWER_EVERY_S seconds and a player who picks sensible cards
(defensive ones when low on BP).
"""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamify import rules  # noqa: E402

ANSWER_EVERY_S = 8
TIME_LIMIT_S = 900


def pick(offers, bp, max_bp):
    order = (["regen", "armor", "heal", "shield", "sharpen", "haste", "crit"] if bp < 0.6 * max_bp
             else ["sharpen", "haste", "regen", "armor", "crit", "shield", "heal"])
    return min(offers, key=lambda c: order.index(c["id"]) if c["id"] in order else 99)


def fight(enemy_id, accuracy, rng):
    enemy = rules.ENEMIES[enemy_id]
    player = {"atk": 1, "max_bp": 20}
    max_bp = player["max_bp"]
    t, dt = 0.0, 0.05
    hp, bp, buffs, block = enemy["max_hp"], max_bp, [], 0
    next_knight = next_enemy = 0.0
    next_answer, correct, since_spawn = ANSWER_EVERY_S, 0, 0
    while t < TIME_LIMIT_S:
        s = rules.battle_stats(player, buffs)
        if t >= next_knight:
            hp -= s["atk"] * (2 if rng.random() < s["crit"] else 1)
            if since_spawn < enemy["answers_to_kill"]:
                hp = max(hp, 1)  # locked until enough correct answers
            next_knight = t + s["attack_every_s"]
        if hp <= 0:
            return t, correct
        if t >= next_enemy:
            if block:
                block -= 1
            else:
                ones = sum(rng.random() < enemy["one_chance"] for _ in range(enemy["bits_per_attack"]))
                bp -= ones * enemy["bit_damage"] * (1 - s["armor"])
            next_enemy = t + enemy["attack_every_s"]
        bp = min(max_bp, bp + s["regen"] * dt)
        if t >= next_answer:
            if rng.random() < accuracy:
                correct += 1
                since_spawn += 1
                card = pick(rng.sample(rules.BUFF_CARDS, 3), bp, max_bp)
                buffs.append(card["id"])
                bp = min(max_bp, bp + max_bp * card["effect"].get("heal", 0))
                block += card["effect"].get("block", 0)
            else:
                bp -= round(max_bp * rules.WRONG_ANSWER_DAMAGE)
                hp = min(enemy["max_hp"], hp + round(enemy["max_hp"] * enemy["wrong_heal"]))
            next_answer = t + ANSWER_EVERY_S
        if bp <= 0:  # knight dies: buffs gone, enemy repairs
            bp, buffs, block, hp = max_bp, [], 0, enemy["max_hp"]
        t += dt
    return None, correct


def main():
    enemy_id = sys.argv[1] if len(sys.argv) > 1 else "ram_chip"
    print(f"{enemy_id}: one answer every {ANSWER_EVERY_S}s, 200 fights per row")
    for accuracy in (0.0, 0.5, 0.8, 1.0):
        results = [fight(enemy_id, accuracy, random.Random(seed)) for seed in range(200)]
        wins = [r for r in results if r[0] is not None]
        if not wins:
            print(f"  accuracy {accuracy:.0%}: never wins")
            continue
        avg_t = sum(r[0] for r in wins) / len(wins)
        avg_c = sum(r[1] for r in wins) / len(wins)
        print(f"  accuracy {accuracy:.0%}: wins {len(wins) / 2:.0f}%  in {avg_t:.0f}s  after {avg_c:.1f} correct answers")


if __name__ == "__main__":
    main()
