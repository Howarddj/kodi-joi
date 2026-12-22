# -*- coding: utf-8 -*-
"""
Finds a player on a video page without knowing the site's layout.

A site-specific scraper looks for one exact piece of markup. When the site changes it ("Player not found on
the page") this looks at everything a page can use to carry a video instead:

  * iframes, including lazy-loaded ones (data-src, data-lazy-src, ...), single/double/no quotes
  * <meta itemprop="embedURL"> and og:video
  * <video>/<source>, bare .m3u8/.mp4/.webm/.mpd links, "file"/"src"/"embed_url" in scripts and JSON
  * links hidden in atob("...") blobs and in packed (eval(function(p,a,c,k,e,d)) scripts
  * one or two levels of nested embed pages

Nothing here is site-specific and nothing is logged except what was looked at.
"""
import re
import base64

from six.moves.urllib.parse import urljoin, urlparse

try:
    from html import unescape
except ImportError:                                       # python 2
    from HTMLParser import HTMLParser
    unescape = HTMLParser().unescape

FLAGS = re.DOTALL | re.IGNORECASE
AD = re.compile(r'(magsrv|exoclick|exosrv|juicyads|trafficjunky|adsco\.re|doubleclick|googletag|googlesyndication|'
                r'google-analytics|facebook\.com|twitter\.com|disqus|gravatar|histats|clickadu|popads|adsterra|'
                r'tsyndicate|realsrv|plugrush|syndication|/banners?/|about:blank)', re.I)
JUNK_MEDIA = re.compile(r'(preview|trailer|teaser|thumb|sprite|poster|intro|logo|/ads?/|sample)', re.I)
MEDIA = re.compile(r'''(?:https?:)?//[^\s"'<>\\()]+?\.(?:m3u8|mp4|webm|mpd)(?:\?[^\s"'<>\\()]*)?''', re.I)
FRAME_ATTR = r'(?:src|data-src|data-lazy-src|data-litespeed-src|data-cfsrc|data-lazy|data-embed|data-url)'


def _norm(text):
    text = text.replace('\\/', '/').replace('\\u0026', '&').replace('\\u003d', '=').replace('\\x26', '&')
    return unescape(text)


def _expand(html):
    """The page plus whatever can be read out of atob() blobs and packed scripts."""
    out = [_norm(html)]
    for blob in re.findall(r'atob\(\s*[\'"]([A-Za-z0-9+/=_-]{24,})[\'"]\s*\)', html):
        try:
            out.append(_norm(base64.b64decode(blob + '=' * (-len(blob) % 4)).decode('utf-8', 'ignore')))
        except Exception:
            pass
    if 'eval(function(p,a,c,k,e' in html:
        try:
            from resolveurl.lib import jsunpack
            for script in re.findall(r'(eval\(function\(p,a,c,k,e.+?\)\)\s*)(?:</script>|;?\s*$)', html, FLAGS) or []:
                try: out.append(_norm(jsunpack.unpack(script)))
                except Exception: pass
            for script in re.findall(r'<script[^>]*>(.*?)</script>', html, FLAGS):
                if 'eval(function(p,a,c,k,e' in script and jsunpack.detect(script):
                    try: out.append(_norm(jsunpack.unpack(script)))
                    except Exception: pass
        except Exception:
            pass
    return out


def _ok(url):
    return bool(url) and not url.startswith(('data:', 'javascript:', '#', 'blob:')) and not AD.search(url)


