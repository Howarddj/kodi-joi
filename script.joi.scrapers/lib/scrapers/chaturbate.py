from kodi_six import xbmc, xbmcaddon, xbmcplugin, xbmcgui, xbmcvfs
from six.moves.urllib.parse import parse_qs, quote_plus, urlparse, parse_qsl, urljoin
from six import PY2
import requests
from resources.lib.modules import lover
from resources.lib.modules import utils
from resources.lib.modules import helper
import log_utils
import kodi
import client
import dom_parser2, os,re
from bs4 import BeautifulSoup
dialog = xbmcgui.Dialog()
translatePath = xbmc.translatePath if PY2 else xbmcvfs.translatePath
buildDirectory = utils.buildDir #CODE BY NEMZZY AND ECHO
ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/72.0.3626.121 Safari/537.36'
headers = {'User-Agent': ua}
filename     = os.path.basename(__file__).split('.')[0]
base_domain  = 'http://chaturbate.com'
base_name    = base_domain.replace('www.',''); base_name = re.findall('(?:\\/\\/|\\.)([^.]+)\\.',base_name)[0].title()
type         = 'cam'
menu_mode    = 300
content_mode = 301
player_mode  = 801

search_tag   = 0

chaturbate_icon = translatePath(os.path.join('special://home/addons/script.joi.artwork/resources/art/', 'main/chaturbate.png'))

import sqlite3
databases = translatePath(os.path.join('special://profile/addon_data/plugin.video.joi', 'databases'))  # was JOI: a different folder on Linux
chaturbatedb = translatePath(os.path.join(databases, 'chaturbate.db'))

if ( not os.path.exists(databases)): os.makedirs(databases)
conn = sqlite3.connect(chaturbatedb)
c = conn.cursor()
try:
    c.executescript("CREATE TABLE IF NOT EXISTS chaturbate (name, url, image);")
except:
    pass
conn.close()

def _get_json(url):
    # Chaturbate sometimes returns HTML (Cloudflare challenge / moved endpoint); .json() then raised
    # requests.exceptions.JSONDecodeError and the whole menu failed.
    try:
        r = requests.get(url, headers=headers, timeout=20)
    except Exception as e:
        log_utils.log('Chaturbate request failed for %s :: %s' % (url, str(e)), log_utils.LOGERROR)
        return None
    try:
        return r.json()
    except Exception:
        # a web page instead of data: say why if it's an age-verification / block page
        reason = log_utils.blocked_reason(r.text)
        title = re.search(r'<title>(.*?)</title>', r.text, re.S | re.I)
        log_utils.log('Chaturbate answered HTTP %s with a page instead of data for %s :: title: %s :: %s'
                      % (r.status_code, url, title.group(1).strip()[:120] if title else '?', reason or 'unknown page'), log_utils.LOGERROR)
        if reason: kodi.notify(msg='Chaturbate: %s' % reason, duration=6000)
        return None

@utils.url_dispatcher.register('%s' % menu_mode)
def menu():
    
    lover.checkupdates()
    
    url = 'https://chaturbate.com/api/ts/hashtags/tag-table-data/?sort=&page=1&g=&limit=100'
    #r = requests.get(url, headers=headers).json()
    link = _get_json(url)  # None when Chaturbate answers with a challenge page instead of JSON
    dirlst = []
    icon = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/main/%s.png' % filename))
    fanarts = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/fanart.jpg' % filename))
    dirlst.append({'name': 'Monitored Performers', 'url': 'none', 'mode': 30, 'icon': icon, 'fanart': fanarts, 'folder': True})
    dirlst.append({'name': 'Search By Username', 'url': 'none', 'mode': 32, 'icon': icon, 'fanart': fanarts, 'folder': False})
    # rooms used to be reachable only through the tag list below; list them directly too
    rooms = 'https://chaturbate.com/api/ts/roomlist/room-list/?enable_recommendations=false&limit=100&offset=0'
    dirlst.append({'name': 'All Rooms', 'url': rooms, 'mode': content_mode, 'icon': icon, 'fanart': fanarts, 'folder': True})
    for g, label in (('f', 'Female'), ('m', 'Male'), ('c', 'Couples'), ('t', 'Trans')):
        dirlst.append({'name': '%s Rooms' % label, 'url': rooms + '&genders=%s' % g, 'mode': content_mode, 'icon': icon, 'fanart': fanarts, 'folder': True})
    dirlst.append({'name': 'Rooms By Tag', 'url': 'tags', 'mode': 302, 'icon': icon, 'fanart': fanarts, 'folder': True})
    for i in (link or {}).get('hashtags', []):
        try:
            cat = i['hashtag']#.title()
            viewercount = i['viewer_count']
            name = ('%s | Viewer Count : %s' %(cat.title(),viewercount))
            url2 = ('https://chaturbate.com/api/ts/roomlist/room-list/?enable_recommendations=false&hashtags=%s&limit=100&offset=0' % cat )
            dirlst.append({'name': cat.title(), 'url': url2, 'mode': content_mode, 'icon': icon, 'fanart': fanarts, 'folder': True})
        except Exception as e:
            log_utils.log('Error adding a menu item in %s:: Error: %s' % (base_name.title(),str(e)), log_utils.LOGERROR)
    #dialog.ok("DIRLIST",str(dirlst))
    if dirlst: buildDirectory(dirlst)    
    else:
        kodi.notify(msg='No Menu Items Found')
        quit()
        
