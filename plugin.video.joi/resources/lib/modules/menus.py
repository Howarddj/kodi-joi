"""
    Copyright (C) 2016 ECHO Coder

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program.  If not, see <http://www.gnu.org/licenses/>.
"""
from kodi_six import xbmc, xbmcaddon, xbmcplugin, xbmcgui, xbmcvfs
from six.moves.urllib.parse import parse_qs, quote_plus, urlparse, parse_qsl
from six import PY2
import os,urllib,base64
import kodi
import log_utils

from resources.lib.modules import helper
from resources.lib.modules import utils
from resources.lib.modules import search
from resources.lib.modules import downloader
from resources.lib.modules import parental
from resources.lib.modules import history
from resources.lib.modules import favorites
from resources.lib.modules import picture_viewer
from resources.lib.modules import debrid   # Debrid section (modes 700-708), kept apart from the website sources
import client
import requests,re,sys
dialog = xbmcgui.Dialog()
translatePath = xbmc.translatePath if PY2 else xbmcvfs.translatePath
#from resources.lib.pyxbmct_.github import xxxgit
from scrapers import __all__
from scrapers import *
AddonTitle   = '[COLOR pink][B]JOI[/B][/COLOR]'
addon_id     = 'plugin.video.joi'
scraper_id   = 'script.joi.scrapers'
artwork_id   = 'script.joi.artwork'
buildDirectory = utils.buildDir
specific_icon       = translatePath(os.path.join('special://home/addons/script.joi.artwork/resources/art/', '%s/icon.png'))
specific_fanart     = translatePath(os.path.join('special://home/addons/script.joi.artwork/resources/art/', '%s/fanart.jpg'))

@utils.url_dispatcher.register('0')


def mainMenu():

    art = translatePath(os.path.join('special://home/addons/script.joi.artwork/resources/art/', 'main/%s.png'))
    dirlst = []
    c = []
    c += [
         #('[COLOR magenta]Install CumWithMe ( New Addon )',None,50,'icon','Versions',False), \
         ('Search...',None,29,'search','Search JOI',True), \
         ('[COLOR pink]Live Cams',None,37,'webcams','Live Cams',True), \
         ('[COLOR pink]Live Channels',None,99,'livexxx','Videos',True), \
         ('[COLOR pink]Tubes',None,4,'tubes','Videos',True), \
         #('[COLOR pink]Scenes',None,36,'scenes','XXX Scenes',True), \
         ('[COLOR pink]Movie Sites',None,43,'movies','Full-length movies from websites',True), \
         ('[COLOR aqua]Debrid (Premiumize / TorBox)',None,700,'movies','Cached releases from your own Premiumize / TorBox account',True), \
         #('[COLOR pink]Films With Sex In',None,48,'sexfilms','Videos',True), \
         ('[COLOR pink]Virtual Reality',None,42,'vr','XXX Virtual Reality',True), \
         ('[COLOR pink]Hentai',None,39,'hentai','Hentai',True), \
         #('Vintage',None,270,'vintage','Vintage',True), \
         #('[COLOR pink]Fetish',None,40,'fetish','Fetish',True), \
         ('[COLOR pink]Pictures',None,35,'pics','Pictures',True), \
         ('[COLOR pink]For Gay Men',None,47,'gaymen','Videos',True), \
         #('Comics',None,41,'comics','Comics',True), \
         ('[COLOR red]Watch History',None,20,'history','View Your History.',True), \
         ('[COLOR red]Favourites',None,23,'favourites','View Your Favourites.',True), \
         ('[COLOR red]Your Downloads',None,27,'downloads','View Your Downloads.',True), \
         ('[COLOR red]JOI Tools',None,6,'addon_info','Changelog, health check, parental controls, settings and reset.',True), \
         #('View Disclaimer',xbmc.translatePath(os.path.join(kodi.addonfolder, 'resources/files/disclaimer.txt')),17,'disclaimer','View JOI Disclaimer.',False), \
         #('View Addon Information',xbmc.translatePath(os.path.join(kodi.addonfolder, 'resources/files/information.txt')),17,'addon_info','View JOI Information.',False), \
         #('Debug Versions',None,45,'addon_info','View the versions of JOI and its dependencies for debugging.',True), \
         ]

    if kodi.get_setting('movies_only') != 'false':      # Movies-only (default): full-length films, search, history, favourites, downloads, tools
        keep = (29, 43, 700, 20, 23, 27, 6)
        c = [i for i in c if i[2] in keep]
    for i in c:
        icon    = art % i[3]
        fanart  = kodi.addonfanart
        dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': i[1], 'mode': i[2], 'icon': icon, 'fanart': fanart, 'description': i[4], 'folder': i[5]})
    #dialog.ok("DIRLIST",str(dirlst))
    buildDirectory(dirlst, cache=False)
    
