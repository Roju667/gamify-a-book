"""Game balance in one place, so it is easy to tune."""

# Rewards for a correct answer, by question kind: harder kinds pay more.
REWARDS = {
    "tf": {"xp": 5, "gold": 2},
    "mc": {"xp": 10, "gold": 4},
    "typed": {"xp": 20, "gold": 8},
}

# A wrong answer smacks the knight for this fraction of max Brain Power.
WRONG_ANSWER_DAMAGE = 0.20

# The knight at level 1 with Bronze gear, and his permanent gains per level.
START_MAX_BP = 20
START_ATK = 1
LEVEL_UP_MAX_BP = 5
LEVEL_UP_ATK = 1

# Spaced repetition: after a correct answer the question rests this many turns, longer each
# time you get it right in a row. A wrong answer brings it back after WRONG_RETRY_TURNS.
REST_TURNS = [3, 6, 12, 24, 48]
WRONG_RETRY_TURNS = 2


def xp_to_next_level(level: int) -> int:
    return 50 * level


# Buff cards: after a correct answer you pick 1 of 3. They stack until the knight dies.
# Effects are percentages so a card is worth as much in chapter 8 as in chapter 4.
# heal and block apply once when picked (battle.pick_buff); the rest feed battle_stats.
BUFF_CARDS = [
    {"id": "sharpen", "name": "Whetstone", "text": "+50% attack", "effect": {"atk_pct": 0.5}},
    {"id": "heal", "name": "Herbal Tonic", "text": "Restore 30% Brain Power", "effect": {"heal": 0.30}},
    {"id": "shield", "name": "Oak Shield", "text": "Block the next 3 bit bursts", "effect": {"block": 3}},
    {"id": "haste", "name": "Swift Boots", "text": "+25% attack speed", "effect": {"speed": 0.25}},
    {"id": "regen", "name": "Monk's Focus", "text": "Regenerate 5% Brain Power per second",
     "effect": {"regen_pct": 0.05}},
    {"id": "crit", "name": "Eagle Eye", "text": "+15% critical hit chance", "effect": {"crit": 0.15}},
    {"id": "armor", "name": "Chain Mail", "text": "Take 20% less damage", "effect": {"armor": 0.20}},
]


# Enemies, one per fight. An enemy repairs to full HP when the knight dies, so each life must be
# won with that life's buffs; otherwise an idle knight wins by attrition without any answers.
# Enemies are generated per chapter by gamify/scaling.py from the book's shape; see the "enemies"
# book setting below. They attack in bursts of bits: each bit is a 0 (no damage) or a 1
# (bit_damage). An enemy cannot die until you have answered `answers_to_kill` questions correctly
# since it spawned (its HP stops at 1). A wrong answer repairs it by `wrong_heal` of its max HP.
ENEMY_MODELS = {"chip": "Rogue RAM Chip", "cpu": "Overclocked CPU", "gpu": "Rogue GPU"}
BOSS_NAMES = ["CEO Chad Synergy", "CTO Brock Pivot", "CFO Tiffany Runway", "Chief Hype Officer Blaze Moonshot"]

# Knight base timing, before Swift Boots, and what a critical hit multiplies.
KNIGHT_ATTACK_EVERY_S = 1.5
CRIT_MULTIPLIER = 2


def battle_stats(player: dict, buffs: list[str]) -> dict:
    """Permanent stats plus every stacked buff card, as the fight should use them."""
    stats = {"atk_pct": 0.0, "regen_pct": 0.0, "speed": 0.0, "crit": 0.0,
             "armor": player.get("armor", 0.0), "block_chance": player.get("block_chance", 0.0)}
    cards = {c["id"]: c["effect"] for c in BUFF_CARDS}
    for buff in buffs:
        for stat, value in cards[buff].items():
            if stat in stats:
                stats[stat] += value
    stats["armor"] = min(stats["armor"], 0.8)  # never fully immune
    stats["atk"] = round(player["atk"] * (1 + stats.pop("atk_pct")), 2)
    stats["regen"] = round(player["max_bp"] * stats.pop("regen_pct"), 2)  # BP per second
    stats["max_bp"] = player["max_bp"]
    stats["attack_every_s"] = round(KNIGHT_ATTACK_EVERY_S / (1 + stats["speed"]), 3)
    stats["crit_multiplier"] = CRIT_MULTIPLIER
    return stats


