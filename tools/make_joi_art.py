"""Generate the JOI icons and fanart (original artwork, teal style to match the menu art).

    python3 tools/make_joi_art.py

Needs Pillow and the Cardo / Montserrat fonts (SIL OFL).
"""
import math
import os
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = '/usr/share/fonts/truetype/google-fonts/ofl/'
TITLE_FONT = FONTS + 'cardo/Cardo-Bold.ttf'
SUB_FONT = FONTS + 'montserrat/Montserrat[wght].ttf'


def background(w, h, seed):
    rnd = random.Random(seed)
    # radial teal glow, brightest a little above and right of centre
    small = Image.new('RGB', (64, 64))
    px = small.load()
    cx, cy = 38, 24
    for y in range(64):
        for x in range(64):
            d = min(1.0, math.hypot(x - cx, (y - cy) * 1.1) / 52.0)
            t = (1 - d) ** 1.6
            px[x, y] = (int(4 + 40 * t), int(20 + 150 * t), int(28 + 170 * t))
    img = small.resize((w, h), Image.BICUBIC)
    # cloudy texture
    cloud = Image.effect_noise((max(8, w // 24), max(8, h // 24)), 64).resize((w, h), Image.BICUBIC)
    cloud = cloud.filter(ImageFilter.GaussianBlur(w / 60.0))
    img = Image.blend(img, ImageChops.multiply(img, Image.merge('RGB', [cloud] * 3).point(lambda v: 90 + v)), 0.55)
    # light streaks
    streaks = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(streaks)
    for _ in range(int(14 * (w * h / 262144.0) ** 0.4)):
        x = rnd.randint(-w // 2, w)
        y = rnd.randint(0, h)
        length = rnd.randint(w // 6, w // 2)
        d.line([(x, y), (x + length, y - length * 0.55)], fill=rnd.randint(25, 70), width=max(1, w // 400))
    streaks = streaks.filter(ImageFilter.GaussianBlur(max(1, w // 700)))
    img = ImageChops.add(img, Image.merge('RGB', [streaks.point(lambda v: v // 2), streaks, streaks]))
    # sparkles
    sp = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(sp)
    for _ in range(int(40 * (w * h / 262144.0) ** 0.45)):
        x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.choice((1, 1, 2, 3)) * max(1, min(w, h) // 512)
        d.ellipse([x - r, y - r, x + r, y + r], fill=rnd.randint(120, 255))
    sp = sp.filter(ImageFilter.GaussianBlur(max(1, w // 600)))
    img = ImageChops.add(img, Image.merge('RGB', [sp, sp, sp]))
    # fine grain + vignette
    grain = Image.effect_noise((w, h), 18).point(lambda v: v - 110 if v > 110 else 0)
    img = ImageChops.add(img, Image.merge('RGB', [grain] * 3))
    vig = Image.new('L', (w, h), 0)
    ImageDraw.Draw(vig).ellipse([-w * 0.25, -h * 0.25, w * 1.25, h * 1.25], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(w / 8.0))
    return Image.composite(img, Image.new('RGB', (w, h), (2, 10, 14)), vig)


def metal_text(img, text, font_path, size, centre, tracking=0.0, weight=None):
    """Draw chrome/ice lettering with a dark drop shadow and a teal glow."""
    w, h = img.size
    font = ImageFont.truetype(font_path, size)
    if weight is not None:
        try:
            font.set_variation_by_axes([weight])
        except Exception:
            pass
    # lay out with tracking
    widths = [font.getlength(c) for c in text]
    total = sum(widths) + tracking * size * (len(text) - 1)
    mask = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(mask)
    x = centre[0] - total / 2.0
    for c, cw in zip(text, widths):
        d.text((x, centre[1]), c, font=font, fill=255, anchor='lm')
        x += cw + tracking * size
    blur = max(1, size // 40)
    # glow and shadow
    glow = mask.filter(ImageFilter.GaussianBlur(size / 7.0)).point(lambda v: int(v * 0.9))
    img = Image.composite(Image.new('RGB', (w, h), (60, 230, 255)), img, glow.point(lambda v: v // 2))
    shadow = mask.filter(ImageFilter.GaussianBlur(blur * 2)).transform(
        (w, h), Image.AFFINE, (1, 0, -size / 30.0, 0, 1, -size / 22.0))
    img = Image.composite(Image.new('RGB', (w, h), (0, 8, 12)), img, shadow.point(lambda v: int(v * 0.85)))
    # metallic fill: vertical gradient with a bright horizon line
    bbox = mask.getbbox() or (0, 0, w, h)
    top, bottom = bbox[1], bbox[3]
    grad = Image.new('RGB', (1, h))
    for y in range(h):
        t = 0.0 if bottom == top else min(1.0, max(0.0, (y - top) / float(bottom - top)))
        if t < 0.48:
            k = t / 0.48
            c = (int(250 - 60 * k), int(255 - 35 * k), int(255 - 25 * k))
        elif t < 0.54:
            c = (70, 120, 135)
        else:
            k = (t - 0.54) / 0.46
            c = (int(120 + 110 * k), int(190 + 55 * k), int(205 + 45 * k))
        grad.putpixel((0, y), c)
    fill = grad.resize((w, h))
    # bevel: lighten top-left edges, darken bottom-right
    emb = mask.filter(ImageFilter.GaussianBlur(blur)).filter(ImageFilter.EMBOSS)
    fill = ImageChops.add(fill, Image.merge('RGB', [emb.point(lambda v: max(0, v - 128) * 2)] * 3))
    fill = ImageChops.subtract(fill, Image.merge('RGB', [emb.point(lambda v: max(0, 128 - v) * 2)] * 3))
    img = Image.composite(fill, img, mask)
    # thin dark outline
    edge = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(3)), mask)
    return Image.composite(Image.new('RGB', (w, h), (5, 30, 38)), img, edge)


def make(w, h, seed, sub=None, title_scale=0.42):
    img = background(w, h, seed)
    s = min(w, h)
    cy = h * (0.44 if sub else 0.5)
    img = metal_text(img, 'JOI', TITLE_FONT, int(s * title_scale), (w / 2.0, cy), tracking=0.06)
    if sub:
        img = metal_text(img, sub.upper(), SUB_FONT, int(s * 0.085), (w / 2.0, cy + s * 0.27), tracking=0.28,
                         weight=600)
    return img


def rounded(icon, size=512, inset=0.15, radius=0.16):
    """Menu-style tile: the icon on a rounded square, transparent outside (like the other main-menu art)."""
    out = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    a, b = int(size * inset), int(size * (1 - inset))
    tile = icon.resize((b - a, b - a), Image.LANCZOS).convert('RGBA')
    m = Image.new('L', tile.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, tile.size[0] - 1, tile.size[1] - 1], int(size * radius / 2), fill=255)
    out.paste(tile, (a, a), m)
    return out


def main():
    jobs = [
        ('plugin.video.joi/icon.png', lambda: make(512, 512, 1)),
        ('plugin.video.joi/fanart.jpg', lambda: make(1920, 1080, 2, title_scale=0.36)),
        ('script.joi.artwork/icon.png', lambda: make(512, 512, 3, 'artwork')),
        ('script.joi.artwork/fanart.jpg', lambda: make(1920, 1080, 4, title_scale=0.36)),
        ('script.joi.scrapers/icon.png', lambda: make(512, 512, 5, 'scrapers')),
        ('repository.joi/icon.png', lambda: make(512, 512, 6, 'repository')),
        ('repository.joi/fanart.jpg', lambda: make(1920, 1080, 7, title_scale=0.36)),
    ]
    only = sys.argv[1:]
    for rel, fn in jobs:
        if only and rel not in only:
            continue
        img = fn()
        path = os.path.join(ROOT, rel)
        if rel.endswith('.jpg'):
            img.save(path, quality=90, optimize=True, progressive=True)
        else:
            img.save(path, optimize=True)
        print('wrote', rel)
    main_icon = os.path.join(ROOT, 'script.joi.artwork/resources/art/main/icon.png')
    if not only or 'main' in only:
        rounded(make(512, 512, 1)).save(main_icon, optimize=True)
        print('wrote', os.path.relpath(main_icon, ROOT))


if __name__ == '__main__':
    main()
