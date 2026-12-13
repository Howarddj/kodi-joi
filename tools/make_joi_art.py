#!/usr/bin/env python3
"""
Generate every piece of JOI artwork (original, vector-drawn; nothing is taken from any site or add-on).

Style: opaque black tile, one flat glyph with a soft cool-silver gradient, centred at about half the tile.
Wordmark logo in Montserrat. Same idea as Prism's icon set, with its own glyphs.

    python3 tools/make_joi_art.py            # everything
    python3 tools/make_joi_art.py --only main,issues     # groups: addons, modules, main, dialog, issues
    python3 tools/make_joi_art.py --preview /tmp/sheets  # also write contact sheets

Needs Pillow and the Montserrat font (SIL Open Font License).
"""
import argparse
import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = '/usr/share/fonts/truetype/google-fonts/ofl/montserrat/Montserrat[wght].ttf'
SS = 4                                   # supersampling for glyph tiles
TOP, BOTTOM = (214, 220, 226), (148, 156, 166)
ART = os.path.join(ROOT, 'script.joi.artwork', 'resources')


# ------------------------------------------------------------------------------------------ drawing helpers
def font(size, weight=600):
    f = ImageFont.truetype(FONT, int(round(size)))
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def text(d, s, cx, cy, size, tracking=0.0, weight=600, fill=255, left=False):
    """Draw s with its capital height centred on cy. Returns the width."""
    f = font(size, weight)
    cap = -f.getbbox('H', anchor='ls')[1]
    widths = [f.getlength(c) for c in s]
    total = sum(widths) + tracking * size * (len(s) - 1)
    x = cx if left else cx - total / 2.0
    for c, w in zip(s, widths):
        d.text((x, cy + cap / 2.0), c, font=f, fill=fill, anchor='ls')
        x += w + tracking * size
    return total


def silver(mask, top=TOP, bottom=BOTTOM, base=(0, 0, 0), box=None):
    """Fill the mask with a vertical gradient (over the mask's bounding box) on a solid base colour."""
    w, h = mask.size
    bb = box or mask.getbbox() or (0, 0, w, h)
    grad = Image.new('RGB', (1, h))
    for y in range(h):
        t = min(1.0, max(0.0, (y - bb[1]) / float(max(1, bb[3] - bb[1]))))
        grad.putpixel((0, y), tuple(int(round(top[i] + (bottom[i] - top[i]) * t)) for i in range(3)))
    return Image.composite(grad.resize((w, h)), Image.new('RGB', (w, h), base), mask)


class Canvas(object):
    """Draws a glyph in a 100x100 unit box centred on the tile; `span` is the box's share of the tile."""

    def __init__(self, n=512 * SS, span=0.54, dy=0.0):
        self.n, self.k, self.dy = n, n * span / 100.0, dy * n
        self.im = Image.new('L', (n, n), 0)
        self.d = ImageDraw.Draw(self.im)

    # coordinates
    def p(self, x, y):
        return ((x - 50) * self.k + self.n / 2.0, (y - 50) * self.k + self.n / 2.0 + self.dy)

    def box(self, x0, y0, x1, y1):
        a, b = self.p(x0, y0), self.p(x1, y1)
        return [a[0], a[1], b[0], b[1]]

    # shapes (fill=255 adds, fill=0 cuts)
    def rect(self, x0, y0, x1, y1, rad=0, fill=255):
        self.d.rounded_rectangle(self.box(x0, y0, x1, y1), radius=rad * self.k, fill=fill)

    def circle(self, cx, cy, r, fill=255):
        self.d.ellipse(self.box(cx - r, cy - r, cx + r, cy + r), fill=fill)

    def ring(self, cx, cy, r, w, fill=255):
        self.d.ellipse(self.box(cx - r - w / 2.0, cy - r - w / 2.0, cx + r + w / 2.0, cy + r + w / 2.0),
                       outline=fill, width=int(round(w * self.k)))

    def poly(self, pts, fill=255):
        self.d.polygon([self.p(*q) for q in pts], fill=fill)

    def line(self, x0, y0, x1, y1, w, fill=255):
        self.d.line([self.p(x0, y0), self.p(x1, y1)], fill=fill, width=int(round(w * self.k)))
        self.circle(x0, y0, w / 2.0, fill)
        self.circle(x1, y1, w / 2.0, fill)

    def path(self, pts, w, fill=255, close=False):
        pts = list(pts) + ([pts[0]] if close else [])
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], w, fill)

    def arc(self, cx, cy, r, w, a0, a1, fill=255, caps=True):
        if a1 <= a0:
            a1 += 360
        self.d.arc(self.box(cx - r - w / 2.0, cy - r - w / 2.0, cx + r + w / 2.0, cy + r + w / 2.0),
                   a0, a1, fill=fill, width=int(round(w * self.k)))
        if caps:
            for a in (a0, a1):
                self.circle(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)), w / 2.0, fill)

    def rpoly(self, pts, rad):
        """Polygon with rounded corners (shrunk about its centre, then stroked by rad)."""
        cx = sum(q[0] for q in pts) / float(len(pts))
        cy = sum(q[1] for q in pts) / float(len(pts))
        k = 1 - rad / (min(math.hypot(q[0] - cx, q[1] - cy) for q in pts) * 0.5)
        inner = [(cx + (q[0] - cx) * k, cy + (q[1] - cy) * k) for q in pts]
        self.poly(inner)
        self.path(inner, rad * 2, close=True)

    def head(self, x, y, dx, dy, half, length):
        """Arrow head: base centred on (x, y), pointing along (dx, dy)."""
        m = math.hypot(dx, dy)
        dx, dy = dx / m, dy / m
        nx, ny = -dy, dx
        self.poly([(x + nx * half, y + ny * half), (x - nx * half, y - ny * half), (x + dx * length, y + dy * length)])