@utils.url_dispatcher.register('%s' % content_mode,['url'],['searched'])
def content(url,searched=False):
    link = _get_json(url)
    dirlst = []
    data = (link or {}).get('rooms', [])
    for i in data:
        try:
            pname = i['username']
            img = i['img']
            href = ('https://chaturbate.com/%s/' % pname)
            age = i['display_age']
            if len(str(age)) >=3: age = '?'
            desc = i['subject']
            views = i['num_users']
            description = ('Age : %s\n\nViewers : %s\n\n%s' %(age,views,desc))
            fanarts = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/fanart.jpg' % filename))
            dirlst.append({'name': pname.title(), 'url': href, 'mode': player_mode, 'icon': img, 'fanart': fanarts, 'description': description, 'folder': False})
        except Exception as e:
            pass
            #log_utils.log('Error adding menu item %s in %s:: Error: %s' % (name.title(),base_name.title(),str(e)), log_utils.LOGERROR)
    
    if dirlst: buildDirectory(dirlst, stopend=True, isVideo = False, isDownloadable = False, chaturbate = True)
    else:
        kodi.notify(msg='No Content Found')
        quit()
        
    # the room list is JSON: page by offset (the old HTML 'next' pattern never matched)
    m = re.search(r'offset=(\d+)', url)
    if len(data) >= 100 and m:
        nxt = url.replace(m.group(0), 'offset=%d' % (int(m.group(1)) + 100))
        helper.scraper().get_next_page(content_mode, nxt + '|GOT_URL', None, filename)
    else:
        xbmcplugin.endOfDirectory(kodi.syshandle, cacheToDisc=False)
    
@utils.url_dispatcher.register('302', ['url'])
def byTags(url):
    # the tag API first (the homepage carries no /tag/ links any more), homepage scrape as a fallback
    data = _get_json('https://chaturbate.com/api/ts/hashtags/tag-table-data/?sort=-vc&page=1&g=&limit=100') if url == 'tags' else None
    if data and data.get('hashtags'):
        icon = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/icon.png' % filename))
        fanarts = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/fanart.jpg' % filename))
        dirlst = [{'name': '%s (%s viewers)' % (t['hashtag'].title(), t.get('viewer_count', '?')),
                   'url': 'https://chaturbate.com/api/ts/roomlist/room-list/?enable_recommendations=false&hashtags=%s&limit=100&offset=0' % quote_plus(t['hashtag']),
                   'mode': content_mode, 'icon': icon, 'fanart': fanarts, 'description': t['hashtag'], 'folder': True}
                  for t in data['hashtags'] if t.get('hashtag')]
        buildDirectory(dirlst)
        return
    c = requests.get(base_domain, headers=headers, timeout=20).text
    soup = BeautifulSoup(c, 'html.parser')
    tags = soup.find_all("a", href=lambda href: href and "/tag/" in href)
    #dialog.ok("TAGS",str(tags))
    dirlst = []
    
    for i in tags:
        try:
            name = i.text.title()
            url2 = i['href']
            if base_domain not in url2: url2 = base_domain+url2
            icon = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/icon.png' % filename))
            fanarts = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/fanart.jpg' % filename))
            dirlst.append({'name': name, 'url': url2, 'mode': content_mode, 'icon': icon, 'fanart': fanarts, 'description': name, 'folder': True})
        except Exception: pass
            #log_utils.log('Error adding a menu item in %s:: Error: %s' % (base_name.title(),str(e)), log_utils.LOGERROR)
    
    if dirlst: 
        try:
            np = re.findall('''<a\\s*href=['"]([^'"]+)['"]\\s*class="next.*?page''',c)[0]
            nextpage = base_domain+np
            dirlst.append({'name': 'Next Page -->', 'url': nextpage, 'mode': 302, 'icon': icon, 'fanart': fanarts, 'description': 'View more tags.', 'folder': True})
        except: 
            log_utils.log('No next page link found for Chaturbate :: %s ' % (url), log_utils.LOGNOTICE)
        buildDirectory(dirlst)
    else:
        kodi.notify(msg='No Content Found')
        quit()
        
