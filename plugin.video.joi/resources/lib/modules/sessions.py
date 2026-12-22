# -*- coding: utf-8 -*-
"""
Sign-in sessions for sites that ask for an age check (UK Online Safety Act) or a login.

JOI cannot do an age check for you. You do it once on the site, in a browser, as yourself; this module
keeps the cookie the site gives you and sends it, together with the same User-Agent, on JOI's requests
to that one site. Nothing here fakes or skips a check.

* store      sessions.json in the add-on data folder: {"sessions": {host: {cookie, ua, saved, expired}},
             "gated": {host: time}}  (cookies are as private as passwords; they are never logged)
* hook       install() adds the saved cookie/User-Agent to every requests call that goes to a saved site,
             notices pages that are an age gate, and turns the generic "No Content Found" into a message
             that says what is actually wrong
* menus      tag(): "(sign-in needed)" next to sites known to be gated and not signed in
"""
import os
import re
import json
import time
import threading

from kodi_six import xbmc, xbmcvfs
import kodi
import log_utils

try: translatePath = xbmcvfs.translatePath
except Exception: translatePath = xbmc.translatePath

PATH = os.path.join(translatePath(kodi.datafolder), 'sessions.json')
GATE_FRESH = 14 * 86400            # a "gated" mark older than this is ignored
GATE_RECENT = 20                   # seconds: a gate page this recent explains an empty list
_lock = threading.Lock()
_installed = False
_recent = {'host': None, 'at': 0, 'reason': None}
_notified = set()
_map = {'n': -1, 'by_mode': {}}


# --------------------------------------------------------------------------- store
def _load():
    try:
        with open(PATH, 'rb') as f: data = json.loads(f.read().decode('utf-8'))
    except Exception: data = {}
    data.setdefault('sessions', {}); data.setdefault('gated', {})
    return data


def _save(data):
    try:
        folder = os.path.dirname(PATH)
        if not os.path.exists(folder): os.makedirs(folder)
        with open(PATH + '.tmp', 'wb') as f: f.write(json.dumps(data, indent=1).encode('utf-8'))
        os.replace(PATH + '.tmp', PATH)
        try: os.chmod(PATH, 0o600)
        except Exception: pass
    except Exception as e:
        log_utils.log('sessions: could not save %s :: %s' % (PATH, e), log_utils.LOGERROR)


def host_of(url):
    """'https://www.Pornhub.com/x' -> 'pornhub.com'"""
    try:
        from six.moves.urllib.parse import urlparse
        h = (urlparse(url if '//' in url else '//' + url).hostname or '').lower()
    except Exception: h = ''
    return h[4:] if h.startswith('www.') else h


def _match(table, host):
    """Entry of `table` whose key is the host or a parent domain of it."""
    for key in table:
        if host == key or host.endswith('.' + key): return key
    return None


def parse_curl(text):
    """A browser's "Copy as cURL" -> (cookie, user_agent), or (None, None) when the text is not one."""
    t = (text or '').replace('\\\n', ' ').replace('^\n', ' ')
    if 'curl' not in t[:40].lower(): return None, None
    cookie = ua = None
    for m in re.finditer(r"""(?:-H|--header)\s+(['"])(.*?)\1""", t, re.S):
        name, _, val = m.group(2).partition(':')
        if name.strip().lower() == 'cookie': cookie = val.strip()
        elif name.strip().lower() == 'user-agent': ua = val.strip()
    m = re.search(r"""(?:-b|--cookie)\s+(['"])(.*?)\1""", t, re.S)
    if m and not cookie: cookie = m.group(2).strip()
    return cookie, ua


