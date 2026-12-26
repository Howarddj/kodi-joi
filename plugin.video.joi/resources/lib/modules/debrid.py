# -*- coding: utf-8 -*-
"""
JOI Debrid section (modes 700-709).  Kept apart from the website sources on purpose:
its own main-menu entry, its own search, its own settings tab, and nothing here touches the site scrapers.

Flow:  search a torrent index  ->  ask Premiumize / TorBox which results they already have cached
       ->  list those (instant, full-speed streams)  ->  pick one  ->  the debrid service gives back direct links
       ->  play the film (if a release holds several video files, you choose).

Needs your own account(s); API keys go in Settings > Debrid.  JOI never downloads the torrent itself.
"""
from kodi_six import xbmc, xbmcgui, xbmcvfs
from six import PY2
from six.moves.urllib.parse import quote_plus
import os
import re
import time

import requests

import kodi
import log_utils
from resources.lib.modules import utils

buildDirectory = utils.buildDir
translatePath = xbmc.translatePath if PY2 else xbmcvfs.translatePath
ART = translatePath(os.path.join('special://home/addons/script.joi.artwork/resources/art/', 'main/movies.png'))

PM = 'https://www.premiumize.me/api'
TB = 'https://api.torbox.app/v1/api'
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
VIDEO = ('.mkv', '.mp4', '.avi', '.m4v', '.mov', '.wmv', '.ts', '.m2ts', '.mpg', '.mpeg', '.divx', '.iso')
TRACKERS = ''.join('&tr=' + quote_plus(t) for t in (
    'udp://tracker.opentrackr.org:1337/announce', 'udp://open.stealth.si:80/announce',
    'udp://tracker.torrent.eu.org:451/announce', 'udp://exodus.desync.com:6969/announce'))

# searches worth starting from when you do not know what you want: classic eras and long-form releases
COLLECTIONS = (
    ('Golden age (1970s)', 'golden age 1970s'),
    ('Golden age (1980s)', 'golden age 1980s'),
    ('Vintage / classic', 'vintage classic'),
    ('VHS era features', 'vhs feature'),
    ('Full-length features', 'feature film'),
    ('Parody / story films', 'parody'),
)


class Fail(Exception):
    pass


def _key(name):
    return (kodi.get_setting(name) or '').strip()


def _log(msg, level=None):
    log_utils.log('Debrid: %s' % msg, level or log_utils.LOGINFO)


def _size(n):
    try:
        n = float(n)
    except Exception:
        return ''
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or unit == 'TB':
            return ('%.1f %s' % (n, unit)) if unit not in ('B', 'KB') else '%d %s' % (n, unit)
        n /= 1024.0


def _magnet(h, name=''):
    return 'magnet:?xt=urn:btih:%s&dn=%s%s' % (h.lower(), quote_plus(name or h), TRACKERS)


# --------------------------------------------------------------------------- Premiumize
def _pm(method, path, **kw):
    k = _key('pm_apikey')
    if not k: raise Fail('Premiumize API key not set (Settings > Debrid)')
    r = requests.request(method, PM + path, headers={'Authorization': 'Bearer ' + k, 'User-Agent': UA}, timeout=25, **kw)
    try:
        j = r.json()
    except Exception:
        raise Fail('Premiumize answered HTTP %s' % r.status_code)
    if j.get('status') != 'success':
        raise Fail('Premiumize: %s' % (j.get('message') or j.get('status') or 'error'))
    return j


def pm_cached(hashes):
    """-> set of hashes Premiumize already holds"""
    if not _key('pm_apikey') or not hashes: return set()
    out = set()
    for i in range(0, len(hashes), 90):
        part = hashes[i:i + 90]
        j = _pm('POST', '/cache/check', data={'items[]': [_magnet(h) for h in part]})
        for h, ok in zip(part, j.get('response') or []):
            if ok: out.add(h)
    return out


def pm_files(h, name=''):
    j = _pm('POST', '/transfer/directdl', data={'src': _magnet(h, name)})
    return [{'name': c.get('path') or '', 'size': c.get('size') or 0, 'link': c.get('stream_link') or c.get('link')}
            for c in j.get('content') or [] if c.get('link')]


def pm_add(h, name=''):
    _pm('POST', '/transfer/create', data={'src': _magnet(h, name)})


