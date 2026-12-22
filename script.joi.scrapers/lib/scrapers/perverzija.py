from kodi_six import xbmc, xbmcaddon, xbmcplugin, xbmcgui, xbmcvfs
from six.moves.urllib.parse import urljoin
from resources.lib.modules import utils
from resources.lib.modules import moviesites
import re

# Studio films and scenes, signed HLS streams
base_domain  = 'https://tube.perverzija.com/'
base_name    = 'Perverzija'
filename     = 'perverzija'
type         = 'movies_blocked'      # hidden from the Movies menu: Cloudflare blocks the site (403). Set back to 'movies' to show it again.
menu_mode    = 658
content_mode = 659
player_mode  = 820

search_tag   = 1
search_base  = 'https://tube.perverzija.com/?s=%s'

S = moviesites.perverzija(menu_mode, content_mode)

@utils.url_dispatcher.register('%s' % menu_mode, [], ['url'])
def menu(url=None):
    moviesites.menu(S, url)

@utils.url_dispatcher.register('%s' % content_mode, ['url'], ['searched'])
def content(url, searched=False):
    return moviesites.content(S, url, searched)
