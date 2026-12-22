# -*- coding: utf-8 -*-
"""
Shared engine for the full-length movie sites:
WatchPornX, FullXCinema, ParadiseHill, ClassicAdultCinema and Perverzija.

Each scraper in script.joi.scrapers is a thin file that builds a Site from here. A Site knows how to read
its listing pages, categories and next-page link, and how to find a playable stream on a video page.
Playback is mode 820.  Scraper logic follows the open-source Cumination site modules (GPL).
"""
from kodi_six import xbmc, xbmcgui, xbmcplugin, xbmcvfs
from six import PY2
from six.moves.urllib.parse import urljoin, urlparse, urlencode, quote_plus
import os
import re
import json
import base64
import hashlib

import client
import kodi
import log_utils
import resolveurl
import requests
from resources.lib.modules import utils
from resources.lib.modules import helper
from resources.lib.modules import history
from resources.lib.modules import lover
from resources.lib.modules import playerfinder

try:
    from html import unescape
except ImportError:                                   # python 2
    from HTMLParser import HTMLParser
    unescape = HTMLParser().unescape

translatePath = xbmc.translatePath if PY2 else xbmcvfs.translatePath
buildDirectory = utils.buildDir                       # CODE BY NEMZZY AND ECHO (patched by the self-test)
dialog = xbmcgui.Dialog()

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
FLAGS = re.DOTALL | re.IGNORECASE
SITES = {}
AUTO = False        # the scraper self-test sets this so nothing waits on a selection dialog
CAT = '|CAT|'       # category lists travel as  <list key>|CAT|<url>


class Fail(Exception):
    """A readable reason a video could not be found."""


def clean(text):
    return re.sub(r'\s+', ' ', unescape(str(text or ''))).strip()


def get(url, referer=None):
    return client.request(url, referer=referer or None) or ''


def fetch(url, referer=None, headers=None, session=None):
    """Always-fresh request for player/API pages (client.request may cache)."""
    h = {'User-Agent': UA}
    if referer: h['Referer'] = referer
    if headers: h.update(headers)
    r = (session or requests).get(url, headers=h, timeout=20)
    r.raise_for_status()
    return r.text


def hdr(referer):
    return '|' + urlencode({'User-Agent': UA, 'Referer': referer})


# --------------------------------------------------------------------------- the Site
class Site(object):
    def __init__(self, name, filename, base, menu_mode, content_mode, menu_items, list_items, next_url, cats, resolve):
        self.name, self.filename, self.base = name, filename, base
        self.menu_mode, self.content_mode = menu_mode, content_mode
        self.menu_items = menu_items          # [(label, url, 'list' | <cats key>)]
        self.list_items = list_items          # f(html, url) -> [(page, name, img, duration)]
        self.next_url = next_url              # f(html, url) -> url or None
        self.cats = cats                      # {key: f(url) -> ([(url, name, img)], next_url or None)}
        self.resolve = resolve                # f(page) -> result dict (see play_mode)
        SITES[filename] = self

    def art(self, what):
        return translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/%s' % (self.filename, what)))


