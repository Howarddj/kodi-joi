# One-time move of XXX-O-DUS's data (favourites, history, databases, settings, downloads) to JOI.
# JOI is XXX-O-DUS under a new add-on ID, so Kodi gives it a new, empty data folder.
import os
import shutil

from kodi_six import xbmc, xbmcvfs

OLD_ID = 'plugin.video.xxx-o-dus'
NEW_ID = 'plugin.video.joi'
MARKER = 'migrated_from_xxx-o-dus.txt'


def _log(msg, level=xbmc.LOGINFO):
    xbmc.log('[JOI] migration: %s' % msg, level)


def _fix_settings(path):
    """Point settings that held XXX-O-DUS paths (e.g. the download folder) at JOI's folder."""
    with open(path, 'rb') as fh:
        data = fh.read()
    fixed = data.replace(OLD_ID.encode(), NEW_ID.encode())
    if fixed != data:
        with open(path + '.tmp', 'wb') as fh:
            fh.write(fixed)
        os.replace(path + '.tmp', path)


def run():
    try:
        base = xbmcvfs.translatePath('special://profile/addon_data/')
        old = os.path.join(base, OLD_ID)
        new = os.path.join(base, NEW_ID)
        marker = os.path.join(new, MARKER)
        if not os.path.isdir(old) or os.path.exists(marker):
            return
        copied = moved = 0
        for root, dirs, files in os.walk(old):
            rel = os.path.relpath(root, old)
            dst_dir = os.path.normpath(os.path.join(new, rel))
            if rel == '.':
                # downloads can be huge: move the folder instead of copying it (only if JOI has none yet)
                for d in list(dirs):
                    if d.lower() == 'downloads':
                        dirs.remove(d)
                        dst = os.path.join(new, d)
                        if not os.path.exists(dst):
                            if not os.path.isdir(new):
                                os.makedirs(new)
                            shutil.move(os.path.join(old, d), dst)
                            moved += 1
            if not os.path.isdir(dst_dir):
                os.makedirs(dst_dir)
            for f in files:
                dst = os.path.join(dst_dir, f)
                if os.path.exists(dst):
                    continue                        # never overwrite anything JOI already has
                shutil.copy2(os.path.join(root, f), dst)
                copied += 1
                if f == 'settings.xml':
                    _fix_settings(dst)
        with open(marker, 'w') as fh:
            fh.write('Data copied from %s. That folder can be deleted once you have uninstalled XXX-O-DUS.\n' % OLD_ID)
        _log('copied %d files, moved %d folder(s) from %s' % (copied, moved, OLD_ID))
    except Exception as e:
        _log('failed: %s' % e, xbmc.LOGWARNING)
