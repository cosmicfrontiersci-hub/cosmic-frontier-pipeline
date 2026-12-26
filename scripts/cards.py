"""Concept cards: a clean branded picture that shows the key idea of a sentence as big words.
Used whenever no real photo/footage clearly matches the narration, so the picture is never wrong.
Square 2000x2000 so it crops safely to both 1920x1080 and 1080x1920 (text stays in the central 1000 px).
"""
import random, textwrap
from PIL import Image, ImageDraw, ImageFont, ImageFilter

NAVY, CYAN, GOLD, WHITE = (11, 19, 43), (0, 229, 255), (255, 158, 0), (255, 255, 255)
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SIZE = 2000


def _fit(draw, words, max_w=900, max_lines=3):
    for size in (190, 165, 145, 125, 108, 92, 80):
        f = ImageFont.truetype(BOLD, size)
        lines, cur = [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if draw.textlength(t, font=f) <= max_w:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = w
        lines.append(cur)
        if len(lines) <= max_lines and all(draw.textlength(l, font=f) <= max_w for l in lines):
            return f, lines
    f = ImageFont.truetype(BOLD, 72)
    return f, textwrap.wrap(" ".join(words), 18)[:4]


def make_card(path, headline, sub="", seed=0):
    rnd = random.Random(f"{headline}-{seed}")
    im = Image.new("RGB", (SIZE, SIZE), NAVY)
    px = ImageDraw.Draw(im)
    for y in range(0, SIZE, 4):  # deep navy vertical gradient
        k = y / SIZE
        px.rectangle([0, y, SIZE, y + 4], fill=(int(11 - 6 * k), int(19 - 11 * k), int(43 - 20 * k)))
    glow = Image.new("RGB", (SIZE, SIZE), (0, 0, 0))
    g = ImageDraw.Draw(glow)
    cx, cy = rnd.randint(500, 1500), rnd.randint(500, 1500)
    col = rnd.choice([CYAN, GOLD, CYAN])
    for r, a in ((820, 0.20), (560, 0.30), (320, 0.45)):
        g.ellipse([cx - r, cy - r, cx + r, cy + r], fill=tuple(int(c * a) for c in col))
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    from PIL import ImageChops
    im = ImageChops.add(im, glow)
    d = ImageDraw.Draw(im)
    for _ in range(260):  # faint star dust
        x, y, r = rnd.randint(0, SIZE), rnd.randint(0, SIZE), rnd.choice([1, 1, 2, 2, 3])
        v = rnd.randint(90, 200)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(v, v, min(255, v + 40)))
    words = headline.upper().split()[:6] or ["SCIENCE"]
    f, lines = _fit(d, words)
    lh = int(f.size * 1.2)
    top = 640 - lh * len(lines) // 2 - (60 if sub else 0)  # upper third: the spoken captions sit lower down
    for i, ln in enumerate(lines):  # soft shadow, then white / cyan words
        w = d.textlength(ln, font=f)
        x, y = (SIZE - w) / 2, top + i * lh
        d.text((x + 6, y + 8), ln, font=f, fill=(0, 0, 0))
        d.text((x, y), ln, font=f, fill=CYAN if i == len(lines) - 1 and len(lines) > 1 else WHITE)
    ly = top + lh * len(lines) + 30
    d.rounded_rectangle([SIZE // 2 - 220, ly, SIZE // 2 + 220, ly + 12], radius=6, fill=GOLD)
    if sub:
        size = 84
        while size > 40 and d.textlength(sub.upper(), font=ImageFont.truetype(BOLD, size)) > 900:
            size -= 4
        sf = ImageFont.truetype(BOLD, size)
        w = d.textlength(sub.upper(), font=sf)
        d.text(((SIZE - w) / 2, ly + 60), sub.upper(), font=sf, fill=GOLD)
    im.save(path, "JPEG", quality=90)
    return path


if __name__ == "__main__":
    import sys
    make_card("/tmp/card_test.jpg", " ".join(sys.argv[1:]) or "Prediction signal", "Cosmic Frontier Science")
    print("/tmp/card_test.jpg")