def clean_cookie(text):
    """Accepts 'a=b; c=d', a copied 'Cookie: a=b' header line, or several lines. Returns 'a=b; c=d' or ''."""
    text = re.sub(r'(?im)^\s*cookie:\s*', '', text or '')
    pairs = []
    for part in re.split(r'[;\n\r]+', text):
        part = part.strip()
        if '=' not in part: continue
        k, v = part.split('=', 1)
        k = k.strip()
        if not re.match(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$", k): continue
        if k.lower() in ('path', 'domain', 'expires', 'max-age', 'secure', 'httponly', 'samesite'): continue
        pairs.append('%s=%s' % (k, re.sub(r'[\x00-\x1f\x7f]', '', v.strip())))
    return '; '.join(pairs)[:8000]


def save_session(host, cookie, ua=''):
    cookie = clean_cookie(cookie)
    if not cookie: return False
    ua = re.sub(r'[^\x20-\x7e]', '', ua or '')[:300]
    with _lock:
        data = _load()
        h = host_of(host)
        entry = {'cookie': cookie, 'ua': ua, 'saved': int(time.time()), 'expired': False}
        if 'direct' in data['sessions'].get(h, {}):
            entry['direct'] = data['sessions'][h]['direct']     # keep the user's proxy choice for this site
        data['sessions'][h] = entry
        data['gated'].pop(host_of(host), None)
        _save(data)
    return True


def remove_session(host):
    with _lock:
        data = _load(); data['sessions'].pop(host, None); _save(data)


def is_direct(host):
    """True when requests to this saved site skip the proxy (default: yes -- the cookie was most
    likely issued to your normal connection, and sites often tie it to that address)."""
    s = _load()['sessions']
    key = _match(s, host_of(host))
    return bool(key) and s[key].get('direct', True) is not False


def set_direct(host, direct):
    with _lock:
        data = _load()
        key = _match(data['sessions'], host_of(host))
        if key:
            data['sessions'][key]['direct'] = bool(direct)
            _save(data)


def direct_hosts():
    """Saved sites that skip the proxy.  Used by vpnproxy as an extra bypass list."""
    return [k for k, v in _load()['sessions'].items() if v.get('direct', True) is not False]


def clear_gates():
    with _lock:
        data = _load(); data['gated'] = {}; _save(data)


def all_sessions():
    return _load()['sessions']


def get_session(host):
    s = _load()['sessions']
    key = _match(s, host)
    return (key, s[key]) if key else (None, None)


def mark_gate(host, gated=True):
    host = host_of(host)
    if not host: return
    with _lock:
        data = _load()
        if gated: data['gated'][host] = int(time.time())
        else: data['gated'].pop(host, None)
        key = _match(data['sessions'], host)
        if gated and key: data['sessions'][key]['expired'] = True
        _save(data)


def status(host):
    """'ok' signed in | 'expired' signed in but gated again | 'needed' gated and no sign-in | '' nothing known."""
    data = _load()
    key = _match(data['sessions'], host)
    if key: return 'expired' if data['sessions'][key].get('expired') else 'ok'
    gk = _match(data['gated'], host)
    if gk and time.time() - data['gated'][gk] < GATE_FRESH: return 'needed'
    return ''


# --------------------------------------------------------------------------- the request hook
def _cookie_pairs(cookie):
    for part in cookie.split(';'):
        if '=' in part:
            k, v = part.split('=', 1)
            yield k.strip(), v.strip()


def _age_gate(text):
    reason = log_utils.blocked_reason(text)
    return reason if reason and 'age verification' in reason else None


def _challenge(r):
    """A Cloudflare "checking your browser" page: only a real browser can pass it, then JOI reuses that cookie."""
    try:
        if r.status_code not in (403, 429, 503): return None
        if 'challenge' in (r.headers.get('cf-mitigated') or '').lower(): return 'browser check'
        t = (r.text or '')[:30000]
        if re.search(r'<title>\s*Just a moment|/cdn-cgi/challenge-platform|cf-chl-|Checking your browser', t, re.I): return 'browser check'
    except Exception: pass
    return None


def install():
    global _installed
    if _installed: return
    _installed = True
    try:
        import requests.sessions
        orig = requests.sessions.Session.request

        def request(self, method, url, *args, **kwargs):
            host = host_of(url if isinstance(url, str) else str(url))
            key, sess = get_session(host) if host else (None, None)
            if sess:
                try:
                    for k, v in _cookie_pairs(sess['cookie']):
                        self.cookies.set(k, v, domain='.' + key, path='/')
                    if sess.get('ua'):
                        h = dict(kwargs.get('headers') or {})
                        for existing in [x for x in h if x.lower() == 'user-agent']: del h[existing]
                        h['User-Agent'] = sess['ua']
                        kwargs['headers'] = h
                except Exception as e:
                    log_utils.log('sessions: could not attach sign-in for %s :: %s' % (host, e), log_utils.LOGDEBUG)
            r = orig(self, method, url, *args, **kwargs)
            try:
                if host and _challenge(r):
                    _recent.update(host=host, at=time.time(), reason='browser check')
                    log_utils.log('sessions: %s answered with a Cloudflare browser check (HTTP %s)' % (host, r.status_code), log_utils.LOGINFO)
            except Exception: pass
            try:
                if not kwargs.get('stream') and 'html' in (r.headers.get('Content-Type') or '').lower():
                    reason = _age_gate((r.text or '')[:60000])
                    if reason and (r.status_code in (401, 403, 451) or len(r.text or '') < 90000):
                        _recent.update(host=host, at=time.time(), reason=reason)
            except Exception: pass
            return r

        requests.sessions.Session.request = request
    except Exception as e:
        log_utils.log('sessions: could not install request hook :: %s' % e, log_utils.LOGERROR)

    # saved sign-ins keep using the normal connection when the JOI proxy is on (per-site toggle in Manage saved sign-ins)
    try:
        import vpnproxy
        vpnproxy.add_bypass_provider(direct_hosts)
    except Exception as e:
        log_utils.log('sessions: proxy bypass not registered :: %s' % e, log_utils.LOGDEBUG)

    # "No Content Found" / "Scraping Error" right after a gate page: say what is wrong
    try:
        real_notify = kodi.notify

        def notify(header=None, msg='', duration=2000, sound=None, icon_path=None):
            try:
                if (msg.startswith(('Scraping Error', 'No Content Found', 'No Menu Items Found'))
                        and _recent['host'] and time.time() - _recent['at'] < GATE_RECENT):
                    host = _recent['host']
                    mark_gate(host, True)
                    st = status(host)
                    what = 'a browser check' if _recent.get('reason') == 'browser check' else 'an age check'
                    msg = ('%s: your sign-in has expired. JOI Settings > Sign-in' % host if st == 'expired'
                           else '%s needs %s. JOI Settings > Sign-in' % (host, what))
                    duration = max(duration, 7000)
            except Exception: pass
            return real_notify(header, msg, duration, sound, icon_path)
        kodi.notify = notify
    except Exception as e:
        log_utils.log('sessions: could not wrap notify :: %s' % e, log_utils.LOGERROR)


# --------------------------------------------------------------------------- menus
def _scraper_modes():
    """{menu_mode: base_domain} for every scraper module that has been loaded."""
    import sys
    mods = [m for n, m in list(sys.modules.items()) if n.startswith('scrapers.') and m is not None]
    if len(mods) != _map['n']:
        by = {}
        for m in mods:
            mm, bd = getattr(m, 'menu_mode', None), getattr(m, 'base_domain', None)
            if mm is not None and bd: by[str(mm)] = host_of(bd)
        _map['n'], _map['by_mode'] = len(mods), by
    return _map['by_mode']


def tag(name, item):
    """Add a short note to a scraper's entry in a menu."""
    try:
        if item.get('url') or not item.get('folder', True): return name
        host = _scraper_modes().get(str(item.get('mode')))
        if not host: return name
        st = status(host)
        if st == 'needed': return name + ' [COLOR yellow](sign-in needed)[/COLOR]'
        if st == 'expired': return name + ' [COLOR orange](sign in again)[/COLOR]'
    except Exception: pass
    return name


def known_sites():
    """Sorted list of site hosts JOI has scrapers for (what the sign-in screens offer)."""
    import sys
    hosts = set()
    for n, m in list(sys.modules.items()):
        if n.startswith('scrapers.') and m is not None and getattr(m, 'base_domain', None):
            hosts.add(host_of(m.base_domain))
    try:
        import scrapers, importlib
        for n in scrapers.__all__:
            try: m = importlib.import_module('scrapers.%s' % n)
            except Exception: continue
            if getattr(m, 'base_domain', None): hosts.add(host_of(m.base_domain))
    except Exception: pass
    hosts.discard('')
    return sorted(hosts)
