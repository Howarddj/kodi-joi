# -*- coding: utf-8 -*-
"""
JOI proxy test  (Settings > Proxy / VPN > Test proxy).

Asks a public "what is my IP" page twice -- once directly and once the way JOI's website requests
go -- and shows both addresses, so you can see whether the proxy/VPN is really being used.
Nothing is changed and nothing is played.
"""
from kodi_six import xbmcgui
import requests
import vpnproxy
from resources.lib.modules import utils

IP_URL = 'https://api.ipify.org'
TIMEOUT = 15


def _my_ip(direct):
    try:
        if direct:
            with vpnproxy.direct():
                r = requests.get(IP_URL, timeout=TIMEOUT)
        else:
            r = requests.get(IP_URL, timeout=TIMEOUT)
        ip = r.text.strip()
        return (ip[:64] if ip else None), (None if ip else 'empty answer')
    except Exception as e:
        return None, str(e)[:150]


@utils.url_dispatcher.register('901')
def run():
    vpnproxy.refresh()
    dialog = xbmcgui.Dialog()
    direct_ip, direct_err = _my_ip(direct=True)

    if not vpnproxy.is_enabled():
        dialog.ok('JOI proxy test',
                  'The proxy is switched off (or its address is not an http:// or https:// proxy), '
                  'so JOI connects directly.[CR][CR]Your address: %s' % (direct_ip or 'could not be checked (%s)' % direct_err))
        return

    proxy_ip, proxy_err = _my_ip(direct=False)
    lines = ['Direct (playback): %s' % (direct_ip or 'failed: %s' % direct_err),
             'Through proxy (website requests): %s' % (proxy_ip or 'failed: %s' % proxy_err), '']
    if not proxy_ip:
        lines.append('The proxy did not answer. Check that your VPN/proxy is running and the address in JOI settings is right.')
    elif direct_ip and proxy_ip == direct_ip:
        lines.append('Both are the same address, so the proxy is NOT changing your address. '
                     'Check that the proxy is the one that goes out through your VPN.')
    else:
        lines.append('Working: website requests leave from a different address than your normal connection.')
    dialog.ok('JOI proxy test', '[CR]'.join(lines))
