"""Game balance in one place, so it is easy to tune."""

# Rewards for a correct answer, by question kind: harder kinds pay more.
REWARDS = {
    "tf": {"xp": 5, "gold": 2},
    "mc": {"xp": 10, "gold": 4},
    "typed": {"xp": 20, "gold": 8},
}

# A wrong answer smacks the knight for this fraction of max Brain Power.
WRONG_ANSWER_DAMAGE = 0.20

# Permanent gains per level.
LEVEL_UP_MAX_BP = 5
LEVEL_UP_ATK = 1

# Spaced repetition: after a correct answer the question rests this many turns, longer each
# time you get it right in a row. A wrong answer brings it back after WRONG_RETRY_TURNS.
REST_TURNS = [3, 6, 12, 24, 48]
WRONG_RETRY_TURNS = 2


def xp_to_next_level(level: int) -> int:
    return 50 * level


# Buff cards: after a correct answer you pick 1 of 3. They stack until the knight dies.
# The browser applies the effect; the server only decides which cards are offered.
BUFF_CARDS = [
    {"id": "sharpen", "name": "Whetstone", "text": "+2 attack", "effect": {"atk": 2}},
    {"id": "heal", "name": "Herbal Tonic", "text": "Restore 30% Brain Power", "effect": {"heal": 0.30}},
    {"id": "shield", "name": "Oak Shield", "text": "Block the next 3 hits", "effect": {"block": 3}},
    {"id": "haste", "name": "Swift Boots", "text": "+25% attack speed", "effect": {"speed": 0.25}},
    {"id": "regen", "name": "Monk's Focus", "text": "Regenerate 1 BP per second", "effect": {"regen": 1}},
    {"id": "crit", "name": "Eagle Eye", "text": "+15% critical hit chance", "effect": {"crit": 0.15}},
    {"id": "armor", "name": "Chain Mail", "text": "Take 20% less damage", "effect": {"armor": 0.20}},
]
