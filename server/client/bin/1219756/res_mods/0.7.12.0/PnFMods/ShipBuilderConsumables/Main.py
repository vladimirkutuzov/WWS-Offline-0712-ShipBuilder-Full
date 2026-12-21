# -*- coding: utf-8 -*-
API_VERSION = 'API_v1.0'

# Portable client sync for WWS-Offline-0712 ShipBuilder custom consumables.
# Reads server/data/custom-consumables.json using relative paths (no hardcoded drive)
# and attaches per-ship cloned consumable variants (SB_<INDEX>_S<slot>) onto GameParams.

PATCH_SOURCE = r"""# -*- coding: utf-8 -*-
import copy
import json
import os
import sys
import tempfile
import time
import traceback

LOG = os.path.join(tempfile.gettempdir(), 'wws0712-shipbuilder-consumables.log')
_DONE = {'applied': False}


def _log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write('%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg))
    except Exception:
        pass


def _get(obj, name):
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(name)
    d = getattr(obj, '__dict__', None)
    if isinstance(d, dict) and name in d:
        return d[name]
    return getattr(obj, name, None)


def _set(obj, name, value):
    if isinstance(obj, dict):
        obj[name] = value
        return True
    d = getattr(obj, '__dict__', None)
    if isinstance(d, dict):
        d[name] = value
        return True
    try:
        setattr(obj, name, value)
        return True
    except Exception:
        return False


def _clone(src):
    try:
        return copy.copy(src)
    except Exception:
        pass
    try:
        cls = src.__class__
        obj = cls.__new__(cls) if hasattr(cls, '__new__') else cls()
        d = getattr(src, '__dict__', None)
        if isinstance(d, dict):
            obj.__dict__.update(d)
        return obj
    except Exception:
        return None


def _find_config():
    try:
        cur = os.path.abspath(os.getcwd())
    except Exception:
        cur = ''
    checked = set()
    for _ in range(8):
        if not cur or cur in checked:
            break
        checked.add(cur)
        for rel in (
            ('data', 'custom-consumables.json'),
            ('server', 'data', 'custom-consumables.json'),
        ):
            cand = os.path.join(cur, *rel)
            if os.path.isfile(cand):
                return cand
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _apply():
    if _DONE['applied']:
        return True
    gp = sys.modules.get('GameParams')
    if gp is None:
        try:
            gp = __import__('GameParams')
        except Exception:
            return False
    data = getattr(gp, 'data', None)
    if not isinstance(data, dict) or not data:
        return False

    cfg_path = _find_config()
    if not cfg_path:
        _DONE['applied'] = True
        return True

    try:
        with open(cfg_path, 'rb') as f:
            doc = json.loads(f.read().decode('utf-8-sig'))
    except Exception:
        _log('read error: ' + traceback.format_exc())
        _DONE['applied'] = True
        return True

    ships_map = doc.get('ships') if isinstance(doc, dict) else None
    if not isinstance(ships_map, dict):
        _DONE['applied'] = True
        return True

    ships_ok = 0
    slots_ok = 0
    for ship_name, slot_list in ships_map.items():
        ship = data.get(str(ship_name))
        if ship is None:
            continue
        sa = _get(ship, 'ShipAbilities')
        if sa is None:
            continue
        touched = False
        for item in (slot_list or ()):
            try:
                slot_i = int(item.get('slot', 0))
                ab_name = str(item.get('ability', ''))
                base_var = str(item.get('baseVariant', ''))
                s_idx = str(item.get('index', ship_name[:7]))
                params = item.get('params') or {}
                ab_rec = data.get(ab_name)
                if ab_rec is None:
                    continue
                var_name = 'SB_%s_S%d' % (s_idx, slot_i)
                if _get(ab_rec, var_name) is not None:
                    slot_obj = _get(sa, 'AbilitySlot%d' % slot_i)
                    if slot_obj is not None:
                        _set(slot_obj, 'abils', [(ab_name, var_name)])
                    continue
                src_var = _get(ab_rec, base_var)
                if src_var is None:
                    continue
                cloned = _clone(src_var)
                if cloned is None:
                    continue
                for pk, pv in params.items():
                    _set(cloned, str(pk), pv)
                _set(ab_rec, var_name, cloned)
                slot_obj = _get(sa, 'AbilitySlot%d' % slot_i)
                if slot_obj is not None:
                    _set(slot_obj, 'abils', [(ab_name, var_name)])
                    slots_ok += 1
                    touched = True
            except Exception:
                _log('slot error (%s): %s' % (ship_name, traceback.format_exc()))
        if touched:
            ships_ok += 1

    _DONE['applied'] = True
    _log('applied custom consumables: ships=%d slots=%d cfg=%s' % (ships_ok, slots_ok, cfg_path))
    return True


def _bg():
    for _ in range(60):
        if _apply():
            return
        time.sleep(0.5)


try:
    if not _apply():
        import threading
        t = threading.Thread(target=_bg)
        t.daemon = True
        t.start()
except Exception:
    _log('init error: ' + traceback.format_exc())
"""

try:
    RB = constants.__builtins__
    sysmod = RB['__import__']('sys')
    G = {'__builtins__': RB, '__name__': 'shipbuilder_consumables_sync', 'sys': sysmod, 'RB': RB}
    exec PATCH_SOURCE in G
except Exception:
    pass
