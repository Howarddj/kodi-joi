# JOI for Kodi 22 "Piers"

A Kodi repository with JOI and every non-official add-on it depends on, patched to run on Kodi 22 / 23 (Python 3.14).

## Install

1. In Kodi go to **Settings → File manager → Add source** and enter
   `https://raw.githubusercontent.com/Howarddj/kodi-joi/main/`
   (or download `repository.joi-1.0.1.zip` from this repo).
2. **Add-ons → Install from zip file** → pick `repository.joi-1.0.1.zip`.
3. **Add-ons → Install from repository → JOI Repository → Video add-ons → JOI**.
   Kodi installs all dependencies automatically.

## When a player cannot be found

If a site's own lookup fails ("Player not found on the page"), JOI looks at everything the page can carry a video in before giving up: lazy-loaded iframes, embed metadata, video/source tags, direct .m3u8/.mp4 links, atob() blobs, packed scripts and nested embeds, and plays the first that answers. The movie sites use it automatically; every other site uses it as the last step after the resolver and backup resolver fail. It cannot find a player that a page only creates with JavaScript after it loads; in that case the log shows what the page did contain.

## Age checks and sign-in

Many sites now ask UK visitors for an age check. JOI cannot do the check for you and does not fake it: you pass it on the site, as yourself, and JOI reuses the cookie the site gives you.

* Sites that showed an age check are tagged **(sign-in needed)** in the menus; an empty list says the site needs an age check instead of "No Content Found".
* **Settings > Sign-in (Age Check):**
  * **Sign in from your phone (QR code):** scan the code (same Wi-Fi), open the site, pass its check, then send the cookie back with the bookmark on the page, or paste it in the box. The page is served by Kodi only while the QR screen is open, on your local network, behind a one-time secret link.
  * **Paste a cookie for a site**, and **Manage saved sign-ins**.
* The cookie and the browser's User-Agent are sent only to that site (some sites tie the cookie to the User-Agent) and stored in `sessions.json` in the add-on data folder. Treat that file like a password.

Limits: some sign-in cookies are hidden from bookmarks (HttpOnly), so use the paste box with the Cookie header from your browser's developer tools; cookies expire, and JOI then says "sign-in has expired"; a cookie does not help against Cloudflare blocks tied to your network, closed sites, or Aylo's verified-account rule unless the account itself is verified. The QR code needs the optional `script.module.qrcode`; without it the screen shows the address to type.

