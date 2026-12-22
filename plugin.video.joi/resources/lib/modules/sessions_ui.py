# -*- coding: utf-8 -*-
"""
Screens for sign-in sessions (Settings > Sign-in).

  mode 910  Sign in from your phone: a QR code opens a page served by Kodi on your home network
  mode 911  Paste a cookie for a site (keyboard)
  mode 912  Manage saved sign-ins

The phone page never sees your passwords. You pass the site's age check or sign in on the site itself,
then send the resulting cookie back to Kodi with a bookmarklet (or paste it into a box). The page is only
served while the QR screen is open, only on your local network, and only accepts one secret link.
"""
import os
import re
import time
import hmac
import html
import socket
import secrets
import threading

from kodi_six import xbmc, xbmcgui, xbmcvfs
from six.moves.urllib.parse import parse_qs, urlparse
from six.moves import BaseHTTPServer
import kodi
import log_utils
try:
    import vpnproxy
except Exception:
    vpnproxy = None
from resources.lib.modules import utils
from resources.lib.modules import sessions

def _proxy_on():
    try: return bool(vpnproxy and vpnproxy.is_enabled())
    except Exception: return False


def _note(site):
    """Short hint for the 'saved' notification when the JOI proxy is on."""
    if not _proxy_on(): return ''
    return ' (normal connection, not the proxy)' if sessions.is_direct(site) else ' (through the proxy)'


translatePath = xbmcvfs.translatePath if hasattr(xbmcvfs, 'translatePath') else xbmc.translatePath
TIMEOUT = 600          # seconds the phone page stays up
MAX_BODY = 32768


def _lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))       # no packet is sent; this only picks the outgoing interface
        return s.getsockname()[0]
    except Exception:
        return '127.0.0.1'
    finally:
        s.close()


def _site_for(hostname, allowed):
    """The allowed site key that `hostname` belongs to, or None."""
    host = sessions.host_of(hostname or '')
    for a in allowed:
        if host == a or host.endswith('.' + a): return a
    return None


# --------------------------------------------------------------------------- the phone page
def _bookmarklet(origin, token):
    js = ("javascript:(function(){var f=document.createElement('form');f.method='POST';f.action='%s/save';"
          "[['t','%s'],['host',location.hostname],['cookie',document.cookie],['ua',navigator.userAgent]]"
          ".forEach(function(p){var i=document.createElement('input');i.type='hidden';i.name=p[0];i.value=p[1];f.appendChild(i)});"
          "document.body.appendChild(f);f.submit()})()") % (origin, token)
    return js