# --------------------------------------------------------------------------- TorBox
def _tb(method, path, **kw):
    k = _key('tb_apikey')
    if not k: raise Fail('TorBox API key not set (Settings > Debrid)')
    r = requests.request(method, TB + path, headers={'Authorization': 'Bearer ' + k, 'User-Agent': UA}, timeout=25, **kw)
    try:
        j = r.json()
    except Exception:
        raise Fail('TorBox answered HTTP %s' % r.status_code)
    if not j.get('success', True) and j.get('error'):
        raise Fail('TorBox: %s' % (j.get('detail') or j.get('error')))
    return j


def tb_cached(hashes):
    if not _key('tb_apikey') or not hashes: return set()
    out = set()
    for i in range(0, len(hashes), 50):
        part = hashes[i:i + 50]
        j = _tb('GET', '/torrents/checkcached', params={'hash': ','.join(part), 'format': 'list', 'list_files': 'false'})
        d = j.get('data')
        if isinstance(d, dict): d = list(d.keys()) if not any(isinstance(v, dict) and v.get('hash') for v in d.values()) else [v.get('hash') for v in d.values()]
        for e in d or []:
            h = e.get('hash') if isinstance(e, dict) else e
            if h: out.add(str(h).lower())
    return out


def tb_add(h, name='', only_cached=True):
    j = _tb('POST', '/torrents/createtorrent', data={'magnet': _magnet(h, name), 'seed': '1', 'add_only_if_cached': 'true' if only_cached else 'false'})
    d = j.get('data') or {}
    tid = d.get('torrent_id') or d.get('id')
    if not tid: raise Fail('TorBox did not accept the torrent')
    return tid


def tb_files(tid):
    j = _tb('GET', '/torrents/mylist', params={'id': tid, 'bypass_cache': 'true'})
    d = j.get('data')
    if isinstance(d, list): d = next((x for x in d if str(x.get('id')) == str(tid)), d[0] if d else {})
    return [{'name': f.get('name') or f.get('short_name') or '', 'size': f.get('size') or 0, 'id': f.get('id')} for f in (d or {}).get('files') or []]


def tb_link(tid, fid):
    r = requests.get(TB + '/torrents/requestdl', params={'token': _key('tb_apikey'), 'torrent_id': tid, 'file_id': fid, 'redirect': 'false'},
                     headers={'User-Agent': UA}, timeout=25)
    j = r.json()
    if not j.get('data'): raise Fail('TorBox gave no link (%s)' % (j.get('detail') or r.status_code))
    return j['data']


# --------------------------------------------------------------------------- torrent indexes
def _hash_ok(h):
    return bool(h) and re.fullmatch(r'[0-9a-fA-F]{40}', h) is not None


def idx_knaben(q):
    out = []
    for cats in ([5000000], None):    # the XXX category first; fall back to a plain title search
        body = {'search_type': '100%', 'search_field': 'title', 'query': q, 'order_by': 'seeders', 'order_direction': 'desc', 'size': 100, 'hide_unsafe': True}
        if cats: body['categories'] = cats
        r = requests.post('https://api.knaben.org/v1', json=body, headers={'User-Agent': UA}, timeout=25)
        for h in (r.json().get('hits') or []):
            hh = h.get('hash') or ''
            if not hh and h.get('magnetUrl'):
                m = re.search(r'btih:([0-9a-fA-F]{40})', h['magnetUrl']); hh = m.group(1) if m else ''
            if _hash_ok(hh):
                out.append({'title': h.get('title') or '', 'hash': hh.lower(), 'size': h.get('bytes') or 0, 'seeders': h.get('seeders') or 0, 'src': 'knaben'})
        if out: break
    return out


def idx_apibay(q):
    r = requests.get('https://apibay.org/q.php', params={'q': q, 'cat': 500}, headers={'User-Agent': UA}, timeout=25)
    out = []
    for h in r.json() or []:
        if _hash_ok(h.get('info_hash') or ''):
            out.append({'title': h.get('name') or '', 'hash': h['info_hash'].lower(), 'size': int(h.get('size') or 0), 'seeders': int(h.get('seeders') or 0), 'src': 'apibay'})
    return out


INDEXES = (('knaben', idx_knaben), ('apibay', idx_apibay))


def search_index(q):
    seen, out, failed = set(), [], []
    for name, fn in INDEXES:
        if kodi.get_setting('idx_' + name) == 'false': continue
        try:
            for r in fn(q):
                if r['hash'] in seen: continue
                seen.add(r['hash']); out.append(r)
        except Exception as e:
            failed.append(name)
            _log('index %s failed for %r :: %s' % (name, q, e), log_utils.LOGERROR)
    if not out and failed:
        raise Fail('Search sites unreachable: %s' % ', '.join(failed))
    return out