def scan(html, base):
    """-> {'media': [direct video/stream urls, best first], 'frames': [embed page urls, in page order]}"""
    media, frames, links = [], [], []

    def add(lst, u):
        u = (u or '').strip()
        if not _ok(u): return
        u = urljoin(base, u)
        if u not in lst: lst.append(u)

    for text in _expand(html or ''):
        for tag in re.findall(r'<iframe\b[^>]*>', text, FLAGS):
            for a, b, c in re.findall(FRAME_ATTR + r'\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))', tag, FLAGS):
                add(frames, a or b or c)
        for tag in re.findall(r'<meta\b[^>]*>', text, FLAGS):
            if re.search(r'(?:itemprop|property|name)\s*=\s*["\'](?:embedURL|og:video(?::secure_url|:url)?|twitter:player)["\']', tag, FLAGS):
                m = re.search(r'content\s*=\s*"([^"]+)"|content\s*=\s*\'([^\']+)\'', tag, FLAGS)
                if m:
                    u = m.group(1) or m.group(2)
                    (add(media, u) if MEDIA.fullmatch(u) else add(frames, u))
        for m in re.finditer(r'["\'](?:embed_?url|embedUrl|iframe_?src|player_?url)["\']\s*:\s*["\']([^"\']+)', text, FLAGS):
            add(frames, m.group(1))
        for m in re.finditer(r'data-(?:embed|player|video)[a-z-]*\s*=\s*["\'](https?:[^"\']+|//[^"\']+)', text, FLAGS):
            add(frames, m.group(1))
        for tag in re.findall(r'<(?:video|source)\b[^>]*>', text, FLAGS):
            m = re.search(r'\bsrc\s*=\s*(?:"([^"]+)"|\'([^\']+)\')', tag, FLAGS)
            if m: add(media, m.group(1) or m.group(2))
        for m in re.finditer(r'["\'](?:file|src|source|url|hls|stream)["\']\s*:\s*["\']([^"\']+)', text, FLAGS):
            if MEDIA.fullmatch(m.group(1)): add(media, m.group(1))
        for m in MEDIA.finditer(text):
            add(media, m.group(0))
        # plain links and bare addresses: sites that list their hosts (Voe, Mixdrop, Dood...) as links, not iframes
        for m in re.finditer(r'href\s*=\s*["\'](https?://[^"\']+)', text, FLAGS):
            add(links, m.group(1))
        for m in re.finditer(r'(?<![\w"\'=/])(https?://[^\s"\'<>)\]]+)', re.sub(r'<[^>]+>', ' ', text)):
            add(links, m.group(1))

    # WordPress "video-embed" themes: the player lives at /video-embed/<post id> even when the page itself shows no iframe
    if True:
        for text in _expand(html or ''):
            m = (re.search(r'/video-embed/(\d+)', text) or re.search(r'rel=["\']shortlink["\'][^>]*[?&]p=(\d+)', text, FLAGS)
                 or re.search(r'\bpostid-(\d+)', text) or re.search(r'\bpost-(\d+)\b', text))
            if m:
                add(frames, '/video-embed/' + m.group(1)); break  # last in order, so real iframes win

    def rank(u):
        return (bool(JUNK_MEDIA.search(u)), 0 if '.m3u8' in u.lower() else 1 if '.mp4' in u.lower() else 2)
    media = sorted(media, key=rank)
    media = [u for u in media if not JUNK_MEDIA.search(u)] or media
    return {'media': media, 'frames': frames, 'links': [u for u in links if u not in frames and u not in media]}


def find(page, html, fetch, resolvable, depth=2, seen=None):
    """
    Yields (kind, value, referer) in the order they should be tried:
      ('direct', url, referer)           a media file or stream
      ('hoster', embed_url, referer)     an embed the resolver knows
    Embeds the resolver does not know are opened (up to `depth` levels) and searched in turn.
    `fetch(url, referer)` returns the page text; `resolvable(url)` says whether resolveurl handles it.
    """
    seen = seen if seen is not None else set()
    if page in seen: return
    seen.add(page)
    found = scan(html, page)
    for u in found['media']:
        yield ('direct', u, page)
    frames = found['frames']
    for f in frames:
        if resolvable(f): yield ('hoster', f, page)
    for l in found.get('links', []):
        if resolvable(l): yield ('hoster', l, page)
    if depth <= 0: return
    for f in [f for f in frames if not resolvable(f)][:4]:
        try: sub = fetch(f, page)
        except Exception: continue
        for item in find(f, sub, fetch, resolvable, depth - 1, seen):
            yield item


def hlm_hosts(html):
    """Host Links Manager (WordPress): -> (rest_base, post_id, [host keys]) or None. Its buttons ask the site for a go-link per host."""
    import json, html as _h
    for tag in re.findall(r'<[^>]*data-rest\s*=[^>]*>', html or '', FLAGS):
        at = dict((k.lower(), _h.unescape(a or b)) for k, a, b in re.findall(r'(data-[a-z-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', tag, FLAGS))
        if not (at.get('data-rest') and at.get('data-post')): continue
        keys = []
        try:
            for e in json.loads(at.get('data-servers') or '[]'):
                k = e if isinstance(e, str) else (e.get('h') or e.get('k') or e.get('key') or e.get('id') or e.get('host') or e.get('slug') or e.get('name'))
                if k and str(k) not in keys: keys.append(str(k))
        except Exception:
            pass
        for k in re.findall(r'class="[^"]*hlm-btn[^"]*"[^>]*data-(?:hash|g)=["\']([^"\']+)', html, FLAGS):
            if k not in keys: keys.append(k)
        return at['data-rest'], at['data-post'], keys, at
    return None