def pol(cx, cy, r, a):
    return (cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))


# ------------------------------------------------------------------------------------------ glyphs (100 x 100)
def g_info(c):
    c.circle(50, 50, 45)
    c.circle(50, 29, 6.5, 0)
    c.rect(43.5, 41, 56.5, 73, 4, 0)


def g_changelog(c):
    c.rect(20, 6, 80, 94, 9)
    for y, x1 in ((30, 66), (47, 66), (64, 66), (81, 50)):
        c.rect(33, y - 3.5, x1, y + 3.5, 3.5, 0)


def g_chaturbate(c):
    c.rect(6, 12, 94, 70, 20)
    c.poly([(22, 64), (22, 92), (52, 66)])
    for x in (31, 50, 69):
        c.circle(x, 41, 6.5, 0)


def g_comics(c):
    c.rect(8, 10, 92, 46, 7)
    c.rect(8, 54, 46, 90, 7)
    c.rect(54, 54, 92, 90, 7)


def g_disclaimer(c):
    c.rpoly([(50, 6), (95, 88), (5, 88)], 7)
    c.rect(45.5, 36, 54.5, 64, 4.5, 0)
    c.circle(50, 75, 5, 0)


def g_downloads(c):
    c.rect(43, 8, 57, 50, 4)
    c.poly([(26, 42), (74, 42), (50, 70)])
    c.path([(14, 62), (14, 86), (86, 86), (86, 62)], 13)


def g_favourites(c):
    c.circle(31, 34, 22)
    c.circle(69, 34, 22)
    c.poly([(11.5, 44), (88.5, 44), (50, 91)])
    c.poly([(26, 44), (74, 44), (50, 84)])


def g_fetish(c):
    c.poly([(60, 4), (22, 56), (45, 56), (38, 96), (78, 42), (54, 42)])


def g_gaymen(c):
    def mars(x, y, s):
        c.ring(x, y, 15 * s, 7.5 * s)
        a = pol(x, y, 15 * s, -45)
        t = (a[0] + 21 * s, a[1] - 21 * s)
        c.line(a[0], a[1], t[0], t[1], 7.5 * s)
        c.line(t[0], t[1], t[0] - 19 * s, t[1], 7.5 * s)
        c.line(t[0], t[1], t[0], t[1] + 19 * s, 7.5 * s)
    mars(31, 59.5, 1.1)
    mars(57, 59.5, 1.1)


