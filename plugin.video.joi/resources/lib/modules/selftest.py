# -*- coding: utf-8 -*-
"""
JOI scraper self-test  (Settings > Developer > Test all scrapers).

Walks every scraper the way a person would -- site, menu, list of videos, search, play -- and writes
one PASS / FAIL line per step to kodi.log, plus a copy in
userdata/addon_data/plugin.video.joi/selftest.txt.  Every line starts with "JOI SELFTEST" so it is easy to find.

Nothing is shown or played: directory listings are captured instead of drawn, notifications are
suppressed, playback is intercepted, and Watch History is left alone.
"""
from kodi_six import xbmc, xbmcaddon, xbmcgui, xbmcplugin, xbmcvfs
from six import PY2
import os
import re
import sys
import time
import importlib
import traceback

import kodi
import log_utils
import client
from resources.lib.modules import utils
from resources.lib.modules import history

try: from six.moves.urllib.parse import urlparse
except Exception: from urlparse import urlparse

translatePath = xbmc.translatePath if PY2 else xbmcvfs.translatePath

TAG = 'JOI SELFTEST'
REQ_TIMEOUT = 15            # seconds; real requests allow 30 and a dead site would take forever
SEARCH_TERM = 'amateur'
PLAY_MODES = ('801', '803', '810')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/72.0.3626.121 Safari/537.36'
_MISSING = object()
_gate_hint = {}     # scraper -> (its front page looked like an age gate, base address)


# --------------------------------------------------------------------------- reporting
class _Report(object):
    def __init__(self):
        self.lines = []
        folder = translatePath(kodi.datafolder)
        try:
            if not os.path.exists(folder): os.makedirs(folder)
        except Exception: pass
        self.path = os.path.join(folder, 'selftest.txt')

    def write(self, msg, level=None):
        msg = '%s %s' % (TAG, msg)
        self.lines.append(msg)
        log_utils.log(msg, level if level is not None else log_utils.LOGINFO)

    def save(self):
        try:
            with open(self.path, 'wb') as f:
                f.write(('\n'.join(self.lines) + '\n').encode('utf-8', 'replace'))
        except Exception as e:
            log_utils.log('%s could not write %s :: %s' % (TAG, self.path, e), log_utils.LOGERROR)


def _short(text, n=160):
    text = re.sub(r'\s+', ' ', str(text)).strip()
    return text if len(text) <= n else text[:n] + '...'


def _hide_query(url):
    """Resolved video links carry session tokens; keep the host and path only."""
    url = str(url)
    head, sep, tail = url.partition('|')
    head = head.split('?')[0]
    return _short(head, 110) + (' (+headers)' if sep else '')


# --------------------------------------------------------------------------- capturing instead of showing
class _Cap(object):
    def __init__(self):
        self.reset()

    def reset(self):
        self.items = []
        self.played = []
        self.notes = []

    def build(self, items=None, *args, **kwargs):
        try: self.items.extend([i for i in (items or []) if isinstance(i, dict)])
        except Exception: pass

    def add_item(self, handle=-1, url='', listitem=None, isFolder=False, totalItems=0):
        self.items.append({'name': '', 'url': url, 'mode': '', 'folder': bool(isFolder)})
        return True

    def add_items(self, handle=-1, items=None, totalItems=0):
        for it in items or []:
            try: self.add_item(handle, it[0], it[1], it[2])
            except Exception: pass
        return True

    def resolved(self, handle=-1, succeeded=True, listitem=None):
        try: self.played.append(listitem.getPath())
        except Exception: self.played.append('')

    def notify(self, header=None, msg='', duration=2000, sound=None, icon_path=None):
        self.notes.append(str(msg))


class _Player(object):
    """Stands in for xbmc.Player so resolvers 'play' into the capture instead of starting a video."""
    cap = None

    def __init__(self, *args, **kwargs):
        pass

    def play(self, item='', listitem=None, windowed=False, startpos=-1):
        if _Player.cap is not None:
            _Player.cap.played.append(str(item))

    def __getattr__(self, name):
        return lambda *a, **k: False


