from kodi_six import xbmc, xbmcaddon, xbmcplugin, xbmcgui, xbmcvfs
from six.moves.urllib.parse import parse_qs, quote_plus, urlparse, parse_qsl, urljoin
from six import PY2
from resources.lib.modules import lover
from resources.lib.modules import utils
from resources.lib.modules import helper
import log_utils
import kodi
import client
import dom_parser2, os,re,requests
from bs4 import BeautifulSoup
translatePath = xbmc.translatePath if PY2 else xbmcvfs.translatePath
Headers = {'User-Agent' : 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/60.0.3112.113 Safari/537.36' }
buildDirectory = utils.buildDir #CODE BY NEMZZY AND ECHO
dialog = xbmcgui.Dialog()
filename     = os.path.basename(__file__).split('.')[0]
base_domain  = 'https://watchpornfree.info'  # watchpornfree.watch no longer resolves
base_name    = base_domain.replace('www.',''); base_name = re.findall('(?:\\/\\/|\\.)([^.]+)\\.',base_name)[0].title()
type         = 'movies_blocked'      # hidden from the Movies menu: its host links are only issued to a real browser page. Set back to 'movies' to show it again.
menu_mode    = 324
content_mode = 325
player_mode  = 801

search_tag   = 1
search_base  = urljoin(base_domain,'?s=%s')

@utils.url_dispatcher.register('%s' % menu_mode)
def menu():
	url = base_domain + '/'
	lover.checkupdates()
	content(url)
	# try:
		# url = base_domain
		# c = client.request(url)
		# r = re.findall('<header class="entry-header">(.*?)</h3>',c, flags=re.DOTALL)
	# except Exception as e:
		# log_utils.log('Fatal Error in %s:: Error: %s' % (base_name.title(),str(e)), log_utils.LOGERROR)
		# kodi.notify(msg='Fatal Error', duration=4000, sound=True)
		# quit()
		
	# dirlst = []

	# for i in r:
		# try:
			# name = re.findall('rel="bookmark">(.*?)</a>',i,flags=re.DOTALL)[0]
			# url2 = re.findall('<a href="(.*?)"',i,flags=re.DOTALL)[0]
			# icon = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/icon.png' % base_name))
			# fanarts = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/fanart.jpg' % base_name))
			# dirlst.append({'name': name, 'url': url2,'mode': content_mode, 'icon': icon, 'fanart': fanarts, 'folder': True})
		# except Exception as e:
			# log_utils.log('Error adding menu item. %s:: Error: %s' % (base_name.title(),str(e)), log_utils.LOGERROR)

	# if dirlst: buildDirectory(dirlst)    
	# else:
		# kodi.notify(msg='No Menu Items Found')
		# quit()
	
        
@utils.url_dispatcher.register('%s' % content_mode,['url'],['searched'])
def content(url,searched=False):
    # The site's markup changed (no more 'product mb-4' cards), so read the film links themselves:
    # every address ending in -watch-online-free, with the nearest thumbnail and the title.
    link = ''
    try:
        link = requests.get(url,headers=Headers,timeout=25).text
    except Exception as e:
        if ( not searched ):
            log_utils.log('Fatal Error in %s:: Error: %s' % (base_name.title(),str(e)), log_utils.LOGERROR)
            kodi.notify(msg='Fatal Error', duration=4000, sound=True)
            quit()
        return '0'
    items, seen = [], set()
    for m in re.finditer(r'<a\b[^>]*?href=["\'](?P<u>(?:https?://[^"\'/]*)?/[^"\']*-watch-online-free/?)["\'][^>]*>(?P<in>.*?)</a>', link, re.S | re.I):
        u = urljoin(base_domain + '/', m.group('u'))
        if u in seen: continue
        inner = m.group('in')
        img = re.search(r'<img\b[^>]*?(?:data-src|data-lazy-src|src)=["\']([^"\']+)', inner, re.I)
        if not img:      # the thumbnail may sit just before the link
            img = re.search(r'<img\b[^>]*?(?:data-src|data-lazy-src|src)=["\']([^"\']+)["\'][^>]*>\s*$', link[max(0, m.start() - 400):m.start()], re.I)
        alt = re.search(r'(?:alt|title)=["\']([^"\']{3,})', m.group(0), re.I)
        text = re.sub(r'<[^>]+>', ' ', inner); text = re.sub(r'\s+', ' ', text).strip()
        title = (alt.group(1) if alt else '') or (text if 3 < len(text) < 120 and text.lower() not in ('watch now', 'watch') else '')
        if not title:
            title = u.rstrip('/').rsplit('/', 1)[-1].replace('-watch-online-free', '').replace('-', ' ').title()
        title = re.sub(r'\s*(Porn Movie )?(Online )?Free\s*$', '', title.replace('&amp;', '&'), flags=re.I).strip()
        seen.add(u)
        items.append((u, title, urljoin(base_domain + '/', img.group(1)) if img else ''))
    if not items and not searched:
        log_utils.log('Scraping Error in %s:: no film links in %s (page %d bytes)' % (base_name.title(), url, len(link)), log_utils.LOGERROR)
        kodi.notify(msg='Scraping Error: Info Added To Log File', duration=6000, sound=True)
    fanarts = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/fanart.jpg' % filename))
    dirlst = [{'name': t, 'url': u, 'mode': player_mode, 'icon': i, 'fanart': fanarts, 'folder': False} for u, t, i in items]
    if dirlst: buildDirectory(dirlst, stopend=True, isVideo = True, isDownloadable = True)
    elif not searched:
        kodi.notify(msg='No Content Found')
        quit()

    if searched: return str(len(items))

    try:
        cur = re.search(r'/page/(\d+)', url)
        want = (int(cur.group(1)) if cur else 1) + 1
        nxt = next((urljoin(base_domain + '/', h) for h in re.findall(r'href=["\']([^"\']*/page/%d/?)["\']' % want, link)), None)
        if nxt: helper.scraper().get_next_page(content_mode, nxt + '|GOT_URL', None, filename)
    except Exception as e:
        log_utils.log('Error getting next page for %s :: Error: %s' % (base_name.title(),str(e)), log_utils.LOGERROR)
