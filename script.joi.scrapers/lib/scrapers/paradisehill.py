from kodi_six import xbmc, xbmcaddon, xbmcplugin, xbmcgui, xbmcvfs
from six.moves.urllib.parse import urljoin
from resources.lib.modules import utils
from resources.lib.modules import moviesites
import re

# Full-length films, often in several parts
base_domain  = 'https://en.paradisehill.cc/'
base_name    = 'ParadiseHill'
filename     = 'paradisehill'
type         = 'movies'
menu_mode    = 654
content_mode = 655
player_mode  = 820

search_tag   = 1
search_base  = 'https://en.paradisehill.cc/search/?pattern=%s&what=1'

S = moviesites.paradisehill(menu_mode, content_mode)

@utils.url_dispatcher.register('%s' % menu_mode, [], ['url'])
def menu(url=None):
    moviesites.menu(S, url)

@utils.url_dispatcher.register('%s' % content_mode, ['url'], ['searched'])
def content(url, searched=False):
    return moviesites.content(S, url, searched)