def hlm_links(html, page, post, log=None):
    """Asks a Host Links Manager site for each host's real address; yields the addresses it hands back."""
    import json
    info = hlm_hosts(html)
    if not info: return
    rest, pid, keys, at = info
    rest = urljoin(page, rest)
    if not rest.endswith('/'): rest += '/'
    if log: log('Host Links Manager: post %s, %d hosts (%s)' % (pid, len(keys), ','.join(keys)[:120]))
    for k in keys[:9]:
        try:
            r = post(rest + 'link', {'p': int(pid) if str(pid).isdigit() else pid, 'h': k}, page)
            data = r.json()
        except Exception as e:
            if log: log('Host Links Manager: %s failed :: %s' % (k, e))
            continue
        urls = []
        def walk(o):
            if isinstance(o, dict):
                for v in o.values(): walk(v)
            elif isinstance(o, list):
                for v in o: walk(v)
            elif isinstance(o, str) and re.match(r'(https?:)?//|/', o): urls.append(o)
        walk(data)
        if log and not urls: log('Host Links Manager: %s gave %s' % (k, json.dumps(data)[:160]))
        for u in urls[:2]:
            yield k, urljoin(page, u)


def describe(html, limit=700):
    """What the page held, for the log, when nothing was found."""
    bits = re.findall(r'<(?:iframe|video|source|embed|object)\b[^>]*>', html or '', FLAGS)[:6]
    bits += ['script:' + s for s in re.findall(r'<script[^>]+src="([^"]+)"', html or '', FLAGS)[:8]]
    h = html or ''
    hints = ['%s x%d' % (k, len(re.findall(k, h, FLAGS))) for k in ('video-embed', 'data-[a-z-]+=', 'hlm', 'postid-\\d+', 'display:\\s*none') if re.search(k, h, FLAGS)]
    out = ' || '.join(b[:200] for b in bits) or 'no player-like tags'
    return ('%s (%d bytes; %s)' % (out, len(h), ', '.join(hints) or 'no hints'))[:limit + 120]


UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'


def playable_url(url, html=None, log=None):
    """
    Site-independent last resort for any video page: the first thing found on it (or in its embeds) that
    answers, as a url Kodi can play (media links carry the User-Agent/Referer header suffix), else None.
    `log(message, error=False)` is optional.
    """
    from six.moves.urllib.parse import urlencode
    import requests
    say = log or (lambda m, error=False: None)
    try:
        import resolveurl
        valid = lambda u: bool(resolveurl.HostedMediaFile(u).valid_url())
    except Exception:
        resolveurl = None
        valid = lambda u: False

    sess = requests.Session()   # keeps the cookies the site sets, like a browser tab would

    def fetch(u, ref):
        r = sess.get(u, headers={'User-Agent': UA, 'Referer': ref}, timeout=20)
        if r.url != url and ref != u:
            say('Generic player finder opened %s -> HTTP %s, %d bytes: %s' % (u[:100], r.status_code, len(r.text), describe(r.text, 260)))
        return r.text
    try:
        html = html if html is not None else fetch(url, url)
        tried = 0
        for kind, value, ref in find(url, html, fetch, valid):
            tried += 1
            try:
                if kind == 'direct':
                    r = requests.get(value, headers={'User-Agent': UA, 'Referer': ref, 'Range': 'bytes=0-1'}, stream=True, timeout=10)
                    ok = r.status_code in (200, 206); r.close()
                    if ok:
                        say('Generic player finder found %s' % value[:140])
                        return value + '|' + urlencode({'User-Agent': UA, 'Referer': ref})
                elif resolveurl is not None:
                    u = resolveurl.HostedMediaFile(value).resolve()
                    if u:
                        say('Generic player finder resolved %s' % value[:140])
                        return u
            except Exception as e:
                say('Generic player finder: %s failed :: %s' % (value[:140], e))
        def post(u, body, ref):
            return sess.post(u, json=body, headers={'Accept': 'application/json', 'User-Agent': UA, 'Referer': ref, 'Origin': '%s://%s' % tuple(urlparse(ref)[:2])}, timeout=20)
        if hlm_hosts(html):
            try: sess.get(url, headers={'User-Agent': UA}, timeout=20)   # pick up the page's cookies first
            except Exception: pass
        for k, go in hlm_links(html, url, post, say):
            try:
                final = requests.get(go, headers={'User-Agent': UA, 'Referer': url}, timeout=20, allow_redirects=True)
                for kind, value, ref in find(final.url, final.text if not valid(final.url) else '', fetch, valid):
                    tried += 1
                    if kind == 'hoster' and resolveurl is not None:
                        u = resolveurl.HostedMediaFile(value).resolve()
                        if u:
                            say('Generic player finder resolved %s (via %s)' % (value[:140], k)); return u
                if valid(final.url) and resolveurl is not None:
                    u = resolveurl.HostedMediaFile(final.url).resolve()
                    if u:
                        say('Generic player finder resolved %s (via %s)' % (final.url[:140], k)); return u
            except Exception as e:
                say('Generic player finder: host %s failed :: %s' % (k, e))
        say('Generic player finder found nothing usable on %s (%d candidates). Page held: %s' % (url, tried, describe(html)), True)
    except Exception as e:
        say('Generic player finder could not run on %s :: %s' % (url, e), True)
    return None