Using a VPN or proxy as well? See [Using JOI with a VPN or proxy](#using-joi-with-a-vpn-or-proxy): signed-in sites use your normal connection by default, and you can change that per site.

## Using JOI with a VPN or proxy

Putting the whole of Kodi behind a VPN slows video down. JOI can instead send only its **website requests** through a proxy, so the VPN is used where it matters (what the sites see) and **video playback stays on your normal connection at full speed**.

| Goes through the proxy | Always goes direct |
|---|---|
| Menus, searches, page scraping, link look-ups, ResolveURL, the Chaturbate monitor | Video playback (Kodi's own player) |
| | Downloads (unless you switch that on) |
| | Your local network (loopback, `192.168.x.x`, `10.x.x.x`, `*.local`) |
| | Domains in *Never proxy these sites* (default: GitHub) |
| | Sites with a saved sign-in (unless you change it, see below) |

Needs JOI 1.0.7 and `script.module.echo` 99.00.006 or later (the repository installs both).

### 1. Get an HTTP proxy that exits through your VPN

JOI talks to an **HTTP proxy** (`http://host:port`, optionally `http://user:pass@host:port`). SOCKS proxies and a plain VPN app on its own are not enough; you need something that offers an HTTP proxy. The easiest is [gluetun](https://github.com/qdm12/gluetun), a container that connects to your VPN and runs an HTTP proxy. Example with PIA (see the gluetun wiki for the exact variables for your provider):

```bash
docker run -d --name gluetun --cap-add=NET_ADMIN --device /dev/net/tun \
  -e VPN_SERVICE_PROVIDER="private internet access" \
  -e OPENVPN_USER=<user> -e OPENVPN_PASSWORD=<password> \
  -e SERVER_REGIONS=Netherlands -e HTTPPROXY=on \
  -p 127.0.0.1:8888:8888 qmcgaw/gluetun

curl -x http://127.0.0.1:8888 https://api.ipify.org     # should print the VPN's address, not yours
```

* Keep the port bound to `127.0.0.1` (as above) when Kodi runs on the same machine. If Kodi is on another device, bind it to your LAN address only and never expose it to the internet.
* Pick a server near you (for the UK: Netherlands, Belgium, France, Ireland). Menus feel faster with a close, lightly loaded server.
* Any other HTTP proxy that leaves through your VPN works too.

### 2. Turn it on in JOI

**Settings → Proxy / VPN**

| Setting | What it does | Default |
|---|---|---|
| Use proxy for website requests | Master switch. Off = JOI behaves as before. | Off |
| Proxy address | `http://host:port` or `http://user:pass@host:port`. Only `http://` and `https://` are accepted. | `http://127.0.0.1:8888` |
| Never proxy these sites | Comma-separated domains (they and their sub-domains always go direct). | `github.com,githubusercontent.com` |
| Also send downloads through the proxy | Downloads use your normal connection unless this is on. | Off |
| Test proxy | Shows your direct address and the address website requests use. | |

Changes apply the next time you open a JOI menu.

### 3. Check that it works

Press **Test proxy**. It shows two addresses: *Direct (playback)* and *Through proxy (website requests)*. They should be different. If they are the same, the proxy is not leaving through your VPN. If the proxy cannot be reached, you see that instead.

### Signed-in sites and the proxy

Sites that ask for an age check can be handled in two ways, and they work together:

* **Proxy:** many sites only ask for an age check when you connect from the UK. With the proxy on, the site sees the VPN's address and may not ask.
* **Sign-in (Settings → Sign-in (Age Check)):** you pass the check yourself on the site and give JOI the cookie. This is for sites that ask everyone, or whose check the VPN's address does not avoid.

Many sites tie the cookie to the address it was issued to. So **a site with a saved sign-in uses your normal connection by default**, which matches where you normally pass the check (for example your phone on your home Wi-Fi). The notification when you save a sign-in says which way it will go.

To change it for a site: **Settings → Sign-in → Manage saved sign-ins**, pick the site, then choose *Use the proxy for this site* or *Use my normal connection for this site*. Rules of thumb:

* You passed the check on a device that was on the same VPN and server as the proxy: send the site **through the proxy**.
* You passed the check from your normal connection: leave it on **normal connection**.
* "Your sign-in has expired" soon after saving usually means the two did not match. Change the setting for that site and sign in again.
* Sites you have not signed in to follow the proxy switch as normal.

### Troubleshooting

| What you see | Likely cause | What to do |
|---|---|---|
| Notification "Proxy ... is not reachable", nothing loads | The VPN/proxy is not running, or the address or port is wrong | Start it, check the address, run `curl -x <address> https://api.ipify.org`, or switch the proxy off |
| Test shows the same address twice | The proxy is not leaving through the VPN | Check the VPN connected inside gluetun (`docker logs gluetun`) |
| Menus are slow | Far away or busy VPN server | Choose a nearer server |
| A site still shows an age check with the proxy on | It checks everyone, or blocks the VPN's address | Sign in for that site (Settings → Sign-in), or try another server |
| A site refuses to load only through the proxy | It blocks VPN addresses | Add it to *Never proxy these sites* or try another server |
| A video resolves but will not play | That host ties links to the address that asked for them | Use a proxy for the whole of Kodi (Settings → System → Internet access) or run Kodi inside the VPN for those |
| Sign-in "expired" quickly | Cookie tied to an address that does not match | See *Signed-in sites and the proxy* above |
| Downloads are slow | Downloads are on the proxy | Switch off *Also send downloads through the proxy* |

JOI writes lines starting `JOI proxy` to `kodi.log` (proxy address without any password). Switching the proxy off returns everything to direct connections.

### Privacy notes

* Through the proxy, the sites see the VPN's address, not yours, and the proxy looks up the site names, so your DNS does not see them. Sites that go direct (saved sign-ins, the bypass list, your local network) use your normal connection and DNS.
* Your VPN provider can see the traffic that goes through it, so choose one you trust.
* `sessions.json` (saved cookies) is as sensitive as a password. It stays in your Kodi profile and is only sent to its own site.
* Video playback is not hidden by this feature. It uses your normal connection by design.

## What's in the repository

| Add-on | Version | Source | Changes |
|---|---|---|---|
| `plugin.video.joi` | 1.0.8 | Stream Army 5.00.028 | Patched and renamed (see below) |
| `script.module.echo` | 99.00.006 | Stream Army 5.00.000 | Patched |
| `script.joi.scrapers` | 1.0.3 | Stream Army Scrapers 5.00.020 | Patched; 11 sites added from Cum With Me |
| `script.module.nemzzy` | 99.00.001 | Stream Army 12.00.000 | Patched |
| `script.joi.artwork` | 1.0.2 | Stream Army Artwork 5.00.001 | Menu, dialog and add-on artwork redrawn as JOI artwork |
| `script.module.resolveurl` | 5.1.214 | Gujal00 | Unchanged |
| `script.module.resolveurl.xxx` | 2.1.44 | Gujal00 | Unchanged |
| `repository.joi` | 1.0.1 | — | This repository |

The repository add-on also points at Gujal00's upstream ResolveURL repository, so ResolveURL and ResolveURL-XXX keep updating.
The other required modules (`requests`, `six`, `kodi-six`, `beautifulsoup4`, `html5lib`, `pyxbmct`, `inputstreamhelper`, `pyqrcode`) come from Kodi's official repository.

The patched shared modules (`script.module.echo`, `script.module.nemzzy`) use version 99 so Stream Army releases never replace them, and JOI requires those minimum versions so Kodi always uses the patched modules. The JOI add-ons have their own IDs, so they start again at 1.0.0.

## Changes

* **Kodi 22 / Python 3.14:** replaced `urllib.request.FancyURLopener`, which Python 3.14 removed and which crashed the add-on at start-up.
* **Python 3 / Kodi 19+ bugs** that were already breaking parts of the add-on on Kodi 19–21:
  * HTML entity decoding in every scraper (`HTMLParser().unescape`)
  * the cache (`hashlib` on `str`, `xbmc.translatePath`)
  * downloads (progress-dialog signatures and float percentages)
  * parental-control passwords (`hashlib` on `str`)
  * the Chaturbate monitor service (`xbmc.abortRequested`, `LOGNOTICE`, a missing `requests` import)
  * the scraper loader (`find_module` was removed in Python 3.12)
  * `ListItem(iconImage=…)`
  * `Dialog().ok()` with three lines
  * the Python 2-only `extract`, `downloader`, `githubissues` and `plugintools` modules
* **Removed:**
  * the `pinsystem.co.uk` PIN gate
  * the per-scraper online version check that quit on a mismatch
  * the start-up prompt to install `repository.StreamArmy`
  * the Stream Army registration and usage ping, and the update notifications, in `script.module.nemzzy`
  * the online part of the "Check JOI Health" screen, which now only shows installed versions
* **Found by a sandbox test run** (a stub Kodi 23 on Python 3.14 that opens every menu, search and tool, with sites down and with sites returning blank pages):
  * listings that stopped with `quit()` after a site error now tell Kodi the listing failed, so Kodi returns to the previous screen instead of a spinner and a blank list
  * `echo`'s `client.request()` ignored every option (`output='headers'`, `geturl`, `cookie`, `referer`, custom headers), so downloads and some resolvers always failed
  * Watch History was never written for sites that play straight from the resolver
  * the Chaturbate monitor database was written to a folder with the add-on name in capitals, a different folder from the one it is read from on Linux
  * SQL deletes built by string formatting failed on names containing an apostrophe
  * the default download folder was a Windows path
  * `XBMC.`-prefixed built-ins, which Kodi 19+ ignores
* **99.00.037** (before 1.0.0):
  * 11 sites merged from Cum With Me (see below)
  * Monitored Performers and its online alerts fixed
  * the first-run `bit.ly` install counter removed, along with three unused links to outside servers
  * the only outside list still fetched is the "sexmovies" section's own pastebin page
* **99.00.038** (before 1.0.0, from a user's kodi.log):
  * Live XXX Channels, Pandamovies (now `.pw`), Watchpornfree (now `.info`), Freeomovie Next Page and the Chaturbate menus fixed
  * pages that are UK age-verification gates or Cloudflare country blocks are recognised and reported as such, and are no longer written to the log in full
  * in the UK, Aylo's sites (Pornhub, Pornhub Gay, YouPorn, Redtube, Tube8, Thumbzilla) refuse visitors without an account verified before 2 February 2026; no add-on change can get round that
* **1.0.0:** renamed to JOI, with new add-on IDs, new icons and fanart.
* **Kept:** the first-run 18+ confirmation and the optional parental-control lock.
* **Readable source:** the obfuscated `default.py`, `menus.py` and `lover.py` were replaced with readable source.

## Cum With Me (merged and removed)

Cum With Me was added in this repository's history and later dropped. Its 11 sites that JOI lacked are now among JOI's Tubes, with their site code in `script.joi.scrapers/lib/cwm_engines/`. Its other sources (the live-channel site, Chaturbate, Pandamovies and 9 tube sites) were already in JOI, and so was its main feature, favourite performers with online alerts (Live Cams → Monitored Performers). If you installed it, uninstall it from **Video add-ons**: it will receive no further updates.

## Cumination add-ons (moved)

Cumination Bingie posters now lives in its own repository, [Howarddj/kodi-cumination-addons](https://github.com/Howarddj/kodi-cumination-addons), together with Cumination History. Install `repository.cumination.addons` from there to keep receiving updates.

## Added by JOI

Five full-length movie sites (under Movies): WatchPornX, FullXCinema, ParadiseHill, ClassicAdultCinema and Perverzija. Their code is `moviesites.py` in the plugin and one small file each in `script.joi.scrapers`; the logic follows the open-source Cumination site modules.

## Testing the scrapers

In Kodi: JOI settings, Developer, **Test all scrapers**. It checks each site, menu, video list, search and one video link, and writes `JOI SELFTEST` lines (PASS / FAIL with the reason) to `kodi.log` and to `selftest.txt` in the add-on data folder. Upload either to get failures fixed.

## Rebuilding

After editing an add-on, bump its version in `addon.xml`, then run:

```
python3 tools/build_repo.py
```

This regenerates `zips/`, `zips/addons.xml`, `zips/addons.xml.md5` and the repository zip in the root. Repo owner, name and branch live in `repo.json` (`python3 tools/build_repo.py --owner NAME --repo REPO` updates them).

## Licence

The add-ons are GPL-3.0 (see `LICENSE` and each add-on's own licence file). All JOI artwork is original, drawn by `tools/make_joi_art.py` (Montserrat font, SIL Open Font License).
