// Turn the palette-indexed pixel grids in sprites.json into Phaser textures. For every sprite we
// also make a white "_flash" copy for hit flashes; the knight gets a "bob" frame for idling.
// The hero (drawn by tools/draw_hero.py) has his own palette. Each gear slot owns a 5-tone ramp
// of letters (outline, deep, dark, light, hi) that is recoloured by the slot's tier.

function paintTexture(scene, key, rows, colorOf) {
  const h = rows.length, w = Math.max(...rows.map((r) => r.length));
  const tex = scene.textures.exists(key) ? scene.textures.get(key) : scene.textures.createCanvas(key, w, h);
  const ctx = tex.context;
  ctx.clearRect(0, 0, w, h);
  rows.forEach((row, y) => [...row].forEach((ch, x) => {
    if (ch === ".") return;
    ctx.fillStyle = colorOf(ch);
    ctx.fillRect(x, y, 1, 1);
  }));
  tex.refresh();
}

function heroSprites(hero) {
  const idle = hero.sprites.knight_idle, at = hero.bob_row;
  const bob = [".".repeat(idle[0].length), ...idle.slice(0, at), ...idle.slice(at + 1)];
  return { ...hero.sprites, knight_bob: bob };
}

// Enemies are generated per chapter: a model (chip, cpu, gpu, ceo) in a variant style (Mk II
// recolour + heatsink, ...). Their textures are built the first time an enemy appears.
const ENEMY_FRAMES = ["idle", "step", "fire"];

function buildSprites(scene, data) {
  const paintAll = (sprites, palette) => {
    for (const [name, rows] of Object.entries(sprites)) {
      paintTexture(scene, name, rows, (ch) => palette[ch]);
      paintTexture(scene, `${name}_flash`, rows, () => "#fcfcfc");
    }
  };
  paintAll(data.sprites, data.palette);
  paintAll(heroSprites(data.hero), data.hero.palette);
}

function enemyStyle(data, enemy) {
  const list = enemy.boss ? data.boss_variants : data.variants;
  return list[enemy.variant % list.length];
}

function ensureEnemyTextures(scene, data, enemy) {
  if (scene.textures.exists(`${enemy.id}_idle`)) return;
  const style = enemyStyle(data, enemy);
  const palette = { ...data.palette, ...(style.palette || {}) };
  for (const frame of ENEMY_FRAMES) {
    const body = data.sprites[`${enemy.model}_${frame}`];
    const bodyW = Math.max(...body.map((r) => r.length));
    const top = style.top || [];
    const topW = top.length ? top[0].length : 0;
    const pad = ".".repeat(Math.max(0, Math.floor((bodyW - topW) / 2)));
    const width = Math.max(bodyW, topW);
    const rows = [...top.map((r) => pad + r), ...body].map((r) => r.padEnd(width, "."));
    paintTexture(scene, `${enemy.id}_${frame}`, rows, (ch) => palette[ch]);
    paintTexture(scene, `${enemy.id}_${frame}_flash`, rows, () => "#fcfcfc");
  }
}

function mix(a, b, t) {
  const ch = (c, i) => parseInt(c.slice(i, i + 2), 16);
  return "#" + [1, 3, 5].map((i) => Math.round(ch(a, i) + (ch(b, i) - ch(a, i)) * t).toString(16).padStart(2, "0")).join("");
}

// outline, deep, dark, light, hi; tools/draw_hero.py tier_ramp() makes the same for Bronze.
function tierRamp(tier) {
  return [mix(tier.dark, "#000000", 0.62), mix(tier.dark, "#000000", 0.3), tier.dark, tier.light, tier.hi];
}

// Repaint the knight and his shield in the colours of his gear tiers.
function paintGear(scene, data, gear, tiers) {
  const palette = { ...data.hero.palette };
  for (const [slot, letters] of Object.entries(data.hero.gear_ramps)) {
    const ramp = tierRamp(tiers[gear[slot] || 0]);
    [...letters].forEach((letter, i) => (palette[letter] = ramp[i]));
  }
  for (const [name, rows] of Object.entries(heroSprites(data.hero))) paintTexture(scene, name, rows, (ch) => palette[ch]);
}