# --------------------------------------------------------------------------- menus
def _item(name, url, mode, folder=True, desc=''):
    return {'name': kodi.giveColor(name, 'white'), 'url': url, 'mode': mode, 'icon': ART, 'fanart': kodi.addonfanart, 'description': desc or name, 'folder': folder}


@utils.url_dispatcher.register('700')
def debrid_menu():
    have = [n for n, k in (('Premiumize', 'pm_apikey'), ('TorBox', 'tb_apikey')) if _key(k)]
    d = []
    if not have:
        d.append(_item('[COLOR yellow]Sign in with your phone (QR code)[/COLOR]', 'none', '709', False, 'Scan a QR code, paste your Premiumize / TorBox API key on your phone'))
    d += [
        _item('Search', '', '701', True, 'Search torrent indexes; only releases your debrid already has cached are listed'),
        _item('Classic and long-form collections', 'none', '702', True, 'Ready-made searches for classic and feature-length films'),
        _item('My Premiumize cloud', '', '704', True, 'Files already in your Premiumize account'),
        _item('My TorBox downloads', '', '705', True, 'Torrents already in your TorBox account'),
        _item('Sign in with your phone (QR code)', 'none', '709', False, 'Paste your API keys on your phone instead of typing them here'),
        _item('Debrid settings and account check', 'none', '706', False, 'API keys, minimum size, cached-only'),
    ]
    buildDirectory(d, cache=False)


@utils.url_dispatcher.register('702', [], ['url'])
def collections(url=None):
    buildDirectory([_item(label, q, '701') for label, q in COLLECTIONS], cache=False)


@utils.url_dispatcher.register('706', [], ['url'])
def settings_check(url=None):
    msgs = []
    for label, key, fn in (('Premiumize', 'pm_apikey', lambda: _pm('GET', '/account/info')), ('TorBox', 'tb_apikey', lambda: _tb('GET', '/user/me'))):
        if not _key(key):
            msgs.append('%s: no key' % label); continue
        try:
            fn(); msgs.append('%s: connected' % label)
        except Exception as e:
            msgs.append('%s: %s' % (label, e))
    kodi.notify(msg='  |  '.join(msgs), duration=6000, sound=False)
    xbmc.executebuiltin('Addon.OpenSettings(plugin.video.joi)')


def _end(items):
    buildDirectory(items, cache=False)


@utils.url_dispatcher.register('701', [], ['url'])
def search(url=None):
    term = url if url and url != 'none' else ''
    if not term:
        term = kodi.get_keyboard('Search debrid')
    if not term:
        quit()
    if not (_key('pm_apikey') or _key('tb_apikey')):
        kodi.notify(msg='Add a Premiumize or TorBox key in Settings > Debrid', duration=5000)
        quit()
    kodi.busy()
    try:
        found = search_index(term)
        minb = (int(kodi.get_setting('debrid_minsize') or 0)) * 1024 * 1024
        found = [r for r in found if not r['size'] or r['size'] >= minb]
        hashes = [r['hash'] for r in found][:150]
        pmc, tbc, errs = set(), set(), []
        for label, fn in (('Premiumize', pm_cached), ('TorBox', tb_cached)):
            try:
                got = fn(hashes)
                (pmc if label == 'Premiumize' else tbc).update(got)
            except Exception as e:
                errs.append(str(e)); _log('%s cache check failed :: %s' % (label, e), log_utils.LOGERROR)
        show_all = kodi.get_setting('debrid_uncached') == 'true'
        rows = []
        for r in found[:150]:
            p, t = r['hash'] in pmc, r['hash'] in tbc
            if not (p or t or show_all): continue
            tag = ('[COLOR lime]PM[/COLOR] ' if p else '') + ('[COLOR dodgerblue]TB[/COLOR] ' if t else '') or '[COLOR grey]not cached[/COLOR] '
            label = '%s%s  [COLOR grey](%s, %s seeds)[/COLOR]' % (tag, r['title'], _size(r['size']), r['seeders'])
            rows.append((0 if (p or t) else 1, -r['size'], label, r, p, t))
        rows.sort(key=lambda x: (x[0], x[1]))
        kodi.idle()
        if not rows:
            kodi.notify(msg=('No cached results. ' + (errs[0] if errs else 'Try other words, or turn on "Also list uncached" in Settings > Debrid')), duration=6000)
            quit()
        _end([_item(label, '%s|SPLIT|%d%d' % (r['hash'], int(p), int(t)), '703', False, r['title']) for _, _, label, r, p, t in rows])
    except SystemExit:
        raise
    except Exception as e:
        kodi.idle()
        _log('search %r failed :: %s' % (term, e), log_utils.LOGERROR)
        kodi.notify(msg=str(e) if isinstance(e, Fail) else 'Search failed', duration=6000)
        quit()