@utils.url_dispatcher.register('6')
def toolsMenu():

    art = translatePath(os.path.join('special://home/addons/script.joi.artwork/resources/art/', 'main/%s.png'))
    dirlst = []
    c = [
         ('[COLOR yellow]View Changelog[/COLOR]',translatePath(os.path.join(kodi.addonfolder, 'changelog.txt')),17,'changelog','View JOI Changelog.',False), \
         ('[COLOR orange]Check JOI Health',None,46,'icon','Versions',False), \
         ('[COLOR red]Parental Controls',None,5,'parental_controls','View/Change Parental Control Settings.',True), \
         ('[COLOR red]JOI Settings',None,19,'settings','View/Change Addon Settings.',False), \
         ('RESET JOI',None,18,'reset','Reset JOI to Factory Settings.',False), \
         ]

    for i in c:
        icon    = art % i[3]
        fanart  = kodi.addonfanart
        dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': i[1], 'mode': i[2], 'icon': icon, 'fanart': fanart, 'description': i[4], 'folder': i[5]})
    buildDirectory(dirlst, cache=False)

@utils.url_dispatcher.register('37')


def cams():

    sources = __all__ ; cam_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources]
    for i in sources:
        try:
            if eval(i + ".type") == 'cam': 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".menu_mode"))
                art_dir.append(i)
                cam_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    if cam_sources:
        dirlst = []
        for i in sorted(cam_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

    buildDirectory(dirlst)

@utils.url_dispatcher.register('4')
def tubes():

    sources = __all__ ; video_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources if i != 'chaturbate']
    for i in sources:
        try:
            if eval(i + ".type") == 'video': 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".menu_mode"))
                art_dir.append(i)
                video_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    if video_sources:
        dirlst = []
        for i in sorted(video_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

    buildDirectory(dirlst)
@utils.url_dispatcher.register('47')
def gaytubes():

    sources = __all__ ; video_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources if i != 'chaturbate']
    for i in sources:
        try:
            if eval(i + ".type") == 'gay': 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".menu_mode"))
                art_dir.append(i)
                video_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    if video_sources:
        dirlst = []
        for i in sorted(video_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

    buildDirectory(dirlst)
    
@utils.url_dispatcher.register('99')
def livestreams():

    sources = __all__ ; video_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources if i != 'chaturbate']
    for i in sources:
        try:
            if eval(i + ".type") == 'livexxx': 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".menu_mode"))
                art_dir.append(i)
                video_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    if video_sources:
        dirlst = []
        for i in sorted(video_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

    buildDirectory(dirlst)

@utils.url_dispatcher.register('48')

def sexfilms():
	sources = __all__ ; video_sources = []; base_name = []; menu_mode = []; art_dir = []
	sources = [i for i in sources if i != 'chaturbate']
	for i in sources:
		try:
			if eval(i + ".type") == 'sexmovies': 
				base_name.append(eval(i + ".base_name"))
				menu_mode.append(eval(i + ".menu_mode"))
				art_dir.append(i)
				video_sources = zip(base_name,menu_mode,art_dir)
		except: pass

	if video_sources:
		dirlst = []
		for i in sorted(video_sources):
			dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

	buildDirectory(dirlst)
@utils.url_dispatcher.register('36')
def scenes():

    sources = __all__ ; scene_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources if i != 'chaturbate']
    for i in sources:
        try:
            if eval(i + ".type") == 'scenes': 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".menu_mode"))
                art_dir.append(i)
                scene_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    if scene_sources:
        dirlst = []
        for i in sorted(scene_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

    buildDirectory(dirlst)
@utils.url_dispatcher.register('50')
def installcum():
    xbmc.executebuiltin("Container.Update(plugin://plugin.video.cwm)")
@utils.url_dispatcher.register('43')
def movies():

    sources = __all__ ; movies_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources]
    for i in sources:
        try:
            if eval(i + ".type") == 'movies': 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".menu_mode"))
                art_dir.append(i.replace('_movies',''))
                movies_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    dirlst = []
    dirlst.append({'name': kodi.giveColor('Search all movie sites','white'), 'url': 'all', 'mode': '1', 'icon': translatePath(os.path.join('special://home/addons/script.joi.artwork/resources/art/', 'main/search.png')), 'fanart': kodi.addonfanart, 'folder': True})
    dirlst.append({'name': kodi.giveColor('Browse by year','white'), 'url': 'none', 'mode': '660', 'icon': translatePath(os.path.join('special://home/addons/script.joi.artwork/resources/art/', 'main/movies.png')), 'fanart': kodi.addonfanart, 'folder': True})
    if movies_sources:
        for i in sorted(movies_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[0].lower(), 'fanart': specific_fanart % i[0].lower(), 'folder': True})

    buildDirectory(dirlst)