class _Patched(object):
    def __init__(self, cap):
        self.cap = cap
        self.undo = []

    def _set(self, obj, name, value):
        old = getattr(obj, name, _MISSING)
        try:
            setattr(obj, name, value)
            self.undo.append((obj, name, old))
        except Exception as e:
            log_utils.log('%s could not patch %s :: %s' % (TAG, name, e), log_utils.LOGDEBUG)

    def __enter__(self):
        cap = self.cap
        real_build = utils.buildDir
        for mod in list(sys.modules.values()):
            try:
                if mod is not None and getattr(mod, 'buildDirectory', None) is real_build:
                    self._set(mod, 'buildDirectory', cap.build)
            except Exception: pass
        self._set(utils, 'buildDir', cap.build)
        self._set(kodi, 'notify', cap.notify)

        real_request = client.request
        def request(url, *args, **kwargs):
            # timeout is the 15th parameter of client.request; only add it when the caller did not
            if len(args) < 14:
                try: t = float(kwargs.get('timeout', 30))
                except (TypeError, ValueError): t = 30.0
                kwargs['timeout'] = min(t, REQ_TIMEOUT)
            return real_request(url, *args, **kwargs)
        self._set(client, 'request', request)

        # dialogs that ask which link/quality to use: answer "first" so the test is not left waiting
        pick_first = lambda *a, **k: 0
        for d in (getattr(kodi, 'dialog', None), ):
            if d is not None: self._set(d, 'select', pick_first)
        self._set(xbmcgui.Dialog, 'select', pick_first)
        noop = lambda *a, **k: None
        self._set(xbmcplugin, 'endOfDirectory', noop)
        self._set(xbmcplugin, 'setContent', noop)
        self._set(xbmcplugin, 'addSortMethod', noop)
        self._set(xbmcplugin, 'setPluginCategory', noop)
        self._set(xbmcplugin, 'addDirectoryItem', cap.add_item)
        self._set(xbmcplugin, 'addDirectoryItems', cap.add_items)
        self._set(xbmcplugin, 'setResolvedUrl', cap.resolved)
        self._set(xbmc, 'Player', _Player)
        _Player.cap = cap
        self._set(history, 'addHistory', noop)
        try:
            from resources.lib.modules import moviesites
            self._set(moviesites, 'AUTO', True)          # never wait on a selection dialog
        except Exception: pass
        return self

    def __exit__(self, *exc):
        _Player.cap = None
        for obj, name, old in reversed(self.undo):
            try:
                if old is _MISSING: delattr(obj, name)
                else: setattr(obj, name, old)
            except Exception: pass
        self.undo = []
        try: xbmc.executebuiltin('Dialog.Close(busydialog)')
        except Exception: pass
        return False


def _dispatch(mode, **queries):
    """Run a mode exactly as Kodi would. Returns None when it ran, or a short reason it did not."""
    queries = dict((k, str(v)) for k, v in queries.items())
    try:
        utils.url_dispatcher.dispatch(str(mode), queries)
        return None
    except SystemExit:
        return 'stopped itself (quit)'          # scrapers do this after reporting an error
    except Exception as e:
        return '%s: %s' % (type(e).__name__, _short(e, 140))


# --------------------------------------------------------------------------- one scraper
def _check_site(base):
    """Returns (ok, text, detail, reachable)."""
    import requests
    t0 = time.time()
    try:
        r = requests.get(base, headers={'User-Agent': UA}, timeout=REQ_TIMEOUT, allow_redirects=True)
    except Exception as e:
        return False, '', '%s: %s' % (type(e).__name__, _short(e, 120)), False
    secs = time.time() - t0
    text = r.text or ''
    title = re.search(r'<title[^>]*>(.*?)</title>', text, re.S | re.I)
    title = _short(title.group(1), 80) if title else 'no title'
    detail = 'HTTP %s in %.1fs, title: %s' % (r.status_code, secs, title)
    try:
        want, got = urlparse(base).netloc.lower().replace('www.', ''), urlparse(r.url).netloc.lower().replace('www.', '')
        if want != got: detail += ', REDIRECTS TO %s' % got
    except Exception: pass
    block = log_utils.blocked_reason(text)
    if r.status_code >= 400: return False, text, '%s%s' % (detail, ' (%s)' % block if block else ''), True
    # A page that only *looks* like a gate is a warning here; the menu and list steps decide for real
    if block: detail += '  [WARNING: looks like "%s" but this alone is not a failure]' % block
    return True, text, detail, True


def _pick_folder(items, allowed, prefer):
    folders = [i for i in items if i.get('folder') and str(i.get('mode')) in allowed
               and not re.search(r'next|search|back', str(i.get('name', '')), re.I)]
    for i in folders:
        if str(i.get('mode')) == prefer: return i
    return folders[0] if folders else None


