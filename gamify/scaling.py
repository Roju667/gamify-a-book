"""Generate each chapter's enemy so the game stays balanced for any book.

The idea: predict the knight a player will have on reaching each chapter (they mastered every
chapter before it at the mastery accuracy, levelled up, and spent their gold on gear), then
build the enemy against that knight. The prediction starts from the knight the player brings
into the book: a fresh one by default, the real one once they first fight there (the knight is
shared by every book, so a second book must not be planned for a beginner). More questions per chapter -> more answers to master it ->
a stronger knight -> stronger enemies. tools/balance_sim.py checks the result by simulation.
"""

from gamify import rules

ROMAN = ["", " Mk II", " Mk III", " Mk IV", " Mk V", " Mk VI", " Mk VII", " Mk VIII"]

# Roughly one kill per this many correct answers while mastering a chapter (checked with
# tools/balance_sim.py); it estimates the gold enemies drop.
CORRECT_PER_KILL = 9


# The knight a new save starts with: what a book is planned for until the player brings theirs.
FRESH_START = {"level": 1, "xp": 0, "gold": 0, "gear": {slot: 0 for slot in rules.GEAR_SLOTS}}


def start_from(player: dict) -> dict:
    """The planning start for a real knight (game.player)."""
    return {"level": player["level"], "xp": player["xp"], "gold": player["gold"], "gear": dict(player["gear"])}


def level_up(level: int, xp: float) -> tuple[int, float]:
    """Apply level-ups to XP earned into `level`. Returns the new level and the XP into it."""
    while xp >= rules.xp_to_next_level(level):
        xp -= rules.xp_to_next_level(level)
        level += 1
    return level, xp


def buy_gear(gold: float, tiers: dict[str, int]) -> tuple[float, dict[str, int]]:
    """Spend gold the way a player would: always the cheapest next upgrade. Returns the gold left
    and the new tiers."""
    tiers = dict(tiers)
    while True:
        options = [(rules.gear_cost(t + 1), slot) for slot, t in tiers.items() if t + 1 < len(rules.GEAR_TIERS)]
        if not options:
            return gold, tiers
        cost, slot = min(options, key=lambda o: (o[0], list(rules.GEAR_SLOTS).index(o[1])))
        if cost > gold:
            return gold, tiers
        gold -= cost
        tiers[slot] += 1


def knight(level: int, gear: dict[str, int]) -> dict:
    return {
        "level": level,
        "atk": rules.START_ATK + (level - 1) * rules.LEVEL_UP_ATK + int(rules.gear_bonus("sword", gear["sword"])),
        "max_bp": rules.START_MAX_BP + (level - 1) * rules.LEVEL_UP_MAX_BP + int(rules.gear_bonus("helm", gear["helm"])),
        "armor": rules.gear_bonus("armor", gear["armor"]),
        "block_chance": rules.gear_bonus("shield", gear["shield"]),
        "gear": gear,
    }


def boss_flags(chapters: list[dict], every: int) -> list[bool]:
    if any("boss" in ch for ch in chapters):
        return [bool(ch.get("boss")) for ch in chapters]
    return [every > 0 and (i + 1) % every == 0 for i in range(len(chapters))]


def plan(book_id: str, chapters: list[dict], settings: dict, start: dict | None = None) -> list[dict]:
    """One enemy spec per chapter, in order. chapters: dicts with "number", "questions" (each
    with a "kind"), and optional "boss" and "enemy" (overrides merged into the spec). start: the
    knight entering the book (level, xp, gold, gear), FRESH_START if None."""
    return _plan(book_id, chapters, settings, start)[0]


def finish(book_id: str, chapters: list[dict], settings: dict, start: dict | None = None) -> dict:
    """The knight predicted after mastering the whole book, as a start for the next one."""
    return _plan(book_id, chapters, settings, start)[1]


