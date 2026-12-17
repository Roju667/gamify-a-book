// A 5x7 pixel font drawn in code, so canvas text stays crisp at NES resolution.
// Each glyph is 7 rows of 5 bits ("#" = pixel). Text is upper-cased.

const PIXEL_FONT = (() => {
  const G = {
    A: [" ### ", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    B: ["#### ", "#   #", "#   #", "#### ", "#   #", "#   #", "#### "],
    C: [" ### ", "#   #", "#    ", "#    ", "#    ", "#   #", " ### "],
    D: ["#### ", "#   #", "#   #", "#   #", "#   #", "#   #", "#### "],
    E: ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#####"],
    F: ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#    "],
    G: [" ### ", "#   #", "#    ", "# ###", "#   #", "#   #", " ####"],
    H: ["#   #", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    I: [" ### ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    J: ["  ###", "   # ", "   # ", "   # ", "   # ", "#  # ", " ##  "],
    K: ["#   #", "#  # ", "# #  ", "##   ", "# #  ", "#  # ", "#   #"],
    L: ["#    ", "#    ", "#    ", "#    ", "#    ", "#    ", "#####"],
    M: ["#   #", "## ##", "# # #", "# # #", "#   #", "#   #", "#   #"],
    N: ["#   #", "##  #", "# # #", "#  ##", "#   #", "#   #", "#   #"],
    O: [" ### ", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    P: ["#### ", "#   #", "#   #", "#### ", "#    ", "#    ", "#    "],
    Q: [" ### ", "#   #", "#   #", "#   #", "# # #", "#  # ", " ## #"],
    R: ["#### ", "#   #", "#   #", "#### ", "# #  ", "#  # ", "#   #"],
    S: [" ####", "#    ", "#    ", " ### ", "    #", "    #", "#### "],
    T: ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "],
    U: ["#   #", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    V: ["#   #", "#   #", "#   #", "#   #", "#   #", " # # ", "  #  "],
    W: ["#   #", "#   #", "#   #", "# # #", "# # #", "## ##", "#   #"],
    X: ["#   #", "#   #", " # # ", "  #  ", " # # ", "#   #", "#   #"],
    Y: ["#   #", "#   #", " # # ", "  #  ", "  #  ", "  #  ", "  #  "],
    Z: ["#####", "    #", "   # ", "  #  ", " #   ", "#    ", "#####"],
    0: [" ### ", "#   #", "#  ##", "# # #", "##  #", "#   #", " ### "],
    1: ["  #  ", " ##  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    2: [" ### ", "#   #", "    #", "   # ", "  #  ", " #   ", "#####"],
    3: ["#####", "   # ", "  #  ", "   # ", "    #", "#   #", " ### "],
    4: ["   # ", "  ## ", " # # ", "#  # ", "#####", "   # ", "   # "],
    5: ["#####", "#    ", "#### ", "    #", "    #", "#   #", " ### "],
    6: ["  ## ", " #   ", "#    ", "#### ", "#   #", "#   #", " ### "],
    7: ["#####", "    #", "   # ", "  #  ", " #   ", " #   ", " #   "],
    8: [" ### ", "#   #", "#   #", " ### ", "#   #", "#   #", " ### "],
    9: [" ### ", "#   #", "#   #", " ####", "    #", "   # ", " ##  "],
    "!": ["  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "     ", "  #  "],
    ".": ["     ", "     ", "     ", "     ", "     ", " ##  ", " ##  "],
    ",": ["     ", "     ", "     ", "     ", " ##  ", "  #  ", " #   "],
    ":": ["     ", " ##  ", " ##  ", "     ", " ##  ", " ##  ", "     "],
    "-": ["     ", "     ", "     ", "#####", "     ", "     ", "     "],
    "+": ["     ", "  #  ", "  #  ", "#####", "  #  ", "  #  ", "     "],
    "/": ["    #", "    #", "   # ", "  #  ", " #   ", "#    ", "#    "],
    "?": [" ### ", "#   #", "    #", "   # ", "  #  ", "     ", "  #  "],
    "$": ["  #  ", " ####", "# #  ", " ### ", "  # #", "#### ", "  #  "],
    "%": ["##   ", "##  #", "   # ", "  #  ", " #   ", "#  ##", "   ##"],
    "'": ["  #  ", "  #  ", " #   ", "     ", "     ", "     ", "     "],
    " ": ["     ", "     ", "     ", "     ", "     ", "     ", "     "],
  };
  const GW = 5, GH = 7, GAP = 1;

  function width(text) {
    return text.length ? text.length * (GW + GAP) - GAP : 1;
  }

  // Draw text onto a 2D canvas context; a 1px dark outline keeps it readable on any background.
  function draw(ctx, text, color, x0 = 1, y0 = 1) {
    const up = text.toUpperCase();
    for (const [dx, dy, fill] of [[-1, 0, "#000"], [1, 0, "#000"], [0, -1, "#000"], [0, 1, "#000"], [0, 0, color]]) {
      ctx.fillStyle = fill;
      [...up].forEach((ch, i) => {
        const rows = G[ch] || G["?"];
        rows.forEach((row, y) => [...row].forEach((px, x) => {
          if (px === "#") ctx.fillRect(x0 + dx + i * (GW + GAP) + x, y0 + dy + y, 1, 1);
        }));
      });
    }
  }

  return { draw, width, height: GH, glyphs: G };
})();

// A Phaser image whose texture is pixel-font text. setText redraws it.
let pixelTextId = 0;
class PixelText extends Phaser.GameObjects.Image {
  constructor(scene, x, y, text, color = "#f0f0dc") {
    const key = `pixeltext-${pixelTextId++}`;
    scene.textures.createCanvas(key, 2, 2);
    super(scene, x, y, key);
    this.key = key;
    this.color = color;
    this.text = null;
    scene.add.existing(this);
    this.setText(text);
  }

  setText(text) {
    text = String(text);
    if (text === this.text) return this;
    this.text = text;
    const tex = this.scene.textures.get(this.key);
    const w = PIXEL_FONT.width(text) + 2, h = PIXEL_FONT.height + 2;
    tex.setSize(w, h);
    tex.context.clearRect(0, 0, w, h);
    if (text) PIXEL_FONT.draw(tex.context, text, this.color);
    tex.refresh();
    this.setSizeToFrame(tex.get());
    this.updateDisplayOrigin();
    return this;
  }

  destroy(fromScene) {
    const textures = this.scene && this.scene.textures;
    super.destroy(fromScene);
    if (textures) textures.remove(this.key);
  }
}