def g_hentai(c):
    def star(x, y, r, wid):
        pts = []
        for i in range(8):
            rr = r if i % 2 == 0 else r * wid
            pts.append(pol(x, y, rr, -90 + i * 45))
        c.poly(pts)
    star(42, 56, 42, 0.2)
    star(80, 20, 17, 0.22)
    star(80, 82, 11, 0.25)


def g_history(c):
    c.arc(50, 52, 35, 10, 215, 150)
    p = pol(50, 52, 35, 215)
    c.head(p[0], p[1], math.sin(math.radians(215)), -math.cos(math.radians(215)), 16, 24)
    c.line(50, 52, 50, 31, 8.5)
    c.line(50, 52, 65, 61, 8.5)


def g_livexxx(c):
    c.circle(50, 50, 10)
    for r in (27, 43):
        c.arc(50, 50, r, 8, -42, 42)
        c.arc(50, 50, r, 8, 138, 222)


def g_movies(c):
    c.rect(8, 50, 92, 92, 8)
    # the open clapper arm: a rounded bar with slanted stripes, rotated about its left end
    bw, bh = 84 * c.k, 18 * c.k
    pad = 4 * c.k
    arm = Image.new('L', (int(bw + 2 * pad), int(bh + 2 * pad)), 0)
    ad = ImageDraw.Draw(arm)
    ad.rounded_rectangle([pad, pad, pad + bw, pad + bh], radius=6 * c.k, fill=255)
    for i in range(4):
        sx = pad + (12 + i * 22) * c.k
        ad.polygon([(sx, pad), (sx + 9 * c.k, pad), (sx + 1 * c.k, pad + bh), (sx - 8 * c.k, pad + bh)], fill=0)
    arm = arm.rotate(11, resample=Image.BICUBIC, expand=True, center=(pad, pad + bh))
    x0, y0 = c.p(8, 44)
    c.im.paste(255, (int(x0 - pad), int(y0 - pad - bh - 2 * c.k)), arm)
    c.d = ImageDraw.Draw(c.im)


def g_next(c):
    c.ring(50, 50, 41, 9)
    c.rect(27, 43.5, 52, 56.5, 3)
    c.poly([(48, 28), (76, 50), (48, 72)])


def g_parental(c):
    c.rect(28, 8, 72, 62, 22)
    c.rect(38, 18, 62, 64, 12, 0)
    c.rect(18, 42, 82, 94, 9)
    c.circle(50, 64, 7, 0)
    c.rect(46.5, 64, 53.5, 80, 3, 0)


def g_pics(c):
    c.rect(6, 14, 94, 86, 10)
    c.circle(30, 37, 8.5, 0)
    c.poly([(12, 76), (38, 50), (54, 66), (68, 50), (88, 76), (88, 78), (12, 78)], 0)


def g_report(c):
    c.rect(16, 6, 26.5, 94, 4)
    c.poly([(26, 12), (88, 12), (72, 34), (88, 56), (26, 56)])


def g_reset(c):
    c.arc(50, 54, 34, 11, -30, 250)
    p = pol(50, 54, 34, -30)
    c.head(p[0], p[1], math.sin(math.radians(-30)), -math.cos(math.radians(-30)), 18, 26)


def g_scenes(c):
    c.rect(14, 6, 86, 94, 9)
    for y in (16, 34, 52, 70):
        c.rect(21, y, 31, y + 12, 3, 0)
        c.rect(69, y, 79, y + 12, 3, 0)
    for y in (17, 41, 65):
        c.rect(40, y, 60, y + 20, 3, 0)


def g_search(c):
    c.ring(42, 42, 27, 11)
    c.line(63, 63, 87, 87, 13)


def g_settings(c):
    pts = []
    for i in range(8):
        a = i * 45
        pts += [pol(50, 50, 34, a - 14), pol(50, 50, 46, a - 9), pol(50, 50, 46, a + 9), pol(50, 50, 34, a + 14)]
    c.poly(pts)
    c.circle(50, 50, 35)
    c.circle(50, 50, 14, 0)


def g_sexfilms(c):
    c.rect(6, 20, 94, 80, 15)
    c.poly([(41, 36), (41, 64), (66, 50)], 0)


