// The fight's rules, without any drawing: the arena calls these, and gamify/fight.py is their
// line-by-line twin for the balance simulator. tests/test_fight_parity.py runs both on the same
// dice, so change them together. `rand` returns a number in [0, 1).

const fight = (() => {
  const round1 = (x) => Math.floor(x * 10 + 0.5) / 10;

  // The knight's swing: damage, and whether it was a critical hit.
  function swing(stats, rand) {
    const crit = rand() < stats.crit;
    return { dmg: round1(stats.atk * (crit ? stats.crit_multiplier : 1)), crit };
  }

  // Enemy HP after a hit. While `hold` (locked, or a boss waiting for its backup) it stops at 1.
  function hit(hp, dmg, hold) {
    return hold && hp - dmg < 1 ? 1 : hp - dmg;
  }

  // A burst of bits at the knight. Oak Shield charges block first, then the gear shield may block
  // the whole burst; otherwise each bit is a 1 with one_chance, and each 1 does damagePerOne.
  function burst(attacker, stats, blockLeft, rand) {
    if (blockLeft > 0) return { blocked: true, blockLeft: blockLeft - 1, ones: null, damagePerOne: 0 };
    if (rand() < stats.block_chance) return { blocked: true, blockLeft, ones: null, damagePerOne: 0 };
    const ones = [];
    for (let i = 0; i < attacker.bits_per_attack; i++) ones.push(rand() < attacker.one_chance);
    return { blocked: false, blockLeft, ones, damagePerOne: attacker.bit_damage * (1 - stats.armor) };
  }

  // Whether a boss calls its next minion: once per threshold in its "summons" plan as HP drops.
  function summonDue(enemy, hp, summonsDone, hasMinion) {
    const plan = enemy.summons;
    return !!plan && !hasMinion && summonsDone < plan.at.length && hp <= plan.at[summonsDone] * enemy.max_hp;
  }

  return { swing, hit, burst, summonDue };
})();

if (typeof module !== "undefined") module.exports = fight;