# Gear: four slots, each upgraded through the tiers below; everyone starts at Bronze (tier 0).
# Upgrades are permanent. Each tier's colours recolour that slot's pixels on the knight.
GEAR_TIERS = [
    {"name": "Bronze", "light": "#e4a050", "dark": "#a85c1c", "hi": "#fcd8a8"},
    {"name": "Iron", "light": "#a8a8a8", "dark": "#5c5c5c", "hi": "#e0e0e0"},
    {"name": "Steel", "light": "#a8c8f0", "dark": "#5878a8", "hi": "#fcfcfc"},
    {"name": "Mithril", "light": "#98f8e0", "dark": "#00a8a0", "hi": "#fcfcfc"},
    {"name": "Gold", "light": "#f8d838", "dark": "#c88400", "hi": "#fcfcb8"},
]
GEAR_SLOTS = {
    "sword": {"name": "Sword", "per_tier": 1, "text": "+{} attack"},
    "helm": {"name": "Helm", "per_tier": 4, "text": "+{} max Brain Power"},
    "armor": {"name": "Armor", "per_tier": 0.05, "text": "{:.0%} less damage"},
    "shield": {"name": "Shield", "per_tier": 0.08, "text": "{:.0%} chance to block a burst"},
}


def gear_cost(next_tier: int) -> int:
    """Gold to buy `next_tier` (1 = Iron): 100, 200, 400, 800."""
    return 100 * 2 ** (next_tier - 1)


def gear_bonus(slot: str, tier: int) -> float:
    return GEAR_SLOTS[slot]["per_tier"] * tier


# Defaults for every book; a book's book.json "settings" overrides any of them.
DEFAULT_BOOK_SETTINGS = {
    # Guideline for authors and importers: how many questions a chapter file should have.
    # The game works with any count; mastery and enemies scale to the real number.
    "questions_per_chapter": 20,
    # Mastering a chapter of n questions unlocks the next: at least answers_per_question * n
    # answers, `accuracy` over the last window_per_question * n, and every question right once.
    "mastery": {"answers_per_question": 5, "window_per_question": 2, "accuracy": 0.80},
    # How enemies are generated. Their strength follows the knight you are expected to have on
    # reaching each chapter (levels and gear earned by mastering the chapters before it).
    "enemies": {
        "models": ["chip", "cpu", "gpu"],  # rotated; each full rotation comes back as Mk II, Mk III...
        # Rename the enemies to fit the book (the art stays): {"chip": "Rogue Neuron"} for any of
        # ENEMY_MODELS, and boss names, rotated. Empty: the names above.
        "names": {},
        "boss_names": [],
        "boss_every": 5,                   # every 5th chapter is a boss, unless chapters set "boss"
        "difficulty": 1.0,                 # multiplies enemy HP
        "seconds_to_ko": 15,               # an unbuffed knight with no answers survives about this long
        "hp_factor": 65,                   # enemy HP = knight's damage per second x this
        "boss_hp_multiplier": 1.2,
        # Bosses summon a minion (one of the book's two latest regular enemies) when their HP
        # first drops to each fraction below. While it lives, the boss can't be hurt.
        "boss_summon_at": [0.66, 0.33],
        "minion_hp_fraction": 0.12,        # of the boss's max HP
        "answers_to_kill": [3, 6],         # the lock grows from the first value to the second
        "gold": 10,                        # gold dropped in the first chapter...
        "gold_growth": 1.5,                # ...multiplied by this each chapter
        "wrong_heal": 0.20,
    },
}


def book_settings(overrides: dict | None) -> dict:
    """DEFAULT_BOOK_SETTINGS with a book's overrides merged in (one level deep for dicts)."""
    merged = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_BOOK_SETTINGS.items()}
    for key, value in (overrides or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].update(value)
        else:
            merged[key] = value
    return merged