# --------------------------------------------------------------------------- playing
def _videos(files):
    minb = 80 * 1024 * 1024
    v = [f for f in files if f['name'].lower().endswith(VIDEO) and 'sample' not in f['name'].lower()]
    big = [f for f in v if f['size'] >= minb]
    return sorted(big or v, key=lambda f: -f['size'])


def _choose(files, title):
    v = _videos(files)
    if not v: raise Fail('No video files in this release')
    if len(v) == 1 or (v[0]['size'] > 1.8 * v[1]['size']): return v[0]
    labels = ['%s  (%s)' % (os.path.basename(f['name']), _size(f['size'])) for f in v]
    kodi.idle()
    i = kodi.dialog.select(title[:60], labels)
    if i < 0: quit()
    kodi.busy()
    return v[i]


def _play(url, name):
    kodi.idle()
    liz = xbmcgui.ListItem(name)
    liz.setArt({'thumb': ART})
    liz.setPath(url)
    xbmc.Player().play(url, liz, False)


@utils.url_dispatcher.register('703', ['url'], ['name', 'iconimage'])
def play_release(url, name=None, iconimage=None):
    h, _, flags = url.partition('|SPLIT|')
    title = re.sub(r'\[.+?\]', '', name or 'Release').strip() or 'Release'
    title = title.split('(')[0].strip() or title
    pm_ok, tb_ok = flags[:1] == '1', flags[1:2] == '1'
    order = []
    pref = kodi.get_setting('debrid_pref') or '0'
    seq = [('pm', pm_ok), ('tb', tb_ok)] if pref != '1' else [('tb', tb_ok), ('pm', pm_ok)]
    order = [p for p, ok in seq if ok]
    kodi.busy()
    try:
        if not order:
            # not cached anywhere: offer to queue it in whichever account is set up
            kodi.idle()
            have = [p for p, k in (('pm', 'pm_apikey'), ('tb', 'tb_apikey')) if _key(k)]
            if not have: raise Fail('No debrid key set')
            if not kodi.dialog.yesno('JOI Debrid', 'This release is not cached. Send it to your %s to download, then watch it from "My cloud" when ready?' % ('Premiumize' if have[0] == 'pm' else 'TorBox')):
                quit()
            if have[0] == 'pm': pm_add(h, title)
            else: tb_add(h, title, only_cached=False)
            kodi.notify(msg='Sent. Check My cloud in a while.', duration=5000, sound=False)
            quit()
        last = None
        for prov in order:
            try:
                if prov == 'pm':
                    f = _choose(pm_files(h, title), title)
                    _play(f['link'], title); return
                tid = tb_add(h, title, only_cached=True)
                f = _choose(tb_files(tid), title)
                _play(tb_link(tid, f['id']), title); return
            except SystemExit:
                raise
            except Exception as e:
                last = e
                _log('%s could not play %s :: %s' % (prov, h, e), log_utils.LOGERROR)
        raise last or Fail('Could not get a link')
    except SystemExit:
        raise
    except Exception as e:
        kodi.idle()
        kodi.notify(msg=str(e) if isinstance(e, Fail) else 'Could not play this release', duration=6000)
        quit()


# --------------------------------------------------------------------------- your own cloud
@utils.url_dispatcher.register('704', [], ['url'])
def pm_cloud(url=None):
    try:
        kodi.busy()
        j = _pm('GET', '/folder/list', params={'id': url} if url else None)
        rows = []
        for c in j.get('content') or []:
            if c.get('type') == 'folder':
                rows.append(_item('[COLOR gold]%s[/COLOR]' % c.get('name'), c.get('id'), '704'))
            elif (c.get('name') or '').lower().endswith(VIDEO):
                rows.append(_item('%s  [COLOR grey](%s)[/COLOR]' % (c.get('name'), _size(c.get('size'))), c.get('link') or '', '707', False))
        kodi.idle()
        if not rows:
            kodi.notify(msg='Nothing here', duration=3000, sound=False); quit()
        _end(rows)
    except SystemExit:
        raise
    except Exception as e:
        kodi.idle(); kodi.notify(msg=str(e) if isinstance(e, Fail) else 'Could not read Premiumize', duration=6000); quit()


