# -*- coding: utf-8 -*-
"""
JOI proxy support.

Sends JOI's *website* requests (menus, searches, page scraping, link look-ups, ResolveURL) through
a proxy -- typically the HTTP proxy of a VPN client running on this machine -- while video playback
stays on the normal connection.  Playback is done by Kodi's own player, which never goes through
Python, so the heavy traffic does not touch the VPN unless you ask for it.

Settings (plugin.video.joi > Proxy / VPN):
    proxy_enabled    use the proxy for website requests
    proxy_url        http://host:port or http://user:pass@host:port  (HTTP/HTTPS proxies only)
    proxy_bypass     comma-separated domains that are never proxied (suffix match)
    proxy_downloads  also send JOI's file downloads through the proxy (default: direct)

How it works: install() is called once when a JOI plugin or the JOI service starts.  It wraps
requests' Session.request and urllib.request's proxy lookup, inside that Python interpreter only.
Both wrappers do nothing while the proxy is switched off.  Loopback and private-network addresses
are never proxied.
"""
from __future__ import absolute_import

import ipaddress
import threading
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

ADDON_ID = 'plugin.video.joi'
DEFAULT_URL = 'http://127.0.0.1:8888'
DEFAULT_BYPASS = 'github.com,githubusercontent.com'
_TTL = 5.0                      # seconds settings are cached for (the JOI service runs for days)
_WARN_LOG_EVERY = 60.0
_WARN_NOTIFY_EVERY = 300.0

_UNSET = object()
_state = {'t': 0.0, 'cfg': _UNSET, 'installed': False, 'warn_log': 0.0, 'warn_notify': 0.0, 'bad_scheme': None}
_local = threading.local()
_providers = []                # callables returning extra domains that must never be proxied


# --------------------------------------------------------------------------- logging
def _log(msg):
    try:
        import xbmc
        xbmc.log('JOI proxy: %s' % msg, xbmc.LOGINFO)
    except Exception:
        pass


def _notify(msg):
    try:
        import xbmcgui
        xbmcgui.Dialog().notification('JOI', msg, xbmcgui.NOTIFICATION_WARNING, 6000)
    except Exception:
        pass


# --------------------------------------------------------------------------- settings
def _read_settings():
    import xbmcaddon
    get = xbmcaddon.Addon(ADDON_ID).getSetting
    return {
        'enabled': get('proxy_enabled') == 'true',
        'url': get('proxy_url'),
        'bypass': get('proxy_bypass'),
        'downloads': get('proxy_downloads') == 'true',
    }


def _normalise_url(raw):
    raw = (raw or '').strip() or DEFAULT_URL
    if '://' not in raw:
        raw = 'http://' + raw
    try:
        parts = urlsplit(raw)
        parts.port  # raises ValueError on a bad port
    except ValueError:
        return None
    scheme = (parts.scheme or '').lower()
    if scheme not in ('http', 'https') or not parts.hostname:
        if _state['bad_scheme'] != raw:
            _state['bad_scheme'] = raw
            _log('ignoring proxy address %r: only http:// and https:// proxies are supported '
                 '(use your VPN\'s HTTP proxy, not SOCKS)' % raw.split('@')[-1])
        return None
    return raw


def _parse_bypass(raw):
    raw = raw if (raw or '').strip() else DEFAULT_BYPASS
    out = []
    for item in raw.replace(';', ',').split(','):
        item = item.strip().lower().lstrip('.')
        if item:
            out.append(item)
    return out


def add_bypass_provider(fn):
    """Let another module add domains that always go direct (fn() -> iterable of domains).

    JOI's sign-in module uses this: a saved age-check cookie is often tied to the address it was
    issued to, so that site should keep using the normal connection.  fn is called whenever the
    settings are re-read (every few seconds at most), and errors in it are ignored.
    """
    if fn not in _providers:
        _providers.append(fn)
    refresh()


def _provided_bypass():
    out = []
    for fn in list(_providers):
        try:
            for item in fn() or ():
                item = str(item).strip().lower().lstrip('.')
                if item:
                    out.append(item)
        except Exception as e:
            _log('bypass provider failed: %s' % e)
    return out


def refresh():
    """Forget the cached settings (used after the user changed them)."""
    _state['cfg'] = _UNSET