@utils.url_dispatcher.register('30')
def getMonitoring():

    dirlist = []
    fanarts = translatePath(os.path.join('special://home/addons/script.joi.artwork', 'resources/art/%s/fanart.jpg' % filename))

    conn = sqlite3.connect(chaturbatedb)
    conn.text_factory = str
    c = conn.cursor()
    c.execute("SELECT * FROM chaturbate")
    e = [i for i in c.fetchall()]
    conn.close()

    xbmc.executebuiltin("Dialog.Close(busydialog)")
    kodi.dp.create(kodi.get_name(),"[COLOR white]Currently Checking......[/COLOR]" )
    kodi.dp.update(0)
    i = 0
    namelist = []; urllist = []; iconlist = []; countlist = []; combinedlists=[]
    for (name, url, iconimage) in e:
        try:
            iconimage = 'https://roomimg.stream.highwebmedia.com/ri/' + name.lower() + '.jpg'
            progress = int(100 * i / len(e))   # Kodi 19+: int percent and one message (the 3-line form raised TypeError)
            kodi.dp.update(progress, "Currently Checking " + name + "\nChecked " + str(i) + " of " + str(len(e)))
            r = requests.get(url, headers=headers, timeout=15).text  # was the Response object: '.m3u8' in r was always False
            if '.m3u8' in r:
                namelist.append(name)
                urllist.append(url)
                iconlist.append(iconimage)
                countlist.append('0')
                combinedlists = list(zip(countlist,namelist,urllist,iconlist))
            else: 
                try: 
                    last_seen=re.compile("<dt>Last Broadcast:<\\/dt><dd>(.+?)<\\/dd>").findall(r)[0]
                except: last_seen = "Unknown"
                namelist.append(name + '|SPLIT|' + last_seen)
                urllist.append(url)
                iconlist.append(iconimage)
                countlist.append('1')
                combinedlists = list(zip(countlist,namelist,urllist,iconlist))
        except: 
            namelist.append(name)
            urllist.append(url)
            iconlist.append(iconimage)
            countlist.append('2')
            combinedlists = list(zip(countlist,namelist,urllist,iconlist))
        i += 1        
        if kodi.dp.iscanceled(): break

    kodi.dp.close()
    
    dirlist.append({'name': kodi.giveColor('Add A Performer To Monitor','white',True), 'url': 'None', 'mode': 31, 'icon': chaturbate_icon, 'fanart': fanarts, 'folder': False})
    dirlist.append({'name': kodi.giveColor('Delete All Performers from List','white',True), 'url': 'None', 'mode': 33, 'icon': chaturbate_icon, 'fanart': fanarts, 'folder': False})

    if combinedlists: 
        tup = sorted(combinedlists, key=lambda x: (int(x[0]),x[1]),reverse=False)
        for count,title,url,iconimage in tup:
            url += '|CHAT|%s|CHAT|%s' % (base_name,title)
            if count == '0':
                title = '[COLOR pink][B]%s is online now![/B][/COLOR]' % title 
            elif count == '1':
                title,last_seen = title.split('|SPLIT|')
                title = '[COLOR white][B]%s[/B][/COLOR] - Offline! - Last Broadcast: %s' % (title,last_seen)
            else: title = '[COLOR white][B]%s[/B][/COLOR] - Error Checking!' % title
    
            dirlist.append({'name': title, 'url': url, 'mode': player_mode, 'icon': iconimage, 'fanart': fanarts, 'folder': False})
     
    buildDirectory(dirlist, isDownloadable=False, isVideo=True, chaturbate=True)

