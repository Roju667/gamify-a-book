// Turn the palette-indexed pixel grids in sprites.json into Phaser textures. For every sprite we
// also make a white "_flash" copy for hit flashes; the knight gets a "bob" frame for idling.
// Gear tiers recolour the knight: each slot owns some palette letters.

const GEAR_LETTERS = {
  helm: { W: "hi", h: "light", H: "dark" },
  armor: { m: "light", M: "dark" },
  sword: { s: "hi", S: "light" },
  shield: { o: "light", O: "dark" },
};
const KNIGHT_SPRITES = ["knight_idle", "knight_bob", "knight_windup", "knight_slash", "shield"];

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

function allSprites(data) {
  const bob = (rows) => [".".repeat(rows[0].length), ...rows.slice(0, 16), ...rows.slice(17)];
  return { ...data.sprites, knight_bob: bob(data.sprites.knight_idle) };
}

// An enemy is a model's frames, optionally recoloured, with extra rows (e.g. a heatsink) on top.
const ENEMY_FRAMES = ["idle", "step", "fire"];

function buildSprites(scene, data) {
  for (const [name, rows] of Object.entries(allSprites(data))) {
    paintTexture(scene, name, rows, (ch) => data.palette[ch]);
    paintTexture(scene, `${name}_flash`, rows, () => "#fcfcfc");
  }
  for (const [id, spec] of Object.entries(data.enemies)) {
    const palette = { ...data.palette, ...(spec.palette || {}) };
    for (const frame of ENEMY_FRAMES) {
      const body = data.sprites[`${spec.model}_${frame}`];
      const top = spec.top || [];
      const width = Math.max(...[...top, ...body].map((r) => r.length));
      const rows = [...top, ...body].map((r) => r.padEnd(width, "."));
      paintTexture(scene, `${id}_${frame}`, rows, (ch) => palette[ch]);
      paintTexture(scene, `${id}_${frame}_flash`, rows, () => "#fcfcfc");
    }
  }
}

// Repaint the knight and his shield in the colours of his gear tiers.
function paintGear(scene, data, gear, tiers) {
  const palette = { ...data.palette };
  for (const [slot, letters] of Object.entries(GEAR_LETTERS)) {
    const tier = tiers[gear[slot] || 0];
    for (const [letter, shade] of Object.entries(letters)) palette[letter] = tier[shade];
  }
  const sprites = allSprites(data);
  KNIGHT_SPRITES.forEach((name) => paintTexture(scene, name, sprites[name], (ch) => palette[ch]));
}