@utils.url_dispatcher.register('707', ['url'], ['name'])
def play_link(url, name=None):
    _play(url, re.sub(r'\[.+?\]', '', name or 'Video').strip())


@utils.url_dispatcher.register('705', [], ['url'])
def tb_cloud(url=None):
    try:
        kodi.busy()
        if not url:
            j = _tb('GET', '/torrents/mylist', params={'bypass_cache': 'true'})
            rows = [_item('%s  [COLOR grey](%s)[/COLOR]' % (t.get('name'), _size(t.get('size'))), str(t.get('id')), '705')
                    for t in (j.get('data') or []) if t.get('download_finished') or t.get('cached')]
        else:
            rows = [_item('%s  [COLOR grey](%s)[/COLOR]' % (os.path.basename(f['name']), _size(f['size'])), '%s|SPLIT|%s' % (url, f['id']), '708', False)
                    for f in _videos(tb_files(url))]
        kodi.idle()
        if not rows:
            kodi.notify(msg='Nothing here', duration=3000, sound=False); quit()
        _end(rows)
    except SystemExit:
        raise
    except Exception as e:
        kodi.idle(); kodi.notify(msg=str(e) if isinstance(e, Fail) else 'Could not read TorBox', duration=6000); quit()


@utils.url_dispatcher.register('708', ['url'], ['name'])
def play_tb_file(url, name=None):
    try:
        tid, _, fid = url.partition('|SPLIT|')
        kodi.busy()
        _play(tb_link(tid, fid), re.sub(r'\[.+?\]', '', name or 'Video').strip())
    except SystemExit:
        raise
    except Exception as e:
        kodi.idle(); kodi.notify(msg=str(e) if isinstance(e, Fail) else 'Could not play', duration=6000); quit()