def g_tubes(c):
    c.rect(8, 28, 92, 90, 11)
    c.rect(17, 37, 64, 81, 6, 0)
    c.circle(78, 50, 4.5, 0)
    c.circle(78, 66, 4.5, 0)
    c.line(32, 8, 50, 26, 6.5)
    c.line(68, 8, 50, 26, 6.5)


def g_vintage(c):
    c.rect(6, 30, 94, 88, 11)
    c.rect(58, 17, 82, 36, 4)
    c.circle(50, 59, 22, 0)
    c.circle(50, 59, 12, 255)
    c.rect(14, 38, 28, 46, 3, 0)


def g_vr(c):
    c.rect(4, 26, 96, 76, 17)
    c.circle(31, 51, 12.5, 0)
    c.circle(69, 51, 12.5, 0)
    c.rect(44, 62, 56, 80, 6, 0)


def g_webcams(c):
    c.circle(50, 38, 32)
    c.circle(50, 38, 17, 0)
    c.circle(50, 38, 8.5)
    c.rect(43.5, 66, 56.5, 82, 3)
    c.rect(24, 80, 76, 93, 6.5)


def g_layers(c):
    c.poly([(50, 8), (94, 31), (50, 54), (6, 31)])
    c.path([(10, 52), (50, 73), (90, 52)], 9)
    c.path([(10, 69), (50, 90), (90, 69)], 9)


MENU = {
    'addon_info': g_info, 'changelog': g_changelog, 'chaturbate': g_chaturbate, 'comics': g_comics,
    'disclaimer': g_disclaimer, 'downloads': g_downloads, 'favourites': g_favourites, 'fetish': g_fetish,
    'gaymen': g_gaymen, 'hentai': g_hentai, 'history': g_history, 'livexxx': g_livexxx, 'movies': g_movies,
    'next': g_next, 'parental_controls': g_parental, 'pics': g_pics, 'report': g_report, 'reset': g_reset,
    'scenes': g_scenes, 'search': g_search, 'settings': g_settings, 'sexfilms': g_sexfilms, 'tubes': g_tubes,
    'vintage': g_vintage, 'vr': g_vr, 'webcams': g_webcams,
}


# ------------------------------------------------------------------------------------------ assets
def glyph_tile(fn, caption=None, size=512):
    c = Canvas(span=0.42 if caption else 0.54, dy=-0.07 if caption else 0.0)
    fn(c)
    if caption:
        text(c.d, caption, c.n / 2.0, c.n * 0.80, c.n * 0.062 * min(1.0, 11.0 / len(caption)), tracking=0.5, weight=500)
    return silver(c.im, box=c.im.getbbox()).resize((size, size), Image.LANCZOS)


def wordmark(d, cx, cy, size):
    return text(d, 'JOI', cx, cy, size, tracking=0.08, weight=700)


def logo_tile(caption=None, size=512):
    n = size * SS
    im = Image.new('L', (n, n), 0)
    d = ImageDraw.Draw(im)
    wordmark(d, n / 2.0, n * (0.45 if caption else 0.5), n * (0.30 if caption else 0.36))
    if caption:
        text(d, caption, n / 2.0, n * 0.65, n * 0.052, tracking=0.55, weight=500)
    return silver(im).resize((size, size), Image.LANCZOS)


def fanart(caption=None, w=1920, h=1080):
    s = 2
    im = Image.new('L', (w * s, h * s), 0)
    d = ImageDraw.Draw(im)
    wordmark(d, w * s / 2.0, h * s * (0.48 if caption else 0.5), h * s * 0.24)
    if caption:
        text(d, caption, w * s / 2.0, h * s * 0.63, h * s * 0.032, tracking=0.55, weight=500)
    return silver(im).resize((w, h), Image.LANCZOS)


def dialog_bg(w=1920, h=1080):
    small = Image.new('RGB', (48, 27))
    px = small.load()
    for y in range(27):
        for x in range(48):
            d = min(1.0, math.hypot((x - 24) / 24.0, (y - 11) / 14.0))
            v = 4 + 14 * (1 - d) ** 1.4
            px[x, y] = (int(v), int(v + 1.5), int(v + 3.5))
    return small.resize((w, h), Image.BICUBIC)