PAGE = u"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>JOI sign-in</title><style>
body{font:16px/1.45 system-ui,sans-serif;margin:0;padding:18px;background:#111;color:#e8e8e8;max-width:640px}
h1{font-size:20px;margin:0 0 4px}h2{font-size:16px;margin:22px 0 6px;color:#9ab}a{color:#7cf}
textarea,select,input[type=text]{width:100%%;box-sizing:border-box;background:#1c1c1c;color:#eee;border:1px solid #444;border-radius:6px;padding:8px;font-size:15px}
button{background:#2a6;color:#fff;border:0;border-radius:6px;padding:10px 16px;font-size:16px;margin-top:8px}
code{background:#1c1c1c;padding:1px 4px;border-radius:4px;word-break:break-all}.small{color:#9a9a9a;font-size:13px}
.box{border:1px solid #333;border-radius:8px;padding:10px;margin-top:8px}
</style></head><body>
<h1>JOI sign-in</h1><div class="small">This page is served by Kodi on your network. It is closed when the QR screen is closed.</div>
<h2>1. Open the site and pass its age check or sign in</h2>
<select id="site">%(options)s</select>
<div class="box"><a id="open" href="#" target="_blank" rel="noopener">Open the site in a new tab</a></div>
<h2>2. Send the sign-in back to Kodi</h2>
<div class="small">With the site open in the other tab, run this bookmark. Save it once: copy the text below, add any page as a bookmark, and paste the text into the bookmark's address. Then pick that bookmark while you are on the site.</div>
<div class="box"><textarea id="bm" rows="4" readonly onclick="this.select()">%(bookmarklet)s</textarea>
<a href="%(bookmarklet_attr)s">Send to JOI</a> <span class="small">(drag this link to your bookmarks bar on a computer)</span></div>
<div class="small" style="margin-top:6px">Your browser may warn that the page it sends to is not secure. That is Kodi's local address, not the internet.</div>
<h2>Or paste the cookie yourself</h2>
<form method="POST" action="/save"><input type="hidden" name="t" value="%(token)s">
<select name="host" id="site2">%(options)s</select>
<textarea name="cookie" rows="4" placeholder="Cookie header, e.g. age_verified=1; session=..."></textarea>
<input type="text" name="ua" id="ua" placeholder="Browser User-Agent (filled in automatically)">
<button>Save</button></form>
<div class="small" style="margin-top:14px">Some sign-in cookies are hidden from bookmarks (HttpOnly). If the site still asks after sending, copy the Cookie header from your browser's developer tools (Network tab) and paste it above.</div>
<script>
var s=document.getElementById('site'),o=document.getElementById('open'),s2=document.getElementById('site2');
function sync(){o.href='https://'+s.value+'/';s2.value=s.value}
s.onchange=sync;sync();document.getElementById('ua').value=navigator.userAgent;
</script></body></html>"""

DONE = u"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font:18px system-ui,sans-serif;background:#111;color:#e8e8e8;padding:24px}</style></head>
<body><h2>%s</h2><p>%s</p></body></html>"""


def _make_handler(token, allowed, result, done):
    origin = result['origin']

    class Handler(BaseHTTPServer.BaseHTTPRequestHandler):
        def log_message(self, *a): pass          # nothing about requests (or cookies) goes to the log

        def _send(self, code, body):
            data = body.encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            self.wfile.write(data)

        def _authorised(self, t):
            return bool(t) and hmac.compare_digest(str(t), token)

        def do_GET(self):
            q = parse_qs(urlparse(self.path).query)
            if not self._authorised((q.get('t') or [''])[0]):
                return self._send(403, DONE % ('Not allowed', 'Scan the QR code on the Kodi screen to open this page.'))
            options = ''.join('<option>%s</option>' % html.escape(a) for a in allowed)
            bm = _bookmarklet(origin, token)
            self._send(200, PAGE % {'options': options, 'bookmarklet': html.escape(bm), 'token': html.escape(token),
                                    'bookmarklet_attr': html.escape(bm, quote=True)})

        def do_POST(self):
            try: n = int(self.headers.get('Content-Length') or 0)
            except ValueError: n = 0
            if n <= 0 or n > MAX_BODY:
                return self._send(413, DONE % ('Too large', 'The cookie text was empty or too long.'))
            form = parse_qs(self.rfile.read(n).decode('utf-8', 'replace'))
            one = lambda k: (form.get(k) or [''])[0]
            if self.path.split('?')[0] != '/save' or not self._authorised(one('t')):
                return self._send(403, DONE % ('Not allowed', 'This link is no longer valid. Scan the QR code again.'))
            site = _site_for(one('host'), allowed)
            if not site:
                return self._send(400, DONE % ('Not a JOI site', '%s is not one of the sites JOI has a scraper for.' % html.escape(one('host')[:80])))
            if not sessions.save_session(site, one('cookie'), one('ua')):
                return self._send(400, DONE % ('Nothing to save', 'No cookie came with it. If this site hides its cookies from bookmarks, paste the Cookie header instead.'))
            result['site'] = site
            done.set()
            self._send(200, DONE % ('Saved for %s' % html.escape(site), 'JOI will use it on that site. You can close this tab and go back to Kodi.'))

    return Handler


# --------------------------------------------------------------------------- the QR screen
class _QRWindow(xbmcgui.WindowDialog):
    def __init__(self, qr_path, bg_path, lines):
        xbmcgui.WindowDialog.__init__(self)
        self.closed = False
        if bg_path: self.addControl(xbmcgui.ControlImage(240, 40, 800, 640, bg_path))
        if qr_path: self.addControl(xbmcgui.ControlImage(280, 90, 360, 360, qr_path))
        box = xbmcgui.ControlTextBox(660, 90, 360, 560, 'font13', '0xFFEEEEEE')
        self.addControl(box)
        box.setText('\n'.join(lines))

    def onAction(self, action):
        if action.getId() in (9, 10, 13, 92): self.closed = True


def _qr_png(url):
    """Writes the QR code and a dark panel to the temp folder; returns (qr_path, bg_path) (None if the library is missing)."""
    tmp = translatePath('special://temp/')
    qr_path, bg_path = os.path.join(tmp, 'joi_qr.png'), os.path.join(tmp, 'joi_qr_bg.png')
    try:
        import qrcode
        qrcode.make(url, box_size=8, border=4).save(qr_path)
    except Exception as e:
        log_utils.log('JOI sign-in: no QR code (%s); showing the address instead' % e, log_utils.LOGINFO)
        qr_path = None
    try:
        from PIL import Image
        Image.new('RGB', (8, 8), (18, 18, 22)).save(bg_path)
    except Exception:
        bg_path = None
    return qr_path, bg_path


@utils.url_dispatcher.register('910')
def phone_signin():
    allowed = sessions.known_sites()
    if not allowed:
        xbmcgui.Dialog().ok('Sign in', 'No sites found.')
        return
    token = secrets.token_urlsafe(18)
    ip = _lan_ip()
    done, result = threading.Event(), {}
    try:
        server = BaseHTTPServer.HTTPServer((ip, 0), BaseHTTPServer.BaseHTTPRequestHandler)
        port = server.server_address[1]
        server.server_close()
        result['origin'] = 'http://%s:%d' % (ip, port)
        server = BaseHTTPServer.HTTPServer((ip, port), _make_handler(token, allowed, result, done))
    except Exception as e:
        xbmcgui.Dialog().ok('Sign in', 'Could not start the sign-in page on %s: %s' % (ip, e))
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = '%s/?t=%s' % (result['origin'], token)
    qr_path, bg_path = _qr_png(url)
    lines = ['[B]Sign in from your phone[/B]', '',
             '1. Scan the code (phone on the same Wi-Fi).',
             '2. Pick the site, pass its age check or sign in there.',
             '3. Send the cookie back with the bookmark shown on the page, or paste it in the box.', '',
             'Closes when it is saved, or press Back.'] + ([] if qr_path else ['', url])
    win = _QRWindow(qr_path, bg_path, lines)
    win.show()
    monitor, t0 = xbmc.Monitor(), time.time()
    try:
        while not (done.is_set() or win.closed or monitor.abortRequested() or time.time() - t0 > TIMEOUT):
            xbmc.sleep(250)
    finally:
        server.shutdown(); server.server_close()
        win.close(); del win
        for p in (qr_path, bg_path):
            try:
                if p: os.remove(p)
            except Exception: pass
    if result.get('site'):
        kodi.notify(msg='Signed in to %s%s' % (result['site'], _note(result['site'])), duration=5000)


# --------------------------------------------------------------------------- paste a cookie
def _pick_site(title):
    sites = sessions.known_sites()
    labels = []
    for s in sites:
        st = sessions.status(s)
        labels.append(s + {'ok': '  (signed in)', 'expired': '  (sign in again)', 'needed': '  (sign-in needed)'}.get(st, ''))
    # sites that need it first
    order = sorted(range(len(sites)), key=lambda i: (sessions.status(sites[i]) not in ('needed', 'expired'), sites[i]))
    idx = xbmcgui.Dialog().select(title, [labels[i] for i in order])
    return sites[order[idx]] if idx >= 0 else None


@utils.url_dispatcher.register('911')
def paste_cookie():
    site = _pick_site('Which site?')
    if not site: return
    d = xbmcgui.Dialog()
    d.ok('Sign in to %s' % site,
         'On this computer, open %s in your browser and pass the age or browser check. Then open the browser developer tools (F12), '
         'Network tab, reload, right-click the first request > Copy > Copy as cURL. Save it into a text file, or paste it on the next screens. '
         'JOI takes the cookie AND your browser identity from it (a Cloudflare cookie only works with the same browser identity and the same connection).' % site)
    how = d.select('How do you want to give it to JOI?', ['Choose the text file with the copied cURL', 'Paste it (or just a Cookie header)'])
    if how < 0: return
    if how == 0:
        path = d.browse(1, 'Text file with the copied cURL', 'files', '.txt|.curl|.sh', False, False, '')
        if not path: return
        try:
            with open(xbmcvfs.translatePath(path) if hasattr(xbmcvfs, 'translatePath') else path, 'rb') as f: text = f.read().decode('utf-8', 'ignore')
        except Exception as e:
            d.ok('Could not read it', str(e)); return
    else:
        text = d.input('Paste the cURL, or the Cookie header', type=xbmcgui.INPUT_ALPHANUM)
        if not text: return
    cookie, ua = sessions.parse_curl(text)
    if cookie is None:
        cookie, ua = text, None
    if not ua:
        ua = d.input('Your browser User-Agent (needed for Cloudflare; blank = leave as is)', type=xbmcgui.INPUT_ALPHANUM)
    if sessions.save_session(site, cookie, ua):
        kodi.notify(msg='Saved sign-in for %s%s' % (site, _note(site)), duration=5000)
    else:
        d.ok('Nothing saved', 'That did not look like a cookie (name=value; name=value).')


# --------------------------------------------------------------------------- manage
@utils.url_dispatcher.register('912')
def manage():
    d = xbmcgui.Dialog()
    while True:
        saved = sessions.all_sessions()
        keys = sorted(saved)
        proxy_on = _proxy_on()
        labels = ['%s  -  saved %s%s%s' % (k, time.strftime('%d %b %Y', time.localtime(saved[k].get('saved', 0))),
                                            '  [COLOR orange](expired)[/COLOR]' if saved[k].get('expired') else '',
                                            ('  [COLOR grey](%s)[/COLOR]' % ('normal connection' if sessions.is_direct(k) else 'via proxy')) if proxy_on else '')
                  for k in keys]
        labels.append('[COLOR grey]Forget which sites were seen asking for an age check[/COLOR]')
        idx = d.select('Saved sign-ins' if keys else 'No saved sign-ins', labels)
        if idx < 0: return
        if idx == len(keys):
            sessions.clear_gates(); kodi.notify(msg='Cleared', duration=2000); continue
        site = keys[idx]
        direct = sessions.is_direct(site)
        options = ['Use the proxy for this site (now: normal connection)' if direct else
                   'Use my normal connection for this site (now: through the proxy)',
                   'Remove this sign-in']
        choice = d.select(site, options)
        if choice == 0:
            sessions.set_direct(site, not direct)
            kodi.notify(msg='%s now uses %s' % (site, 'the proxy' if direct else 'your normal connection'), duration=3000)
        elif choice == 1 and d.yesno('Remove sign-in', 'Remove the saved sign-in for %s?' % site):
            sessions.remove_session(site)
