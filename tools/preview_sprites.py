"""Render every sprite in gamify/static/sprites.json to a PNG sheet, scaled up, for review.

    python tools/preview_sprites.py [out.png] [scale]
"""

import json
import sys
from pathlib import Path

from PIL import Image

SPRITES = Path(__file__).resolve().parent.parent / "gamify" / "static" / "sprites.json"


def render(rows, palette):
    h, w = len(rows), max(len(r) for r in rows)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                img.putpixel((x, y), tuple(int(palette[ch][i:i + 2], 16) for i in (1, 3, 5)) + (255,))
    return img


def variant_rows(data, model, style, frame="idle"):
    """An enemy is a model's frame, recoloured by a variant style, with its extra rows centred on top."""
    rows = data["sprites"][f"{model}_{frame}"]
    top = style.get("top", [])
    body_w = max(len(r) for r in rows)
    pad = "." * max(0, (body_w - (len(top[0]) if top else 0)) // 2)
    top = [pad + r for r in top]
    width = max(len(r) for r in rows + top)
    return [r.ljust(width, ".") for r in top + rows], {**data["palette"], **style.get("palette", {})}


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("sprites-preview.png")
    scale = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    data = json.loads(SPRITES.read_text())
    imgs = [render(rows, data["hero"]["palette"]) for rows in data["hero"]["sprites"].values()]
    imgs += [render(rows, data["palette"]) for rows in data["sprites"].values()]
    imgs += [render(*variant_rows(data, m, v)) for v in data["variants"] for m in ("chip", "cpu", "gpu")]
    imgs += [render(*variant_rows(data, "ceo", v)) for v in data["boss_variants"]]
    pad = 4
    sheet = Image.new("RGBA", (sum(i.width + pad for i in imgs) + pad, max(i.height for i in imgs) + 2 * pad),
                      (32, 48, 72, 255))
    x = pad
    for img in imgs:
        sheet.paste(img, (x, pad), img)
        x += img.width + pad
    sheet.resize((sheet.width * scale, sheet.height * scale), Image.NEAREST).save(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
