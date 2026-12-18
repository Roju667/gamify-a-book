"""The fight in progress, persisted in SQLite.

The browser animates the fight in real time and saves snapshots (BP, enemy HP, shield hits left).
Everything else changes here and is stored at once: answers, buff picks, deaths and wins.
"""

import json
import random
import sqlite3

from gamify import content, game, progress, rules, scaling


class BattleError(ValueError):
    pass


def _row(conn: sqlite3.Connection) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM battle WHERE id = 1").fetchone()


def _first_chapter(conn: sqlite3.Connection) -> sqlite3.Row:
    row = conn.execute(f"SELECT c.id, c.enemy FROM chapter c {progress.ORDER} LIMIT 1").fetchone()
    if row is None:
        raise BattleError("no chapters loaded")
    return row


def _enemy(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    return game.enemy(conn, row["enemy"])


def _enter_book(conn: sqlite3.Connection, chapter_id: int) -> bool:
    """The first fight in a book plans its enemies for the knight you bring. The knight is shared
    by every book, so a second book must not be planned for a beginner. Later level-ups don't
    re-plan it: the book already expects them. Returns whether the enemies changed."""
    row = conn.execute(
        "SELECT b.id, b.start FROM chapter c JOIN book b ON b.id = c.book_id WHERE c.id = ?", (chapter_id,)).fetchone()
    if row is None or row["start"] is not None:
        return False
    with conn:
        conn.execute("UPDATE book SET start = ? WHERE id = ?",
                     (json.dumps(scaling.start_from(game.player(conn))), row["id"]))
        content.plan_enemies(conn, row["id"])
    return True


def _ensure(conn: sqlite3.Connection, rng: random.Random) -> sqlite3.Row:
    if _row(conn) is None:
        _enter_book(conn, _first_chapter(conn)["id"])
        chapter = _first_chapter(conn)
        player = game.player(conn)
        with conn:
            conn.execute(
                "INSERT INTO battle (id, chapter_id, enemy, enemy_hp, knight_bp) VALUES (1, ?, ?, ?, ?)",
                (chapter["id"], chapter["enemy"], game.enemy(conn, chapter["enemy"])["max_hp"], player["max_bp"]),
            )
    row = _row(conn)
    if _enter_book(conn, row["chapter_id"]):  # a fight saved before its book was entered: fresh enemy
        enemy_id = conn.execute("SELECT enemy FROM chapter WHERE id = ?", (row["chapter_id"],)).fetchone()[0]
        with conn:
            _update(conn, enemy=enemy_id, enemy_hp=game.enemy(conn, enemy_id)["max_hp"])
        row = _row(conn)
    chapter_enemy = conn.execute("SELECT enemy FROM chapter WHERE id = ?", (row["chapter_id"],)).fetchone()
    if chapter_enemy and chapter_enemy[0] != row["enemy"]:
        # The book's enemies were regenerated (or this save predates generated enemies): fight the
        # chapter's current enemy, fresh.
        with conn:
            _update(conn, enemy=chapter_enemy[0], enemy_hp=game.enemy(conn, chapter_enemy[0])["max_hp"])
        row = _row(conn)
    if row["question_id"] is None:
        q = game.next_question(conn, row["chapter_id"], rng)
        with conn:
            conn.execute("UPDATE battle SET question_id = ? WHERE id = 1", (q["id"] if q else None,))
        row = _row(conn)
    return row


def _update(conn: sqlite3.Connection, **fields) -> None:
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE battle SET {cols}, updated_at = datetime('now') WHERE id = 1", list(fields.values()))


def state(conn: sqlite3.Connection, rng: random.Random = random) -> dict:
    row = _ensure(conn, rng)
    player = game.player(conn)
    buffs = json.loads(row["buffs"])
    cards = {c["id"]: c for c in rules.BUFF_CARDS}
    q = conn.execute("SELECT * FROM question WHERE id = ?", (row["question_id"],)).fetchone()
    enemy = _enemy(conn, row)
    return {
        "chapter_id": row["chapter_id"],
        "chapters": progress.chapters(conn),
        "enemy": {
            **{k: v for k, v in enemy.items() if k != "arrival"},
            "hp": row["enemy_hp"],
            "locks_left": max(0, enemy["answers_to_kill"] - row["enemy_correct"]),
            "summons_done": row["summons_done"],
        },
        "minion": {**json.loads(row["minion"]), "hp": row["minion_hp"]} if row["minion"] else None,
        "knight": {"bp": row["knight_bp"], "block_left": row["block_left"], "buffs": buffs,
                   "stats": rules.battle_stats(player, buffs)},
        "buff_offers": [cards[c] for c in json.loads(row["buff_offers"])],
        "buff_catalog": rules.BUFF_CARDS,
        "question": game.public_question(conn, q) if q else None,
        "last_result": json.loads(row["last_result"]) if row["last_result"] else None,
        "deaths": row["deaths"],
        "wins": row["wins"],
        "player": player,
        "shop": game.shop(conn),
        "gear_tiers": rules.GEAR_TIERS,
    }


def snapshot(conn: sqlite3.Connection, knight_bp: int, enemy_hp: int, block_left: int,
             minion_hp: int | None = None) -> None:
    """Save the browser's view of the fight. Values are clamped to legal ranges. Sent every few
    seconds, so it returns nothing: building the full state each time is the costly part."""
    row = _ensure(conn, random)
    if row["minion"] and minion_hp is not None:
        with conn:
            _update(conn, minion_hp=max(1, min(minion_hp, json.loads(row["minion"])["max_hp"])))
    max_bp = game.player(conn)["max_bp"]
    max_hp = _enemy(conn, row)["max_hp"]
    with conn:
        _update(
            conn,
            knight_bp=max(1, min(knight_bp, max_bp)),  # 0 BP is a death, reported separately
            enemy_hp=max(1, min(enemy_hp, max_hp)),    # 0 HP is a win, reported separately
            block_left=max(0, min(block_left, row["block_left"])),  # shields only get used up
        )


def _die(conn: sqlite3.Connection) -> None:
    """The knight gets back up at full BP, without his buffs, and the enemy repairs to full.
    The question stays."""
    row = _row(conn)
    _update(
        conn,
        enemy_hp=_enemy(conn, row)["max_hp"],
        knight_bp=game.player(conn)["max_bp"],
        buffs="[]",
        block_left=0,
        minion=None,
        minion_hp=0,
        summons_done=0,
        deaths=row["deaths"] + 1,
    )


def death(conn: sqlite3.Connection) -> dict:
    _ensure(conn, random)
    with conn:
        _die(conn)
    return state(conn)


def win(conn: sqlite3.Connection) -> dict:
    """The enemy falls, drops its gold, and a fresh one spawns: an endless line to farm."""
    row = _ensure(conn, random)
    enemy = _enemy(conn, row)
    if row["enemy_correct"] < enemy["answers_to_kill"]:
        raise BattleError("the enemy is still locked: answer more questions")
    if row["minion"]:
        raise BattleError("the boss is shielded by its minion")
    with conn:
        conn.execute("UPDATE player SET gold = gold + ? WHERE id = 1", (enemy["gold"],))
        _update(conn, enemy_hp=enemy["max_hp"], enemy_correct=0, summons_done=0, wins=row["wins"] + 1)
    return state(conn)


def answer(conn: sqlite3.Connection, given: str, rng: random.Random = random) -> dict:
    row = _ensure(conn, rng)
    if row["question_id"] is None:
        raise BattleError("no question to answer")
    if json.loads(row["buff_offers"]):
        raise BattleError("pick a buff card first")
    result = game.answer(conn, row["question_id"], given, rng)
    max_bp = result["player"]["max_bp"]
    next_q = game.next_question(conn, row["chapter_id"], rng)
    with conn:
        _update(
            conn,
            question_id=next_q["id"] if next_q else None,
            buff_offers=json.dumps([c["id"] for c in result["buff_offers"]]),
            last_result=json.dumps({k: result[k] for k in
                                    ("correct", "answer", "explanation", "source_ref", "reward", "levels_gained")}),
        )
        enemy = _enemy(conn, row)
        if result["correct"]:
            _update(conn, enemy_correct=row["enemy_correct"] + 1)
            if result["levels_gained"]:  # level-up raises max BP; top the knight up by the gain
                _update(conn, knight_bp=min(max_bp, row["knight_bp"] + result["levels_gained"] * rules.LEVEL_UP_MAX_BP))
        else:
            _update(conn, enemy_hp=min(enemy["max_hp"], row["enemy_hp"] + round(enemy["max_hp"] * enemy["wrong_heal"])))
            bp = row["knight_bp"] - round(max_bp * result["damage_fraction"])
            if bp <= 0:
                _die(conn)
            else:
                _update(conn, knight_bp=bp)
    return state(conn, rng)


def pick_buff(conn: sqlite3.Connection, card_id: str) -> dict:
    row = _ensure(conn, random)
    if card_id not in json.loads(row["buff_offers"]):
        raise BattleError("that card is not on offer")
    effect = next(c["effect"] for c in rules.BUFF_CARDS if c["id"] == card_id)
    max_bp = game.player(conn)["max_bp"]
    with conn:
        _update(
            conn,
            buffs=json.dumps(json.loads(row["buffs"]) + [card_id]),
            buff_offers="[]",
            knight_bp=min(max_bp, row["knight_bp"] + round(max_bp * effect.get("heal", 0))),
            block_left=row["block_left"] + effect.get("block", 0),
        )
    return state(conn)


def buy(conn: sqlite3.Connection, slot: str) -> dict:
    """Upgrade one gear slot by a tier. A better helm also raises current BP by its gain."""
    row = _ensure(conn, random)
    if slot not in rules.GEAR_SLOTS:
        raise BattleError("no such gear slot")
    tier = game.gear(conn)[slot]
    if tier + 1 >= len(rules.GEAR_TIERS):
        raise BattleError("already the best tier")
    cost = rules.gear_cost(tier + 1)
    if game.player(conn)["gold"] < cost:
        raise BattleError("not enough gold")
    with conn:
        conn.execute("UPDATE player SET gold = gold - ? WHERE id = 1", (cost,))
        conn.execute("UPDATE gear SET tier = tier + 1 WHERE slot = ?", (slot,))
        if slot == "helm":
            _update(conn, knight_bp=row["knight_bp"] + int(rules.GEAR_SLOTS["helm"]["per_tier"]))
    return state(conn)


def switch_chapter(conn: sqlite3.Connection, chapter_id: int, rng: random.Random = random) -> dict:
    """Fight in another unlocked chapter: its enemy spawns fresh and its questions start.
    The knight keeps his BP and buffs."""
    row = _ensure(conn, rng)
    if not progress.is_unlocked(conn, chapter_id):
        raise BattleError("that chapter is locked: master the one before it")
    if chapter_id == row["chapter_id"]:
        return state(conn, rng)
    _enter_book(conn, chapter_id)
    enemy = conn.execute("SELECT enemy FROM chapter WHERE id = ?", (chapter_id,)).fetchone()["enemy"]
    q = game.next_question(conn, chapter_id, rng)
    with conn:
        _update(
            conn,
            chapter_id=chapter_id,
            enemy=enemy,
            enemy_hp=game.enemy(conn, enemy)["max_hp"],
            enemy_correct=0,
            minion=None,
            minion_hp=0,
            summons_done=0,
            question_id=q["id"] if q else None,
            buff_offers="[]",
            last_result=None,
        )
    return state(conn, rng)


def summon(conn: sqlite3.Connection, rng: random.Random = random) -> dict:
    """The boss calls a minion, once per threshold in its "summons" as its HP drops."""
    row = _ensure(conn, rng)
    enemy = _enemy(conn, row)
    plan = enemy.get("summons")
    if not plan:
        raise BattleError("this enemy does not summon")
    if row["minion"]:
        raise BattleError("a minion is already fighting")
    done = row["summons_done"]
    if done >= len(plan["at"]):
        raise BattleError("no summons left")
    if row["enemy_hp"] > plan["at"][done] * enemy["max_hp"]:
        raise BattleError("the boss is not hurt enough to summon")
    minion = rng.choice(plan["minions"])
    with conn:
        _update(conn, minion=json.dumps(minion), minion_hp=minion["max_hp"], summons_done=done + 1)
    return state(conn, rng)


def minion_down(conn: sqlite3.Connection) -> dict:
    row = _ensure(conn, random)
    if not row["minion"]:
        raise BattleError("no minion to defeat")
    gold = json.loads(row["minion"])["gold"]
    with conn:
        conn.execute("UPDATE player SET gold = gold + ? WHERE id = 1", (gold,))
        _update(conn, minion=None, minion_hp=0)
    return state(conn)
