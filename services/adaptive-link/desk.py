"""Shared desk layout, with no tile polling when the desk is hidden."""
import json
import os
from pathlib import Path
import tempfile

TILES = ['claude', 'usage', 'media', 'focus', 'machine', 'buttons', 'office']
DEFAULT = {'tiles': TILES, 'night_start': 22, 'night_end': 7, 'idle_seconds': 120}


def clean(data):
    if not isinstance(data, dict):
        raise ValueError('desk settings must be an object')
    result = dict(DEFAULT)
    tiles = data.get('tiles', TILES)
    if not isinstance(tiles, list) or any(t not in TILES for t in tiles) or len(set(tiles)) != len(tiles):
        raise ValueError('tiles must be unique known tile names')
    result['tiles'] = tiles
    for key, low, high in [('night_start', 0, 23), ('night_end', 0, 23), ('idle_seconds', 30, 3600)]:
        value = data.get(key, DEFAULT[key])
        if type(value) is not int or not low <= value <= high:
            raise ValueError('invalid ' + key)
        result[key] = value
    return result


def read(folder):
    try:
        return clean(json.loads((Path(folder) / 'desk.json').read_text()))
    except (OSError, ValueError, TypeError):
        return dict(DEFAULT)


def write(folder, data):
    data = clean(data)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=folder, prefix='.desk-')
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, folder / 'desk.json')
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return data


def focus(action='read', seconds=1500):
    try:
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        reply = bus.call_sync('org.gnome.Shell', '/org/adaptive/Shell', 'org.adaptive.Shell',
                              'FocusTimer', GLib.Variant('(su)', (action, seconds)),
                              GLib.VariantType.new('(s)'), Gio.DBusCallFlags.NONE, 1500, None)
        return json.loads(reply.unpack()[0])
    except Exception:
        return {'error': 'Focus timer unavailable'}
