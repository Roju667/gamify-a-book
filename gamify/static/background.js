// San Francisco at dusk, drawn pixel by pixel: the Golden Gate in the fog, the skyline, and the
// glass tower of GIGA AI, home of the AI Giga-Computer. Deterministic, so it looks the same each load.

function drawBackground(scene, W, H, groundY) {
  const tex = scene.textures.createCanvas("background", W, H);
  const ctx = tex.context;
  const rect = (x, y, w, h, c) => { ctx.fillStyle = c; ctx.fillRect(x, y, w, h); };
  let seed = 7;
  const rand = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);

  // Sky in NES-style bands, dithered where they meet.
  const bands = [["#24184c", 0], ["#3c1c64", 22], ["#6c2c78", 42], ["#a83860", 60], ["#e45c50", 76], ["#f8945c", 88]];
  bands.forEach(([c, y], i) => rect(0, y, W, (bands[i + 1]?.[1] ?? 104) - y, c));
  bands.slice(1).forEach(([, y], i) => {
    ctx.fillStyle = bands[i][0];
    for (let x = (y % 2); x < W; x += 2) ctx.fillRect(x, y, 1, 1);
  });
  for (let i = 0; i < 30; i++) rect(Math.floor(rand() * W), Math.floor(rand() * 40), 1, 1, "#fcfcfc"); // stars

  // Setting sun behind the bridge.
  ctx.fillStyle = "#fcd8a8";
  for (let dy = -10; dy <= 0; dy++) {
    const half = Math.floor(Math.sqrt(100 - dy * dy));
    ctx.fillRect(48 - half, 104 + dy, half * 2, 1);
  }

  // Marin headlands and the bay.
  ctx.fillStyle = "#2c2448";
  for (let x = 0; x < 120; x++) {
    const top = 92 + Math.round(6 * Math.sin(x / 14) + 3 * Math.sin(x / 5));
    ctx.fillRect(x, top, 1, 104 - top);
  }
  rect(0, 104, W, 30, "#1c3c64");
  for (let i = 0; i < 60; i++) rect(Math.floor(rand() * W), 106 + Math.floor(rand() * 26), 3, 1, "#3c6ca0");
  // Embarcadero seawall and a pier, then the city's low streets up to the sidewalk.
  rect(0, 132, W, 3, "#5c5c7c");
  rect(0, 135, W, groundY - 135, "#2c2448");
  for (let x = 0; x < W; x += 12) {
    const h = 6 + Math.floor(rand() * 14);
    rect(x, 135 + 20 - h, 10, groundY - 155 + h, "#3c2c5c");
    for (let wy = 135 + 22 - h; wy < groundY - 4; wy += 4)
      for (let wx = x + 1; wx < x + 9; wx += 3) if (rand() < 0.3) rect(wx, wy, 1, 2, "#f8d878");
  }

  // Golden Gate: two towers, deck, and sagging main cables.
  const red = "#c84c0c", dark = "#882800";
  const towers = [26, 86], deckY = 100;
  towers.forEach((tx) => {
    rect(tx, 70, 2, 34, red); rect(tx + 5, 70, 2, 34, red);
    [72, 80, 88, 96].forEach((y) => rect(tx, y, 7, 1, red));
    rect(tx + 2, 70, 3, 1, dark);
  });
  rect(0, deckY, 124, 2, red); rect(0, deckY + 2, 124, 1, dark);
  const cable = (x0, x1, y0, y1, sag) => {
    for (let x = x0; x <= x1; x++) {
      const t = (x - x0) / (x1 - x0);
      rect(x, Math.round(y0 + (y1 - y0) * t + sag * 4 * t * (1 - t)), 1, 1, red);
    }
  };
  cable(29, 89, 71, 71, 26); cable(0, 29, 92, 71, 6); cable(89, 123, 71, 98, 6);
  for (let x = 32; x < 88; x += 4) {          // suspender cables
    const t = (x - 29) / 60, y = Math.round(71 + 26 * 4 * t * (1 - t));
    rect(x, y, 1, deckY - y, "#a8402c");
  }
  // Fog rolling in under the bridge.
  for (let i = 0; i < 60; i++) rect(Math.floor(rand() * 130), 101 + Math.floor(rand() * 6), 6 + Math.floor(rand() * 10), 1, "#c8b8d8");

  // Skyline silhouettes with lit windows, and a pyramid tower.
  const skyline = [[118, 18, 30], [132, 12, 44], [146, 16, 24], [168, 14, 36], [186, 10, 28]];
  skyline.forEach(([x, w, h]) => {
    rect(x, groundY - h, w, h, "#1c1438");
    for (let wy = groundY - h + 4; wy < groundY - 8; wy += 4)
      for (let wx = x + 2; wx < x + w - 1; wx += 3) if (rand() < 0.35) rect(wx, wy, 1, 2, "#f8d878");
  });
  for (let y = 0; y < 52; y++) {            // pyramid
    const half = Math.max(1, Math.floor(y / 4.5));
    rect(158 - half, groundY - 74 + y, half * 2 + 1, 1, "#2c2050");
  }
  rect(158, groundY - 80, 1, 6, "#2c2050");

  // GIGA AI tower: glass curtain wall on the right, behind the enemy.
  const gx = 204, gw = W - gx, top = 44;
  rect(gx, top, gw, groundY - top, "#0c4c6c");
  for (let y = top + 16; y < groundY - 6; y += 6)
    for (let x = gx + 3; x < W; x += 6) {
      rect(x, y, 4, 4, rand() < 0.25 ? "#a8e4fc" : "#3c8cb8");
      rect(x, y, 4, 1, "#58b8e0");
    }
  rect(gx, top, gw, 2, "#a8e4fc");
  rect(gx - 2, top + 3, gw + 2, 11, "#000000");
  ctx.save();
  PIXEL_FONT.draw(ctx, "GIGA AI", "#f83800", gx + 4, top + 5);
  ctx.restore();
  rect(gx - 1, groundY - 22, 1, 22, "#082838");

  // Street: sidewalk with seams, curb, asphalt with lane dashes.
  rect(0, groundY, W, 10, "#9c9c9c");
  rect(0, groundY, W, 1, "#bcbcbc");
  for (let x = 6; x < W; x += 24) rect(x, groundY + 1, 1, 9, "#7c7c7c");
  rect(0, groundY + 10, W, 2, "#5c5c5c");
  rect(0, groundY + 12, W, H - groundY - 12, "#303030");
  for (let x = 4; x < W; x += 28) rect(x, groundY + 28, 14, 2, "#f8b800");
  for (let i = 0; i < 80; i++) rect(Math.floor(rand() * W), groundY + 13 + Math.floor(rand() * (H - groundY - 13)), 1, 1, "#404040");

  tex.refresh();
  return scene.add.image(0, 0, "background").setOrigin(0);
}