@utils.url_dispatcher.register('32')  
def searchUser():

    user = kodi.get_keyboard('Enter Username')
    if user:
        user = user.replace(' ','_')
        url = 'https://chaturbate.com/' + user
        iconimg = 'https://roomimg.stream.highwebmedia.com/ri/' + user + '.jpg'
        url += '|SPLIT|Chaturbate'
        from resources.lib.modules import player  # was used but never imported
        player.resolve_url(url,user,iconimg)
    else:
        kodi.dialog.ok(kodi.get_name(), 'No username entered. Please try again.')
        quit()

@utils.url_dispatcher.register('31')  
def followUser():

    user = kodi.get_keyboard('Enter Username')
    if user:
        user = user.replace(' ','_')
        pass  # Kodi 18+ refuses DialogBusy from add-ons
        
        conn = sqlite3.connect(chaturbatedb)
        conn.text_factory = str
        c = conn.cursor()
        c.execute("SELECT name FROM chaturbate")
        e = [i for i in c.fetchall()]
        conn.close()
        if user in str(e):
            kodi.dialog.ok(kodi.get_name(), user + ' is already being monitored.')
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            quit()
        url = 'https://chaturbate.com/' + user
        try:
            r = requests.get(url, headers=headers)
        except:
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            kodi.dialog.ok(kodi.get_name(), 'We could not find any model matching the username ' + user + '. Please check the username and try again.')
            quit()
        if not 'Bio and Free Webcam' in r.text:
                xbmc.executebuiltin("Dialog.Close(busydialog)")
                dialog.ok(kodi.get_name(), 'We could not find any model matching the username ' + user + '. Please check the username and try again.')
                quit()
        else:
            iconimg = 'https://roomimg.stream.highwebmedia.com/ri/' + user + '.jpg'
            addPerformer(user,url,iconimg)
            kodi.dialog.ok(kodi.get_name(), user + ' has been added to the monitor list.')
            xbmc.executebuiltin("Dialog.Close(busydialog)")
            xbmc.executebuiltin('Container.Refresh')
            quit()
    else:
        kodi.dialog.ok(kodi.get_name(), 'No username entered. Please try again.')
        xbmc.executebuiltin("Dialog.Close(busydialog)")
        quit()
            
@utils.url_dispatcher.register('101', ['chat','chatmode','name','url','iconimage','folder'])  
def monitorRunner(chat,chatmode,name,url,img,_folder):
    try: name = name.split(' - ')[0]
    except: pass
    if chat == "add":
        delPerformer(url)
        addPerformer(name, url, img)
        kodi.notify('Chaturbate','%s is being monitored.' % name, sound=True, icon_path=chaturbate_icon)
    elif chat == "del":
        delPerformer(url)
        log_utils.log('Deleting %s from chaturbate monitoring' % (url), log_utils.LOGNOTICE)
        kodi.notify('Chaturbate','Performer removed from monitoring.', sound=True, icon_path=chaturbate_icon)
    xbmc.executebuiltin('Container.Refresh')
        
def addPerformer(name,url,img):
    conn = sqlite3.connect(chaturbatedb)
    conn.text_factory = str
    c = conn.cursor()
    c.execute("INSERT INTO chaturbate VALUES (?,?,?)", (name, url, img))
    conn.commit()
    conn.close()


def delPerformer(url):
    conn = sqlite3.connect(chaturbatedb)
    c = conn.cursor()
    c.execute("DELETE FROM chaturbate WHERE url = ?", (url,))
    conn.commit()
    conn.close()
 
@utils.url_dispatcher.register('33')
def clearMonitor():

    if os.path.isfile(chaturbatedb):
        choice = xbmcgui.Dialog().yesno(kodi.get_name(), kodi.giveColor('Would you like to clear all history?','white'))
        if choice:
            try: os.remove(chaturbatedb)
            except: kodi.notify(msg='Error removing history.')
            xbmc.executebuiltin("Container.Refresh")
            kodi.notify(msg='Monitoring list reset.')