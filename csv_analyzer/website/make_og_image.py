"""Draw the picture shown when a link to the site is shared (Open Graph, 1200 x 630).

Run by hand when the design or the wording changes, and commit the result:
    python -m csv_analyzer.website.make_og_image
Needs Pillow (not a runtime dependency: the site build only copies the PNG).
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT = HERE / "static" / "fonts" / "schibsted-grotesk-latin-wght-normal.woff2"
OUT = HERE / "static" / "og.png"

W, H, S = 1200, 630, 2  # drawn at twice the size, then reduced: smooth edges
GROUND, GRID, INK, GREEN, MUTED = "#F1F4F1", "#E1E8E3", "#14201A", "#0B6B52", "#55645C"
BORDER, WARN_FILL, WARN_TEXT, WHITE = "#C9D6CF", "#FCEBD8", "#8A4B0F", "#FFFFFF"


def font(size, weight=400):
    f = ImageFont.truetype(str(FONT), size * S)
    f.set_variation_by_axes([weight])
    return f


def draw_image() -> Image.Image:
    img = Image.new("RGB", (W * S, H * S), GROUND)
    d = ImageDraw.Draw(img)
    p = lambda *v: [x * S for x in v]

    for x in range(0, W, 120):
        d.line(p(x, 0, x, H), fill=GRID, width=S)
    for y in range(0, H, 32):
        d.line(p(0, y, W, y), fill=GRID, width=S)

    # Brand: the grid mark and the name.
    d.rounded_rectangle(p(72, 64, 112, 104), radius=6 * S, outline=INK, width=3 * S, fill=WHITE)
    d.line(p(72, 77, 112, 77), fill=INK, width=3 * S)
    d.line(p(85, 64, 85, 104), fill=INK, width=3 * S)
    d.rectangle(p(87, 79, 110, 102), fill=GREEN)
    d.text(p(128, 84), "CSV Analyzer", font=font(32, 800), fill=INK, anchor="lm")

    # Headline.
    d.text(p(72, 170), "Drop a CSV.", font=font(84, 800), fill=INK)
    d.text(p(72, 262), "See what’s in it.", font=font(84, 800), fill=INK)
    d.text(p(72, 392), "Column types, data quality checks", font=font(30, 500), fill=MUTED)
    d.text(p(72, 432), "and interactive charts in seconds.", font=font(30, 500), fill=MUTED)

    # A typed table, as on the home page.
    x0, y0, x1 = 760, 168, 1128
    cols = [("age", "number", GREEN), ("city", "category", MUTED), ("rating", "30% missing", WARN_TEXT)]
    rows = [("32", "Valencia", "empty"), ("32", "Las Palmas", "5"), ("69", "Vigo", "3"), ("23", "Murcia", "5")]
    widths = [92, 150, 126]
    row_h, head_h = 52, 74
    y1 = y0 + head_h + row_h * len(rows)
    d.rounded_rectangle(p(x0 + 8, y0 + 12, x1 + 8, y1 + 12), radius=12 * S, fill="#DCE4DF")  # shadow
    d.rounded_rectangle(p(x0, y0, x1, y1), radius=12 * S, fill=WHITE, outline=BORDER, width=2 * S)
    warn_x = x0 + widths[0] + widths[1]
    d.rectangle(p(warn_x, y0 + 2, x1 - 2, y1 - 12), fill=WARN_FILL)
    d.rounded_rectangle(p(warn_x, y1 - 24, x1 - 2, y1 - 2), radius=10 * S, fill=WARN_FILL)
    d.line(p(x0, y0 + head_h, x1, y0 + head_h), fill=BORDER, width=2 * S)
    cx = x0
    for (name, kind, color), w in zip(cols, widths):
        d.text(p(cx + 16, y0 + 18), name, font=font(22, 700), fill=INK if color != WARN_TEXT else WARN_TEXT)
        d.text(p(cx + 16, y0 + 46), kind, font=font(17, 500), fill=color)
        cx += w
    for i, row in enumerate(rows):
        ry = y0 + head_h + row_h * i
        if i:
            d.line(p(x0, ry, x1, ry), fill="#E6ECE8", width=S)
        cx = x0
        for j, (value, w) in enumerate(zip(row, widths)):
            color = WARN_TEXT if (j == 2 and value == "empty") else INK
            d.text(p(cx + 16, ry + row_h / 2), value, font=font(21, 400), fill=color, anchor="lm")
            cx += w

    # Address and promise.
    d.line(p(72, 532, W - 72, 532), fill=BORDER, width=2 * S)
    d.text(p(72, 568), "csv.jlbou.dev", font=font(28, 700), fill=GREEN, anchor="lm")
    d.text(p(W - 72, 568), "Free, no sign-up. Files are never stored.", font=font(24, 500), fill=MUTED, anchor="rm")

    return img.resize((W, H), Image.LANCZOS)


def main():
    draw_image().save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
