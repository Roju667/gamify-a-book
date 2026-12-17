// Turn the palette-indexed pixel grids in sprites.json into Phaser textures. For every sprite we
// also make a white "_flash" copy for hit flashes; the knight gets a "bob" frame for idling.

function makeTexture(scene, key, rows, palette, colorOf = (ch) => palette[ch]) {
  const h = rows.length, w = Math.max(...rows.map((r) => r.length));
  const tex = scene.textures.createCanvas(key, w, h);
  const ctx = tex.context;
  rows.forEach((row, y) => [...row].forEach((ch, x) => {
    if (ch === ".") return;
    ctx.fillStyle = colorOf(ch);
    ctx.fillRect(x, y, 1, 1);
  }));
  tex.refresh();
}

function buildSprites(scene, data) {
  const { palette, sprites } = data;
  const bob = (rows) => [".".repeat(rows[0].length), ...rows.slice(0, 16), ...rows.slice(17)];
  const all = { ...sprites, knight_bob: bob(sprites.knight_idle) };
  for (const [name, rows] of Object.entries(all)) {
    makeTexture(scene, name, rows, palette);
    makeTexture(scene, `${name}_flash`, rows, palette, () => "#fcfcfc");
  }
}