def _plan(book_id: str, chapters: list[dict], settings: dict, start: dict | None) -> tuple[list[dict], dict]:
    es, mastery = settings["enemies"], settings["mastery"]
    acc = mastery["accuracy"]
    bosses = boss_flags(chapters, es["boss_every"])
    lock_lo, lock_hi = es["answers_to_kill"]
    start = start or FRESH_START
    level, xp, gold, gear = start["level"], float(start["xp"]), float(start["gold"]), start["gear"]
    specs, regular_index, boss_index = [], 0, 0
    for i, ch in enumerate(chapters):
        level, xp = level_up(level, xp)
        gold, gear = buy_gear(gold, gear)
        player = knight(level, gear)
        boss = bosses[i]
        spec = _enemy(i, len(chapters), player, boss, es, lock_lo, lock_hi)
        if boss:
            names = es["boss_names"] or rules.BOSS_NAMES
            spec.update(model="ceo", variant=boss_index, name=names[boss_index % len(names)], glyphs=["?", "$"])
            boss_index += 1
        else:
            models = es["models"]
            model = models[regular_index % len(models)]
            mark = regular_index // len(models)
            name = es["names"].get(model, rules.ENEMY_MODELS[model])
            spec.update(model=model, variant=mark,
                        name=name + (ROMAN[mark] if mark < len(ROMAN) else f" Mk {mark + 1}"))
            regular_index += 1
        spec.update(id=f"{book_id}-{ch['number']}", boss=boss, arrival=player)
        if boss:
            spec["summons"] = _summons(spec, [s for s in specs if not s["boss"]], es)
        spec.update(ch.get("enemy") or {})
        specs.append(spec)

        # The player masters this chapter before reaching the next one.
        answers = mastery["answers_per_question"] * len(ch["questions"])
        correct = acc * answers
        per_q = [rules.REWARDS[q["kind"]] for q in ch["questions"]]
        xp += correct * sum(r["xp"] for r in per_q) / len(per_q)
        gold += correct * sum(r["gold"] for r in per_q) / len(per_q)
        gold += correct / CORRECT_PER_KILL * spec["gold"]
    level, xp = level_up(level, xp)
    return specs, {"level": level, "xp": round(xp), "gold": round(gold), "gear": gear}


def _enemy(i, n, player, boss, es, lock_lo, lock_hi) -> dict:
    attack_every = 1.3 if boss else 1.5
    bits = 8 if boss else min(8, 4 + i // 2)
    # Enough damage that an unbuffed knight lasts about seconds_to_ko, through his armor and shield.
    shrug = (1 - player["armor"]) * (1 - player["block_chance"])
    per_burst = player["max_bp"] / es["seconds_to_ko"] / shrug * attack_every
    bit_damage = max(1, round(per_burst / (bits * 0.5)))
    knight_dps = player["atk"] / rules.KNIGHT_ATTACK_EVERY_S
    hp = knight_dps * es["hp_factor"] * es["difficulty"] * (es["boss_hp_multiplier"] if boss else 1)
    lock = round(lock_lo + (lock_hi - lock_lo) * (i / (n - 1) if n > 1 else 0)) + (1 if boss else 0)
    gold = round(es["gold"] * es["gold_growth"] ** i * (3 if boss else 1))
    return {
        "max_hp": max(10, round(hp / 5) * 5),
        "attack_every_s": attack_every,
        "bits_per_attack": bits,
        "one_chance": 0.5,
        "bit_damage": bit_damage,
        "gold": gold,
        "answers_to_kill": lock,
        "wrong_heal": es["wrong_heal"],
    }


def _summons(boss: dict, earlier_regulars: list[dict], es: dict) -> dict | None:
    """The boss calls in the two most recent regular enemies, sized for this fight."""
    if not earlier_regulars or not es["boss_summon_at"]:
        return None
    minions = []
    for src in earlier_regulars[-2:]:
        minions.append({
            "id": src["id"], "name": src["name"], "model": src["model"], "variant": src["variant"],
            "boss": False,
            "max_hp": max(5, round(boss["max_hp"] * es["minion_hp_fraction"])),
            "attack_every_s": 2.0,
            "bits_per_attack": 4,
            "one_chance": 0.5,
            "bit_damage": max(1, round(boss["bit_damage"] / 2)),
            "gold": src["gold"],
        })
    return {"at": es["boss_summon_at"], "minions": minions}
