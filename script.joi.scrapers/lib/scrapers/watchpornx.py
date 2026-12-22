from kodi_six import xbmc, xbmcaddon, xbmcplugin, xbmcgui, xbmcvfs
from six.moves.urllib.parse import urljoin
from resources.lib.modules import utils
from resources.lib.modules import moviesites
import re

# Full movies and scenes in HD, with servers per title
base_domain  = 'https://watchpornx.com/'
base_name    = 'WatchPornX'
filename     = 'watchpornx'
type         = 'movies'
menu_mode    = 650
content_mode = 651
player_mode  = 820

search_tag   = 0      # its search page is filled in by JavaScript, so a plain request gets "Loading results..."
search_base  = 'https://watchpornx.com/search/%s'

S = moviesites.watchpornx(menu_mode, content_mode)

@utils.url_dispatcher.register('%s' % menu_mode, [], ['url'])
def menu(url=None):
    moviesites.menu(S, url)

@utils.url_dispatcher.register('%s' % content_mode, ['url'], ['searched'])
def content(url, searched=False):
    return moviesites.content(S, url, searched)
