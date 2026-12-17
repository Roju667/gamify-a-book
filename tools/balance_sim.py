"""Simulate fights to tune gamify/rules.py: how many correct answers does a win take?

    python tools/balance_sim.py              # every enemy, with the player you'd have on arrival
    python tools/balance_sim.py ram_chip     # one enemy

Assumes one answer every ANSWER_EVERY_S seconds and a player who picks sensible cards
(defensive ones when low on BP). ARRIVAL estimates the knight's stats when you first reach each
enemy's chapter, after mastering the chapters before it (~100 answers each, ~80% right).
"""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gamify import rules  # noqa: E402

ANSWER_EVERY_S = 8
TIME_LIMIT_S = 900

# level-ups (+1 atk, +5 BP each) and gear bought with the gold earned by then
ARRIVAL = {
    "ram_chip":     {"atk": 1,  "max_bp": 20,  "armor": 0.00, "block_chance": 0.00},
    "cpu_core":     {"atk": 8,  "max_bp": 49,  "armor": 0.00, "block_chance": 0.00},
    "gpu_card":     {"atk": 12, "max_bp": 68,  "armor": 0.05, "block_chance": 0.08},
    "ram_chip_mk2": {"atk": 15, "max_bp": 86,  "armor": 0.10, "block_chance": 0.08},
    "ceo_synergy":  {"atk": 18, "max_bp": 104, "armor": 0.15, "block_chance": 0.16},
}


def pick(offers, bp, max_bp):
    order = (["regen", "armor", "heal", "shield", "sharpen", "haste", "crit"] if bp < 0.6 * max_bp
             else ["sharpen", "haste", "regen", "armor", "crit", "shield", "heal"])
    return min(offers, key=lambda c: order.index(c["id"]) if c["id"] in order else 99)


def fight(enemy_id, player, accuracy, rng):
    enemy = rules.ENEMIES[enemy_id]
    max_bp = player["max_bp"]
    t, dt = 0.0, 0.05
    hp, bp, buffs, block = enemy["max_hp"], max_bp, [], 0
    next_knight = next_enemy = 0.0
    next_answer, correct, since_spawn, first_death = ANSWER_EVERY_S, 0, 0, None
    while t < TIME_LIMIT_S:
        s = rules.battle_stats(player, buffs)
        if t >= next_knight:
            hp -= s["atk"] * (2 if rng.random() < s["crit"] else 1)
            if since_spawn < enemy["answers_to_kill"]:
                hp = max(hp, 1)  # locked until enough correct answers
            next_knight = t + s["attack_every_s"]
        if hp <= 0:
            return t, correct, first_death
        if t >= next_enemy:
            if block:
                block -= 1
            elif rng.random() >= s["block_chance"]:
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
            first_death = first_death or t
            bp, buffs, block, hp = max_bp, [], 0, enemy["max_hp"]
        t += dt
    return None, correct, first_death


def idle_survival(enemy_id, player, rng):
    """Seconds an unbuffed knight survives with no answers at all."""
    return fight(enemy_id, player, 0.0, rng)[2]


def report(enemy_id):
    player = ARRIVAL[enemy_id]
    surv = [idle_survival(enemy_id, player, random.Random(s)) for s in range(50)]
    surv = [x for x in surv if x]
    print(f"{enemy_id} (arrive with atk {player['atk']}, {player['max_bp']} BP): "
          f"idle knight survives {sum(surv) / len(surv):.0f}s" if surv else f"{enemy_id}: idle knight never dies")
    for accuracy in (0.5, 0.8, 1.0):
        results = [fight(enemy_id, player, accuracy, random.Random(seed)) for seed in range(150)]
        wins = [r for r in results if r[0] is not None]
        if not wins:
            print(f"  accuracy {accuracy:.0%}: never wins")
            continue
        avg_t = sum(r[0] for r in wins) / len(wins)
        avg_c = sum(r[1] for r in wins) / len(wins)
        print(f"  accuracy {accuracy:.0%}: wins {len(wins) / 1.5:.0f}%  in {avg_t:.0f}s  "
              f"after {avg_c:.1f} correct answers")


def main():
    ids = sys.argv[1:] or [e for e in ARRIVAL if e in rules.ENEMIES]
    for enemy_id in ids:
        report(enemy_id)


if __name__ == "__main__":
    main()