def menu(S, url=None):
    lover.checkupdates()
    fanart = S.art('fanart.jpg')
    dirlst = []
    if url and url.rstrip('/') != S.base.rstrip('/') and CAT in url:
        key, real = url.split(CAT, 1)
        try:
            found, nxt = S.cats[key](real)
        except Exception as e:
            log_utils.log('Fatal Error in %s:: Error: %s' % (S.name, str(e)), log_utils.LOGERROR)
            kodi.notify(msg='Fatal Error', duration=4000, sound=True)
            quit()
        for page, name, img in found:
            dirlst.append({'name': clean(name), 'url': page, 'mode': S.content_mode, 'icon': img or S.art('icon.png'), 'fanart': fanart, 'folder': True})
        if nxt:
            dirlst.append({'name': kodi.giveColor('Next Page -->', 'white'), 'url': key + CAT + nxt, 'mode': S.menu_mode,
                           'icon': translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/main/next.png')), 'fanart': fanart, 'folder': True})
    else:
        for label, page, kind in S.menu_items:
            if kind == 'list': dirlst.append({'name': kodi.giveColor(label, 'white'), 'url': page, 'mode': S.content_mode, 'icon': S.art('icon.png'), 'fanart': fanart, 'folder': True})
            else: dirlst.append({'name': kodi.giveColor(label, 'white'), 'url': kind + CAT + page, 'mode': S.menu_mode, 'icon': S.art('icon.png'), 'fanart': fanart, 'folder': True})
    if dirlst: buildDirectory(dirlst)
    else:
        kodi.notify(msg='No Menu Items Found')
        quit()


YEAR = None      # set by the Browse-by-year search: keep only titles that carry this year


def content(S, url, searched=False):
    html, items = '', []
    try:
        html = get(url, S.base)
        items = S.list_items(html, url)
        if YEAR: items = [i for i in items if re.search(r'(?<!\d)%s(?!\d)' % YEAR, i[1])]
        if not items and not searched:
            log_utils.log('Scraping Error in %s:: Content of request: %s' % (S.name, str(html)[:1000]), log_utils.LOGERROR)
            kodi.notify(msg='Scraping Error: Info Added To Log File', duration=6000, sound=True)
    except Exception as e:
        if not searched:
            log_utils.log('Fatal Error in %s:: Error: %s' % (S.name, str(e)), log_utils.LOGERROR)
            kodi.notify(msg='Fatal Error', duration=4000, sound=True)
            quit()
        return '0'

    fanart = S.art('fanart.jpg')
    dirlst = []
    for page, name, img, duration in items:
        try:
            desc = ('[COLOR yellow]Video Length :: [/COLOR]' + duration) if duration else clean(name)
            dirlst.append({'name': clean(name), 'url': page + '|SPLIT|' + S.filename, 'mode': 820, 'icon': img, 'fanart': fanart, 'description': desc, 'folder': False})
        except Exception as e:
            log_utils.log('Error adding menu item. %s:: Error: %s' % (S.name, str(e)), log_utils.LOGERROR)
    if dirlst: buildDirectory(dirlst, stopend=True, isVideo=True, isDownloadable=True)
    else:
        if not searched:
            kodi.notify(msg='No Content Found')
            quit()

    if searched: return str(len(items))

    try:
        nxt = S.next_url(html, url)
        if nxt: helper.scraper().get_next_page(S.content_mode, nxt + '|GOT_URL', None, S.filename)
    except Exception as e:
        log_utils.log('Error getting next page for %s :: Error: %s' % (S.name, str(e)), log_utils.LOGERROR)



def _diag(html, page):
    """When no player is found, log what the page does contain so the scraper can be fixed from the log."""
    try:
        bits = re.findall(r'<(?:iframe|video|source|embed)\b[^>]*>', html or '', re.I)
        bits += re.findall(r'<[^>]+(?:player|data-servers|data-src|data-video)[^>]*>', html or '', re.I)[:12]
        bits += ['SCRIPT ' + u for u in re.findall(r'<script[^>]+src="([^"]+)"', html or '', re.I)[:12]]
        log_utils.log('No player on %s (page %d bytes) :: %s' % (page, len(html or ''), ' || '.join(b[:260] for b in bits[:25]) or 'no player-like tags at all'), log_utils.LOGDEBUG)
    except Exception: pass

# --------------------------------------------------------------------------- playing (mode 820)
@utils.url_dispatcher.register('820', ['url'], ['name', 'iconimage'])
def play_mode(url, name=None, iconimage=None):
    page, _, tag = url.partition('|SPLIT|')
    S = SITES.get(tag)
    if S is None:
        host = '.'.join(urlparse(page).netloc.split('.')[-2:])
        S = next((s for s in SITES.values() if host and host in s.base), None)
    name = re.sub(r'\[.+?\]', '', name or 'Unknown').strip() or 'Unknown'
    iconimage = iconimage or kodi.addonicon
    kodi.busy()
    try:
        if S is None: raise Fail('Unknown site')
        try:
            res = S.resolve(page)
            _play_result(S, res, page, name, iconimage)
        except SystemExit:
            raise
        except Exception as first:
            # the site's own lookup failed (layout change?): look at everything the page can carry a video in
            log_utils.log('%s lookup failed on %s (%s: %s); trying the generic player finder' % (S.name, page, type(first).__name__, first), log_utils.LOGINFO)
            if not _generic(S, page, name, iconimage): raise first
    except SystemExit:
        raise
    except Exception as e:
        kodi.idle()
        log_utils.log('Could not find a stream on %s :: %s :: %s' % (page, type(e).__name__, str(e)), log_utils.LOGERROR)
        kodi.notify(msg=str(e) if isinstance(e, Fail) else 'Could not find a playable link', duration=6000, sound=True)
        quit()


def _alive(url, referer):
    """Does this media link answer? (a ranged request, so nothing is downloaded)"""
    try:
        r = requests.get(url, headers={'User-Agent': UA, 'Referer': referer, 'Range': 'bytes=0-1'}, stream=True, timeout=10)
        ok = r.status_code in (200, 206)
        r.close()
        return ok
    except Exception:
        return False


def _generic(S, page, name, icon):
    """Last resort for any of these sites; True once something started playing."""
    html = get(page, S.base)
    resolvable = lambda u: bool(resolveurl.HostedMediaFile(u).valid_url())
    tried = 0
    for kind, value, ref in playerfinder.find(page, html, lambda u, r: fetch(u, r), resolvable):
        tried += 1
        if kind == 'direct':
            if not AUTO and not _alive(value, ref): continue
            res = {'direct': value + hdr(ref)}
        else:
            res = {'hosters': [(urlparse(value).netloc, value)]}
        try:
            _play_result(S, res, page, name, icon)
            log_utils.log('Generic player finder played %s from %s' % (kind, value[:120]), log_utils.LOGINFO)
            return True
        except SystemExit:
            raise
        except Exception as e:
            log_utils.log('Generic player finder: %s %s failed :: %s' % (kind, value[:120], e), log_utils.LOGDEBUG)
    log_utils.log('Generic player finder found nothing usable on %s (%d candidates). Page held: %s' % (page, tried, playerfinder.describe(html)), log_utils.LOGERROR)
    return False


def _record(page, name, icon, site):
    try:
        if kodi.get_setting('history_setting') == 'true':
            history.delEntry(page)
            history.addHistory(name, page, site.title(), icon)
    except Exception as e:
        log_utils.log('Could not record history for %s :: %s' % (page, e), log_utils.LOGERROR)


def _play_url(S, u, page, name, icon):
    from resources.lib.modules import player
    player.play(u, name, icon, page, S.filename)


def _pick(labels, heading='Select a link.'):
    if AUTO or len(labels) < 2: return 0
    kodi.idle()
    i = dialog.select(heading, [kodi.giveColor(l, 'white', True) for l in labels])
    if i < 0:
        kodi.notify(msg='No option selected.')
        quit()
    return i


def _first_resolved(entries):
    """entries = [(label, link or callable returning a link)].  The chosen one is tried first, the rest as fallbacks."""
    i = _pick([e[0] for e in entries])
    for label, link in entries[i:] + entries[:i]:
        try:
            if callable(link): link = link()
            if not link: continue
            if link.startswith('//'): link = 'https:' + link
            if not resolveurl.HostedMediaFile(link).valid_url(): continue
            u = resolveurl.HostedMediaFile(link).resolve()
            if u: return u
        except Exception as e:
            log_utils.log('Link %s failed :: %s' % (label, e), log_utils.LOGDEBUG)
    return None


def _play_result(S, res, page, name, icon):
    if 'direct' in res:
        return _play_url(S, res['direct'], page, name, icon)
    if 'hosters' in res:
        u = _first_resolved(res['hosters'])
        if not u: raise Fail('None of the video hosts would resolve')
        return _play_url(S, u, page, name, icon)
    if 'parts' in res:                                    # one movie in several files
        parts = res['parts']
        i = 0
        if len(parts) > 1 and not AUTO:
            i = _pick(['Play all parts'] + [p[0] for p in parts], 'Multiple videos found')
        if i == 0 and len(parts) > 1:
            pl = xbmc.PlayList(xbmc.PLAYLIST_VIDEO); pl.clear()
            for label, link in parts:
                liz = xbmcgui.ListItem('%s - %s' % (name, label)); liz.setArt({'thumb': icon}); pl.add(link, liz)
            _record(page, name, icon, S.filename)
            kodi.idle()
            return xbmc.Player().play(pl)
        label, link = parts[i - 1] if len(parts) > 1 else parts[0]
        return _play_url(S, link, page, name if len(parts) < 2 else '%s - %s' % (name, label), icon)
    if 'hls' in res:                                      # signed HLS that needs inputstream.adaptive
        if not xbmc.getCondVisibility('System.AddonIsEnabled(inputstream.adaptive)') and not AUTO:
            raise Fail('Install and enable InputStream Adaptive to play this site')
        url, ref = res['hls'], res['referer']
        liz = xbmcgui.ListItem(name); liz.setArt({'thumb': icon}); liz.setPath(url)
        liz.setProperty('inputstream', 'inputstream.adaptive')
        liz.setProperty('inputstream.adaptive.manifest_type', 'hls')
        heads = urlencode({'User-Agent': UA, 'Referer': ref})
        liz.setProperty('inputstream.adaptive.manifest_headers', heads)
        liz.setProperty('inputstream.adaptive.stream_headers', heads)
        liz.setMimeType('application/vnd.apple.mpegurl'); liz.setContentLookup(False)
        _record(page, name, icon, S.filename)
        kodi.idle()
        return xbmc.Player().play(url, liz, False)
    raise Fail('No playable link found')


# --------------------------------------------------------------------------- AES-CBC decrypt (ClassicAdultCinema encrypts its player data)
def _make_tables():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = (p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q = (q ^ (q << 1)) & 0xFF; q = (q ^ (q << 2)) & 0xFF; q = (q ^ (q << 4)) & 0xFF
        if q & 0x80: q ^= 0x09
        rot = lambda x, n: ((x << n) | (x >> (8 - n))) & 0xFF
        sbox[p] = (q ^ rot(q, 1) ^ rot(q, 2) ^ rot(q, 3) ^ rot(q, 4) ^ 0x63) & 0xFF
        if p == 1: break
    sbox[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(sbox): inv[v] = i
    return sbox, inv


_SBOX, _INV = _make_tables()


def _xtime(a):
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1


def _gmul(a, b):
    r = 0
    while b:
        if b & 1: r ^= a
        a, b = _xtime(a), b >> 1
    return r


_M9, _M11, _M13, _M14 = [[_gmul(i, k) for i in range(256)] for k in (9, 11, 13, 14)]


def _expand(key):
    nk = len(key) // 4
    w = [list(bytearray(key[4 * i:4 * i + 4])) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nk + 7)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = [_SBOX[b] for b in t[1:] + t[:1]]; t[0] ^= rcon; rcon = _xtime(rcon)
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w


def aes_cbc_decrypt(key, iv, data):
    w = _expand(key)
    nr = len(key) // 4 + 6
    out, prev = bytearray(), bytearray(iv)
    for off in range(0, len(data), 16):
        block = bytearray(data[off:off + 16])
        s = list(block)
        for i in range(16): s[i] ^= w[4 * nr + i // 4][i % 4]
        for rnd in range(nr - 1, -1, -1):
            s = [s[(i % 4) + 4 * (((i // 4) - (i % 4)) % 4)] for i in range(16)]        # inverse shift rows
            s = [_INV[b] for b in s]
            for i in range(16): s[i] ^= w[4 * rnd + i // 4][i % 4]
            if rnd:                                                                      # inverse mix columns
                for c in range(0, 16, 4):
                    a0, a1, a2, a3 = s[c:c + 4]
                    s[c:c + 4] = [_M14[a0] ^ _M11[a1] ^ _M13[a2] ^ _M9[a3], _M9[a0] ^ _M14[a1] ^ _M11[a2] ^ _M13[a3],
                                  _M13[a0] ^ _M9[a1] ^ _M14[a2] ^ _M11[a3], _M11[a0] ^ _M13[a1] ^ _M9[a2] ^ _M14[a3]]
        out += bytearray(s[i] ^ prev[i] for i in range(16))
        prev = block
    return bytes(out)


# --------------------------------------------------------------------------- WatchPornX
def watchpornx(menu_mode, content_mode):
    base = 'https://watchpornx.com/'

    def list_items(html, url):
        found = re.findall(r'<article class="card".+?href="([^"]+)".+?(?:data-lazy-src=|\ssrc=)"([^"]+\.jpg[^"]*)"\salt="Watch\s([^"]+)".+?class="card__q">([^>]+)</span.+?class="card__dur">([^>]+)</span', html, FLAGS)
        return [(p, '%s (%s)' % (clean(n), clean(y)), i, clean(d)) for p, i, n, y, d in found]

    def next_url(html, url):
        m = re.search(r'<a\s*class="next page-numbers"\s*href="([^"]+)', html, FLAGS)
        return m.group(1).replace('&#038;', '&') if m else None

    def chips(url):
        out = []
        for pg in ('', '?pg=2', '?pg=3'):
            try: h = get(url + pg, base)
            except Exception: break
            for page, name, cnt in re.findall(r'class="chip"\shref="([^"]+)">([^>]+)<small>(.+?)<', h, FLAGS):
                out.append((page, '%s (%s)' % (clean(name), clean(cnt)), ''))
        return out, None

    def cards(url):
        h = get(url, base)
        out = []
        for href, inner in re.findall(r'<a\s+class="tcard"\s+href="([^"]+)"[^>]*>(.*?)</a>', h, FLAGS):
            img = re.search(r'src="([^"]+\.jpg[^"]*)"', inner, re.I); alt = re.search(r'alt="([^"]+)"', inner, re.I)
            bold = re.search(r'<b>([^<]+)</b>', inner, re.I); cnt = re.search(r'<small>([^<]+)</small>', inner, re.I)
            name = (alt.group(1) if alt else '') or (bold.group(1) if bold else '')
            out.append((href, '%s (%s)' % (clean(name), clean(cnt.group(1) if cnt else '')), img.group(1) if img else ''))
        nxt = re.search(r'<a\s+class="next\spage-numbers"\s+href="([^"]+)"', h, FLAGS)
        return out, (nxt.group(1).replace('&#038;', '&') if nxt else None)

    def resolve(page):
        s = requests.Session(); s.headers['User-Agent'] = UA
        html = fetch(page, session=s)
        tag = re.search(r'<div[^>]+class="hlm[^>]*>', html)
        if not tag: _diag(html, page); raise Fail('Player not found on the page')
        attrs = dict(re.findall(r'(\w[\w-]*)="([^"]*)"', tag.group(0)))
        raw = re.search(r'data-servers="([^"]+)"', html)
        try: servers = json.loads(raw.group(1).replace('&quot;', '"')) if raw else []
        except ValueError: servers = []
        if not servers: raise Fail('No servers listed for this movie')
        rest, post = attrs.get('data-rest', ''), int(attrs.get('data-post', '0') or 0)

        def link_for(sv):
            def go():
                if sv.get('u'): return sv['u']
                r = s.post(rest + 'link', json={'p': post, 'h': sv.get('h')}, timeout=20)
                return r.json().get('go', '')
            return go
        return {'hosters': [(sv.get('l', 'Server %d' % (n + 1)), link_for(sv)) for n, sv in enumerate(servers)]}

    menu_items = [('Movies', base + 'adult/x-movies', 'list'), ('Popular', base + 'adult/x-popular', 'list'),
                  ('Top Rated', base + 'adult/x-top-rated', 'list'), ('Latest', base + 'adult', 'list'),
                  ('Genres', base + 'adult/porn-genres', 'genres'), ('Studios', base + 'adult/studios', 'cards'),
                  ('Pornstars', base + 'adult/pornstars', 'cards'), ('Year', base + 'adult/porn-years', 'cards')]
    return Site('WatchPornX', 'watchpornx', base, menu_mode, content_mode, menu_items, list_items, next_url,
                {'genres': chips, 'cards': cards}, resolve)


# --------------------------------------------------------------------------- FullXCinema
def fullxcinema(menu_mode, content_mode):
    base = 'https://fullxcinema.com/'

    def list_items(html, url):
        html = html.split('>SHOULD WATCH<')[0]
        out = []
        for chunk in html.split('<article data-video-id')[1:]:
            page = re.search(r'<a href="([^"]+)"', chunk, FLAGS); name = re.search(r'title="([^"]+)"', chunk, FLAGS)
            img = re.search(r'data-main-thumb="([^"]+)"', chunk, FLAGS); dur = re.search(r'fa-clock-o"></i>([^<]+)<', chunk, FLAGS)
            if page and name: out.append((page.group(1), clean(name.group(1)), img.group(1) if img else '', clean(dur.group(1)) if dur else ''))
        return out

    def next_url(html, url):
        head = html.split('>SHOULD WATCH<')[0]
        m = re.search(r'href="([^"]+)"[^>]*>Next', head, FLAGS) if '>Next' in head else re.search(r'class="current".+?href="([^"]+)"', head, FLAGS)
        return m.group(1) if m else None

    def tags(url):
        h = get(url, base).split('title">Tags<')[-1].split('/section>')[0]
        return [(p, n, '') for p, n in re.findall(r'<a href="([^"]+)".+?aria-label="([^"]+)"', h, FLAGS)], None

    def resolve(page):
        html = get(page, base)
        m = re.search(r'player">\s*<iframe src="([^"]+)"', html, FLAGS)
        if not m: _diag(html, page); raise Fail('Player not found on the page')
        link = urljoin(page, m.group(1))
        if resolveurl.HostedMediaFile(link).valid_url():
            return {'hosters': [(urlparse(link).netloc, link)]}
        src = re.search(r'<source src="([^"]+)"', get(link, page), FLAGS)
        if not src: raise Fail('No video found in the player')
        return {'direct': urljoin(link, src.group(1)) + hdr(link)}

    return Site('FullXCinema', 'fullxcinema', base, menu_mode, content_mode,
                [('Latest', base + '?filter=latest', 'list'), ('Tags', base, 'tags')], list_items, next_url, {'tags': tags}, resolve)


# --------------------------------------------------------------------------- ParadiseHill
def paradisehill(menu_mode, content_mode):
    base = 'https://en.paradisehill.cc/'
    root = base[:-1]

    def list_items(html, url):
        return [(root + p, clean(n), root + i, '') for p, i, n in re.findall(r'class="item\s.+?href="([^"]+).+?src="([^"]+).+?name">([^<]+)', html, FLAGS)]

    def next_url(html, url):
        pag = re.search(r'(<ul\s*class="pagination".+?/ul>)', html, FLAGS)
        m = re.search(r'class="next"><a\s*href="([^"]+)"\s*data-page="(\d+)"', pag.group(1)) if pag else None
        return root + clean(m.group(1)) if m else None

    def cats(url):
        h = get(url, base)
        out = [(root + p, n, root + i) for p, n, i in re.findall(r'class="item".+?href="([^"]+).+?span>([^<]+).+?src="([^"]+)', h, FLAGS)]
        m = re.search(r'class="next"><a href="([^"]+)"\s*data-page="(\d+)"', h, FLAGS)
        return out, (root + m.group(1).replace('&amp;', '&') if m else None)

    def resolve(page):
        m = re.search(r'videoList = ([^;]+)', get(page, base), FLAGS)
        if not m: raise Fail('Video list not found on the page')
        lst = json.loads(m.group(1))
        parts = []
        for n, v in enumerate(lst):
            src = v['sources'][0]['src']
            src = ('https:' + src if src.startswith('//') else src) + hdr(page)
            parts.append(('Part %d/%d' % (n + 1, len(lst)), src))
        if not parts: raise Fail('No video parts listed')
        return {'parts': parts}

    return Site('ParadiseHill', 'paradisehill', base, menu_mode, content_mode,
                [('All Films', base + 'all/?sort=created_at', 'list'), ('Categories', base + 'categories/', 'cats'),
                 ('Studios', base + 'studios/?sort=title', 'cats'), ('Actors', base + 'actors/?sort=name', 'cats')],
                list_items, next_url, {'cats': cats}, resolve)


# --------------------------------------------------------------------------- ClassicAdultCinema
def classicadultcinema(menu_mode, content_mode):
    base = 'https://classicadultcinema.com/'

    def list_items(html, url):
        out = []
        for chunk in html.split('<div class="video-card">')[1:]:
            page = re.search(r'<a href="([^"]+)" class="video-thumb"', chunk, FLAGS); name = re.search(r'class="video-title">([^<]+)<', chunk, FLAGS)
            img = re.search(r'<img src="([^"]+)"', chunk, FLAGS); dur = re.search(r'class="video-duration">([^<]+)<', chunk, FLAGS)
            if page and name:
                out.append((urljoin(base, page.group(1)), clean(name.group(1)), urljoin(base, img.group(1)) if img else '', clean(dur.group(1)) if dur else ''))
        return out

    def next_url(html, url):
        m = re.search(r'aria-label="Pagination">.+?aria-current="page">.+?<a href="([^"]+)" class="page-link', html, FLAGS)
        return urljoin(url.split('?')[0], m.group(1).replace('&amp;', '&')) if m else None

    def cats(url):
        h = get(url, base)
        out = [(urljoin(base, p), n, urljoin(base, i)) for p, i, n in re.findall(r'<a href="([^"]+)" class="category-card".+?<img src="([^"]+)".+?<h3>([^<]+)</h3>', h, FLAGS)]
        m = re.search(r'<link rel="next" href="([^"]+)"', h, FLAGS)
        return out, (urljoin(base, m.group(1).replace('&amp;', '&')) if m else None)

    def resolve(page):
        html = get(page, base)
        m = re.search(r'<iframe[^>]+src="([^"]+)"', html, FLAGS)
        if m: embed = urljoin(page, m.group(1))
        else:                                    # the page no longer carries an iframe: its og:video meta names the player
            others = [f for f in playerfinder.scan(html, page)['frames'] if urlparse(f).netloc != urlparse(page).netloc]
            if not others: _diag(html, page); raise Fail('Player not found on the page')
            embed = next((f for f in others if '/e/' in f), others[0])
        sess = requests.Session()
        r = sess.get(embed, headers={'User-Agent': UA, 'Referer': page}, timeout=20)
        eh, embed = r.text, r.url            # the player host redirects (player.* -> the main site); work from where it ended up
        # The player now takes a POST with the page's wsToken (and an HMAC proof when the page sets a client seed)
        def conf(*names):
            for n in names:
                m = re.search(r"""(?:\b%s)["']?\s*[:=]\s*["']([^"']{6,})["']""" % n, eh, re.I)
                if m: return m.group(1)
        ws = conf('wsToken', 'ws_token', '_t', 'token')
        seed = conf('clientSeed', 'client_seed', 'seed', '_seed')
        if not ws or re.match(r'^[a-z]+(\.[a-z]+)+$', ws):
            inl = [l.strip()[:160] for l in re.findall(r'<script(?![^>]+src)[^>]*>(.*?)</script>', eh, FLAGS) for l in l.split('\n') if re.search(r'token|seed|\bws\b|turnstile|_bk|_dk', l, re.I)]
            log_utils.log('ClassicAdultCinema player page %s (%d bytes): no wsToken. Relevant lines: %s' % (embed, len(eh), ' || '.join(inl[:12]) or 'none'), log_utils.LOGERROR)
            raise Fail('Player layout changed')
        direct = 0
        heads = {'Content-Type': 'application/json', 'Origin': urlparse(embed).scheme + '://' + urlparse(embed).netloc}
        if seed:
            import hmac, time
            ts = str(int(time.time() * 1000))
            heads['X-GDP-TS'] = ts
            heads['X-GDP-Proof'] = hmac.new(seed.encode(), ('gdp-meta:%s|%s|%d' % (ws, ts, direct)).encode(), hashlib.sha256).hexdigest()
        r = sess.post(urljoin(embed, '/api/player/meta'), data=json.dumps({'token': ws, 'direct': direct}),
                      headers=dict({'User-Agent': UA, 'Referer': embed}, **heads), timeout=20)
        if r.status_code == 403 and 'turnstile' in r.text.lower():
            log_utils.log('ClassicAdultCinema asks for a Cloudflare Turnstile challenge before giving the stream (%s)' % r.text[:200], log_utils.LOGERROR)
            raise Fail('ClassicAdultCinema now requires a browser check (Turnstile); JOI cannot pass it')
        if r.status_code != 200 or 'meta' not in r.text:
            log_utils.log('ClassicAdultCinema meta POST gave %s :: %s' % (r.status_code, r.text[:300]), log_utils.LOGERROR)
            raise Fail('Player data not available')
        resp = r.json()
        if resp.get('_bk') and not resp.get('_dk'):
            log_utils.log('ClassicAdultCinema uses a blinded key (_bk) which JOI does not implement', log_utils.LOGERROR)
            raise Fail('Player uses a newer protection JOI cannot read')
        enc = base64.b64decode(resp['meta'])
        key = hashlib.sha256(resp['_dk'].encode('utf-8')).digest()
        dec = aes_cbc_decrypt(key, enc[:16], enc[16:])
        meta = json.loads(dec[:-bytearray(dec)[-1]].decode('utf-8'))
        su = meta.get('streamUrl')
        if not su:
            qf = meta.get('qualityFbwUrls') or {}
            su = next(iter(qf.values()), None) if qf else None
        if su:
            if isinstance(su, list): su = su[0] if su else ''
            if su: return {'direct': su + hdr(embed)}
        quality = meta.get('defaultQuality')
        stream = meta.get('cfStreamFallbacks', {}).get(quality, [])
        if not stream: stream = meta.get('cfStreamUrls', {}).get(quality) or meta.get('cfStreamUrl')
        if isinstance(stream, list): stream = stream[0] if stream else ''
        if stream: return {'direct': stream + hdr(embed)}
        return {'hosters': [('Embedded player', embed)]}

    return Site('ClassicAdultCinema', 'classicadultcinema', base, menu_mode, content_mode,
                [('Latest', base + 'videos/latest', 'list'), ('Categories', base + 'categories', 'cats')], list_items, next_url, {'cats': cats}, resolve)


# --------------------------------------------------------------------------- Perverzija
def perverzija(menu_mode, content_mode):
    base = 'https://tube.perverzija.com/'

    def list_items(html, url):
        out = []
        for v in html.split('class="video-listing-filter"')[-1].split('<div class="item-thumbnail">')[1:]:
            page = re.search(r'<a href="([^"]+)"', v, FLAGS); name = re.search(r'title="([^"]+)"', v, FLAGS)
            img = re.search(r'src="([^"]+)"', v, FLAGS); dur = re.search(r'time_dur">([^<]+)<', v, FLAGS)
            if page and name: out.append((page.group(1), clean(name.group(1)), img.group(1) if img else '', clean(dur.group(1)) if dur else ''))
        return out

    def next_url(html, url):
        m = re.search(r'label="Next\s*Page"\s*href="([^"]+)', html, FLAGS)
        return m.group(1) if m else None

    def lister(word):
        def f(url):
            h = get(url, base)
            return [(base + p, n, '') for p, n in re.findall(r'(%s/[^"]+)">\s+([^\)]+\))' % word, h, FLAGS)], None
        return f

    def stream(iframe, html):
        boot = re.search(r'''\bXSFTK\s*\.\s*boot\s*\(\s*['"]([^'"]+)['"]\s*,\s*['"]([^'"]+)['"]''', html)
        if boot:
            vid, vt = boot.groups()
            api = urljoin(iframe, '/player/proto_api.php')
            q = {'data': vid, 'vt': vt, 'op': 'key'}
            if len(fetch(api + '?' + urlencode(q), iframe, {'X-XS-P': '1'})) != 16: raise Fail('Could not start the playback session')
            q['op'] = 'manifest'
            if not fetch(api + '?' + urlencode(q), iframe): raise Fail('Could not start the playback session')
            q['op'] = 'castsign'
            cast = fetch(api + '?' + urlencode(q), iframe, {'X-XS-P': '1'}).strip()
            if not re.match(r'^[A-Za-z0-9_+./=-]{16,512}(?:~(?:\d{1,3}\.){2,3}\d{1,3})?$', cast): raise Fail('Could not create the playback session')
            q.update(op='castmaster', ct=cast)
            playlist_url = api + '?' + urlencode(q)
        else:
            vid = re.search(r'''\bvar\s+video_id\s*=\s*[`'"]([^`'"]+)''', html, re.I)
            loader = re.search(r'''\bvar\s+m3u8_loader_url\s*=\s*[`'"]([^`'"]+)''', html, re.I)
            if not vid or not loader: raise Fail('This player layout is not supported yet')
            playlist_url = urljoin(iframe, loader.group(1)) + vid.group(1)
        playlist = fetch(playlist_url, iframe)
        if not playlist.lstrip('﻿ \t\r\n').startswith('#EXTM3U'): raise Fail('No playable stream came back')
        best = playlist_url
        if not re.search(r'^#EXT-X-MEDIA:.*TYPE=AUDIO', playlist, re.I | re.M):          # keep a master that has separate audio
            links, info = {}, None
            for line in playlist.splitlines():
                line = line.strip()
                if line.upper().startswith('#EXT-X-STREAM-INF:'): info = line
                elif line and not line.startswith('#') and info:
                    res = re.search(r'RESOLUTION=\d+x(\d+)', info, re.I)
                    if res: links[int(res.group(1))] = urljoin(playlist_url, line)
                    info = None
            if links: best = links[max(links)]
        if '.m3u8' not in best.lower(): best += ('&' if '?' in best else '?') + 'filename=stream.m3u8'
        return best

    def resolve(page):
        html = get(page, base)
        m = re.search(r'''["']player-embed["'][^>]*>\s*<iframe\b[^>]*?\ssrc\s*=\s*["']([^"']+)''', html, FLAGS)
        if not m: raise Fail('No video player found')
        iframe = urljoin(page, m.group(1).replace('&amp;', '&'))
        if 'xtremestream' in (urlparse(iframe).hostname or '').lower():
            return {'hls': stream(iframe, fetch(iframe, page, {'Cache-Control': 'no-cache'})), 'referer': iframe}
        if resolveurl.HostedMediaFile(iframe).valid_url():
            return {'hosters': [(urlparse(iframe).netloc, iframe)]}
        raise Fail('This video host is not supported')

    return Site('Perverzija', 'perverzija', base, menu_mode, content_mode,
                [('Latest', base + 'page/1/', 'list'), ('Full Movies', base + 'full-movie/', 'list'), ('Tags', base + 'tags/', 'tag'),
                 ('Studios', base + 'studios/', 'studio'), ('Stars', base + 'stars/', 'stars')],
                list_items, next_url, {'tag': lister('tag'), 'studio': lister('studio'), 'stars': lister('stars')}, resolve)


# --------------------------------------------------------------------------- Browse by year (modes 660-662)
@utils.url_dispatcher.register('660', [], ['url'])
def year_decades(url=None):
    art = translatePath(os.path.join('special://home/addons/script.joi.artwork/resources/art/', 'main/movies.png'))
    dirlst = [{'name': kodi.giveColor(label, 'white'), 'url': str(start), 'mode': '661', 'icon': art, 'fanart': kodi.addonfanart, 'folder': True}
              for label, start in (('1960s', 1960), ('1970s  (golden age)', 1970), ('1980s  (golden age)', 1980), ('1990s', 1990), ('2000s', 2000), ('2010s', 2010), ('2020s', 2020))]
    buildDirectory(dirlst)


@utils.url_dispatcher.register('661', ['url'])
def year_list(url):
    start = int(url)
    art = translatePath(os.path.join('special://home/addons/script.joi.artwork/resources/art/', 'main/movies.png'))
    dirlst = [{'name': kodi.giveColor(str(y), 'white'), 'url': str(y), 'mode': '662', 'icon': art, 'fanart': kodi.addonfanart, 'folder': True}
              for y in range(start, min(start + 10, 2027))]
    buildDirectory(dirlst)


@utils.url_dispatcher.register('662', ['url'])
def year_search(url):
    """Search every full-length movie site for the year and keep only titles that carry it."""
    global YEAR
    from scrapers import __all__ as names
    import scrapers
    YEAR = url
    found, failed = 0, []
    for n in sorted(names):
        try:
            m = getattr(scrapers, n)
            if getattr(m, 'type', None) != 'movies' or getattr(m, 'search_tag', 0) != 1: continue
            got = m.content(m.search_base % quote_plus(url), True)
            found += int(got or 0)
        except Exception as e:
            failed.append(n)
            log_utils.log('Browse by year %s failed on %s :: %s' % (url, n, e), log_utils.LOGERROR)
    kodi.notify(msg='%d films from %s' % (found, url), duration=3000, sound=False)
    xbmcplugin.setContent(kodi.syshandle, 'videos')
    xbmcplugin.endOfDirectory(kodi.syshandle, cacheToDisc=True)
