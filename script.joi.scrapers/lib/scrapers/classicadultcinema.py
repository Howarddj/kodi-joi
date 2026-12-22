from kodi_six import xbmc, xbmcaddon, xbmcplugin, xbmcgui, xbmcvfs
from six.moves.urllib.parse import urljoin
from resources.lib.modules import utils
from resources.lib.modules import moviesites
import re

# Classic feature films
base_domain  = 'https://classicadultcinema.com/'
base_name    = 'ClassicAdultCinema'
filename     = 'classicadultcinema'
type         = 'movies_blocked'      # hidden from the Movies menu: player now needs a Cloudflare Turnstile / HMAC check. Set back to 'movies' to show it again.
menu_mode    = 656
content_mode = 657
player_mode  = 820

search_tag   = 1
search_base  = 'https://classicadultcinema.com/all-catalog?q=%s'

S = moviesites.classicadultcinema(menu_mode, content_mode)

@utils.url_dispatcher.register('%s' % menu_mode, [], ['url'])
def menu(url=None):
    moviesites.menu(S, url)

@utils.url_dispatcher.register('%s' % content_mode, ['url'], ['searched'])
def content(url, searched=False):
    return moviesites.content(S, url, searched)