def issues_panel(w, h, header=120):
    im = Image.new('RGB', (w, h), (10, 11, 14))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w - 1, header], fill=(18, 20, 25))
    d.line([(0, header), (w, header)], fill=(70, 77, 86), width=2)
    d.rectangle([0, 0, w - 1, h - 1], outline=(46, 51, 58), width=2)
    s = 2
    m = Image.new('L', (w * s, header * s), 0)
    md = ImageDraw.Draw(m)
    wordmark(md, w * s / 2.0, header * s / 2.0, header * s * 0.5)
    logo = silver(m).resize((w, header), Image.LANCZOS)
    mask = m.resize((w, header), Image.LANCZOS)
    im.paste(logo, (0, 0), mask)
    return im


def issues_button(focused, w=132, h=64):
    s = 4
    base = Image.new('RGBA', (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    box = [3 * s, 3 * s, (w - 4) * s, (h - 4) * s]
    if focused:
        d.rounded_rectangle(box, radius=14 * s, fill=(210, 217, 223, 255))
        fill = (8, 9, 11, 255)
    else:
        d.rounded_rectangle(box, radius=14 * s, fill=(20, 22, 27, 255), outline=(110, 118, 128, 255), width=2 * s)
        fill = (205, 212, 219, 255)
    t = Image.new('L', base.size, 0)
    text(ImageDraw.Draw(t), 'CLOSE', w * s / 2.0, h * s / 2.0, 22 * s, tracking=0.12, weight=700)
    base.paste(Image.new('RGBA', base.size, fill), (0, 0), t)
    return base.resize((w, h), Image.LANCZOS)


def issues_badge(label, state, selected, w=443, h=173):
    s = 2
    img = Image.new('RGBA', (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([2 * s, 2 * s, (w - 3) * s, (h - 3) * s], radius=12 * s, fill=(6, 7, 9, 190))
    if selected:
        d.rounded_rectangle([2 * s, 2 * s, (w - 3) * s, (h - 3) * s], radius=12 * s, outline=(190, 198, 206, 255),
                            width=2 * s)
    cx, cy, r = 76 * s, h * s / 2.0, 54 * s
    disc = Image.new('L', img.size, 0)
    ImageDraw.Draw(disc).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    img.paste(silver(disc, box=(0, int(cy - r), 0, int(cy + r))).convert('RGBA'), (0, 0), disc)
    num = Image.new('L', img.size, 0)
    size = 66 if len(label) <= 1 else 56 if len(label) == 2 else 44
    text(ImageDraw.Draw(num), label, cx, cy, size * s, weight=700)
    img.paste(Image.new('RGBA', img.size, (8, 9, 11, 255)), (0, 0), num)
    lay = Image.new('L', img.size, 0)
    ld = ImageDraw.Draw(lay)
    word = state.upper()
    tw = text(ld, word + ' ', 150 * s, 62 * s, 30 * s, tracking=0.03, weight=700, left=True)
    img.paste(Image.new('RGBA', img.size, (214, 220, 226, 255)), (0, 0), lay)
    lay = Image.new('L', img.size, 0)
    ld = ImageDraw.Draw(lay)
    text(ld, 'ISSUES', 150 * s + tw, 62 * s, 30 * s, tracking=0.03, weight=700, left=True)
    text(ld, 'READ THE %s ISSUES' % word, 150 * s, 104 * s, 18 * s, tracking=0.03, weight=500, left=True)
    text(ld, 'FOR JOI', 150 * s, 130 * s, 18 * s, tracking=0.03, weight=500, left=True)
    img.paste(Image.new('RGBA', img.size, (255, 255, 255, 255)), (0, 0), lay)
    return img.resize((w, h), Image.LANCZOS)


def badge_label(name):
    if name == 'default':
        return '?'
    if name.endswith('plus'):
        return name[:-4] + '+'
    return name


# ------------------------------------------------------------------------------------------ job runner
def save(img, rel):
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if rel.endswith('.jpg'):
        img.convert('RGB').save(path, quality=92, optimize=True, subsampling=0)
    else:
        img.save(path, optimize=True)
    return path


# sites JOI added itself (folder name = lower-case site name, as the Movies menu looks it up)
SITES = [('watchpornx', 'WATCHPORNX'), ('fullxcinema', 'FULLXCINEMA'), ('paradisehill', 'PARADISEHILL'),
         ('classicadultcinema', 'CLASSICADULTCINEMA'), ('perverzija', 'PERVERZIJA')]


def run(groups, preview=None):
    made = {}
    if 'addons' in groups:
        made['plugin.video.joi/icon.png'] = logo_tile()
        made['plugin.video.joi/fanart.jpg'] = fanart()
        made['script.joi.artwork/icon.png'] = logo_tile('ARTWORK')
        made['script.joi.artwork/fanart.jpg'] = fanart('ARTWORK')
        made['script.joi.scrapers/icon.png'] = logo_tile('SCRAPERS')
        made['repository.joi/icon.png'] = logo_tile('REPOSITORY')
        made['repository.joi/fanart.jpg'] = fanart('REPOSITORY')
    if 'modules' in groups:
        made['script.module.echo/icon.png'] = glyph_tile(g_layers, 'ECHO')
        made['script.module.echo/fanart.jpg'] = fanart('ECHO')
        made['script.module.nemzzy/icon.png'] = glyph_tile(g_layers, 'NEMZZY')
        made['script.module.nemzzy/fanart.jpg'] = fanart('NEMZZY')
    if 'sites' in groups:
        for folder, caption in SITES:
            made['script.joi.artwork/resources/art/%s/icon.png' % folder] = glyph_tile(g_movies, caption)
            made['script.joi.artwork/resources/art/%s/fanart.jpg' % folder] = fanart(caption)
    if 'main' in groups:
        base = 'script.joi.artwork/resources/art/main/'
        made[base + 'icon.png'] = logo_tile()
        for name, fn in sorted(MENU.items()):
            made[base + name + '.png'] = glyph_tile(fn)
    if 'dialog' in groups:
        made['script.joi.artwork/resources/art/dialog/bg.jpg'] = dialog_bg()
    if 'issues' in groups:
        base = 'script.joi.artwork/resources/pyxbmct/issues/'
        made[base + 'tbg.png'] = issues_panel(1074, 885)
        made[base + 'bg.png'] = issues_panel(1074, 509)
        made[base + 'close.png'] = issues_button(False)
        made[base + 'closef.png'] = issues_button(True)
        for sel in ('selected', 'not-selected'):
            for state in ('open', 'closed'):
                folder = os.path.join(ART, 'pyxbmct', 'issues', 'numbers', sel, state)
                for f in sorted(os.listdir(folder)):
                    made[base + 'numbers/%s/%s/%s' % (sel, state, f)] = issues_badge(
                        badge_label(f[:-4]), state, sel == 'selected')
    for rel, img in made.items():
        save(img, rel)
    print('wrote %d images' % len(made))
    if preview:
        os.makedirs(preview, exist_ok=True)
        sheet(preview, made)


def sheet(folder, made):
    def tiles(keys, cols, w, name):
        keys = [k for k in keys if k in made]
        if not keys:
            return
        rows = (len(keys) + cols - 1) // cols
        im = Image.new('RGB', (cols * (w + 8) + 8, rows * (w + 8) + 8), (58, 60, 66))
        for i, k in enumerate(keys):
            t = made[k].convert('RGBA')
            t.thumbnail((w, w))
            im.paste(t, (8 + (i % cols) * (w + 8), 8 + (i // cols) * (w + 8)), t)
        im.save(os.path.join(folder, name))
    tiles([k for k in made if '/art/main/' in k], 7, 170, 'main.png')
    tiles([k for k in made if k.endswith('icon.png') and '/art/' not in k], 4, 200, 'addons.png')
    tiles([k for k in made if k.endswith('fanart.jpg') or k.endswith('bg.jpg')], 3, 420, 'fanart.png')
    tiles([k for k in made if 'issues/' in k and 'numbers' not in k], 2, 480, 'issues.png')
    badge = [k for k in made if 'numbers/' in k and ('/5.png' in k or '/10plus.png' in k or 'default' in k)]
    tiles(badge, 3, 440, 'badges.png')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--only', default='addons,modules,main,dialog,issues,sites')
    ap.add_argument('--preview')
    a = ap.parse_args()
    run(set(a.only.split(',')), a.preview)


if __name__ == '__main__':
    main()