def _test_scraper(name, cap, rep):
    """Returns (failed_steps, passed_steps)."""
    failed, passed = [], []

    def ok(step, msg):
        passed.append(step); rep.write('[%s] %-6s PASS  %s' % (name, step, msg))

    def bad(step, msg):
        failed.append(step); rep.write('[%s] %-6s FAIL  %s' % (name, step, msg), log_utils.LOGERROR)

    def info(step, msg):
        rep.write('[%s] %-6s skip  %s' % (name, step, msg))

    try:
        mod = importlib.import_module('scrapers.%s' % name)
    except Exception as e:
        bad('import', '%s: %s' % (type(e).__name__, _short(e, 200)))
        rep.write(traceback.format_exc().strip().splitlines()[-3:][0], log_utils.LOGERROR)
        return failed, passed

    base = getattr(mod, 'base_domain', None)
    menu_mode = getattr(mod, 'menu_mode', getattr(mod, 'pic_men_mode', None))          # 8muses is a picture site
    content_mode = getattr(mod, 'content_mode', getattr(mod, 'pic_con_mode', getattr(mod, 'comics_mode', None)))
    if not (base and menu_mode is not None and content_mode is not None):
        info('import', 'helper module, not a site')
        return failed, passed

    # 1. is the site there
    site_ok, _text, detail, reachable = _check_site(base)
    _why = log_utils.blocked_reason(_text)
    _gate_hint[name] = (bool(_why and 'age verification' in _why), base)
    (ok if site_ok else bad)('site', '%s  %s' % (base, detail))
    if not reachable:
        info('menu', 'not tried, site unreachable')
        return failed, passed

    # 2. main menu
    log_utils.log('%s [%s] menu' % (TAG, name), log_utils.LOGDEBUG)
    cap.reset(); log_utils.BLOCKED = None
    err = _dispatch(menu_mode, url=base)
    items = list(cap.items)
    if items:
        ok('menu', '%d items' % len(items))
    else:
        bad('menu', 'no items; %s%s' % (err or 'returned nothing', ('; ' + cap.notes[-1]) if cap.notes else ''))
        return failed, passed

    # 3. open categories until videos show up
    allowed = set(str(getattr(mod, n)) for n in ('menu_mode', 'content_mode', 'pic_men_mode', 'pic_con_mode') if hasattr(mod, n))
    trail, videos, cur, err = ['menu'], [], items, None
    for depth in range(3):
        videos = [i for i in cur if not i.get('folder')]
        if videos: break
        nxt = _pick_folder(cur, allowed, str(content_mode))
        if not nxt: break
        trail.append(_short(nxt.get('name') or nxt.get('url'), 40))
        cap.reset(); log_utils.BLOCKED = None
        err = _dispatch(nxt.get('mode'), url=nxt.get('url', ''), name=nxt.get('name', ''))
        cur = list(cap.items)
    else:
        videos = [i for i in cur if not i.get('folder')]
    if videos:
        ok('list', '%d videos (%s)' % (len(videos), ' > '.join(trail)))
    else:
        why = err or ('only folders' if cur else 'returned nothing')
        if log_utils.BLOCKED: why += '; ' + log_utils.BLOCKED
        if cap.notes: why += '; ' + cap.notes[-1]
        bad('list', 'no videos (%s); %s' % (' > '.join(trail), why))

    # 4. search
    if getattr(mod, 'search_tag', 0) == 1 and getattr(mod, 'search_base', None):
        cap.reset(); log_utils.BLOCKED = None
        try:
            n = mod.content(mod.search_base % SEARCH_TERM, True)
            n = int(n)
            (ok if n else bad)('search', '%d results for "%s"' % (n, SEARCH_TERM))
        except SystemExit:
            bad('search', 'stopped itself (quit)')
        except Exception as e:
            bad('search', '%s: %s' % (type(e).__name__, _short(e, 160)))
    else:
        info('search', 'site has no search')

    # 5. play: resolve the first video to a real stream (nothing is started)
    if not videos:
        info('play', 'no video to try')
        return failed, passed
    vid = videos[0]
    mode = str(vid.get('mode'))
    if mode not in PLAY_MODES and mode != str(getattr(mod, 'player_mode', '')):
        info('play', 'items are not videos (mode %s)' % mode)
        return failed, passed
    page = str(vid.get('url', '')).split('|SPLIT|')[0]
    cap.reset(); log_utils.BLOCKED = None
    err = _dispatch(mode, url=vid.get('url', ''), name=vid.get('name') or 'selftest')
    links = [p for p in cap.played if p and p.split('|')[0] != page]
    if links:
        ok('play', _hide_query(links[0]))
    else:
        why = err or 'no stream found'
        if cap.played: why = 'only the page address came back (no stream found)'
        if cap.notes: why += '; ' + _short(cap.notes[-1], 90)
        bad('play', '%s  [page: %s]' % (why, _hide_query(page)))
    return failed, passed


