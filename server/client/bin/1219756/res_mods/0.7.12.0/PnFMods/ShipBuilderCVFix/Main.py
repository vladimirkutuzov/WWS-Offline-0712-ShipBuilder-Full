# -*- coding: utf-8 -*-
API_VERSION = 'API_v1.0'

# Ensures custom AirCarrier Aircraft & FlightControl records loaded from
# offline_ships.json use native Python tuples/str (not JSON lists/unicode)
# so WoWS 0.7.12 Avatar.onFirstVehicleBoard never raises 'invalid formation parameter'.

PATCH_SOURCE = r'''# -*- coding: utf-8 -*-
import os
import sys
import time
import tempfile
import traceback

LOG = os.path.join(tempfile.gettempdir(), 'wws0712-sb-cv-fix.log')
_DONE = {'ok': False}

_TUPLE_AIRCRAFT_FIELDS = (
    'formationAttack', 'formationAttackMove', 'formationAvoidThreat',
    'formationBombing', 'formationEscortPlane', 'formationEscortShip',
    'formationMove', 'formationMoveToTarget', 'formationSpinAround',
    'stormingFormation', 'stormingMoveAttackFormation',
    'bombSalvoCoef', 'bombSalvoCoefDefense',
    'bombSalvoCoefGround', 'bombSalvoCoefGroundDefense',
    'stormingArea',
)


def _log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write('%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg))
    except Exception:
        pass


def _to_tuple(val):
    if isinstance(val, unicode):
        return val.encode('utf-8')
    if isinstance(val, (list, tuple)):
        return tuple(_to_tuple(x) for x in val)
    return val


def _read_formations():
    cands = []
    try:
        base = os.getcwd()
    except Exception:
        base = ''
    if base:
        cands.append(os.path.join(base, '..', '..', '..', 'data', 'custom-cv-formations.json'))
        cands.append(os.path.join(base, '..', '..', '..', '..', 'server', 'data', 'custom-cv-formations.json'))
    for p in cands:
        if os.path.isfile(p):
            try:
                import json
                with open(p, 'rb') as f:
                    return json.loads(f.read().decode('utf-8-sig'))
            except Exception:
                _log('read formations error: ' + traceback.format_exc())
    return {}


def _get(obj, key):
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(key)
    d = getattr(obj, '__dict__', None)
    if isinstance(d, dict) and key in d:
        return d[key]
    return getattr(obj, key, None)


def _set(obj, key, val):
    if isinstance(obj, dict):
        obj[key] = val
        return True
    d = getattr(obj, '__dict__', None)
    if isinstance(d, dict):
        d[key] = val
        return True
    try:
        setattr(obj, key, val)
        return True
    except Exception:
        return False


def _items(obj):
    if isinstance(obj, dict):
        return list(obj.items())
    d = getattr(obj, '__dict__', None)
    if isinstance(d, dict):
        return list(d.items())
    return []


def _apply():
    gp = sys.modules.get('GameParams')
    if gp is None:
        try:
            gp = __import__('GameParams')
        except Exception:
            return False
    data = getattr(gp, 'data', None)
    if not isinstance(data, dict) or not data:
        return False

    custom_forms = _read_formations()
    fixed_planes = 0
    fixed_fcs = 0

    for rec_name, rec in list(data.items()):
        ti = _get(rec, 'typeinfo')
        if ti is None:
            continue
        rtype = _get(ti, 'type')
        if rtype == 'Aircraft':
            changed = False
            for fk in _TUPLE_AIRCRAFT_FIELDS:
                v = _get(rec, fk)
                if isinstance(v, list):
                    _set(rec, fk, _to_tuple(v))
                    changed = True
                elif isinstance(v, tuple):
                    nv = _to_tuple(v)
                    if nv != v:
                        _set(rec, fk, nv)
                        changed = True
            f_override = custom_forms.get(str(rec_name))
            if f_override:
                _set(rec, 'formationAttack', ((str(f_override),), 1.0))
                changed = True
            if changed:
                fixed_planes += 1
        elif rtype == 'Ship' and _get(ti, 'species') == 'AirCarrier':
            for ck, cv in _items(rec):
                if not isinstance(ck, basestring) or 'FlightControl' not in ck:
                    continue
                sq = _get(cv, 'squadrons')
                if isinstance(sq, list):
                    _set(cv, 'squadrons', _to_tuple(sq))
                    fixed_fcs += 1
                pra = _get(cv, 'planesReserveAssignment')
                if isinstance(pra, dict):
                    fixed_pra = {}
                    for pk, pv in pra.items():
                        fixed_pra[pk.encode('utf-8') if isinstance(pk, unicode) else pk] = int(pv)
                    _set(cv, 'planesReserveAssignment', fixed_pra)

    _DONE['ok'] = True
    _log('applied ok: fixed_planes=%d fixed_fcs=%d custom_forms=%d' % (
        fixed_planes, fixed_fcs, len(custom_forms)))
    return True


def _watcher():
    for _ in range(120):
        if _DONE['ok']:
            return
        try:
            if _apply():
                return
        except Exception:
            _log('watcher error: ' + traceback.format_exc())
        time.sleep(0.5)


try:
    if not _apply():
        import threading
        _t = threading.Thread(target=_watcher)
        _t.daemon = True
        _t.start()
except Exception:
    _log('init error: ' + traceback.format_exc())
'''

try:
    RB = constants.__builtins__
    sysmod = RB['__import__']('sys')
    G = {'__builtins__': RB, '__name__': 'shipbuildercvfix_task', 'sys': sysmod, 'RB': RB}
    exec PATCH_SOURCE in G
except Exception:
    pass