# --------------------------------------------------------------------------- phone sign-in (QR)
# Neither service offers JOI a "scan and approve" login, so the QR opens a small page on your phone, on your own Wi-Fi,
# where you paste each API key (copied from the account page, which is also linked there) instead of typing it with a remote.
_PAGE = u"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>JOI debrid sign-in</title><style>
body{font:16px/1.45 system-ui,sans-serif;margin:0;padding:18px;background:#111;color:#e8e8e8;max-width:640px}
h1{font-size:20px;margin:0 0 4px}h2{font-size:16px;margin:22px 0 6px;color:#9ab}a{color:#7cf}
input[type=text]{width:100%%;box-sizing:border-box;background:#1c1c1c;color:#eee;border:1px solid #444;border-radius:6px;padding:10px;font-size:15px}
button{margin-top:8px;padding:10px 16px;font-size:16px;border:0;border-radius:6px;background:#2a7;color:#fff}
.small{color:#999;font-size:13px}</style></head><body>
<h1>JOI debrid sign-in</h1><p class="small">Sent only to your Kodi on this Wi-Fi. The link works once and closes when you are done.</p>
<h2>Premiumize</h2>
<p>1. <a href="https://www.premiumize.me/account" target="_blank" rel="noreferrer">Open your Premiumize account</a>, copy the API key.<br>2. Paste it here.</p>
<form method="post" action="/save"><input type="hidden" name="t" value="%(token)s"><input type="hidden" name="p" value="pm">
<input type="text" name="key" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Premiumize API key"><button>Save Premiumize</button></form>
<h2>TorBox</h2>
<p>1. <a href="https://torbox.app/settings" target="_blank" rel="noreferrer">Open TorBox settings</a>, copy the API key.<br>2. Paste it here.</p>
<form method="post" action="/save"><input type="hidden" name="t" value="%(token)s"><input type="hidden" name="p" value="tb">
<input type="text" name="key" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="TorBox API key"><button>Save TorBox</button></form>
</body></html>"""
_DONE = u"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font:18px system-ui,sans-serif;background:#111;color:#e8e8e8;padding:24px}a{color:#7cf}</style></head>
<body><h2>%s</h2><p>%s</p></body></html>"""


def _check_key(provider, key):
    """Tries a key against its own service without touching the saved settings. Returns None when it works, else a reason."""
    try:
        if provider == 'pm':
            r = requests.get(PM + '/account/info', headers={'Authorization': 'Bearer ' + key, 'User-Agent': UA}, timeout=20).json()
            return None if r.get('status') == 'success' else (r.get('message') or 'Premiumize refused that key')
        r = requests.get(TB + '/user/me', headers={'Authorization': 'Bearer ' + key, 'User-Agent': UA}, timeout=20).json()
        return None if r.get('success') or r.get('data') else (r.get('detail') or 'TorBox refused that key')
    except Exception as e:
        return 'Could not reach the service (%s)' % e


@utils.url_dispatcher.register('709', [], ['url'])
def phone_login(url=None):
    import hmac, html, secrets, threading
    from six.moves import BaseHTTPServer
    from six.moves.urllib.parse import parse_qs, urlparse
    from resources.lib.modules import sessions_ui as ui
    token = secrets.token_urlsafe(18)
    ip = ui._lan_ip()
    done, result = threading.Event(), {'saved': []}
    names = {'pm': 'Premiumize', 'tb': 'TorBox'}
    setting = {'pm': 'pm_apikey', 'tb': 'tb_apikey'}

    class Handler(BaseHTTPServer.BaseHTTPRequestHandler):
        def log_message(self, *a): pass            # nothing about requests (or keys) goes to the log

        def _send(self, code, body):
            data = body.encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            self.wfile.write(data)

        def _ok(self, t):
            return bool(t) and hmac.compare_digest(str(t), token)

        def do_GET(self):
            q = parse_qs(urlparse(self.path).query)
            if not self._ok((q.get('t') or [''])[0]):
                return self._send(403, _DONE % ('Not allowed', 'Scan the QR code on the Kodi screen to open this page.'))
            self._send(200, _PAGE % {'token': html.escape(token)})

        def do_POST(self):
            try: n = int(self.headers.get('Content-Length') or 0)
            except ValueError: n = 0
            if n <= 0 or n > 4096:
                return self._send(413, _DONE % ('Too large', 'The key was empty or too long.'))
            form = parse_qs(self.rfile.read(n).decode('utf-8', 'replace'))
            one = lambda k: (form.get(k) or [''])[0].strip()
            if self.path.split('?')[0] != '/save' or not self._ok(one('t')):
                return self._send(403, _DONE % ('Not allowed', 'This link is no longer valid. Scan the QR code again.'))
            p, key = one('p'), one('key')
            if p not in names or not re.fullmatch(r'[A-Za-z0-9_\-.]{8,200}', key or ''):
                return self._send(400, _DONE % ('That does not look like an API key', 'Copy the key again and paste it, with nothing around it. <a href="javascript:history.back()">Back</a>'))
            bad = _check_key(p, key)
            if bad:
                return self._send(400, _DONE % ('%s did not accept that key' % names[p], '%s. <a href="javascript:history.back()">Back</a>' % html.escape(bad)))
            kodi.set_setting(setting[p], key)
            result['saved'].append(p)
            if len(set(result['saved'])) == 2: done.set()
            self._send(200, _DONE % ('%s saved' % names[p], 'It works. %s' % ('Both are set; you can close this tab.' if done.is_set() else 'Add the other one now if you use it, or close this tab and go back to Kodi.')))

    try:
        server = BaseHTTPServer.HTTPServer((ip, 0), BaseHTTPServer.BaseHTTPRequestHandler)
        port = server.server_address[1]; server.server_close()
        server = BaseHTTPServer.HTTPServer((ip, port), Handler)
    except Exception as e:
        xbmcgui.Dialog().ok('Debrid sign-in', 'Could not start the sign-in page on %s: %s' % (ip, e))
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    link = 'http://%s:%d/?t=%s' % (ip, port, token)
    qr_path, bg_path = ui._qr_png(link)
    lines = ['[B]Sign in to Premiumize / TorBox[/B]', '',
             '1. Scan the code (phone on the same Wi-Fi).',
             '2. Open the account page from the link, copy your API key.',
             '3. Paste it on the page and save. JOI checks it first.', '',
             'Closes when both are saved, or press Back.'] + ([] if qr_path else ['', link])
    win = ui._QRWindow(qr_path, bg_path, lines)
    win.show()
    monitor, t0 = xbmc.Monitor(), time.time()
    try:
        while not (done.is_set() or win.closed or monitor.abortRequested() or time.time() - t0 > ui.TIMEOUT):
            xbmc.sleep(250)
    finally:
        server.shutdown(); server.server_close()
        win.close(); del win
        for pth in (qr_path, bg_path):
            try:
                if pth: os.remove(pth)
            except Exception: pass
    if result['saved']:
        kodi.notify(msg='Saved: %s' % ', '.join(names[x] for x in dict.fromkeys(result['saved'])), duration=5000)