@utils.url_dispatcher.register('39')
def hentai():

    sources = __all__ ; hentai_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources]
    for i in sources:
        try:
            if eval(i + ".type") == 'hentai': 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".menu_mode"))
                art_dir.append(i)
                hentai_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    if hentai_sources:
        dirlst = []
        for i in sorted(hentai_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

    buildDirectory(dirlst)

@utils.url_dispatcher.register('41')
def comics():

    sources = __all__ ; comics_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources]
    for i in sources:
        try:
            if eval(i + ".type") == 'comics': 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".pic_men_mode"))
                art_dir.append(i)
                comics_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    if comics_sources:
        dirlst = []
        for i in sorted(comics_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

    buildDirectory(dirlst)

@utils.url_dispatcher.register('40')
def fetish():

    sources = __all__ ; fetish_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources]
    for i in sources:
        try:
            if eval(i + ".type") == 'fetish': 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".menu_mode"))
                art_dir.append(i)
                fetish_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    if fetish_sources:
        dirlst = []
        for i in sorted(fetish_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

    buildDirectory(dirlst)

@utils.url_dispatcher.register('42')
def virtualReality():

    sources = __all__ ; vr_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources]
    for i in sources:
        try:
            if eval(i + ".type") == 'vr': 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".menu_mode"))
                art_dir.append(i)
                vr_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    if vr_sources:
        dirlst = []
        for i in sorted(vr_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

    buildDirectory(dirlst)

@utils.url_dispatcher.register('35')
def pictures():

    sources = __all__ ; picture_sources = []; base_name = []; menu_mode = []; art_dir = []
    sources = [i for i in sources if i != 'chaturbate']
    for i in sources:
        try:
            if eval(i + ".pictures_tag") == 1: 
                base_name.append(eval(i + ".base_name"))
                menu_mode.append(eval(i + ".pic_men_mode"))
                art_dir.append(i)
                picture_sources = zip(base_name,menu_mode,art_dir)
        except: pass

    if picture_sources:
        dirlst = []
        for i in sorted(picture_sources):
            dirlst.append({'name': kodi.giveColor(i[0],'white'), 'url': None, 'mode': i[1], 'icon': specific_icon % i[2], 'fanart': specific_fanart % i[2], 'folder': True})

    buildDirectory(dirlst)
	
@utils.url_dispatcher.register('46')
def versioncheck():
	# Local-only: shows installed versions. The original fetched the Stream Army
	# repo index and flagged any non-matching version as "Malicious".
	string = ''
	for label, aid in (('JOI', addon_id), ('Scraper MODULE', scraper_id), ('Artwork MODULE', artwork_id)):
		try:
			x = open(translatePath(os.path.join('special://home/addons/' + aid, 'addon.xml')), 'r').read()
			v = re.findall('<addon\\s+id=.+?version="(.*?)"', x, flags=re.DOTALL)[0]
			string += '[COLOR lime]%s | Installed Version : %s[/COLOR]\n' % (label, v)
		except Exception:
			string += '[COLOR orange]%s | Not installed[/COLOR]\n' % label
	showText(AddonTitle, string)

def showText(heading, text):

	try:
		id = 10147
		xbmc.executebuiltin('ActivateWindow(%d)' % id)
		xbmc.sleep(500)
		win = xbmcgui.Window(id)
		retry = 50
		while (retry > 0):
			try:
				xbmc.sleep(10)
				retry -= 1
				win.getControl(1).setLabel(heading)
				win.getControl(5).setText(text)
				quit()
				return
			except: pass
	except: pass
