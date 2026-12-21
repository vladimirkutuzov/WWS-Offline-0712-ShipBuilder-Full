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
    carriers_out = {}
    shells_out = {}
    torps_out = {}
    bombs_out = {}
    aircraft_out = {}

    for rec_name, rec in gp.items():
        ti = _get(rec, 'typeinfo')
        if ti is None:
            continue
        rtype = _get(ti, 'type')
        species = _get(ti, 'species')
        nation = _get(ti, 'nation')

        if rtype == 'Aircraft' and species in ('Fighter', 'Bomber', 'Dive'):
            if _get(rec, 'isConsumablePlane'):
                continue
            fa = _to_plain(_get(rec, 'formationAttack', [[], 1.0]))
            form_name = ''
            if isinstance(fa, list) and fa and isinstance(fa[0], list) and fa[0]:
                form_name = str(fa[0][0])
            aircraft_out[str(rec_name)] = {
                'id': int(_get(rec, 'id', 0) or 0),
                'index': str(_get(rec, 'index', '') or ''),
                'name': str(_get(rec, 'name', rec_name) or rec_name),
                'nation': str(nation or ''),
                'species': str(species),
                'level': int(_get(rec, 'level', 1) or 1),
                'model': str(_get(rec, 'model', '') or ''),
                'bombName': str(_get(rec, 'bombName', '') or ''),
                'speedMove': float(_get(rec, 'speedMove', 100.) or 100.),
                'speedMoveWithBomb': float(_get(rec, 'speedMoveWithBomb', 100.) or 100.),
                'speedAttack': float(_get(rec, 'speedAttack', 100.) or 100.),
                'speedEscort': float(_get(rec, 'speedEscort', 100.) or 100.),
                'speedDefense': float(_get(rec, 'speedDefense', 80.) or 80.),
                'speedSpinAround': float(_get(rec, 'speedSpinAround', 60.) or 60.),
                'vitalityTime': float(_get(rec, 'vitalityTime', 10.) or 10.),
                'vitalityTimeAir': float(_get(rec, 'vitalityTimeAir', _get(rec, 'vitalityTime', 10.)) or 10.),
                'activeAntiAirAura': float(_get(rec, 'activeAntiAirAura', 0.) or 0.),
                'passiveAntiAirAura': float(_get(rec, 'passiveAntiAirAura', 0.) or 0.),
                'aaAmmoAmount': float(_get(rec, 'aaAmmoAmount', 0.) or 0.),
                'prepareTime': float(_get(rec, 'prepareTime', 5.) or 5.),
                'fuelTime': float(_get(rec, 'fuelTime', 180.) or 180.),
                'launchPrepareTime': float(_get(rec, 'launchPrepareTime', 1.5) or 1.5),
                'launchDelayTime': float(_get(rec, 'launchDelayTime', 0.7) or 0.7),
                'launchMeetingTime': float(_get(rec, 'launchMeetingTime', 7.) or 7.),
                'flightHeight': float(_get(rec, 'flightHeight', 20.) or 20.),
                'flightRadius': float(_get(rec, 'flightRadius', 40.) or 40.),
                'stormingSpeed': float(_get(rec, 'stormingSpeed', 200.) or 200.),
                'stormingAuraCoeff': float(_get(rec, 'stormingAuraCoeff', 10.) or 10.),
                'stormingAmmoSpendCoeff': float(_get(rec, 'stormingAmmoSpendCoeff', 4.) or 4.),
                'stormingTime': float(_get(rec, 'stormingTime', 5.) or 5.),
                'visionToShip': float(_get(rec, 'visionToShip', 11.) or 11.),
                'visionToPlane': float(_get(rec, 'visionToPlane', 8.) or 8.),
                'minVisibilityFactor': float(_get(rec, 'minVisibilityFactor', 8.) or 8.),
                'minVisibilityFactorByPlane': float(_get(rec, 'minVisibilityFactorByPlane', 7.) or 7.),
                'formation': form_name,
                'torpedoSpreading': float(_get(rec, 'torpedoSpreading', 45.) or 45.),
                'torpedoSpreadingGround': float(_get(rec, 'torpedoSpreadingGround', 26.) or 26.),
                'torpedoSpreadingDefense': float(_get(rec, 'torpedoSpreadingDefense', 98.) or 98.),
                'torpedoAimDist': float(_get(rec, 'torpedoAimDist', 80.) or 80.),
                'bombingAttackPointDistance': float(_get(rec, 'bombingAttackPointDistance', 35.) or 35.),
                'bombingAttackPointDistanceGround': float(_get(rec, 'bombingAttackPointDistanceGround', 37.) or 37.),
                'bombSalvoCoef': _to_plain(_get(rec, 'bombSalvoCoef', [1.0, 1.0])),
                'bombSalvoCoefGround': _to_plain(_get(rec, 'bombSalvoCoefGround', [0.6, 0.6])),
                'bombSalvoCoefDefense': _to_plain(_get(rec, 'bombSalvoCoefDefense', [1.5, 1.5])),
                'bombFallingTime': float(_get(rec, 'bombFallingTime', 0.3) or 0.3),
            }
            continue

        if rtype == 'Projectile' and species == 'Bomb':
            bombs_out[str(rec_name)] = {
                'id': int(_get(rec, 'id', 0) or 0),
                'index': str(_get(rec, 'index', '') or ''),
                'name': str(_get(rec, 'name', rec_name) or rec_name),
                'nation': str(nation or ''),
                'species': 'Bomb',
                'ammoType': str(_get(rec, 'ammoType', 'HE') or 'HE'),
                'alphaDamage': float(_get(rec, 'alphaDamage', 0.) or 0.),
                'alphaPiercingHE': float(_get(rec, 'alphaPiercingHE', 0.) or 0.),
                'burnProb': float(_get(rec, 'burnProb', 0.) or 0.),
                'bulletSpeed': float(_get(rec, 'bulletSpeed', 500.) or 500.),
                'bulletMass': float(_get(rec, 'bulletMass', 227.) or 227.),
                'bulletDiametr': float(_get(rec, 'bulletDiametr', 0.254) or 0.254),
                'bulletAirDrag': float(_get(rec, 'bulletAirDrag', 0.35) or 0.35),
                'bulletKrupp': float(_get(rec, 'bulletKrupp', 3.) or 3.),
                'bulletDetonator': float(_get(rec, 'bulletDetonator', 0.01) or 0.01),
                'bulletDetonatorThreshold': float(_get(rec, 'bulletDetonatorThreshold', 2.) or 2.),
                'bulletRicochetAt': float(_get(rec, 'bulletRicochetAt', 60.) or 60.),
                'bulletAlwaysRicochetAt': float(_get(rec, 'bulletAlwaysRicochetAt', 60.) or 60.),
            }
            continue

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
                'depth': float(_get(rec, 'depth', 0.14) or 0.14),
                'uwCritical': float(_get(rec, 'uwCritical', 0.) or 0.),
            }
            if species == 'Artillery':
                shells_out[str(rec_name)] = entry
            else:
                torps_out[str(rec_name)] = entry
            continue

        if rtype != 'Ship' or species not in ('Destroyer', 'Cruiser', 'Battleship', 'AirCarrier'):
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

        if species == 'AirCarrier':
            air_arms = {}
            fc_comps = {}
            plane_comps = {}
            for uinfo in upgrades.values():
                uc = uinfo['components']
                for cname in uc.get('airArmament', ()):
                    if cname not in air_arms:
                        co = _get(rec, cname)
                        if co is not None:
                            air_arms[cname] = {
                                'planesReserveCapacity': int(_get(co, 'planesReserveCapacity', 60) or 60),
                                'deckPlaceCount': int(_get(co, 'deckPlaceCount', 20) or 20),
                                'launchPrepareTime': float(_get(co, 'launchPrepareTime', 0.) or 0.),
                            }
                for cname in uc.get('flightControl', ()):
                    if cname not in fc_comps:
                        co = _get(rec, cname)
                        if co is not None:
                            fc_comps[cname] = {
                                'squadrons': _to_plain(_get(co, 'squadrons', [])),
                                'planesReserveAssignment': _to_plain(_get(co, 'planesReserveAssignment', {})),
                                'prepareTimeFactor': float(_get(co, 'prepareTimeFactor', 1.0) or 1.0),
                                'isGroundAttackEnabled': bool(_get(co, 'isGroundAttackEnabled', True)),
                            }
                for slot_k in ('fighter', 'torpedoBomber', 'diveBomber'):
                    for cname in uc.get(slot_k, ()):
                        if cname not in plane_comps:
                            co = _get(rec, cname)
                            if co is not None:
                                plane_comps[cname] = {
                                    'slot': slot_k,
                                    'planeType': str(_get(co, 'planeType', '') or ''),
                                }
            carriers_out[str(rec_name)] = {
                'id': int(_get(rec, 'id', 0) or 0),
                'index': str(_get(rec, 'index', '') or ''),
                'name': str(rec_name),
                'level': int(_get(rec, 'level', 1) or 1),
                'nation': str(nation or ''),
                'species': 'AirCarrier',
                'group': str(_get(rec, 'group', '') or ''),
                'permoflages': [str(x) for x in (_get(rec, 'permoflages') or ())],
                'components': sorted(comp_keys),
                'upgrades': upgrades,
                'atba': atba_comps,
                'abilities': abilities_out,
                'airArmament': air_arms,
                'flightControls': fc_comps,
                'planeComponents': plane_comps,
            }
            continue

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
        'schema': 3,
        'build': 1219756,
        'dumpedAt': int(time.time()),
        'ships': ships_out,
        'carriers': carriers_out,
        'shells': shells_out,
        'torpedoes': torps_out,
        'bombs': bombs_out,
        'aircraft': aircraft_out,
    }
    tmp = out_path + '.tmp'
    with open(tmp, 'wb') as f:
        json.dump(payload, f, separators=(',', ':'), sort_keys=True)
    if os.path.exists(out_path):
        os.remove(out_path)
    os.rename(tmp, out_path)
    with_atba = sum(1 for s in ships_out.values() if s.get('atba'))
    return len(ships_out), with_atba, len(carriers_out), len(aircraft_out), len(bombs_out), len(shells_out), len(torps_out)


if __name__ == '__main__':
    print('Extracted:', extract_to_file())
