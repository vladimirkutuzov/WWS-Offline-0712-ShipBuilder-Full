# -*- coding: utf-8 -*-
"""Extract complete stock_weapon_catalog.json (schema 2) directly from client GameParams.data.

Includes all 358 stock surface ships' main artillery, torpedoes, secondary (ATBA) mounts
with firing sectors/deadZones, stock ShipAbilities, and all shells/torpedoes.
"""
from __future__ import print_function
import cPickle
import cStringIO
import json
import os
import struct
import time
import zlib

BUILDER_DIR = os.path.dirname(os.path.abspath(
    __file__.decode('mbcs' if os.name == 'nt' else 'utf-8')
    if isinstance(__file__, bytes) else __file__))
ROOT = os.path.dirname(os.path.dirname(BUILDER_DIR))
SERVER = os.path.join(ROOT, 'server')
DATA = os.path.join(SERVER, 'data')
CLIENT_ROOT = os.path.join(SERVER, 'client')
IDX_PATH = os.path.join(CLIENT_ROOT, 'bin', '1219756', 'idx', 'system_data.idx')
OUT_PATH = os.path.join(DATA, 'stock_weapon_catalog.json')


class _Obj:
    def __init__(self, *a, **kw):
        pass


def _get(obj, key, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    d = getattr(obj, '__dict__', None)
    if isinstance(d, dict) and key in d:
        return d[key]
    return getattr(obj, key, default)


def _items(obj):
    if obj is None:
        return []
    if isinstance(obj, dict):
        return list(obj.items())
    d = getattr(obj, '__dict__', None)
    if isinstance(d, dict):
        return list(d.items())
    return []


def _to_plain(val):
    if val is None or isinstance(val, (bool, int, long, float)):
        return val
    if isinstance(val, basestring):
        return val
    if isinstance(val, (list, tuple)):
        return [_to_plain(x) for x in val]
    if isinstance(val, dict):
        return dict((str(k), _to_plain(v)) for k, v in val.items())
    return str(val)


def _load_gameparams():
    with open(IDX_PATH, 'rb') as f:
        data = f.read()
    names, count, vols, _, na, fa, va = struct.unpack_from('<4I3Q', data, 16)
    vol_map = {}
    for i in xrange(vols):
        pos = 16 + va + 24 * i
        vlen, vrel, vid = struct.unpack_from('<3Q', data, pos)
        vol_map[vid] = data[pos + vrel:pos + vrel + vlen - 1]
    table = {}
    for i in xrange(names):
        pos = 16 + na + 32 * i
        n, rel, key, parent = struct.unpack_from('<4Q', data, pos)
        table[key] = data[pos + rel:pos + rel + n - 1], parent
    gp_raw = None
    for i in xrange(count):
        key, vol, offset, comp, _, size, crc, length = struct.unpack_from('<3Q4IQ', data, 16 + fa + i * 48)
        name, parent = table[key]
        if name == 'GameParams.data':
            vname = os.path.basename(vol_map[vol].replace('\\', '/'))
            pkg_path = os.path.join(CLIENT_ROOT, 'res_packages', vname)
            with open(pkg_path, 'rb') as pf:
                pf.seek(offset)
                raw = pf.read(size)
                if comp:
                    raw = zlib.decompress(raw, -15)
            gp_raw = raw
            break
    if not gp_raw:
        raise RuntimeError('GameParams.data not found in ' + IDX_PATH)
    dec = zlib.decompress(gp_raw[::-1])
    up = cPickle.Unpickler(cStringIO.StringIO(dec))
    up.find_global = lambda m, n: _Obj
    gp = up.load()
    if isinstance(gp, list):
        gp = gp[0]
    return gp


def extract_to_file(out_path=OUT_PATH):
    gp = _load_gameparams()
    ships_out = {}
    shells_out = {}
    torps_out = {}

    for rec_name, rec in gp.items():
        ti = _get(rec, 'typeinfo')
        if ti is None:
            continue
        rtype = _get(ti, 'type')
        species = _get(ti, 'species')
        nation = _get(ti, 'nation')

        if rtype == 'Projectile' and species in ('Artillery', 'Torpedo'):
            entry = {
                'id': int(_get(rec, 'id', 0) or 0),
                'index': str(_get(rec, 'index', '') or ''),
                'name': str(_get(rec, 'name', rec_name) or rec_name),
                'nation': str(nation or ''),
                'species': str(species),
                'ammoType': str(_get(rec, 'ammoType', '') or ''),
                'alphaDamage': float(_get(rec, 'alphaDamage', 0.) or 0.),
                'damage': float(_get(rec, 'damage', 0.) or 0.),
                'bulletSpeed': float(_get(rec, 'bulletSpeed', _get(rec, 'speed', 0.)) or 0.),
                'bulletDiametr': float(_get(rec, 'bulletDiametr', 0.) or 0.),
                'bulletMass': float(_get(rec, 'bulletMass', 0.) or 0.),
                'bulletAirDrag': float(_get(rec, 'bulletAirDrag', 0.) or 0.),
                'bulletKrupp': float(_get(rec, 'bulletKrupp', 0.) or 0.),
                'alphaPiercingHE': float(_get(rec, 'alphaPiercingHE', 0.) or 0.),
                'burnProb': float(_get(rec, 'burnProb', 0.) or 0.),
                'maxDist': float(_get(rec, 'maxDist', 0.) or 0.),
                'armingTime': float(_get(rec, 'armingTime', 0.) or 0.),
                'visibilityFactor': float(_get(rec, 'visibilityFactor', 0.) or 0.),
            }
            if species == 'Artillery':
                shells_out[str(rec_name)] = entry
            else:
                torps_out[str(rec_name)] = entry
            continue

        if rtype != 'Ship' or species not in ('Destroyer', 'Cruiser', 'Battleship'):
            continue

        sui = _get(rec, 'ShipUpgradeInfo')
        if sui is None:
            continue

        comp_keys = []
        for ck, cv in _items(rec):
            if ck in ('typeinfo', 'ShipUpgradeInfo', 'ShipAbilities', 'ShipConsumables',
                      'battleLevels', 'groupCustom'):
                continue
            if not isinstance(cv, (int, long, float, bool, basestring, list, tuple)):
                comp_keys.append(str(ck))

        upgrades = {}
        for uk, uv in _items(sui):
            if not isinstance(uk, basestring) or not uk.startswith('P'):
                continue
            ucomps = _get(uv, 'components')
            if ucomps is None:
                continue
            cmap = {}
            for slot_name, slot_vals in _items(ucomps):
                if isinstance(slot_vals, (list, tuple)):
                    cmap[str(slot_name)] = [str(x) for x in slot_vals]
            upgrades[str(uk)] = {
                'prev': str(_get(uv, 'prev', '') or ''),
                'components': cmap,
            }

        def extract_mounts(comp_name, want_species):
            comp = _get(rec, comp_name)
            if comp is None:
                return None
            mounts = []
            for mk, mv in sorted(_items(comp)):
                if not isinstance(mk, basestring) or not mk.startswith('HP_'):
                    continue
                mti = _get(mv, 'typeinfo')
                if mti is None or _get(mti, 'type') != 'Gun':
                    continue
                if want_species and _get(mti, 'species') not in want_species:
                    continue
                ammo_list = _get(mv, 'ammoList') or []
                mounts.append({
                    'hp': str(mk),
                    'name': str(_get(mv, 'name', '') or ''),
                    'index': str(_get(mv, 'index', '') or ''),
                    'id': int(_get(mv, 'id', 0) or 0),
                    'numBarrels': int(_get(mv, 'numBarrels', 1) or 1),
                    'barrelDiameter': float(_get(mv, 'barrelDiameter', 0.) or 0.),
                    'shotDelay': float(_get(mv, 'shotDelay', 0.) or 0.),
                    'rotationSpeed': _to_plain(_get(mv, 'rotationSpeed', [6.0, 6.0])),
                    'horizSector': _to_plain(_get(mv, 'horizSector', [-150.0, 150.0])),
                    'deadZone': _to_plain(_get(mv, 'deadZone', [])),
                    'position': _to_plain(_get(mv, 'position', [1.0, 1.0])),
                    'torpedoAngles': _to_plain(_get(mv, 'torpedoAngles', [])),
                    'model': str(_get(mv, 'model', '') or ''),
                    'ammoList': [str(a) for a in ammo_list],
                    'hasHitLocationATBA': _get(mv, 'HitLocationATBA') is not None,
                })
            if not mounts:
                return None
            return {
                'component': str(comp_name),
                'maxDist': float(_get(comp, 'maxDist', 0.) or 0.),
                'mounts': mounts,
            }

        art_comps = {}
        torp_comps = {}
        atba_comps = {}
        for uinfo in upgrades.values():
            for cname in uinfo['components'].get('artillery', ()):
                if cname not in art_comps:
                    info = extract_mounts(cname, ('Main',))
                    if info:
                        art_comps[cname] = info
            for cname in uinfo['components'].get('torpedoes', ()):
                if cname not in torp_comps:
                    info = extract_mounts(cname, ('Torpedo',))
                    if info:
                        torp_comps[cname] = info
            for cname in uinfo['components'].get('atba', ()):
                if cname not in atba_comps:
                    info = extract_mounts(cname, ('Secondary', 'Auxiliary'))
                    if info:
                        atba_comps[cname] = info

        # Extract stock ShipAbilities (5 slots)
        sa = _get(rec, 'ShipAbilities')
        abilities_out = []
        if sa is not None:
            for si in xrange(5):
                sobj = _get(sa, 'AbilitySlot%d' % si)
                abils = _get(sobj, 'abils') or []
                abilities_out.append([[str(a[0]), str(a[1])] for a in abils if isinstance(a, (list, tuple)) and len(a) >= 2])

        ships_out[str(rec_name)] = {
            'id': int(_get(rec, 'id', 0) or 0),
            'index': str(_get(rec, 'index', '') or ''),
            'name': str(rec_name),
            'level': int(_get(rec, 'level', 1) or 1),
            'nation': str(nation or ''),
            'species': str(species),
            'group': str(_get(rec, 'group', '') or ''),
            'permoflages': [str(x) for x in (_get(rec, 'permoflages') or ())],
            'components': sorted(comp_keys),
            'upgrades': upgrades,
            'artillery': art_comps,
            'torpedoes': torp_comps,
            'atba': atba_comps,
            'abilities': abilities_out,
        }

    payload = {
        'schema': 2,
        'build': 1219756,
        'dumpedAt': int(time.time()),
        'ships': ships_out,
        'shells': shells_out,
        'torpedoes': torps_out,
    }
    tmp = out_path + '.tmp'
    with open(tmp, 'wb') as f:
        json.dump(payload, f, separators=(',', ':'), sort_keys=True)
    if os.path.exists(out_path):
        os.remove(out_path)
    os.rename(tmp, out_path)
    with_atba = sum(1 for s in ships_out.values() if s.get('atba'))
    return len(ships_out), with_atba, len(shells_out), len(torps_out)


if __name__ == '__main__':
    print('Extracted:', extract_to_file())