def _config():
    """Return the active proxy configuration, or None when the proxy is off or misconfigured."""
    now = time.time()
    if _state['cfg'] is not _UNSET and now - _state['t'] < _TTL:
        return _state['cfg']
    cfg = None
    try:
        raw = _read_settings()
        if raw['enabled']:
            url = _normalise_url(raw['url'])
            if url:
                cfg = {'url': url, 'bypass': _parse_bypass(raw['bypass']) + _provided_bypass(), 'downloads': raw['downloads']}
    except Exception as e:
        _log('could not read settings: %s' % e)
    _state['cfg'] = cfg
    _state['t'] = now
    return cfg


def is_enabled():
    return _config() is not None


# --------------------------------------------------------------------------- decisions
def _direct_forced():
    return getattr(_local, 'depth', 0) > 0


@contextmanager
def direct():
    """Inside this block nothing is proxied (same thread only)."""
    _local.depth = getattr(_local, 'depth', 0) + 1
    try:
        yield
    finally:
        _local.depth -= 1


@contextmanager
def for_downloads():
    """Wrap file downloads: direct, unless the user asked for downloads to use the proxy too."""
    cfg = _config()
    if cfg and cfg['downloads']:
        yield
    else:
        with direct():
            yield


def _bypassed(host, cfg):
    if not host:
        return True
    h = host.lower().strip('[]').rstrip('.')
    if h == 'localhost' or h.endswith('.localhost') or h.endswith('.local'):
        return True
    try:
        ip = ipaddress.ip_address(h)
        if ip.is_loopback or ip.is_private or ip.is_link_local:
            return True
    except ValueError:
        pass
    for suffix in cfg['bypass']:
        if h == suffix or h.endswith('.' + suffix):
            return True
    return False


def proxies_for(url):
    """requests-style proxies dict for this URL, or None when it should go direct."""
    cfg = _config()
    if not cfg or _direct_forced():
        return None
    if isinstance(url, bytes):
        url = url.decode('utf-8', 'replace')
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return None
    if _bypassed(host, cfg):
        return None
    return {'http': cfg['url'], 'https': cfg['url']}


def _warn_unreachable(cfg):
    now = time.time()
    shown = cfg['url'].split('@')[-1]
    if now - _state['warn_log'] > _WARN_LOG_EVERY:
        _state['warn_log'] = now
        _log('proxy %s is not reachable -- start your VPN/proxy or switch the proxy off in JOI settings' % shown)
    if now - _state['warn_notify'] > _WARN_NOTIFY_EVERY:
        _state['warn_notify'] = now
        _notify('Proxy %s is not reachable' % shown)


# --------------------------------------------------------------------------- install
def install():
    """Hook requests and urllib in this interpreter.  Safe to call more than once."""
    if _state['installed']:
        return
    _state['installed'] = True

    try:
        import requests.sessions as _sessions
        _orig_request = _sessions.Session.request

        def request(self, method, url, *args, **kwargs):
            px = None
            # 'proxies' is the 9th positional argument after method and url
            if kwargs.get('proxies') is None and len(args) < 9:
                px = proxies_for(url)
                if px:
                    kwargs['proxies'] = px
            try:
                return _orig_request(self, method, url, *args, **kwargs)
            except Exception as e:
                if px and 'ProxyError' in type(e).__name__:
                    cfg = _config()
                    if cfg:
                        _warn_unreachable(cfg)
                raise

        _sessions.Session.request = request
    except Exception as e:
        _log('could not hook requests: %s' % e)

    try:
        import urllib.request as _ur
        _orig_getproxies = _ur.getproxies
        _orig_bypass = _ur.proxy_bypass

        def getproxies():
            # Always answer with the proxy while it is on: a ProxyHandler keeps whatever this
            # returned when it was built.  Direct blocks and bypassed hosts are decided per
            # request in proxy_bypass() below.
            cfg = _config()
            if cfg:
                return {'http': cfg['url'], 'https': cfg['url']}
            return _orig_getproxies()

        def proxy_bypass(host, *args, **kwargs):
            cfg = _config()
            if cfg:
                if _direct_forced():
                    return True
                try:
                    name = urlsplit('//' + host).hostname   # req.host may carry a port
                except ValueError:
                    name = host
                return _bypassed(name, cfg)
            return _orig_bypass(host, *args, **kwargs)

        _ur.getproxies = getproxies
        _ur.proxy_bypass = proxy_bypass
    except Exception as e:
        _log('could not hook urllib: %s' % e)
