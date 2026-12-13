from kodi_six import xbmc, xbmcaddon, xbmcplugin, xbmcgui, xbmcvfs
from six.moves.urllib.parse import urljoin
from resources.lib.modules import utils
from resources.lib.modules import moviesites
import re

# Full-length studio movies
base_domain  = 'https://fullxcinema.com/'
base_name    = 'FullXCinema'
filename     = 'fullxcinema'
type         = 'movies'
menu_mode    = 652
content_mode = 653
player_mode  = 820

search_tag   = 1
search_base  = 'https://fullxcinema.com/?s=%s'

S = moviesites.fullxcinema(menu_mode, content_mode)

@utils.url_dispatcher.register('%s' % menu_mode, [], ['url'])
def menu(url=None):
    moviesites.menu(S, url)

@utils.url_dispatcher.register('%s' % content_mode, ['url'], ['searched'])
def content(url, searched=False):
    return moviesites.content(S, url, searched)