# --------------------------------------------------------------------------- entry point
@utils.url_dispatcher.register('900')
def run():
    dialog = xbmcgui.Dialog()
    import scrapers
    names = sorted(n for n in scrapers.__all__ if n not in ('adapter', 'kvs'))
    if not dialog.yesno('Test all scrapers',
                        'This opens every site, its menu, a list of videos, a search and one video link, '
                        'for %d scrapers. It can take 10 minutes or more, and nothing is played.[CR][CR]'
                        'Results go to kodi.log (search for JOI SELFTEST) and to selftest.txt in the add-on data folder.[CR][CR]Start now?' % len(names)):
        return

    rep = _Report()
    cap = _Cap()
    versions = []
    for addon_id in ('plugin.video.joi', 'script.joi.scrapers', 'script.module.echo'):
        try: versions.append('%s %s' % (addon_id, xbmcaddon.Addon(addon_id).getAddonInfo('version')))
        except Exception: pass
    rep.write('===== START %s | %d scrapers | Kodi %s | %s' % (time.strftime('%Y-%m-%d %H:%M'), len(names), xbmc.getInfoLabel('System.BuildVersion').split(' ')[0], ', '.join(versions)))

    progress = xbmcgui.DialogProgress()
    progress.create('JOI scraper test', 'Starting...')
    results, cancelled = {}, False
    t_start = time.time()
    with _Patched(cap):
        for n, name in enumerate(names):
            if progress.iscanceled():
                cancelled = True
                break
            pct = int(100 * n / float(len(names)))
            msg = '%s  (%d of %d)' % (name, n + 1, len(names))
            if PY2: progress.update(pct, msg)
            else: progress.update(pct, msg)
            rep.write('--- %s' % name)
            t0 = time.time()
            try:
                failed, passed = _test_scraper(name, cap, rep)
            except Exception:
                failed, passed = ['crash'], []
                rep.write('[%s] test crashed :: %s' % (name, traceback.format_exc().strip().splitlines()[-1]), log_utils.LOGERROR)
            results[name] = (failed, passed)
            rep.write('[%s] RESULT %s  (%.0fs)' % (name, 'FAIL: ' + ', '.join(failed) if failed else 'PASS', time.time() - t0),
                      log_utils.LOGERROR if failed else None)
    progress.close()

    from resources.lib.modules import sessions
    needs_signin = []
    for n, (f, p) in results.items():
        hint, base_ = _gate_hint.get(n, (False, None))
        if not base_: continue
        if hint and ('menu' in f or 'list' in f):
            sessions.mark_gate(base_, True); needs_signin.append(n)      # shown as "(sign-in needed)" in the menus
        elif not hint and 'site' not in f:
            sessions.mark_gate(base_, False)
    good = sorted(n for n, (f, p) in results.items() if not f and p)
    broken = sorted((n, f) for n, (f, p) in results.items() if f)
    rep.write('===== SUMMARY: %d passed, %d failed%s, %d minutes' % (len(good), len(broken), ' (cancelled)' if cancelled else '', (time.time() - t_start) / 60))
    skipped = sorted(n for n, (f, p) in results.items() if not f and not p)
    if skipped: rep.write('NOT TESTED (helper modules): %s' % ', '.join(skipped))
    rep.write('PASSED: %s' % (', '.join(good) or 'none'))
    rep.write('FAILED: %s' % (', '.join('%s (%s)' % (n, '+'.join(f)) for n, f in broken) or 'none'),
              log_utils.LOGERROR if broken else None)
    if needs_signin: rep.write('NEEDS SIGN-IN (age check, see Settings > Sign-in): %s' % ', '.join(sorted(needs_signin)))
    rep.write('===== END')
    rep.save()

    text = ('%d scrapers passed, %d failed%s.[CR][CR]' % (len(good), len(broken), ' (stopped early)' if cancelled else ''))
    if broken:
        text += 'Failed: ' + ', '.join('%s' % n for n, f in broken[:25]) + ('...' if len(broken) > 25 else '') + '[CR][CR]'
    text += 'Upload kodi.log (or %s) so the failures can be fixed.' % rep.path
    dialog.ok('Scraper test finished', text)
