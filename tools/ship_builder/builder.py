# -*- coding: utf-8 -*-
"""Transactional custom-ship installer, editor, validator, and uninstaller for WWS-Offline-0712."""
from __future__ import print_function
import copy
import datetime
import gettext
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zlib

import catalog as CAT

ROOT = CAT.ROOT
SERVER = CAT.SERVER
DATA = CAT.DATA
CLIENT = CAT.CLIENT
PYTHON = os.path.join(ROOT, 'tools', 'python2-2.7.18', 'tools', 'python.exe')
BACKUPS_ROOT = os.path.join(SERVER, 'saves', 'ship-builder-backups')

MANAGED_FILES = (
    os.path.join(CLIENT, 'content', 'offline_ships.json'),
    os.path.join(CLIENT, 'texts', 'zh_cn', 'LC_MESSAGES', 'global.mo'),
    os.path.join(DATA, 'ship-extensions.json'),
    os.path.join(DATA, 'arena_main_slots.json'),
    os.path.join(DATA, 'arena_sections.json'),
    os.path.join(DATA, 'arena_skills.json'),
    os.path.join(DATA, 'arena_visual_slots.json'),
    CAT.CUSTOM_OFFERS_PATH,
    CAT.CUSTOM_CONSUMABLES_PATH,
    CAT.CUSTOM_COMBAT_ORDERS_PATH,
    CAT.REGISTRY_PATH,
)


def running_game_processes():
    found = []
    for name in ('WorldOfWarships.exe', 'wws-local-server.exe'):
        try:
            text = subprocess.check_output(
                ['tasklist', '/FI', 'IMAGENAME eq ' + name, '/NH']).decode('mbcs', 'replace')
        except Exception:
            continue
        if name.lower() in text.lower():
            found.append(name)
    return found


def write_json(path, obj, compact=True):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        if compact:
            json.dump(obj, f, separators=(',', ':'), sort_keys=True)
        else:
            json.dump(obj, f, indent=2, sort_keys=True)
    if os.path.exists(path):
        os.remove(path)
    os.rename(tmp, path)


CUSTOM_CV_FORMATIONS_PATH = os.path.join(DATA, 'custom-cv-formations.json')
MO_TW_PATH = os.path.join(CLIENT, 'texts', 'zh_tw', 'LC_MESSAGES', 'global.mo')
RES_MO_TW_PATH = os.path.join(SERVER, 'client', 'bin', '1219756', 'res', 'texts', 'zh_tw', 'LC_MESSAGES', 'global.mo')


def _sync_extra_mo(add_dict=None, remove_keys=None):
    """Mirror custom ship localization into zh_tw global.mo so Traditional Chinese UI displays real names."""
    if not os.path.isfile(MO_TW_PATH):
        if os.path.isfile(RES_MO_TW_PATH):
            d = os.path.dirname(MO_TW_PATH)
            if not os.path.isdir(d):
                os.makedirs(d)
            shutil.copy2(RES_MO_TW_PATH, MO_TW_PATH)
        else:
            return
    mo_tw = CAT.read_mo_raw(MO_TW_PATH)
    if remove_keys:
        for mk in remove_keys:
            mo_tw.pop(str(mk), None)
    if add_dict:
        mo_tw.update(add_dict)
    write_mo(MO_TW_PATH, mo_tw)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1048576), b''):
            h.update(chunk)
    return h.hexdigest()


def write_mo(path, entries):
    items = sorted(entries.items(), key=lambda kv: kv[0])
    keys = [k.encode('utf-8') if isinstance(k, unicode) else k for k, _ in items]
    vals = [v.encode('utf-8') if isinstance(v, unicode) else v for _, v in items]
    n = len(keys)
    orig_off = 28
    trans_off = orig_off + n * 8
    str_off = trans_off + n * 8
    orig_tab, trans_tab, blobs = [], [], []
    off = str_off
    for kb in keys:
        orig_tab.append(struct.pack('<2I', len(kb), off))
        blobs.append(kb + '\x00')
        off += len(kb) + 1
    for vb in vals:
        trans_tab.append(struct.pack('<2I', len(vb), off))
        blobs.append(vb + '\x00')
        off += len(vb) + 1
    header = struct.pack('<7I', 0x950412de, 0, n, orig_off, trans_off, 0, 0)
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(header)
        f.write(''.join(orig_tab))
        f.write(''.join(trans_tab))
        f.write(''.join(blobs))
    if os.path.exists(path):
        os.remove(path)
    os.rename(tmp, path)


def _gui_pkg_index():
    pkg_path = os.path.join(SERVER, 'client', 'res_packages', 'gui_0001.pkg')
    idx_path = os.path.join(SERVER, 'client', 'bin', '1219756', 'idx', 'gui.idx')
    with open(idx_path, 'rb') as f:
        data = f.read()
    names, count, vols, _, na, fa, va = struct.unpack_from('<4I3Q', data, 16)
    _, _, volume = struct.unpack_from('<3Q', data, 16 + va)
    table = {}
    for i in xrange(names):
        pos = 16 + na + 32 * i
        n, rel, key, parent = struct.unpack_from('<4Q', data, pos)
        table[key] = data[pos + rel:pos + rel + n - 1], parent
    cat = {}
    for i in xrange(count):
        key, vol, offset, comp, _, size, crc, length = struct.unpack_from('<3Q4IQ', data, 16 + fa + i * 48)
        name, parent = table[key]
        if not name.endswith(('.png', '.jpg')):
            continue
        while parent in table:
            folder, parent = table[parent]
            name = folder + '/' + name
        if vol == volume and comp in (0, 5):
            cat[name.lower()] = (offset, comp, size, crc, length)
    return pkg_path, cat


def _extract_gui_icons(base_index, new_index):
    """Extract base ship's real PNG icons/previews from gui_0001.pkg (or res_mods fallback) for new_index."""
    gui_dir = os.path.join(CLIENT, 'gui')
    pkg_path, pkg_cat = _gui_pkg_index()
    templates = [
        ('ship_bars/%s_h.png', 'ship_bars/%s_h.png'),
        ('ship_bars/%s_h_bg.png', 'ship_bars/%s_h_bg.png'),
        ('ship_bars/%s_h_bgdead.png', 'ship_bars/%s_h_bgdead.png'),
        ('ship_dead_icons/%s.png', 'ship_dead_icons/%s.png'),
        ('ship_icons/%s.png', 'ship_icons/%s.png'),
        ('ship_own_icons/%s.png', 'ship_own_icons/%s.png'),
        ('ship_previews/%s.png', 'ship_previews/%s.png'),
        ('ship_previews_ds/%s.png', 'ship_previews_ds/%s.png'),
    ]
    created_files = []
    with open(pkg_path, 'rb') as pf:
        for src_pat, dst_pat in templates:
            src_rel = src_pat % base_index
            dst_rel = dst_pat % new_index
            dst = os.path.join(gui_dir, *dst_rel.split('/'))
            if not os.path.isdir(os.path.dirname(dst)):
                os.makedirs(os.path.dirname(dst))
            entry = pkg_cat.get(('gui/' + src_rel).lower())
            if entry:
                offset, comp, size, crc, length = entry
                pf.seek(offset)
                raw = pf.read(size)
                if comp:
                    raw = zlib.decompress(raw, -15)
                with open(dst, 'wb') as out:
                    out.write(raw)
                created_files.append(dst)
            else:
                # Fallback to res_mods PJSD111 / base
                for fb in (base_index, 'PJSD111'):
                    cand = os.path.join(gui_dir, *(src_pat % fb).split('/'))
                    if os.path.isfile(cand):
                        shutil.copy2(cand, dst)
                        created_files.append(dst)
                        break

    # ship_bars/<INDEX>/config.xml
    cfg_dir = os.path.join(gui_dir, 'ship_bars', new_index)
    if not os.path.isdir(cfg_dir):
        os.makedirs(cfg_dir)
    cfg_path = os.path.join(cfg_dir, 'config.xml')
    with open(cfg_path, 'wb') as f:
        f.write('<data>\n  <health left="22" top="15" right="22" bottom="3"></health>\n</data>\n')
    created_files.append(cfg_path)
    return created_files


def _load_registry():
    if os.path.isfile(CAT.REGISTRY_PATH):
        try:
            return CAT.read_json(CAT.REGISTRY_PATH)
        except Exception:
            pass
    # Seed with PJSD980_Yamakaze if already installed
    reg = {'schema': 1, 'ships': []}
    try:
        ext = CAT.read_json(os.path.join(DATA, 'ship-extensions.json'))
        if '3267245776' in ext.get('port', {}):
            reg['ships'].append({
                'shipId': 3267245776,
                'index': 'PJSD980',
                'recordName': 'PJSD980_Yamakaze',
                'displayName': u'Yamakaze',
                'baseSid': '4282267344',
                'baseName': 'PJSD012_Shimakaze_1943',
                'nation': 'Japan',
                'species': 'Destroyer',
                'level': 10,
                'offerId': 221,
                'coalPrice': 100000,
                'goldPrice': 20000,
                'createdAt': int(time.time()),
                'ownedRecordNames': [
                    'PJSD980_Yamakaze', 'PJPA981_460MM_HE_YAMAKAZE', 'PJPA982_460MM_AP_YAMAKAZE',
                    'PJUH980_D10_HULL_YAMAKAZE', 'PJUA980_D10_ART_YAMAKAZE',
                    'PJUT980_D10_TORP_YAMAKAZE', 'PJUS980_D10_SUO_YAMAKAZE',
                    'PJUE980_D10_ENG_YAMAKAZE',
                ],
                'hullMid': '3267112656',
                'artMid': '3267342032',
                'torpMid': '3266719440',
                'shellIds': ['3266298576', '3265250000'],
                'moKeys': [
                    'IDS_PJSD980', 'IDS_PJSD980_FULL', 'IDS_PJSD980_SHORT',
                    'IDS_PJSD980_DESCR', 'IDS_PJSD980_YEAR', 'IDS_PJSD980_NUMBER',
                    'IDS_PJPA981_460MM_HE_YAMAKAZE', 'IDS_PJPA982_460MM_AP_YAMAKAZE',
                    'IDS_PJUA980_D10_ART_YAMAKAZE', 'IDS_PJUH980_D10_HULL_YAMAKAZE',
                    'IDS_PJUT980_D10_TORP_YAMAKAZE', 'IDS_PJUS980_D10_SUO_YAMAKAZE',
                    'IDS_PJUE980_D10_ENG_YAMAKAZE',
                ],
                'spec': None,
            })
            write_json(CAT.REGISTRY_PATH, reg, compact=False)
    except Exception:
        pass
    return reg


def list_custom_ships():
    return _load_registry().get('ships', [])


def _backup_snapshot(tag):
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + tag
    folder = os.path.join(BACKUPS_ROOT, stamp)
    os.makedirs(folder)
    copied = []
    for p in MANAGED_FILES:
        rel = os.path.relpath(p, ROOT)
        dst = os.path.join(folder, rel)
        if os.path.isfile(p):
            if not os.path.isdir(os.path.dirname(dst)):
                os.makedirs(os.path.dirname(dst))
            shutil.copy2(p, dst)
            copied.append((p, dst, True))
        else:
            copied.append((p, dst, False))
    return folder, copied


def _restore_snapshot(copied, extra_created_files=()):
    for p, dst, existed in copied:
        if existed and os.path.isfile(dst):
            shutil.copy2(dst, p)
        elif not existed and os.path.isfile(p):
            try:
                os.remove(p)
            except OSError:
                pass
    for fp in extra_created_files:
        if os.path.isfile(fp):
            try:
                os.remove(fp)
            except OSError:
                pass


def _allocate_ids(nation, species, need_torp, need_sec, used_ids, used_indices):
    nc = CAT.NATION_CODE.get(nation, 'J')
    sc = CAT.SPECIES_CODE.get(species, 'D')
    # Allocate ship + 5 units using same 3-digit slot from 979 down to 810
    ship_num = None
    for n in xrange(979, 809, -1):
        idxs = [
            'P%sS%s%03d' % (nc, sc, n),
            'P%sUH%03d' % (nc, n),
            'P%sUA%03d' % (nc, n),
            'P%sUS%03d' % (nc, n),
            'P%sUE%03d' % (nc, n),
        ]
        if need_torp:
            idxs.append('P%sUT%03d' % (nc, n))
        ids = [CAT.index_to_id(x) for x in idxs]
        if all(x not in used_indices for x in idxs) and all(str(i) not in used_ids for i in ids):
            ship_num = n
            break
    if ship_num is None:
        raise ValueError('No free custom ship index available for %s %s' % (nation, species))

    def alloc_proj(ptype):
        for n in xrange(979, 700, -1):
            idx = 'P%sP%s%03d' % (nc, ptype, n)
            pid = CAT.index_to_id(idx)
            if idx not in used_indices and str(pid) not in used_ids:
                used_indices.add(idx)
                used_ids.add(str(pid))
                return idx, pid
        raise ValueError('No free projectile index for P%sP%s' % (nc, ptype))

    out = {
        'shipIdx': 'P%sS%s%03d' % (nc, sc, ship_num),
        'shipId': CAT.index_to_id('P%sS%s%03d' % (nc, sc, ship_num)),
        'hullIdx': 'P%sUH%03d' % (nc, ship_num),
        'hullId': CAT.index_to_id('P%sUH%03d' % (nc, ship_num)),
        'artIdx': 'P%sUA%03d' % (nc, ship_num),
        'artId': CAT.index_to_id('P%sUA%03d' % (nc, ship_num)),
        'suoIdx': 'P%sUS%03d' % (nc, ship_num),
        'suoId': CAT.index_to_id('P%sUS%03d' % (nc, ship_num)),
        'engIdx': 'P%sUE%03d' % (nc, ship_num),
        'engId': CAT.index_to_id('P%sUE%03d' % (nc, ship_num)),
    }
    if need_torp:
        out['torpIdx'] = 'P%sUT%03d' % (nc, ship_num)
        out['torpId'] = CAT.index_to_id(out['torpIdx'])
    for k in ('shipIdx', 'hullIdx', 'artIdx', 'suoIdx', 'engIdx', 'torpIdx'):
        if k in out:
            used_indices.add(out[k])
    for k in ('shipId', 'hullId', 'artId', 'suoId', 'engId', 'torpId'):
        if k in out:
            used_ids.add(str(out[k]))

    out['heIdx'], out['heId'] = alloc_proj('A')
    out['apIdx'], out['apId'] = alloc_proj('A')
    if need_torp:
        out['torpProjIdx'], out['torpProjId'] = alloc_proj('T')
    if need_sec:
        out['secShellIdx'], out['secShellId'] = alloc_proj('A')
    return out


def _allocate_cv_ids(nation, need_sec, used_ids, used_indices):
    nc = CAT.NATION_CODE.get(nation, 'A')
    ship_num = None
    for n in xrange(979, 809, -1):
        idxs = [
            'P%sSA%03d' % (nc, n),
            'P%sUH%03d' % (nc, n),
            'P%sUE%03d' % (nc, n),
            'P%sUF%03d' % (nc, n),
            'P%sUI%03d' % (nc, n),
            'P%sUB%03d' % (nc, n),
            'P%sUD%03d' % (nc, n),
        ]
        ids = [CAT.index_to_id(x) for x in idxs]
        if all(x not in used_indices for x in idxs) and all(str(i) not in used_ids for i in ids):
            ship_num = n
            break
    if ship_num is None:
        raise ValueError('No free custom AirCarrier index available for %s' % (nation,))

    def alloc_kind(prefix2):
        for n in xrange(979, 700, -1):
            idx = 'P%s%s%03d' % (nc, prefix2, n)
            pid = CAT.index_to_id(idx)
            if idx not in used_indices and str(pid) not in used_ids:
                used_indices.add(idx)
                used_ids.add(str(pid))
                return idx, pid
        raise ValueError('No free index for P%s%s' % (nc, prefix2))

    out = {
        'shipIdx': 'P%sSA%03d' % (nc, ship_num),
        'shipId': CAT.index_to_id('P%sSA%03d' % (nc, ship_num)),
        'hullIdx': 'P%sUH%03d' % (nc, ship_num),
        'hullId': CAT.index_to_id('P%sUH%03d' % (nc, ship_num)),
        'engIdx': 'P%sUE%03d' % (nc, ship_num),
        'engId': CAT.index_to_id('P%sUE%03d' % (nc, ship_num)),
        'fcIdx': 'P%sUF%03d' % (nc, ship_num),
        'fcId': CAT.index_to_id('P%sUF%03d' % (nc, ship_num)),
        'fIdx': 'P%sUI%03d' % (nc, ship_num),
        'fId': CAT.index_to_id('P%sUI%03d' % (nc, ship_num)),
        'tbIdx': 'P%sUB%03d' % (nc, ship_num),
        'tbId': CAT.index_to_id('P%sUB%03d' % (nc, ship_num)),
        'dbIdx': 'P%sUD%03d' % (nc, ship_num),
        'dbId': CAT.index_to_id('P%sUD%03d' % (nc, ship_num)),
    }
    for k in ('shipIdx', 'hullIdx', 'engIdx', 'fcIdx', 'fIdx', 'tbIdx', 'dbIdx'):
        used_indices.add(out[k])
    for k in ('shipId', 'hullId', 'engId', 'fcId', 'fId', 'tbId', 'dbId'):
        used_ids.add(str(out[k]))

    out['fPlaneIdx'], out['fPlaneId'] = alloc_kind('AF')
    out['tbPlaneIdx'], out['tbPlaneId'] = alloc_kind('AB')
    out['dbPlaneIdx'], out['dbPlaneId'] = alloc_kind('AD')
    out['bombIdx'], out['bombId'] = alloc_kind('PB')
    out['airTorpIdx'], out['airTorpId'] = alloc_kind('PT')
    if need_sec:
        out['secShellIdx'], out['secShellId'] = alloc_kind('PA')
    return out


def _write_cv_moduletree_xml(ship_index, fc_name, hull_name, f_name, tb_name, db_name, eng_name):
    mt_dir = os.path.join(CLIENT, 'gui', 'lobby', 'moduletree')
    if not os.path.isdir(mt_dir):
        os.makedirs(mt_dir)
    mt_path = os.path.join(mt_dir, ship_index + '.xml')
    xml = (
        '<module_tree>\n'
        '  <arrows></arrows>\n'
        '  <modules>\n'
        '    <module name="%s" x="0" y="0"></module>\n'
        '    <module name="%s" x="1" y="0"></module>\n'
        '    <module name="%s" x="2" y="0"></module>\n'
        '    <module name="%s" x="3" y="0"></module>\n'
        '    <module name="%s" x="4" y="0"></module>\n'
        '    <module name="%s" x="5" y="0"></module>\n'
        '  </modules>\n'
        '  <ships></ships>\n'
        '</module_tree>\n'
    ) % (fc_name, hull_name, f_name, tb_name, db_name, eng_name)
    with open(mt_path, 'wb') as f:
        f.write(xml)
    return mt_path


def _isa_max_altitude(v0, mass, diam, drag, pitch_deg=45.0, dt=0.05):
    """Simulate client ISA atmosphere ballistic peak altitude.

    WoWS 0.7.12 precalculate_pitches uses T(y) = 288.15 - 0.0065*y without
    clamping T > 0. Any shell climbing past y = 44330.77m produces NaN density
    and enters an infinite std::vector loop -> 32-bit OOM crash at startup.
    """
    p0, lapse, t0, g, mol, r_gas = 101325.0, 0.0065, 288.15, 9.8, 0.0289644, 8.31447
    exp_p = g * mol / (r_gas * lapse)
    k = 0.5 * float(drag) * (float(diam) * 0.5) ** 2 * math.pi / max(0.1, float(mass))
    rad = math.radians(pitch_deg)
    vx = float(v0) * math.cos(rad)
    vy = float(v0) * math.sin(rad)
    y = 0.0
    ymax = 0.0
    for _ in xrange(120000):
        t = t0 - lapse * y
        if t <= 0.0:
            return float('nan')
        rho = p0 * ((t / t0) ** exp_p) * mol / (r_gas * t)
        v = math.hypot(vx, vy)
        vx += (-k * rho * v * vx) * dt
        vy += (-g - k * rho * v * vy) * dt
        y += vy * dt
        if y > ymax:
            ymax = y
        if y < 0.0:
            break
    return ymax


def safe_max_bullet_speed(mass, diam, drag, alt_cap=39000.0):
    """Return the highest integer m/s whose 45-deg trajectory stays under alt_cap."""
    lo, hi = 200.0, 4500.0
    for _ in xrange(24):
        mid = 0.5 * (lo + hi)
        ym = _isa_max_altitude(mid, mass, diam, drag, 45.0)
        if math.isnan(ym) or ym > alt_cap:
            hi = mid
        else:
            lo = mid
    return float(int(lo // 10) * 10)


def _ensure_armory_hook():
    """Idempotently hook port_arsenal.py to load server/data/custom-armory-offers.json."""
    hook_code = (
        "\n# [ShipBuilder] Load dynamic custom ship offers from server/data/custom-armory-offers.json\n"
        "def _sb_load_custom_armory():\n"
        "    import json as _sb_json, os as _sb_os\n"
        "    _p = _sb_os.path.join(_sb_os.path.dirname(_sb_os.path.abspath(__file__)), 'data', 'custom-armory-offers.json')\n"
        "    if not _sb_os.path.isfile(_p):\n"
        "        _p = _sb_os.path.join(_sb_os.path.dirname(_sb_os.path.dirname(_sb_os.path.abspath(__file__))), 'server', 'data', 'custom-armory-offers.json')\n"
        "    if not _sb_os.path.isfile(_p):\n"
        "        return\n"
        "    try:\n"
        "        with open(_p, 'rb') as _f:\n"
        "            _custom = _sb_json.load(_f)\n"
        "        for _cfg in _custom.get('offers', []):\n"
        "            _oid = int(_cfg['id'])\n"
        "            _sid = int(_cfg['ship'])\n"
        "            _fin = int(_cfg.get('finish') or 0)\n"
        "            _cur = str(_cfg.get('currency') or 'coal')\n"
        "            _prc = int(_cfg.get('price') or 100000)\n"
        "            if _sid not in port_ships.SHIPS:\n"
        "                continue\n"
        "            _permos = port_ships.SHIPS[_sid].get('permoflages') or []\n"
        "            if _fin not in _permos and _permos:\n"
        "                _fin = _permos[0]\n"
        "            if not _fin:\n"
        "                continue\n"
        "            PRICES[_oid] = (_cur, _prc)\n"
        "            _CATALOG[_oid] = dict(id=_oid, name=_cfg.get('name', port_ships.SHIPS[_sid]['index']),\n"
        "                                  description=_cfg.get('description', u''),\n"
        "                                  kind='Ship', item=_sid, ship=0, count=1)\n"
        "            _FINISHES[_sid] = _fin\n"
        "    except Exception:\n"
        "        pass\n"
        "_sb_load_custom_armory()\n"
    )
    anchor = '_CATALOG, _FINISHES = _catalog()'
    targets = [
        os.path.join(SERVER, 'port_arsenal.py'),
        os.path.join(ROOT, 'sideload', 'modules', 'port_arsenal.py'),
    ]
    for path in targets:
        if not os.path.isfile(path):
            continue
        with open(path, 'rb') as f:
            text = f.read()
        if 'custom-armory-offers.json' in text or anchor not in text:
            continue
        bak = path + '.shipbuilder.bak'
        if not os.path.isfile(bak):
            shutil.copy2(path, bak)
        patched = text.replace(anchor, anchor + hook_code, 1)
        tmp = path + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(patched)
        os.remove(path)
        os.rename(tmp, path)


def _pick_valid_assets(ext):
    """Pick an existing supplemental .model + .primitives pair from ship-extensions.json."""
    for assets in ext.get('assets', {}).values():
        if (isinstance(assets, list) and len(assets) >= 2
                and any(a.endswith('.model') for a in assets)
                and any(a.endswith('.primitives') for a in assets)):
            if all(os.path.isfile(os.path.join(CLIENT, *a.split('/'))) for a in assets):
                return list(assets)
    return [
        'content/gameplay/japan/ship/destroyer/JSD050_Yamagiri_1944/JSD050_Yamagiri_1944.model',
        'content/gameplay/japan/ship/destroyer/JSD050_Yamagiri_1944/JSD050_Yamagiri_1944.primitives',
    ]


def _sanitize_slug(name):
    ascii_only = re.sub(r'[^A-Za-z0-9]+', '_', name.encode('ascii', 'ignore')).strip('_')
    return (ascii_only[:24] or 'CustomShip')


def _verify_in_subprocess(ship_id, has_torp):
    code = (
        "import sys, copy, sqlite3\n"
        "sys.path.insert(0, r'%s')\n"
        "import ship_extensions, arena_effects, port_ships, port_arsenal, port_art, port_store, port_arena, arena_air, arena_duel\n"
        "from arena_codec import ArenaCodec\n"
        "sid = %d\n"
        "assert str(sid) in ship_extensions.PACKAGE['port'], 'ship missing from ship_extensions'\n"
        "assert sid in port_ships.SHIPS, 'ship missing from port_ships'\n"
        "art = port_art.load('/art/s%%d.png' %% sid)\n"
        "assert art.startswith('\\x89PNG'), 'invalid preview png'\n"
        "st = copy.deepcopy(port_store.load_profile())\n"
        "st['wallet']['coal'] = max(st['wallet'].get('coal', 0), 5000000)\n"
        "st['wallet']['gold'] = max(st['wallet'].get('gold', 0), 500000)\n"
        "st['slots'] = max(st.get('slots', 0), 5)\n"
        "if not dict(st.get('ships', ())).get(sid):\n"
        "    port_ships.buy_special(st, sid)\n"
        "ship = port_arena.native_ship(st, sid)\n"
        "bot = port_arena.opponent(sid)\n"
        "w = ArenaCodec()\n"
        "assert len(port_arena.world(w, ship, bot, 99999)) > 0\n"
        "air = arena_air.AirWing(sid, dict(st['ships'])[sid])\n"
        "duel = arena_duel.Duel(w, ship, bot, air)\n"
        "duel.clock = 60.0\n"
        "duel.gun_ready = [0.0] * len(duel.gun_ready)\n"
        "duel.cursor[0] = (duel.bot.position[0], 0.0, duel.bot.position[2])\n"
        "duel.ammo = 0\n"
        "assert len(duel.click(True)) > 0, 'HE fire failed'\n"
        "duel.gun_ready = [0.0] * len(duel.gun_ready)\n"
        "duel.ammo = 1\n"
        "assert len(duel.click(True)) > 0, 'AP fire failed'\n"
        "if %s:\n"
        "    duel.tube_ready = [0.0] * len(duel.tube_ready)\n"
        "    duel.cursor[2] = (duel.bot.position[0] - duel.player.position[0], 0.0, duel.bot.position[2] - duel.player.position[2])\n"
        "    assert len(duel.launch(1, 0)) > 0, 'Torpedo launch failed'\n"
        "if duel.xi.keys:\n"
        "    duel.xi.initial()\n"
        "    if duel.xi.burst:\n"
        "        duel.xi.change(126)\n"
        "        assert duel.xi.burst_selected, 'Burst toggle failed'\n"
        "        duel.gun_ready = [0.0] * len(duel.gun_ready)\n"
        "        assert len(duel.click(True)) > 0, 'Burst fire failed'\n"
        "        for _ in xrange(40): duel.clock += 0.1; duel.xi.tick()\n"
        "        duel.xi.change(126)\n"
        "    elif duel.xi.instructions:\n"
        "        duel.xi.progress = 100.0\n"
        "        duel.xi.change(126)\n"
        "        assert duel.xi.ends > duel.clock, 'Combat order activation failed'\n"
        "for _ in xrange(20): duel.tick(0.1)\n"
        "print('DRYRUN_OK mounts=%%d barrels=%%s he=%%.0f@%%.0f ap=%%.0f@%%.0f consumables=%%d fkey=%%s' %% ("
        "ship['guns']['count'], ship['guns'].get('mountBarrels'), "
        "arena_effects.CATALOG['shells'][str(ship['guns']['ammo'][0][0])]['alphaDamage'], ship['guns']['ammo'][0][1], "
        "arena_effects.CATALOG['shells'][str(ship['guns']['ammo'][1][0])]['alphaDamage'], ship['guns']['ammo'][1][1], "
        "len(ship.get('consumables', {})), duel.xi.keys or 'none'))\n"
    ) % (SERVER.replace('\\', '\\\\'), int(ship_id), 'True' if has_torp else 'False')
    proc = subprocess.Popen([PYTHON, '-B', '-c', code], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = proc.communicate()
    return proc.returncode == 0, (out + '\n' + err).decode('utf-8', 'replace').strip()


def _verify_cv_in_subprocess(ship_id):
    code = (
        "import sys, copy, sqlite3\n"
        "sys.path.insert(0, r'%s')\n"
        "import ship_extensions, arena_effects, port_ships, port_arsenal, port_art, port_store, port_arena, arena_air, arena_duel\n"
        "from arena_codec import ArenaCodec\n"
        "sid = %d\n"
        "assert str(sid) in ship_extensions.PACKAGE['port'], 'cv missing from ship_extensions'\n"
        "assert str(sid) in ship_extensions.PACKAGE['air'], 'cv missing from ship_extensions.air'\n"
        "assert sid in port_ships.SHIPS, 'cv missing from port_ships'\n"
        "art = port_art.load('/art/s%%d.png' %% sid)\n"
        "assert art.startswith('\\x89PNG'), 'invalid preview png'\n"
        "st = copy.deepcopy(port_store.load_profile())\n"
        "st['wallet']['coal'] = max(st['wallet'].get('coal', 0), 5000000)\n"
        "st['wallet']['gold'] = max(st['wallet'].get('gold', 0), 500000)\n"
        "st['slots'] = max(st.get('slots', 0), 5)\n"
        "if not dict(st.get('ships', ())).get(sid):\n"
        "    port_ships.buy_special(st, sid)\n"
        "ship = port_arena.native_ship(st, sid)\n"
        "bot = port_arena.opponent(sid)\n"
        "w = ArenaCodec()\n"
        "assert len(port_arena.world(w, ship, bot, 99999)) > 0\n"
        "air = arena_air.AirWing(sid, dict(st['ships'])[sid])\n"
        "assert len(air.groups) > 0, 'no air groups'\n"
        "assert min(air.pool.values()) >= 0, 'negative pool'\n"
        "duel = arena_duel.Duel(w, ship, bot, air)\n"
        "for g in air.groups:\n"
        "    p = g['params']\n"
        "    if g['kind'] == 'Bomber':\n"
        "        pts, aims = arena_air._torpedo_pattern((0.,0.,0.), 0., p, 1, g['count'])\n"
        "        assert len(pts) == g['count'] and len(aims) == g['count']\n"
        "    elif g['kind'] == 'Dive':\n"
        "        pts = arena_air._dive_pattern((0.,0.,0.), 0., p, 1, g['count'])\n"
        "        assert len(pts) == g['count']\n"
        "        assert str(p['item']) in arena_effects.CATALOG['bombs'], 'bomb missing'\n"
        "duel.clock = 10.0\n"
        "if duel.xi.keys and duel.xi.instructions:\n"
        "    duel.xi.initial()\n"
        "    duel.xi.progress = 100.0\n"
        "    duel.xi.change(126)\n"
        "    assert duel.xi.ends > duel.clock, 'CV Combat order activation failed'\n"
        "for _ in xrange(20): duel.tick(0.1)\n"
        "print('CV_DRYRUN_OK squads=%%d pool=%%s kinds=%%s consumables=%%d fkey=%%s' %% ("
        "len(air.groups), dict(air.pool), [(g['kind'], g['count']) for g in air.groups], len(ship.get('consumables', {})), duel.xi.keys or 'none'))\n"
    ) % (SERVER.replace('\\', '\\\\'), int(ship_id))
    proc = subprocess.Popen([PYTHON, '-B', '-c', code], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = proc.communicate()
    return proc.returncode == 0, (out + '\n' + err).decode('utf-8', 'replace').strip()


def _normalize_consumables(spec, base):
    req_cons = spec.get('consumables')
    if not isinstance(req_cons, list) or not req_cons:
        req_cons = base.get('defaultConsumables') or [{'type': 'crashCrew', 'params': dict(CAT.CONSUMABLE_BY_TYPE['crashCrew']['defaults'])}]
    if len(req_cons) > 5:
        raise ValueError('At most 5 consumables (including Damage Control) are allowed')
    chosen_cons = []
    seen_cons_types = set()
    for citem in req_cons:
        ctype = citem.get('type') if isinstance(citem, dict) else None
        if ctype not in CAT.CONSUMABLE_BY_TYPE:
            raise ValueError('Unknown consumable type: %r' % (ctype,))
        cdef = CAT.CONSUMABLE_BY_TYPE[ctype]
        game_ctype = cdef.get('consumableType', ctype)
        if game_ctype in seen_cons_types:
            raise ValueError('Duplicate consumable type is not supported by WoWS 0.7.12: %s' % game_ctype)
        seen_cons_types.add(game_ctype)
        raw_p = citem.get('params') or {}
        dfl = cdef['defaults']
        num_c = int(raw_p.get('numConsumables', dfl['numConsumables']))
        if num_c == 0 or num_c < -1:
            num_c = -1 if num_c < 0 else 1
        norm_p = {
            'reloadTime': round(max(1.0, float(raw_p.get('reloadTime', dfl['reloadTime']))), 1),
            'workTime': round(max(1.0, float(raw_p.get('workTime', dfl['workTime']))), 1),
            'numConsumables': num_c,
        }
        battle_spec = {
            'consumableType': game_ctype,
            'reloadTime': norm_p['reloadTime'],
            'workTime': norm_p['workTime'],
            'numConsumables': norm_p['numConsumables'],
        }
        client_params = {
            'reloadTime': norm_p['reloadTime'],
            'workTime': norm_p['workTime'],
            'numConsumables': norm_p['numConsumables'],
        }
        if game_ctype == 'regenCrew':
            v = round(max(0.001, min(0.5, float(raw_p.get('regenerationHPSpeed', dfl['regenerationHPSpeed'])))), 4)
            norm_p['regenerationHPSpeed'] = battle_spec['regenerationHPSpeed'] = client_params['regenerationHPSpeed'] = v
        elif game_ctype == 'speedBoosters':
            v = round(max(0.01, min(5.0, float(raw_p.get('boostCoeff', dfl['boostCoeff'])))), 3)
            norm_p['boostCoeff'] = battle_spec['boostCoeff'] = client_params['boostCoeff'] = v
        elif game_ctype == 'smokeGenerator':
            lt = round(max(5.0, float(raw_p.get('lifeTime', dfl['lifeTime']))), 1)
            rad = round(max(5.0, float(raw_p.get('radius', dfl['radius']))), 1)
            norm_p['lifeTime'] = battle_spec['lifeTime'] = client_params['lifeTime'] = lt
            norm_p['radius'] = battle_spec['radius'] = client_params['radius'] = rad
            sfx = cdef.get('smokeEffects') or {}
            battle_spec.update({
                'height': 15.0, 'activationDelay': 0.0, 'startDelayTime': 2.0,
                'spawnPointEffect': sfx.get('spawnPointEffect', 'sfx/spawnSmokeScreenPoint.xml'),
                'livePointEffect': sfx.get('livePointEffect', 'sfx/activatedSmokeScreenPoint.xml'),
            })
        elif game_ctype == 'sonar':
            ds_km = round(max(1.0, float(raw_p.get('distShipKm', dfl['distShipKm']))), 2)
            dt_km = round(max(1.0, float(raw_p.get('distTorpedoKm', dfl['distTorpedoKm']))), 2)
            norm_p['distShipKm'] = ds_km
            norm_p['distTorpedoKm'] = dt_km
            battle_spec['distShip'] = client_params['distShip'] = round(ds_km * 1000.0 / 30.0, 2)
            battle_spec['distTorpedo'] = client_params['distTorpedo'] = round(dt_km * 1000.0 / 30.0, 2)
        elif game_ctype == 'rls':
            ds_km = round(max(1.0, float(raw_p.get('distShipKm', dfl['distShipKm']))), 2)
            norm_p['distShipKm'] = ds_km
            battle_spec['distShip'] = client_params['distShip'] = round(ds_km * 1000.0 / 30.0, 2)
        elif game_ctype == 'artilleryBoosters':
            v = round(max(0.05, min(0.95, float(raw_p.get('boostCoeff', dfl['boostCoeff'])))), 2)
            norm_p['boostCoeff'] = battle_spec['boostCoeff'] = client_params['boostCoeff'] = v
        elif game_ctype == 'airDefenseDisp':
            v = round(max(1.05, min(50.0, float(raw_p.get('auraCoeff', dfl['auraCoeff'])))), 2)
            norm_p['auraCoeff'] = battle_spec['auraCoeff'] = client_params['auraCoeff'] = v
        elif game_ctype == 'torpedoReloader':
            v = round(max(0.5, min(60.0, float(raw_p.get('torpedoReloadTime', dfl['torpedoReloadTime'])))), 1)
            norm_p['torpedoReloadTime'] = battle_spec['torpedoReloadTime'] = client_params['torpedoReloadTime'] = v
        elif game_ctype == 'scout':
            v = round(max(1.05, min(5.0, float(raw_p.get('artilleryDistCoeff', dfl['artilleryDistCoeff'])))), 2)
            norm_p['artilleryDistCoeff'] = battle_spec['artilleryDistCoeff'] = client_params['artilleryDistCoeff'] = v
            battle_spec['plane'] = cdef['planeId']
        elif game_ctype == 'fighter':
            battle_spec['plane'] = cdef['planeId']
        chosen_cons.append({
            'type': ctype, 'cdef': cdef, 'norm': norm_p,
            'battle': battle_spec, 'client': client_params,
        })
    return chosen_cons


_ICON_PANEL_MAP = dict((m['key'], m['panelShip']) for m in CAT.FKEY_ICON_MODES)
_INST_BUFF_MAP = dict((b['key'], b) for b in CAT.FKEY_INSTRUCTION_BUFFS)
_BURST_BUFF_MAP = dict((b['key'], b) for b in CAT.FKEY_BURST_BUFFS)
_TRIGGER_MAP = dict((t['key'], t) for t in CAT.FKEY_TRIGGERS)


def _normalize_dispersion(raw_disp, base_disp, is_sec=False, sigma_override=None):
    """Normalize a 10-parameter WoWS dispersion formula for UI, battle JSON, and client GameParams.

    CRITICAL UNIT MAPPING:
    - GameParams (offline_ships.json): taperDist is in METERS (e.g. 5000.0); A_ATBA has no normalDistribution.
    - arena_battle.json (ship-extensions.json): taperDist is in BigWorld units (meters / 30.0).
    - All mount-level fields (idealRadius, minRadius, idealDistance, delim, radiusOnZero/Delim/Max)
      share identical values in GameParams and arena_battle.json.
    """
    raw = raw_disp if isinstance(raw_disp, dict) else {}
    bd = base_disp if isinstance(base_disp, dict) else {}

    def _f(key, dft, lo, hi, nd=3):
        v = raw.get(key)
        if v is None or v == '':
            v = dft
        return round(max(lo, min(hi, float(v))), nd)

    base_sigma = float(bd.get('sigma', 1.0 if is_sec else 2.0))
    if raw.get('sigma') not in (None, ''):
        sigma = _f('sigma', base_sigma, 0.5, 5.0, 3)
    elif sigma_override not in (None, ''):
        sigma = round(max(0.5, min(5.0, float(sigma_override))), 3)
    else:
        sigma = round(max(0.5, min(5.0, base_sigma)), 3)

    ideal_d = _f('idealDistance', float(bd.get('idealDistance', 333.333 if is_sec else 1000.0)), 50.0, 3000.0, 3)
    if (raw.get('slopeA') not in (None, '') or raw.get('interceptK') not in (None, '')) and (
            raw.get('idealRadius') in (None, '') or raw.get('minRadius') in (None, '')):
        base_min = float(bd.get('minRadius', 1.0 if is_sec else 1.5))
        base_ideal = float(bd.get('idealRadius', 20.0 if is_sec else 10.0))
        base_a = 1000.0 * (base_ideal - base_min) / ideal_d
        base_k = 30.0 * base_min
        slope_a = max(0.0, min(500.0, float(raw['slopeA'] if raw.get('slopeA') not in (None, '') else base_a)))
        intercept_k = max(0.0, min(6000.0, float(raw['interceptK'] if raw.get('interceptK') not in (None, '') else base_k)))
        min_r = round(intercept_k / 30.0, 4)
        ideal_r = round(max(0.01, min_r + slope_a * ideal_d / 1000.0), 4)
    else:
        ideal_r = _f('idealRadius', float(bd.get('idealRadius', 20.0 if is_sec else 10.0)), 0.01, 500.0, 4)
        min_r = _f('minRadius', float(bd.get('minRadius', 1.0 if is_sec else 1.5)), 0.0, 200.0, 4)
    slope_a_out = round(1000.0 * (ideal_r - min_r) / ideal_d, 3)
    intercept_k_out = round(30.0 * min_r, 2)

    base_taper_m = float(bd.get('taperDist', 0.0 if is_sec else 133.3333)) * 30.0
    if raw.get('taperDistM') not in (None, ''):
        taper_m = round(max(0.0, min(15000.0, float(raw['taperDistM']))), 1)
    elif raw.get('taperDist') not in (None, ''):
        taper_m = round(max(0.0, min(15000.0, float(raw['taperDist']) * 30.0)), 1)
    else:
        taper_m = round(max(0.0, min(15000.0, base_taper_m)), 1)

    delim = _f('delim', float(bd.get('delim', 0.6 if is_sec else 0.5)), 0.05, 0.95, 3)
    r_zero = _f('radiusOnZero', float(bd.get('radiusOnZero', 0.1 if is_sec else 0.2)), 0.05, 2.0, 3)
    r_delim = _f('radiusOnDelim', float(bd.get('radiusOnDelim', 0.8 if is_sec else 0.5)), 0.05, 2.0, 3)
    r_max = _f('radiusOnMax', float(bd.get('radiusOnMax', 1.0 if is_sec else 0.6)), 0.05, 2.0, 3)
    normal = bool(raw['normal']) if 'normal' in raw else bool(bd.get('normal', True))

    ui_dict = {
        'sigma': sigma,
        'slopeA': slope_a_out,
        'interceptK': intercept_k_out,
        'idealRadius': ideal_r,
        'minRadius': min_r,
        'idealDistance': ideal_d,
        'taperDistM': taper_m,
        'delim': delim,
        'radiusOnZero': r_zero,
        'radiusOnDelim': r_delim,
        'radiusOnMax': r_max,
        'normal': normal,
    }
    battle_dict = {
        'sigma': sigma,
        'idealRadius': ideal_r,
        'minRadius': min_r,
        'idealDistance': ideal_d,
        'taperDist': round(taper_m / 30.0, 4),
        'delim': delim,
        'radiusOnZero': r_zero,
        'radiusOnDelim': r_delim,
        'radiusOnMax': r_max,
        'normal': normal,
    }
    client_comp = {
        'sigmaCount': sigma,
        'taperDist': taper_m,
    }
    if not is_sec:
        client_comp['normalDistribution'] = normal
    client_mount = {
        'idealRadius': ideal_r,
        'minRadius': min_r,
        'idealDistance': ideal_d,
        'delim': delim,
        'radiusOnZero': r_zero,
        'radiusOnDelim': r_delim,
        'radiusOnMax': r_max,
    }
    return ui_dict, battle_dict, client_comp, client_mount


def _normalize_f_key(spec, allow_burst=True):
    """Validate and normalize F-Key configuration (strictly mutually exclusive: none | instructions | burst)."""
    raw = spec.get('fKey')
    if not isinstance(raw, dict):
        return {'mode': 'none'}, None
    mode = str(raw.get('mode') or 'none').strip().lower()
    if mode not in ('none', 'instructions', 'burst'):
        raise ValueError('Invalid F-Key mode: %r (must be none, instructions, or burst)' % (mode,))
    if mode == 'none':
        return {'mode': 'none'}, None
    if mode == 'burst' and not allow_burst:
        raise ValueError('Alternative Firing Mode (Burst Fire) requires main artillery (surface ships only)')

    if mode == 'burst':
        braw = raw.get('burst') or {}
        shots = max(2, min(10, int(braw.get('shotsCount', 3))))
        interval = round(max(0.2, min(15.0, float(braw.get('burstReloadTime', 1.5)))), 2)
        full_cd = round(max(1.0, min(180.0, float(braw.get('fullReloadTime', 35.0)))), 1)
        raw_mods = braw.get('modifiers') or {}
        clean_mods = {}
        for mk, bdef in _BURST_BUFF_MAP.items():
            if mk not in raw_mods or raw_mods[mk] in (None, ''):
                continue
            val = float(raw_mods[mk])
            val = max(float(bdef['min']), min(float(bdef['max']), val))
            if bdef['kind'] == 'mult':
                if abs(val - 1.0) > 1e-4:
                    clean_mods[mk] = round(val, 4)
            else:
                if val > 1e-4:
                    clean_mods[mk] = round(val, 2)
        norm_ui = {
            'mode': 'burst',
            'burst': {
                'shotsCount': shots,
                'burstReloadTime': interval,
                'fullReloadTime': full_cd,
                'modifiers': clean_mods,
            },
        }
        server_entry = {
            'fKeyMode': 'burst',
            'panelShip': 'PASC111',
            'burst': {
                'shotsCount': shots,
                'burstReloadTime': interval,
                'fullReloadTime': full_cd,
                'shotIntensity': 1.0,
                'modifiers': clean_mods,
                'secondaryAmmoList': [],
                'secondaryAmmoPool': {},
            },
        }
        return norm_ui, server_entry

    # mode == 'instructions'
    iraw = raw.get('instructions') or {}
    rmode = str(iraw.get('rageModeName') or 'main_gun_accuracy')
    if rmode not in _ICON_PANEL_MAP:
        rmode = 'main_gun_accuracy'
    cname = (iraw.get('customName') or u'').strip()[:40]
    dur = round(max(1.0, min(600.0, float(iraw.get('boostDuration', 30.0)))), 1)
    dec_delay = round(max(0.0, min(600.0, float(iraw.get('decrementDelay', 45.0)))), 1)
    dec_count = round(max(0.0, min(100.0, float(iraw.get('decrementCount', 4.0)))), 2)
    dec_period = round(max(0.1, min(60.0, float(iraw.get('decrementPeriod', 1.0)))), 2)
    init_prog = round(max(0.0, min(100.0, float(iraw.get('initialProgress', 0.0)))), 1)
    auto_use = bool(iraw.get('isAutoUsage', False))

    raw_mods = iraw.get('modifiers') or {}
    clean_mods = {}
    for mk, bdef in _INST_BUFF_MAP.items():
        if mk not in raw_mods or raw_mods[mk] in (None, ''):
            continue
        if bdef['kind'] == 'bool':
            if bool(raw_mods[mk]):
                clean_mods[mk] = True
        else:
            val = float(raw_mods[mk])
            val = max(float(bdef['min']), min(float(bdef['max']), val))
            if bdef['kind'] == 'mult':
                if abs(val - 1.0) > 1e-4:
                    clean_mods[mk] = round(val, 4)
            else:
                if val > 1e-6:
                    clean_mods[mk] = round(val, 4)

    raw_trigs = iraw.get('triggers') or {}
    clean_trigs = {}
    for tk, tdef in _TRIGGER_MAP.items():
        tv = raw_trigs.get(tk)
        if tv is None or tv == '':
            continue
        if tdef['hasStep']:
            if isinstance(tv, dict):
                prog = max(0.0, min(100.0, float(tv.get('progress', 0.0) or 0.0)))
                step = max(1.0, min(5000000.0, float(tv.get('step', tdef['defaultStep']) or tdef['defaultStep'])))
            else:
                prog = max(0.0, min(100.0, float(tv or 0.0)))
                step = float(tdef['defaultStep'])
            if prog > 1e-6:
                clean_trigs[tk] = {'progress': round(prog, 3), 'step': round(step, 1)}
        else:
            prog = max(0.0, min(100.0, float(tv or 0.0)))
            if prog > 1e-6:
                clean_trigs[tk] = round(prog, 3)

    if not clean_trigs and init_prog < 100.0:
        raise ValueError(u'作战指令至少需要设置一个触发蓄力条件（或将初始进度设为 100%）')
    if not clean_mods:
        raise ValueError(u'作战指令至少需要启用一个生效增益效果')

    norm_ui = {
        'mode': 'instructions',
        'instructions': {
            'customName': cname,
            'rageModeName': rmode,
            'boostDuration': dur,
            'decrementDelay': dec_delay,
            'decrementCount': dec_count,
            'decrementPeriod': dec_period,
            'initialProgress': init_prog,
            'isAutoUsage': auto_use,
            'modifiers': clean_mods,
            'triggers': clean_trigs,
        },
    }
    server_entry = {
        'fKeyMode': 'instructions',
        'customName': cname,
        'panelShip': _ICON_PANEL_MAP[rmode],
        'instructions': dict(norm_ui['instructions']),
    }
    return norm_ui, server_entry


def _save_combat_order(ship_sid, server_entry):
    doc = (CAT.read_json(CAT.CUSTOM_COMBAT_ORDERS_PATH)
           if os.path.isfile(CAT.CUSTOM_COMBAT_ORDERS_PATH)
           else {'schema': 1, 'ships': {}})
    ships_map = doc.setdefault('ships', {})
    if server_entry:
        ships_map[str(ship_sid)] = server_entry
    else:
        ships_map.pop(str(ship_sid), None)
    write_json(CAT.CUSTOM_COMBAT_ORDERS_PATH, doc, compact=False)


def _stock_component_hps(stock_dump, stock_ship_name, comp_kind, comp_name):
    if not stock_dump:
        return []
    srec = stock_dump.get('ships', {}).get(stock_ship_name) or stock_dump.get('carriers', {}).get(stock_ship_name)
    if not srec:
        return []
    comp = (srec.get(comp_kind) or {}).get(comp_name)
    if not comp:
        return []
    return [m['hp'] for m in comp.get('mounts', ()) if m.get('hp')]


def _build_mount_from_donor(off_records, donor, overrides, hl_key, fallback_derive=None):
    """Build a client $components mount record from either a stock donor or a T11 supership donor."""
    if donor and donor.get('isSupership'):
        src_rec = off_records.get(donor['sourceRecord'], {})
        src_mount = src_rec.get('$components', {}).get(donor['sourceComp'], {}).get('$set', {}).get(donor['sourceHp'])
        if src_mount:
            out = copy.deepcopy(src_mount)
            mset = out.setdefault('$set', {})
            for k, v in overrides.items():
                mset[k] = v
            if hl_key and isinstance(mset.get(hl_key), dict):
                mset[hl_key].setdefault('$set', {})['splashBoxes'] = []
            return out
    dpath = [donor['shipName'], donor['comp'], donor['hp']] if donor else list(fallback_derive)
    mset = dict(overrides)
    if hl_key:
        mset[hl_key] = {
            '$derive': dpath + [hl_key],
            '$drop': [],
            '$set': {'splashBoxes': []},
        }
    return {
        '$derive': dpath,
        '$drop': [],
        '$set': mset,
    }


def _calc_pool_and_weights(capacity, roster, custom_weights=None):
    """Guarantee AirWing._pool(capacity, weights, roster) succeeds with >=0 reserve."""
    need = {}
    for k, c in roster:
        need[k] = need.get(k, 0) + int(c)
    if not need:
        raise ValueError('Carrier deck must have at least 1 squadron')
    weights = {}
    for k in ('Fighter', 'Bomber', 'Dive'):
        if k in need:
            w = int((custom_weights or {}).get(k, 0) or 0)
            weights[k] = w if w > 0 else need[k]

    def sim_pool(cap):
        total = float(sum(weights.values()))
        pool = {}
        left = cap
        last = None
        for name in ('Fighter', 'Bomber', 'Dive'):
            if name not in weights:
                continue
            pool[name] = int(min(round(cap * weights[name] / total), left))
            left -= pool[name]
            last = name
        pool[last] += left
        for name, cnt in roster:
            pool[name] -= cnt
        return pool

    cap = max(int(capacity), sum(need.values()))
    pool = sim_pool(cap)
    # If custom weights starve one species below active deck count, increase capacity safely
    guard = 0
    while min(pool.values()) < 0 and guard < 2000:
        cap += 1
        pool = sim_pool(cap)
        guard += 1
    if min(pool.values()) < 0:
        # Fallback to exact proportional weights
        weights = dict(need)
        cap = max(int(capacity), sum(need.values()))
        pool = sim_pool(cap)
    return cap, weights, pool


def delete_custom_ship(ship_id, _skip_running_check=False):
    if not _skip_running_check:
        running = running_game_processes()
        if running:
            raise RuntimeError('Close game and local server first: ' + ', '.join(running))
    ship_id = int(ship_id)
    ship_sid = str(ship_id)
    reg = _load_registry()
    entry = next((r for r in reg['ships'] if int(r['shipId']) == ship_id), None)
    if entry is None:
        raise ValueError('Custom ship %s not found in registry' % ship_id)

    bk_folder, copied = _backup_snapshot('delete-' + entry['index'])
    try:
        # 1. Remove from offline_ships.json
        off = CAT.read_json(CAT.OFFLINE_SHIPS_PATH)
        for rname in entry.get('ownedRecordNames', ()):
            off['records'].pop(rname, None)
        write_json(CAT.OFFLINE_SHIPS_PATH, off, compact=True)
        new_sha = sha256_file(CAT.OFFLINE_SHIPS_PATH)

        # 2. Remove from ship-extensions.json
        ext = CAT.read_json(os.path.join(DATA, 'ship-extensions.json'))
        ext['clientSha256'] = new_sha
        ext['port'].pop(ship_sid, None)
        ext['items'].pop(ship_sid, None)
        ext['assets'].pop(ship_sid, None)
        ext['arena']['health'].pop(ship_sid, None)
        ext['arena']['motion'].pop(ship_sid, None)
        ext.get('air', {}).pop(ship_sid, None)
        for tbl in ('abilities', 'antiAir', 'armor', 'catapults', 'defenses', 'fires', 'floods', 'secondaries', 'ships', 'visibility'):
            ext['battle'].get(tbl, {}).pop(ship_sid, None)
        for sh_id in entry.get('shellIds', ()):
            ext['battle'].get('shells', {}).pop(str(sh_id), None)
            ext['battle'].get('projectiles', {}).pop(str(sh_id), None)
        if entry.get('fcMid'):
            ext['battle'].get('control', {}).pop(str(entry['fcMid']), None)
        for pid in entry.get('planeIds', ()):
            ext['battle'].get('planes', {}).pop(str(pid), None)
        for bid in entry.get('bombIds', ()):
            ext['battle'].get('bombs', {}).pop(str(bid), None)
            ext['battle'].get('projectiles', {}).pop(str(bid), None)
        for tid in entry.get('airTorpIds', ()):
            ext['battle'].get('floodProjectiles', {}).pop(str(tid), None)
            ext['battle'].get('torpedoDepth', {}).pop(str(tid), None)
            ext['battle'].get('torpedoVisibility', {}).pop(str(tid), None)
        write_json(os.path.join(DATA, 'ship-extensions.json'), ext, compact=True)

        # 3. Remove from arena_main_slots, arena_sections, arena_skills, arena_visual_slots
        hull_key = '%s/%s' % (ship_sid, entry['hullMid'])
        art_key = '%s/%s/%s' % (ship_sid, entry['hullMid'], entry['artMid']) if entry.get('artMid') else None
        for fname, key in (
            ('arena_main_slots.json', art_key),
            ('arena_sections.json', hull_key),
            ('arena_visual_slots.json', hull_key),
        ):
            if not key:
                continue
            p = os.path.join(DATA, fname)
            d = CAT.read_json(p)
            if key in d:
                del d[key]
                write_json(p, d, compact=True)
        sk_p = os.path.join(DATA, 'arena_skills.json')
        sk = CAT.read_json(sk_p)
        sk_dirty = False
        if hull_key in sk.get('hulls', {}):
            del sk['hulls'][hull_key]
            sk_dirty = True
        for pid in entry.get('planeIds', ()):
            if str(pid) in sk.get('planes', {}):
                del sk['planes'][str(pid)]
                sk_dirty = True
        if sk_dirty:
            write_json(sk_p, sk, compact=True)

        # 4. Remove from custom-armory-offers.json and custom-consumables.json
        if os.path.isfile(CAT.CUSTOM_OFFERS_PATH):
            co = CAT.read_json(CAT.CUSTOM_OFFERS_PATH)
            co['offers'] = [o for o in co.get('offers', []) if int(o.get('ship', 0)) != ship_id]
            write_json(CAT.CUSTOM_OFFERS_PATH, co, compact=False)
        _ensure_armory_hook()
        if os.path.isfile(CAT.CUSTOM_CONSUMABLES_PATH):
            cc = CAT.read_json(CAT.CUSTOM_CONSUMABLES_PATH)
            cc.get('ships', {}).pop(entry['recordName'], None)
            write_json(CAT.CUSTOM_CONSUMABLES_PATH, cc, compact=False)
        if os.path.isfile(CAT.CUSTOM_COMBAT_ORDERS_PATH):
            _save_combat_order(ship_sid, None)

        # 5. Remove MO keys
        mo = CAT.read_mo_raw(CAT.MO_PATH)
        for mk in entry.get('moKeys', ()):
            mo.pop(str(mk), None)
        write_mo(CAT.MO_PATH, mo)
        _sync_extra_mo(remove_keys=entry.get('moKeys', ()))
        if os.path.isfile(CUSTOM_CV_FORMATIONS_PATH):
            cf = CAT.read_json(CUSTOM_CV_FORMATIONS_PATH)
            dirty_cf = False
            for rname in entry.get('ownedRecordNames', ()):
                if rname in cf:
                    del cf[rname]
                    dirty_cf = True
            if dirty_cf:
                write_json(CUSTOM_CV_FORMATIONS_PATH, cf, compact=False)

        # 6. Remove GUI files
        idx = entry['index']
        gui = os.path.join(CLIENT, 'gui')
        for rel in (
            'ship_bars/%s_h.png', 'ship_bars/%s_h_bg.png', 'ship_bars/%s_h_bgdead.png',
            'ship_dead_icons/%s.png', 'ship_icons/%s.png', 'ship_own_icons/%s.png',
            'ship_previews/%s.png', 'ship_previews_ds/%s.png', 'lobby/moduletree/%s.xml',
        ):
            fp = os.path.join(gui, *(rel % idx).split('/'))
            if os.path.isfile(fp):
                os.remove(fp)
        sb_dir = os.path.join(gui, 'ship_bars', idx)
        if os.path.isdir(sb_dir):
            shutil.rmtree(sb_dir, ignore_errors=True)

        # 7. Update registry
        reg['ships'] = [r for r in reg['ships'] if int(r['shipId']) != ship_id]
        write_json(CAT.REGISTRY_PATH, reg, compact=False)

        # 8. Validate remaining game data loads cleanly
        proc = subprocess.Popen(
            [PYTHON, '-B', '-c', "import sys; sys.path.insert(0, r'%s'); import ship_extensions, arena_effects, port_ships, port_arsenal; print('DELETE_VALID_OK')" % SERVER.replace('\\', '\\\\')],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError('Validation after delete failed:\n' + (out + '\n' + err).decode('utf-8', 'replace'))
        return {'ok': True, 'deleted': entry['index'], 'backup': bk_folder}
    except Exception:
        _restore_snapshot(copied)
        raise


def install_custom_ship(spec):
    """Create (or replace if editing) a custom ship from a UI specification dict.

    Validates everything in a clean Python 2.7 subprocess and rolls back atomically on error.
    """
    running = running_game_processes()
    if running:
        raise RuntimeError('Please close WorldOfWarships.exe and wws-local-server.exe first: ' + ', '.join(running))

    cat = CAT.load_catalog()
    base_sid = str(spec['baseSid'])
    carrier_sids = set(c['sid'] for c in cat.get('baseCarriers', ()))
    if spec.get('shipKind') == 'AirCarrier' or base_sid in carrier_sids:
        return install_custom_carrier(spec)
    base_map = {s['sid']: s for s in cat['baseShips']}
    donor_main_map = {d['key']: d for d in cat['donorMainTurrets']}
    donor_torp_map = {d['key']: d for d in cat['donorTorpedoes']}
    donor_sec_map = {d['key']: d for d in cat['donorSecondaries']}

    if base_sid not in base_map:
        raise ValueError('Unknown base ship: ' + base_sid)
    base = base_map[base_sid]

    display_name = (spec.get('displayName') or u'Custom Ship').strip()
    if not display_name:
        raise ValueError('Display name is required')
    description = (spec.get('description') or (u'Custom %s based on %s.' % (base['species'], base['title']))).strip()
    level = max(8, min(11, int(spec.get('level', base['level']))))
    coal_price = max(1, int(spec.get('coalPrice', 100000)))
    gold_price = max(1, int(spec.get('goldPrice', 20000)))
    fkey_norm, fkey_server = _normalize_f_key(spec, allow_burst=True)

    # Hull overrides
    hp = max(1000, int(spec.get('hp', base['hp'])))
    speed = max(5.0, float(spec.get('speed', base['speed'])))
    turn = max(100.0, float(spec.get('turn', base['turn'])))
    rudder = max(0.5, float(spec.get('rudder', base['rudder'])))
    conceal_ship = max(1.0, float(spec.get('concealShip', base['concealShip'])))
    conceal_plane = max(1.0, float(spec.get('concealPlane', base['concealPlane'])))

    # Main battery spec
    guns_spec = spec.get('guns') or {}
    gun_delay = max(0.5, float(guns_spec.get('delay', base['guns']['delay'])))
    gun_dist_km = max(3.0, float(guns_spec.get('distanceKm', base['guns']['distanceKm'])))
    gun_sigma = max(0.5, float(guns_spec.get('sigma', base['guns']['sigma'])))
    gun_rot = max(0.5, float(guns_spec.get('rotSpeed', base['mainSlots'][0]['rotSpeed'])))
    he_dmg = max(100.0, float(guns_spec.get('heDamage', base['guns']['heDamage'] or 2000.0)))
    he_spd = max(200.0, float(guns_spec.get('heSpeed', base['guns']['heSpeed'] or 800.0)))
    he_fire = max(0.0, min(1.0, float(guns_spec.get('heFire', base['guns']['heFire']))))
    he_pen = max(1.0, float(guns_spec.get('hePen', base['guns']['hePen'] or 25.0)))
    ap_dmg = max(100.0, float(guns_spec.get('apDamage', base['guns']['apDamage'] or 3000.0)))
    ap_spd = max(200.0, float(guns_spec.get('apSpeed', base['guns']['apSpeed'] or 800.0)))
    ap_krupp = max(100.0, float(guns_spec.get('apKrupp', base['guns']['apKrupp'] or 2000.0)))

    # Per-turret donor choices
    req_main_slots = spec.get('mainSlots') or []
    chosen_main = []
    for i, bslot in enumerate(base['mainSlots']):
        dkey = (req_main_slots[i].get('donorKey') if i < len(req_main_slots) else None) or bslot['donorKey']
        donor = donor_main_map.get(dkey) or donor_main_map.get(bslot['donorKey'])
        if donor is None:
            raise ValueError('Invalid main turret donor at slot %d: %s' % (i + 1, dkey))
        slot_rot = float(req_main_slots[i].get('rotSpeed', gun_rot)) if i < len(req_main_slots) and req_main_slots[i].get('rotSpeed') else gun_rot
        chosen_main.append((bslot, donor, max(0.5, slot_rot)))

    primary_donor = chosen_main[0][1]

    # Torpedo spec (only if base hull has torpedo sockets)
    has_torp = bool(base['torpSlots'])
    torp_spec = spec.get('torpedoes') or {}
    req_torp_slots = spec.get('torpSlots') or []
    chosen_torps = []
    if has_torp:
        for i, tslot in enumerate(base['torpSlots']):
            dkey = (req_torp_slots[i].get('donorKey') if i < len(req_torp_slots) else None) or tslot['donorKey']
            donor = donor_torp_map.get(dkey) or donor_torp_map.get(tslot['donorKey'])
            if donor is None:
                raise ValueError('Invalid torpedo donor at slot %d' % (i + 1))
            chosen_torps.append((tslot, donor))

    # Secondary spec (only if base hull has secondary sockets)
    has_sec = bool(base['secSlots'])
    sec_spec = spec.get('secondaries') or {}
    req_sec_slots = spec.get('secSlots') or []
    chosen_secs = []
    if has_sec:
        for i, sslot in enumerate(base['secSlots']):
            dkey = (req_sec_slots[i].get('donorKey') if i < len(req_sec_slots) else None) or sslot['donorKey']
            donor = donor_sec_map.get(dkey)
            chosen_secs.append((sslot, donor))

    # Consumables spec (1 to 5 slots, distinct types)
    req_cons = spec.get('consumables')
    if not isinstance(req_cons, list) or not req_cons:
        req_cons = base.get('defaultConsumables') or [{'type': 'crashCrew', 'params': dict(CAT.CONSUMABLE_BY_TYPE['crashCrew']['defaults'])}]
    if len(req_cons) > 5:
        raise ValueError('At most 5 consumables (including Damage Control) are allowed')
    chosen_cons = []
    seen_cons_types = set()
    for citem in req_cons:
        ctype = citem.get('type') if isinstance(citem, dict) else None
        if ctype not in CAT.CONSUMABLE_BY_TYPE:
            raise ValueError('Unknown consumable type: %r' % (ctype,))
        cdef = CAT.CONSUMABLE_BY_TYPE[ctype]
        game_ctype = cdef.get('consumableType', ctype)
        if game_ctype in seen_cons_types:
            raise ValueError('Duplicate consumable type is not supported by WoWS 0.7.12: %s' % game_ctype)
        seen_cons_types.add(game_ctype)
        raw_p = citem.get('params') or {}
        dfl = cdef['defaults']
        num_c = int(raw_p.get('numConsumables', dfl['numConsumables']))
        if num_c == 0 or num_c < -1:
            num_c = -1 if num_c < 0 else 1
        norm_p = {
            'reloadTime': round(max(1.0, float(raw_p.get('reloadTime', dfl['reloadTime']))), 1),
            'workTime': round(max(1.0, float(raw_p.get('workTime', dfl['workTime']))), 1),
            'numConsumables': num_c,
        }
        battle_spec = {
            'consumableType': game_ctype,
            'reloadTime': norm_p['reloadTime'],
            'workTime': norm_p['workTime'],
            'numConsumables': norm_p['numConsumables'],
        }
        client_params = {
            'reloadTime': norm_p['reloadTime'],
            'workTime': norm_p['workTime'],
            'numConsumables': norm_p['numConsumables'],
        }
        if game_ctype == 'regenCrew':
            v = round(max(0.001, min(0.5, float(raw_p.get('regenerationHPSpeed', dfl['regenerationHPSpeed'])))), 4)
            norm_p['regenerationHPSpeed'] = battle_spec['regenerationHPSpeed'] = client_params['regenerationHPSpeed'] = v
        elif game_ctype == 'speedBoosters':
            v = round(max(0.01, min(5.0, float(raw_p.get('boostCoeff', dfl['boostCoeff'])))), 3)
            norm_p['boostCoeff'] = battle_spec['boostCoeff'] = client_params['boostCoeff'] = v
        elif game_ctype == 'smokeGenerator':
            lt = round(max(5.0, float(raw_p.get('lifeTime', dfl['lifeTime']))), 1)
            rad = round(max(5.0, float(raw_p.get('radius', dfl['radius']))), 1)
            norm_p['lifeTime'] = battle_spec['lifeTime'] = client_params['lifeTime'] = lt
            norm_p['radius'] = battle_spec['radius'] = client_params['radius'] = rad
            sfx = cdef.get('smokeEffects') or {}
            battle_spec.update({
                'height': 15.0, 'activationDelay': 0.0, 'startDelayTime': 2.0,
                'spawnPointEffect': sfx.get('spawnPointEffect', 'sfx/spawnSmokeScreenPoint.xml'),
                'livePointEffect': sfx.get('livePointEffect', 'sfx/activatedSmokeScreenPoint.xml'),
            })
        elif game_ctype == 'sonar':
            ds_km = round(max(1.0, float(raw_p.get('distShipKm', dfl['distShipKm']))), 2)
            dt_km = round(max(1.0, float(raw_p.get('distTorpedoKm', dfl['distTorpedoKm']))), 2)
            norm_p['distShipKm'] = ds_km
            norm_p['distTorpedoKm'] = dt_km
            battle_spec['distShip'] = client_params['distShip'] = round(ds_km * 1000.0 / 30.0, 2)
            battle_spec['distTorpedo'] = client_params['distTorpedo'] = round(dt_km * 1000.0 / 30.0, 2)
        elif game_ctype == 'rls':
            ds_km = round(max(1.0, float(raw_p.get('distShipKm', dfl['distShipKm']))), 2)
            norm_p['distShipKm'] = ds_km
            battle_spec['distShip'] = client_params['distShip'] = round(ds_km * 1000.0 / 30.0, 2)
        elif game_ctype == 'artilleryBoosters':
            v = round(max(0.05, min(0.95, float(raw_p.get('boostCoeff', dfl['boostCoeff'])))), 2)
            norm_p['boostCoeff'] = battle_spec['boostCoeff'] = client_params['boostCoeff'] = v
        elif game_ctype == 'airDefenseDisp':
            v = round(max(1.05, min(50.0, float(raw_p.get('auraCoeff', dfl['auraCoeff'])))), 2)
            norm_p['auraCoeff'] = battle_spec['auraCoeff'] = client_params['auraCoeff'] = v
        elif game_ctype == 'torpedoReloader':
            v = round(max(0.5, min(60.0, float(raw_p.get('torpedoReloadTime', dfl['torpedoReloadTime'])))), 1)
            norm_p['torpedoReloadTime'] = battle_spec['torpedoReloadTime'] = client_params['torpedoReloadTime'] = v
        elif game_ctype == 'scout':
            v = round(max(1.05, min(5.0, float(raw_p.get('artilleryDistCoeff', dfl['artilleryDistCoeff'])))), 2)
            norm_p['artilleryDistCoeff'] = battle_spec['artilleryDistCoeff'] = client_params['artilleryDistCoeff'] = v
            battle_spec['plane'] = cdef['planeId']
        elif game_ctype == 'fighter':
            battle_spec['plane'] = cdef['planeId']
        chosen_cons.append({
            'type': ctype, 'cdef': cdef, 'norm': norm_p,
            'battle': battle_spec, 'client': client_params,
        })

    # If editing an existing custom ship, delete it first inside a fresh backup
    edit_ship_id = spec.get('editShipId')
    bk_folder, copied = _backup_snapshot('install-' + _sanitize_slug(display_name))
    extra_created = []

    try:
        if edit_ship_id:
            delete_custom_ship(int(edit_ship_id), _skip_running_check=True)

        ships = CAT.read_json(os.path.join(DATA, 'ships.json'))
        battle = CAT.read_json(os.path.join(DATA, 'arena_battle.json'))
        items = CAT.read_json(os.path.join(DATA, 'items.json'))
        ext = CAT.read_json(os.path.join(DATA, 'ship-extensions.json'))
        off = CAT.read_json(CAT.OFFLINE_SHIPS_PATH)
        stock_dump = CAT.read_json(CAT.STOCK_DUMP_PATH) if os.path.isfile(CAT.STOCK_DUMP_PATH) else {}

        # Merge stock battle tables with ship-extensions battle tables so T11 superships & shells resolve uniformly
        all_shells_b = dict(battle['shells'])
        all_shells_b.update(ext.get('battle', {}).get('shells', {}))
        def _btable(tbl_name, sid_k):
            v = battle.get(tbl_name, {}).get(sid_k)
            if v is not None:
                return v
            return ext.get('battle', {}).get(tbl_name, {}).get(sid_k)

        used_ids = set(ships.keys()) | set(items.keys()) | set(battle['shells'].keys()) | set(ext['battle'].get('shells', {}).keys())
        used_indices = set()
        for sv in ships.values():
            used_indices.add(sv.get('index', ''))
            for mid, mv in sv.get('modules', {}).items():
                used_ids.add(str(mid))
                used_indices.add(mv.get('name', '').split('_')[0])
        for rv in off['records'].values():
            used_ids.add(str(rv['id']))
            used_indices.add(rv.get('index', ''))

        ids = _allocate_ids(base['nation'], base['species'], has_torp, has_sec, used_ids, used_indices)
        slug = _sanitize_slug(display_name).upper()
        ship_sid = str(ids['shipId'])
        hull_mid = str(ids['hullId'])
        art_mid = str(ids['artId'])
        suo_mid = str(ids['suoId'])
        eng_mid = str(ids['engId'])
        torp_mid = str(ids['torpId']) if has_torp else None

        ship_rec_name = '%s_%s' % (ids['shipIdx'], _sanitize_slug(display_name))
        hull_rec_name = '%s_HULL_%s' % (ids['hullIdx'], slug)
        art_rec_name = '%s_ART_%s' % (ids['artIdx'], slug)
        suo_rec_name = '%s_SUO_%s' % (ids['suoIdx'], slug)
        eng_rec_name = '%s_ENG_%s' % (ids['engIdx'], slug)
        torp_rec_name = ('%s_TORP_%s' % (ids['torpIdx'], slug)) if has_torp else None
        he_rec_name = '%s_HE_%s' % (ids['heIdx'], slug)
        ap_rec_name = '%s_AP_%s' % (ids['apIdx'], slug)
        torp_proj_name = ('%s_TORP_%s' % (ids['torpProjIdx'], slug)) if has_torp else None
        sec_shell_name = ('%s_SEC_%s' % (ids['secShellIdx'], slug)) if has_sec else None

        # Pick valid donor shell templates for HE & AP
        he_src_id = str(guns_spec.get('heDonorId') or primary_donor.get('heId') or base['guns'].get('heId') or '4276077264')
        ap_src_id = str(guns_spec.get('apDonorId') or primary_donor.get('apId') or base['guns'].get('apId') or '4277125840')
        he_src_battle = all_shells_b.get(he_src_id) or battle['shells']['4276077264']
        ap_src_battle = all_shells_b.get(ap_src_id) or battle['shells']['4277125840']

        he_tpl = guns_spec.get('heTemplate') or primary_donor.get('heTemplate') or base['guns'].get('heTemplate') or 'PJPA018_Shell_460mm_HE_C_Type_0'
        ap_tpl = guns_spec.get('apTemplate') or primary_donor.get('apTemplate') or base['guns'].get('apTemplate') or 'PJPA017_Shell_460mm_AP_APC_Type_91'

        # Extended HE & AP shell ballistics / ricochet / normalization / fuse parameters
        def _opt_f(dct, key, dft, lo, hi, nd=4):
            v = dct.get(key)
            if v is None or v == '':
                v = dft
            return round(max(lo, min(hi, float(v))), nd)

        he_cal_mm = _opt_f(guns_spec, 'heCaliberMm', float(he_src_battle['bulletDiametr']) * 1000.0, 20.0, 1000.0, 1)
        he_diam = round(he_cal_mm / 1000.0, 4)
        he_mass = _opt_f(guns_spec, 'heMass', float(he_src_battle['bulletMass']), 1.0, 20000.0, 2)
        he_drag = _opt_f(guns_spec, 'heDrag', float(he_src_battle['bulletAirDrag']), 0.05, 2.0, 4)

        ap_cal_mm = _opt_f(guns_spec, 'apCaliberMm', float(ap_src_battle['bulletDiametr']) * 1000.0, 20.0, 1000.0, 1)
        ap_diam = round(ap_cal_mm / 1000.0, 4)
        ap_mass = _opt_f(guns_spec, 'apMass', float(ap_src_battle['bulletMass']), 1.0, 20000.0, 2)
        ap_drag = _opt_f(guns_spec, 'apDrag', float(ap_src_battle['bulletAirDrag']), 0.05, 2.0, 4)
        ap_ricochet = _opt_f(guns_spec, 'apRicochet', float(ap_src_battle.get('bulletRicochetAt', 45.0)), 0.0, 90.0, 2)
        ap_always_ric = _opt_f(guns_spec, 'apAlwaysRicochet', float(ap_src_battle.get('bulletAlwaysRicochetAt', 60.0)), ap_ricochet, 90.0, 2)
        ap_norm = _opt_f(guns_spec, 'apNormalize', float(ap_src_battle.get('bulletCapNormalizeMaxAngle', 6.0)), 0.0, 45.0, 2)
        ap_det = _opt_f(guns_spec, 'apDetonator', float(ap_src_battle.get('bulletDetonator', 0.033)), 0.001, 0.5, 4)
        ap_det_thr = _opt_f(guns_spec, 'apDetonatorThreshold', float(ap_src_battle.get('bulletDetonatorThreshold', 30.0)), 1.0, 500.0, 1)

        # Normalize Main & Secondary Dispersion Formulas (synced to both client & server)
        bh = base['hullMid']
        base_main_disp_raw = copy.deepcopy(_btable('ships', base_sid)[bh][base['artMid']]['dispersion'][0])
        main_disp_ui, main_disp_b, main_disp_comp, main_disp_mount = _normalize_dispersion(
            guns_spec.get('dispersion'), base_main_disp_raw, is_sec=False, sigma_override=guns_spec.get('sigma'))
        gun_sigma = main_disp_ui['sigma']

        # Clamp shell velocities using FINAL EDITED (mass, diam, drag) to stay safely under
        # the 44.3 km NaN threshold in WorldOfWarships.exe precalculate_pitches!
        warnings = []
        spec_saved = copy.deepcopy(spec)
        he_max_v = safe_max_bullet_speed(he_mass, he_diam, he_drag)
        if he_spd > he_max_v:
            warnings.append('HE velocity clamped %.0f -> %.0f m/s (client 0.7.12 ISA 44.3km pitch-table safety limit)' % (he_spd, he_max_v))
            he_spd = he_max_v
        ap_max_v = safe_max_bullet_speed(ap_mass, ap_diam, ap_drag)
        if ap_spd > ap_max_v:
            warnings.append('AP velocity clamped %.0f -> %.0f m/s (client 0.7.12 ISA 44.3km pitch-table safety limit)' % (ap_spd, ap_max_v))
            ap_spd = ap_max_v

        if isinstance(spec_saved.get('guns'), dict):
            spec_saved['guns'].update({
                'sigma': gun_sigma,
                'dispersion': main_disp_ui,
                'heSpeed': he_spd,
                'heCaliberMm': he_cal_mm,
                'heMass': he_mass,
                'heDrag': he_drag,
                'apSpeed': ap_spd,
                'apCaliberMm': ap_cal_mm,
                'apMass': ap_mass,
                'apDrag': ap_drag,
                'apRicochet': ap_ricochet,
                'apAlwaysRicochet': ap_always_ric,
                'apNormalize': ap_norm,
                'apDetonator': ap_det,
                'apDetonatorThreshold': ap_det_thr,
            })

        # 1. Build offline_ships.json records
        recs = off['records']
        owned_records = []

        recs[he_rec_name] = {
            '$template': he_tpl,
            'id': ids['heId'],
            'index': ids['heIdx'],
            'name': he_rec_name,
            'ammoType': 'HE',
            'alphaDamage': round(he_dmg, 1),
            'damage': round(he_dmg * 0.75, 1),
            'bulletSpeed': round(he_spd, 1),
            'bulletDiametr': he_diam,
            'bulletMass': he_mass,
            'bulletAirDrag': he_drag,
            'alphaPiercingHE': round(he_pen, 1),
            'burnProb': round(he_fire, 4),
            'costCR': 100,
            'typeinfo': {'nation': base['nation'], 'species': 'Artillery', 'type': 'Projectile'},
        }
        owned_records.append(he_rec_name)

        recs[ap_rec_name] = {
            '$template': ap_tpl,
            'id': ids['apId'],
            'index': ids['apIdx'],
            'name': ap_rec_name,
            'ammoType': 'AP',
            'alphaDamage': round(ap_dmg, 1),
            'bulletSpeed': round(ap_spd, 1),
            'bulletDiametr': ap_diam,
            'bulletMass': ap_mass,
            'bulletAirDrag': ap_drag,
            'bulletKrupp': round(ap_krupp, 1),
            'bulletRicochetAt': ap_ricochet,
            'bulletAlwaysRicochetAt': ap_always_ric,
            'bulletCapNormalizeMaxAngle': ap_norm,
            'bulletDetonator': ap_det,
            'bulletDetonatorThreshold': ap_det_thr,
            'costCR': 100,
            'typeinfo': {'nation': base['nation'], 'species': 'Artillery', 'type': 'Projectile'},
        }
        owned_records.append(ap_rec_name)

        # Units (resolve stock $template if base is a T11 supership)
        is_ss_base = bool(base.get('isSupership'))
        base_off_rec = copy.deepcopy(recs[base['name']]) if is_ss_base else None
        def _unit_tpl(mod_name):
            if is_ss_base and mod_name in recs and recs[mod_name].get('$template'):
                return recs[mod_name]['$template']
            return mod_name
        unit_rows = [
            (hull_rec_name, ids['hullIdx'], ids['hullId'], 'HullUnit', _unit_tpl(base['hullModName'])),
            (art_rec_name, ids['artIdx'], ids['artId'], 'ArtilleryUnit', _unit_tpl(base['artModName'])),
            (suo_rec_name, ids['suoIdx'], ids['suoId'], 'SuoUnit', _unit_tpl(base['suoModName'])),
            (eng_rec_name, ids['engIdx'], ids['engId'], 'EngineUnit', _unit_tpl(base['engModName'])),
        ]
        if has_torp:
            unit_rows.append((torp_rec_name, ids['torpIdx'], ids['torpId'], 'TorpedoesUnit', _unit_tpl(base['torpModName'])))
        for uname, uidx, uid, uspecies, utpl in unit_rows:
            recs[uname] = {
                '$template': utpl,
                'id': uid,
                'index': uidx,
                'name': uname,
                'costCR': 0,
                'costXP': 0,
                'typeinfo': {'nation': base['nation'], 'species': uspecies, 'type': 'Unit'},
            }
            owned_records.append(uname)

        # Custom Torpedo projectile if base has torpedoes
        t_speed = float(torp_spec.get('speed', chosen_torps[0][1]['speed'])) if has_torp else 65.0
        t_range_km = float(torp_spec.get('rangeKm', chosen_torps[0][1]['rangeKm'])) if has_torp else 10.0
        t_dmg = int(torp_spec.get('damage', chosen_torps[0][1]['damage'])) if has_torp else 20000
        t_delay = max(1.0, float(torp_spec.get('delay', chosen_torps[0][1]['delay']))) if has_torp else 120.0
        t_arming = max(0.1, float(torp_spec.get('arming', chosen_torps[0][1]['arming']))) if has_torp else 1.0
        t_narrow = max(1.0, float(torp_spec.get('narrowArc', chosen_torps[0][0]['arcs'][0]))) if has_torp else 6.0
        t_wide = max(t_narrow, float(torp_spec.get('wideArc', chosen_torps[0][0]['arcs'][1]))) if has_torp else 20.0

        torp_comp_new = 'A_CustomTorpedoes'
        if has_torp:
            torp_tpl = chosen_torps[0][1].get('torpTemplate') or 'PAPT001_Torpedo_533mm_Mk_15'
            recs[torp_proj_name] = {
                '$template': torp_tpl,
                'id': ids['torpProjId'],
                'index': ids['torpProjIdx'],
                'name': torp_proj_name,
                'ammoType': 'torpedo',
                'alphaDamage': float(t_dmg),
                'damage': round(t_dmg * 0.15, 1),
                'speed': round(t_speed, 1),
                'maxDist': round(t_range_km * 1000.0 / 30.0, 1),
                'costCR': 100,
                'typeinfo': {'nation': base['nation'], 'species': 'Torpedo', 'type': 'Projectile'},
            }
            owned_records.append(torp_proj_name)

        # Custom Secondary shell if base has secondaries
        sec_delay = max(0.5, float(sec_spec.get('delay', base['secSlots'][0]['delay']))) if has_sec else 6.0
        sec_dist_km = max(2.0, float(sec_spec.get('distanceKm', base['secSlots'][0]['distanceKm']))) if has_sec else 6.0
        sec_dmg = max(100.0, float(sec_spec.get('alphaDamage', base['secSlots'][0]['alphaDamage']))) if has_sec else 1800.0
        sec_spd = max(200.0, float(sec_spec.get('bulletSpeed', base['secSlots'][0]['bulletSpeed']))) if has_sec else 800.0
        sec_fire = max(0.0, min(1.0, float(sec_spec.get('burnProb', base['secSlots'][0]['burnProb'])))) if has_sec else 0.05

        sec_disp_ui = sec_disp_b = sec_disp_comp = sec_disp_mount = None
        sec_pen = 21.0
        sec_mass = 25.0
        sec_drag = 0.35
        sec_diam = 0.127
        if has_sec:
            sec_donor0 = next((d for _, d in chosen_secs if d is not None), None)
            sec_src_id = str(sec_donor0['ammoId'] if sec_donor0 and sec_donor0.get('ammoId') else base['secSlots'][0]['ammoId'] or '4273980112')
            sec_src_sh = all_shells_b.get(sec_src_id) or battle['shells']['4273980112']
            sec_pen = _opt_f(sec_spec, 'alphaPiercingHE', float(sec_src_sh.get('alphaPiercingHE', 21.0)), 1.0, 500.0, 1)
            sec_mass = _opt_f(sec_spec, 'bulletMass', float(sec_src_sh.get('bulletMass', 25.0)), 0.5, 5000.0, 2)
            sec_drag = _opt_f(sec_spec, 'bulletAirDrag', float(sec_src_sh.get('bulletAirDrag', 0.35)), 0.05, 2.0, 4)
            sec_diam = float(sec_src_sh.get('bulletDiametr', 0.127))
            sec_max_v = safe_max_bullet_speed(sec_mass, sec_diam, sec_drag)
            if sec_spd > sec_max_v:
                warnings.append('Secondary velocity clamped %.0f -> %.0f m/s (client 0.7.12 ISA 44.3km pitch-table safety limit)' % (sec_spd, sec_max_v))
                sec_spd = sec_max_v
            base_secs_raw = _btable('secondaries', base_sid)[bh]
            base_sec_disp_raw = (base_secs_raw[0].get('dispersion') or [{}])[0] if base_secs_raw else {}
            sec_disp_ui, sec_disp_b, sec_disp_comp, sec_disp_mount = _normalize_dispersion(
                sec_spec.get('dispersion'), base_sec_disp_raw, is_sec=True)
            if isinstance(spec_saved.get('secondaries'), dict):
                spec_saved['secondaries'].update({
                    'bulletSpeed': sec_spd,
                    'alphaPiercingHE': sec_pen,
                    'bulletMass': sec_mass,
                    'bulletAirDrag': sec_drag,
                    'dispersion': sec_disp_ui,
                })
            sec_tpl = (sec_donor0.get('shellTemplate') if sec_donor0 else None) or 'PJPA018_Shell_460mm_HE_C_Type_0'
            recs[sec_shell_name] = {
                '$template': sec_tpl,
                'id': ids['secShellId'],
                'index': ids['secShellIdx'],
                'name': sec_shell_name,
                'ammoType': 'HE',
                'alphaDamage': round(sec_dmg, 1),
                'damage': round(sec_dmg * 0.5, 1),
                'bulletSpeed': round(sec_spd, 1),
                'bulletDiametr': sec_diam,
                'bulletMass': sec_mass,
                'bulletAirDrag': sec_drag,
                'alphaPiercingHE': sec_pen,
                'burnProb': round(sec_fire, 4),
                'costCR': 20,
                'typeinfo': {'nation': base['nation'], 'species': 'Artillery', 'type': 'Projectile'},
            }
            owned_records.append(sec_shell_name)

        # Build ShipUpgradeInfo & $components for the custom ship
        base_stock_ship = ext['port'][base_sid] if is_ss_base else ships[base_sid]
        tpl_ship_name = base_off_rec['$template'] if is_ss_base else base['name']
        if is_ss_base:
            tpl_stock_ship = next((v for v in ships.values() if v.get('name') == tpl_ship_name), None)
            drop_mods = [m['name'] for m in tpl_stock_ship['modules'].values()] if tpl_stock_ship else []
            ss_sui_set = base_off_rec.get('$components', {}).get('ShipUpgradeInfo', {}).get('$set', {})
            def _sui_derive(mod_name):
                d = (ss_sui_set.get(mod_name) or {}).get('$derive')
                return list(d) if d else [tpl_ship_name, 'ShipUpgradeInfo', _unit_tpl(mod_name)]
        else:
            drop_mods = [m['name'] for m in base_stock_ship['modules'].values()]
            def _sui_derive(mod_name):
                return [base['name'], 'ShipUpgradeInfo', mod_name]

        hull_comps_clean = copy.deepcopy(base['hullCompMap'])
        hull_comps_clean['artillery'] = ['A_CustomArtillery']
        if has_torp:
            hull_comps_clean['torpedoes'] = [torp_comp_new]
        if has_sec and base['atbaComp']:
            hull_comps_clean['atba'] = ['A_CustomATBA']
        hull_comps_clean.pop('fireControl', None)
        hull_comps_clean.pop('engine', None)

        sui_set = {
            'costCR': 0,
            'costXP': 0,
            'costGold': gold_price,
            'costSaleGold': 0,
            hull_rec_name: {
                '$derive': _sui_derive(base['hullModName']),
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': hull_comps_clean},
            },
            art_rec_name: {
                '$derive': _sui_derive(base['artModName']),
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': {'artillery': ['A_CustomArtillery']}},
            },
            suo_rec_name: {
                '$derive': _sui_derive(base['suoModName']),
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': {'fireControl': base['hullCompMap'].get('fireControl') or ['A1_FireControl']}},
            },
            eng_rec_name: {
                '$derive': _sui_derive(base['engModName']),
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': {'engine': base['hullCompMap'].get('engine') or ['EngineDefault']}},
            },
        }
        if has_torp:
            sui_set[torp_rec_name] = {
                '$derive': _sui_derive(base['torpModName']),
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': {'torpedoes': [torp_comp_new]}},
            }

        # Build A_CustomArtillery: derive top from stock component, drop any foreign stock HPs, mount each HP from its chosen donor!
        art_set = {'maxDist': round(gun_dist_km * 1000.0, 1)}
        art_set.update(main_disp_comp)
        base_hp_names = set(bslot['hp'] for bslot, _, _ in chosen_main)
        if primary_donor.get('isSupership'):
            art_top_derive = list(primary_donor.get('artDerive') or [tpl_ship_name, 'A_Artillery'])
        else:
            art_top_derive = [primary_donor['shipName'], primary_donor['comp']]
        src_stock_art_hps = _stock_component_hps(stock_dump, art_top_derive[0], 'artillery', art_top_derive[1])
        if not src_stock_art_hps:
            primary_base_ship = base_map.get(primary_donor['shipSid'])
            if primary_base_ship and not primary_base_ship.get('isSupership'):
                src_stock_art_hps = [m['hp'] for m in primary_base_ship['mainSlots']]
        art_drop = [hp_n for hp_n in src_stock_art_hps if hp_n not in base_hp_names]
        for bslot, donor, slot_rot in chosen_main:
            m_ov = {
                'ammoList': [he_rec_name, ap_rec_name],
                'shotDelay': round(gun_delay, 2),
                'rotationSpeed': [round(slot_rot, 2), round(slot_rot, 2)],
                'horizSector': list(bslot['horizSector']),
                'deadZone': [],
                'position': list(bslot['position']),
            }
            m_ov.update(main_disp_mount)
            art_set[bslot['hp']] = _build_mount_from_donor(
                recs, donor, m_ov, 'HitLocationArtillery',
            )

        # Build ShipAbilities (5 slots)
        sa_set = {}
        for si in xrange(5):
            if si < len(chosen_cons):
                cc_item = chosen_cons[si]
                abils_val = [[cc_item['cdef']['abilityName'], cc_item['cdef']['baseVariant']]]
            else:
                abils_val = []
            sa_set['AbilitySlot%d' % si] = {
                '$derive': [tpl_ship_name, 'ShipAbilities', 'AbilitySlot%d' % si],
                '$drop': [],
                '$set': {'slot': si, 'abils': abils_val},
            }

        ship_components = {}
        if is_ss_base:
            # Preserve T11 hull, engine, fireControl, airDefense, directors, finders, radars, airArmament
            for ck, cv in (base_off_rec.get('$components') or {}).items():
                if ck in ('ShipUpgradeInfo', 'ShipAbilities', 'A_Artillery', 'A_ATBA') or 'Torpedoes' in ck:
                    continue
                ship_components[ck] = copy.deepcopy(cv)
        ship_components['ShipUpgradeInfo'] = {
            '$derive': [tpl_ship_name, 'ShipUpgradeInfo'],
            '$drop': sorted(set(drop_mods)),
            '$set': sui_set,
        }
        ship_components['ShipAbilities'] = {
            '$derive': [tpl_ship_name, 'ShipAbilities'],
            '$drop': [],
            '$set': sa_set,
        }
        ship_components['A_CustomArtillery'] = {
            '$derive': art_top_derive,
            '$drop': sorted(set(art_drop)),
            '$set': art_set,
        }

        if has_torp:
            t_set = {}
            torp_base_hps = set(tslot['hp'] for tslot, _ in chosen_torps)
            if is_ss_base:
                ss_tcomp = (base_off_rec.get('$components') or {}).get(base['torpComp'], {})
                torp_top_derive = list(ss_tcomp.get('$derive') or [tpl_ship_name, 'A_Torpedoes'])
                torp_drop = [hp_n for hp_n in _stock_component_hps(stock_dump, torp_top_derive[0], 'torpedoes', torp_top_derive[1]) if hp_n not in torp_base_hps]
            else:
                torp_top_derive = [base['name'], base['torpComp']]
                torp_drop = []
            for tslot, tdonor in chosen_torps:
                t_set[tslot['hp']] = _build_mount_from_donor(
                    recs, tdonor,
                    {
                        'ammoList': [torp_proj_name],
                        'shotDelay': round(t_delay, 2),
                        'torpedoAngles': [round(t_narrow, 2), round(t_wide, 2)],
                        'horizSector': list(tslot['sector']),
                        'deadZone': list(tslot['closed']),
                        'position': list(tslot['position']),
                    },
                    'HitLocationTorpedo',
                )
            ship_components[torp_comp_new] = {
                '$derive': torp_top_derive,
                '$drop': sorted(set(torp_drop)),
                '$set': t_set,
            }

        if has_sec and base['atbaComp']:
            s_set = {'maxDist': round(sec_dist_km * 1000.0, 1)}
            if sec_disp_comp:
                s_set.update(sec_disp_comp)
            sec_base_hps = set(sslot['hp'] for sslot, _ in chosen_secs if sslot.get('hp'))
            if is_ss_base:
                ss_scomp = (base_off_rec.get('$components') or {}).get(base['atbaComp'], {})
                sec_top_derive = list(ss_scomp.get('$derive') or [tpl_ship_name, 'A_ATBA'])
                sec_drop = [hp_n for hp_n in _stock_component_hps(stock_dump, sec_top_derive[0], 'atba', sec_top_derive[1]) if hp_n not in sec_base_hps]
            else:
                sec_top_derive = [base['name'], base['atbaComp']]
                sec_drop = []
            for sslot, sdonor in chosen_secs:
                if not sslot.get('hp'):
                    continue
                mount_set = {
                    'ammoList': [sec_shell_name],
                    'shotDelay': round(sec_delay, 2),
                }
                if sec_disp_mount:
                    mount_set.update(sec_disp_mount)
                if sslot.get('horizSector'):
                    mount_set['horizSector'] = list(sslot['horizSector'])
                if 'deadZone' in sslot:
                    mount_set['deadZone'] = list(sslot['deadZone'])
                has_hl = (sdonor.get('hasHitLocationATBA', True) if sdonor is not None else sslot.get('hasHitLocationATBA', True))
                if sdonor is not None:
                    s_set[sslot['hp']] = _build_mount_from_donor(
                        recs, sdonor, mount_set, 'HitLocationATBA' if has_hl else None)
                elif is_ss_base:
                    ss_self_donor = {
                        'isSupership': True, 'sourceRecord': base['name'],
                        'sourceComp': base['atbaComp'], 'sourceHp': sslot['hp'],
                    }
                    s_set[sslot['hp']] = _build_mount_from_donor(
                        recs, ss_self_donor, mount_set, 'HitLocationATBA' if has_hl else None)
                else:
                    s_set[sslot['hp']] = _build_mount_from_donor(
                        recs, None, mount_set, 'HitLocationATBA' if has_hl else None,
                        fallback_derive=[base['name'], base['atbaComp'], sslot['hp']])
            ship_components['A_CustomATBA'] = {
                '$derive': sec_top_derive,
                '$drop': sorted(set(sec_drop)),
                '$set': s_set,
            }

        # Pick valid permanent camo for special group (ship_extensions requires at least 1 permoflage)
        base_permos = list(base_stock_ship.get('permoflages') or [])
        if not base_permos:
            base_permos = [4168642480]  # PCEP120_Permo_Upgr_10_lvl
        permo_id = int(base_permos[0])
        permo_name = items.get(str(permo_id), {}).get('name') or ext.get('items', {}).get(str(permo_id), {}).get('name')
        if not permo_name:
            # Ensure permo_id exists in stock items.json for ship_extensions validation
            permo_id = 4168642480
            permo_name = items.get(str(permo_id), {}).get('name', 'PCEP120_Permo_Upgr_10_lvl')

        remove_list = list(base['dropComps'])
        if is_ss_base:
            # Remove stock template's original artillery/torp/atba if not already removed
            tpl_dump = (stock_dump.get('ships') or {}).get(tpl_ship_name) or {}
            for ak in (tpl_dump.get('artillery') or {}).keys():
                if ak not in ship_components and ak not in remove_list:
                    remove_list.append(ak)
            for tk in (tpl_dump.get('torpedoes') or {}).keys():
                if tk not in ship_components and tk not in remove_list:
                    remove_list.append(tk)
            for sk_c in (tpl_dump.get('atba') or {}).keys():
                if sk_c not in ship_components and sk_c not in remove_list:
                    remove_list.append(sk_c)
        if has_torp and base['torpComp'] and base['torpComp'] not in remove_list:
            remove_list.append(base['torpComp'])
        if has_sec and base['atbaComp'] and 'A_CustomATBA' in ship_components and base['atbaComp'] not in remove_list:
            remove_list.append(base['atbaComp'])

        # Client App::initPersonality parity check: verify every component referenced in
        # ShipUpgradeInfo actually exists on the resulting ship record!
        stock_comps = base.get('stockComponents') or []
        if stock_comps:
            avail_comps = (set(stock_comps) - set(remove_list)) | set(ship_components.keys())
            missing_refs = []
            for mod_name, mod_cfg in sui_set.items():
                if not isinstance(mod_cfg, dict):
                    continue
                mcomps = (mod_cfg.get('$set') or {}).get('components') or {}
                for slot_type, comp_names in mcomps.items():
                    for cname in (comp_names or ()):
                        if cname not in avail_comps:
                            missing_refs.append('%s/%s (in %s)' % (slot_type, cname, mod_name))
            if missing_refs:
                raise RuntimeError('Client ShipUpgradeInfo component validation failed: ' + ', '.join(missing_refs))

        recs[ship_rec_name] = {
            '$template': tpl_ship_name,
            '$remove': sorted(set(remove_list)),
            'id': ids['shipId'],
            'index': ids['shipIdx'],
            'name': ship_rec_name,
            'level': level,
            'group': 'special',
            'groupCustom': {},
            'isPaperShip': True,
            'canEquipCamouflage': True,
            'maxEquippedFlags': 8,
            'nativePermoflage': '',
            'permoflages': [permo_name],
            'typeinfo': {'nation': base['nation'], 'species': base['species'], 'type': 'Ship'},
            '$components': ship_components,
        }
        owned_records.append(ship_rec_name)

        write_json(CAT.OFFLINE_SHIPS_PATH, off, compact=True)
        new_sha = sha256_file(CAT.OFFLINE_SHIPS_PATH)

        # 2. Update server/data/ship-extensions.json
        ext['clientSha256'] = new_sha
        ext['items'][ship_sid] = {'kind': 'Ship', 'camo': True, 'maxFlags': 8}
        port_mods = {
            hull_mid: {'name': hull_rec_name, 'type': '_Hull', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0},
            art_mid: {'name': art_rec_name, 'type': '_Artillery', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0},
            suo_mid: {'name': suo_rec_name, 'type': '_Suo', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0},
            eng_mid: {'name': eng_rec_name, 'type': '_Engine', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0},
        }
        if has_torp:
            port_mods[torp_mid] = {'name': torp_rec_name, 'type': '_Torpedoes', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0}

        port_abilities = [[c['cdef']['itemId']] for c in chosen_cons]
        while len(port_abilities) < 5:
            port_abilities.append([])

        ext['port'][ship_sid] = {
            'index': ids['shipIdx'],
            'name': ship_rec_name,
            'nation': base['nation'],
            'species': base['species'],
            'level': level,
            'group': 'special',
            'costGold': gold_price,
            'costCR': 0,
            'costXP': 0,
            'maxEquippedFlags': 8,
            'permoflages': [permo_id],
            'abilities': port_abilities,
            'modules': port_mods,
        }
        ext['assets'][ship_sid] = (list(ext['assets'][base_sid]) if is_ss_base and ext.get('assets', {}).get(base_sid) else _pick_valid_assets(ext))
        ext['arena']['health'][ship_sid] = {hull_mid: hp}
        ext['arena']['motion'][ship_sid] = {hull_mid: [round(speed, 2), round(turn, 1), round(rudder, 2)]}

        # Battle shells
        he_b = copy.deepcopy(he_src_battle)
        he_b['alphaDamage'] = round(he_dmg, 1)
        he_b['bulletSpeed'] = round(he_spd, 1)
        he_b['alphaPiercingHE'] = round(he_pen, 1)
        he_b['bulletDiametr'] = he_diam
        he_b['bulletMass'] = he_mass
        he_b['bulletAirDrag'] = he_drag

        ap_b = copy.deepcopy(ap_src_battle)
        ap_b['alphaDamage'] = round(ap_dmg, 1)
        ap_b['bulletSpeed'] = round(ap_spd, 1)
        ap_b['bulletKrupp'] = round(ap_krupp, 1)
        ap_b['bulletDiametr'] = ap_diam
        ap_b['bulletMass'] = ap_mass
        ap_b['bulletAirDrag'] = ap_drag
        ap_b['bulletRicochetAt'] = ap_ricochet
        ap_b['bulletAlwaysRicochetAt'] = ap_always_ric
        ap_b['bulletCapNormalizeMaxAngle'] = ap_norm
        ap_b['bulletDetonator'] = ap_det
        ap_b['bulletDetonatorThreshold'] = ap_det_thr

        shell_ids_created = [str(ids['heId']), str(ids['apId'])]
        ext['battle'].setdefault('shells', {})[str(ids['heId'])] = he_b
        ext['battle']['shells'][str(ids['apId'])] = ap_b
        ext['battle'].setdefault('projectiles', {})[str(ids['heId'])] = round(he_fire, 4)

        if has_sec:
            sec_b = copy.deepcopy(sec_src_sh)
            sec_b['alphaDamage'] = round(sec_dmg, 1)
            sec_b['bulletSpeed'] = round(sec_spd, 1)
            sec_b['alphaPiercingHE'] = sec_pen
            sec_b['bulletMass'] = sec_mass
            sec_b['bulletAirDrag'] = sec_drag
            sec_b['bulletDiametr'] = sec_diam
            ext['battle']['shells'][str(ids['secShellId'])] = sec_b
            ext['battle']['projectiles'][str(ids['secShellId'])] = round(sec_fire, 4)
            shell_ids_created.append(str(ids['secShellId']))

        # Battle ship hull tables & custom consumables
        battle_ab = {}
        needs_catapult = False
        for c in chosen_cons:
            battle_ab[str(c['cdef']['itemId'])] = c['battle']
            if c['cdef'].get('consumableType', c['type']) in ('scout', 'fighter'):
                needs_catapult = True
        ext['battle']['abilities'][ship_sid] = battle_ab
        if needs_catapult:
            base_cat_tbl = _btable('catapults', base_sid) or {}
            base_cat = base_cat_tbl.get(bh, 0)
            ext['battle'].setdefault('catapults', {})[ship_sid] = {hull_mid: base_cat}
        else:
            ext['battle'].get('catapults', {}).pop(ship_sid, None)
        ext['battle']['antiAir'][ship_sid] = {hull_mid: copy.deepcopy(_btable('antiAir', base_sid)[bh])}
        ext['battle']['armor'][ship_sid] = {hull_mid: copy.deepcopy(_btable('armor', base_sid)[bh])}
        ext['battle']['defenses'][ship_sid] = {hull_mid: copy.deepcopy(_btable('defenses', base_sid)[bh])}
        ext['battle']['fires'][ship_sid] = {hull_mid: copy.deepcopy(_btable('fires', base_sid)[bh])}
        ext['battle']['floods'][ship_sid] = {hull_mid: copy.deepcopy(_btable('floods', base_sid)[bh])}
        vis_b = copy.deepcopy(_btable('visibility', base_sid)[bh])
        vis_b['ship'] = round(conceal_ship, 2)
        vis_b['plane'] = round(conceal_plane, 2)
        ext['battle']['visibility'][ship_sid] = {hull_mid: vis_b}

        # Battle secondaries
        if has_sec:
            base_secs = copy.deepcopy(_btable('secondaries', base_sid)[bh])
            sec_out = []
            for i, sb in enumerate(base_secs):
                _, sdonor = chosen_secs[i]
                sb['barrels'] = int(sdonor['barrels']) if sdonor else sb['barrels']
                sb['delay'] = round(sec_delay, 2)
                sb['distance'] = round(sec_dist_km * 1000.0 / 30.0, 4)
                sb['power'] = int(round(sec_dmg / 3.0))
                sb['ammoTypes'] = ['HE']
                sb['ammo'] = [[ids['secShellId'], round(sec_spd, 1), 0, 0]]
                if sec_disp_b:
                    sb['dispersion'] = [copy.deepcopy(sec_disp_b)]
                sec_out.append(sb)
            ext['battle']['secondaries'][ship_sid] = {hull_mid: sec_out}
        else:
            ext['battle']['secondaries'][ship_sid] = {hull_mid: []}

        # Battle main artillery + torpedoes
        mount_barrels = [int(donor['barrels']) for _, donor, _ in chosen_main]
        gun_entry = {
            'barrels': max(mount_barrels),
            'count': len(chosen_main),
            'mountBarrels': mount_barrels,
            'distance': round(gun_dist_km * 1000.0 / 30.0, 4),
            'fireControl': {suo_mid: [1.0, 1.0]},
            'delay': round(gun_delay, 2),
            'ammoTypes': ['HE', 'AP'],
            'ammo': [[ids['heId'], round(he_spd, 1), 0, 0], [ids['apId'], round(ap_spd, 1), 0, 0]],
            'dispersion': [copy.deepcopy(main_disp_b) for _ in chosen_main],
        }
        ship_weapons = {art_mid: gun_entry}

        if has_torp:
            launchers_out = []
            for tslot, tdonor in chosen_torps:
                launchers_out.append({
                    'barrels': int(tdonor['barrels']),
                    'sector': list(tslot['sector']),
                    'arcs': [round(t_narrow, 2), round(t_wide, 2)],
                    'delay': round(t_delay, 2),
                    'closed': list(tslot['closed']),
                    'yawSpeed': 25.0,
                    'ammo': {
                        'speed': round(t_speed, 1),
                        'range': round(t_range_km * 1000.0 / 30.0, 2),
                        'arming': round(t_arming, 2),
                        'damage': int(t_dmg),
                        'id': ids['torpProjId'],
                    },
                })
            ship_weapons[torp_mid] = {
                'barrels': max(l['barrels'] for l in launchers_out),
                'count': len(launchers_out),
                'distance': 0.0,
                'delay': round(t_delay, 2),
                'ammoTypes': ['torpedo'],
                'launchers': launchers_out,
                'ammo': [[ids['torpProjId'], round(t_speed, 1), round(t_range_km * 1000.0 / 30.0, 2), round(t_arming, 2)]],
            }

        ext['battle']['ships'][ship_sid] = {hull_mid: ship_weapons}
        write_json(os.path.join(DATA, 'ship-extensions.json'), ext, compact=True)

        # 3. Update arena_main_slots.json, arena_sections.json, arena_skills.json, arena_visual_slots.json
        ms_p = os.path.join(DATA, 'arena_main_slots.json')
        ms = CAT.read_json(ms_p)
        new_ms = []
        for bslot, _, slot_rot in chosen_main:
            row = list(bslot['slotRow'])
            row[3] = round(slot_rot, 2)
            new_ms.append(row)
        ms['%s/%s/%s' % (ship_sid, hull_mid, art_mid)] = new_ms
        write_json(ms_p, ms, compact=True)

        sec_p = os.path.join(DATA, 'arena_sections.json')
        sec_d = CAT.read_json(sec_p)
        sec_d['%s/%s' % (ship_sid, hull_mid)] = copy.deepcopy(sec_d['%s/%s' % (base_sid, bh)])
        write_json(sec_p, sec_d, compact=True)

        if has_sec:
            vs_p = os.path.join(DATA, 'arena_visual_slots.json')
            vs_d = CAT.read_json(vs_p)
            vs_d['%s/%s' % (ship_sid, hull_mid)] = copy.deepcopy(vs_d['%s/%s' % (base_sid, bh)])
            write_json(vs_p, vs_d, compact=True)

        sk_p = os.path.join(DATA, 'arena_skills.json')
        sk = CAT.read_json(sk_p)
        base_sk = copy.deepcopy(sk['hulls']['%s/%s' % (base_sid, bh)])
        base_gun_locs = copy.deepcopy(base_sk['guns'][base['artMid']]['locations'])
        cal_mm = int(round(ap_b['bulletDiametr'] * 1000))
        sec_cal_mm = int(round(sec_src_sh['bulletDiametr'] * 1000)) if has_sec else 127
        new_sk = {
            'aa': base_sk['aa'],
            'secondary': [sec_cal_mm <= 139 for _ in base['secSlots']] if has_sec else [],
            'rudder': base_sk['rudder'],
            'engine': {eng_mid: base_sk['engine'][base['engMid']]},
            'tubes': ({torp_mid: base_sk['tubes'][base['torpMid']]} if has_torp and base['torpMid'] in base_sk.get('tubes', {}) else {}),
            'guns': {
                art_mid: {
                    'aa': [],
                    'small': cal_mm <= 139,
                    'locations': base_gun_locs,
                }
            },
        }
        sk['hulls']['%s/%s' % (ship_sid, hull_mid)] = new_sk
        write_json(sk_p, sk, compact=True)

        # 4. Extract GUI icons + write moduletree XML
        extra_created.extend(_extract_gui_icons(base['index'], ids['shipIdx']))
        mt_path = os.path.join(CLIENT, 'gui', 'lobby', 'moduletree', ids['shipIdx'] + '.xml')
        mt_lines = [
            '<module_tree>',
            '  <arrows></arrows>',
            '  <modules>',
            '    <module name="%s" x="0" y="0"></module>' % art_rec_name,
            '    <module name="%s" x="1" y="0"></module>' % hull_rec_name,
        ]
        xcol = 2
        if has_torp:
            mt_lines.append('    <module name="%s" x="%d" y="0"></module>' % (torp_rec_name, xcol))
            xcol += 1
        mt_lines.append('    <module name="%s" x="%d" y="0"></module>' % (suo_rec_name, xcol))
        mt_lines.append('    <module name="%s" x="%d" y="0"></module>' % (eng_rec_name, xcol + 1))
        mt_lines.extend(['  </modules>', '  <ships></ships>', '</module_tree>', ''])
        with open(mt_path, 'wb') as f:
            f.write('\n'.join(mt_lines))
        extra_created.append(mt_path)

        # 5. Update global.mo
        mo = CAT.read_mo_raw(CAT.MO_PATH)
        short_tag = _sanitize_slug(display_name)[:5].upper() or ids['shipIdx'][-4:]
        mo_add = {
            'IDS_' + ids['shipIdx']: display_name,
            'IDS_' + ids['shipIdx'] + '_FULL': display_name,
            'IDS_' + ids['shipIdx'] + '_SHORT': short_tag,
            'IDS_' + ids['shipIdx'] + '_DESCR': description,
            'IDS_' + ids['shipIdx'] + '_YEAR': u'1945',
            'IDS_' + ids['shipIdx'] + '_NUMBER': u'1',
            'IDS_' + he_rec_name.upper(): u'%d mm HE (%s)' % (cal_mm, display_name),
            'IDS_' + ap_rec_name.upper(): u'%d mm AP (%s)' % (cal_mm, display_name),
            'IDS_' + art_rec_name.upper(): u'%d mm Main Battery (%s)' % (cal_mm, display_name),
            'IDS_' + hull_rec_name.upper(): u'%s (H)' % display_name,
            'IDS_' + suo_rec_name.upper(): u'Fire Control (%s)' % display_name,
            'IDS_' + eng_rec_name.upper(): u'Propulsion (%s)' % display_name,
        }
        if has_torp:
            mo_add['IDS_' + torp_rec_name.upper()] = u'Torpedoes (%s)' % display_name
            mo_add['IDS_' + torp_proj_name.upper()] = u'Torpedo %.0fkt / %.1fkm (%s)' % (t_speed, t_range_km, display_name)
        if has_sec:
            sec_cal_mm = int(round(sec_src_sh['bulletDiametr'] * 1000))
            mo_add['IDS_' + sec_shell_name.upper()] = u'%d mm Sec HE (%s)' % (sec_cal_mm, display_name)
        mo_encoded = {}
        for mk, mv in mo_add.items():
            enc = mv.encode('utf-8')
            mo[mk] = enc
            mo_encoded[mk] = enc
        write_mo(CAT.MO_PATH, mo)
        _sync_extra_mo(add_dict=mo_encoded)

        # 6. Register in custom-armory-offers.json
        co = CAT.read_json(CAT.CUSTOM_OFFERS_PATH) if os.path.isfile(CAT.CUSTOM_OFFERS_PATH) else {'offers': []}
        used_oids = set(int(o['id']) for o in co.get('offers', [])) | set(range(1, 221))
        offer_id = 221
        while offer_id in used_oids:
            offer_id += 1
        co.setdefault('offers', []).append({
            'id': offer_id,
            'ship': ids['shipId'],
            'finish': permo_id,
            'currency': 'coal',
            'price': coal_price,
            'name': display_name,
            'description': description,
        })
        write_json(CAT.CUSTOM_OFFERS_PATH, co, compact=False)
        _ensure_armory_hook()

        # 6b. Save per-ship custom consumable overrides for client PnFMod sync
        cc_doc = CAT.read_json(CAT.CUSTOM_CONSUMABLES_PATH) if os.path.isfile(CAT.CUSTOM_CONSUMABLES_PATH) else {'schema': 1, 'ships': {}}
        cc_doc.setdefault('ships', {})[ship_rec_name] = [
            {
                'slot': si,
                'index': ids['shipIdx'],
                'ability': c['cdef']['abilityName'],
                'baseVariant': c['cdef']['baseVariant'],
                'type': c['cdef'].get('consumableType', c['type']),
                'params': c['client'],
            }
            for si, c in enumerate(chosen_cons)
        ]
        write_json(CAT.CUSTOM_CONSUMABLES_PATH, cc_doc, compact=False)

        # 6c. Save custom F-Key (Combat Instructions / Burst Fire) config
        _save_combat_order(ship_sid, fkey_server)

        # Save normalized consumables & F-Key into spec_saved for future editing
        spec_saved['consumables'] = [{'type': c['type'], 'params': c['norm']} for c in chosen_cons]
        spec_saved['fKey'] = fkey_norm

        # 7. Save in custom-ships-registry.json
        reg = _load_registry()
        reg['ships'].append({
            'shipId': ids['shipId'],
            'index': ids['shipIdx'],
            'recordName': ship_rec_name,
            'displayName': display_name,
            'baseSid': base_sid,
            'baseName': base['name'],
            'baseTitle': base['title'],
            'nation': base['nation'],
            'species': base['species'],
            'level': level,
            'offerId': offer_id,
            'coalPrice': coal_price,
            'goldPrice': gold_price,
            'fKeyMode': fkey_norm.get('mode', 'none'),
            'createdAt': int(time.time()),
            'ownedRecordNames': owned_records,
            'hullMid': hull_mid,
            'artMid': art_mid,
            'torpMid': torp_mid,
            'shellIds': shell_ids_created,
            'moKeys': sorted(mo_add.keys()),
            'spec': spec_saved,
        })
        write_json(CAT.REGISTRY_PATH, reg, compact=False)

        # 8. Full subprocess verification (rolls back automatically if anything fails!)
        ok, log = _verify_in_subprocess(ids['shipId'], has_torp)
        if not ok:
            raise RuntimeError('Verification failed (all changes rolled back):\n' + log)

        return {
            'ok': True,
            'shipId': ids['shipId'],
            'index': ids['shipIdx'],
            'recordName': ship_rec_name,
            'displayName': display_name,
            'offerId': offer_id,
            'backup': bk_folder,
            'warnings': warnings,
            'verifyLog': log,
        }
    except Exception:
        _restore_snapshot(copied, extra_created)
        raise


def install_custom_carrier(spec):
    """Create (or replace if editing) a custom AirCarrier with full deck, aircraft, weapon & secondary customization."""
    running = running_game_processes()
    if running:
        raise RuntimeError('Please close WorldOfWarships.exe and wws-local-server.exe first: ' + ', '.join(running))

    cat = CAT.load_catalog()
    base_map = {c['sid']: c for c in cat.get('baseCarriers', ())}
    donor_f_map = {d['key']: d for d in cat.get('donorFighters', ())}
    donor_tb_map = {d['key']: d for d in cat.get('donorTorpBombers', ())}
    donor_db_map = {d['key']: d for d in cat.get('donorDiveBombers', ())}
    donor_bomb_map = {d['key']: d for d in cat.get('donorBombs', ())}
    donor_atorp_map = {d['key']: d for d in cat.get('donorAirTorpedoes', ())}
    donor_sec_map = {d['key']: d for d in cat.get('donorSecondaries', ())}

    base_sid = str(spec['baseSid'])
    if base_sid not in base_map:
        raise ValueError('Unknown base carrier: ' + base_sid)
    base = base_map[base_sid]
    warnings = []

    display_name = (spec.get('displayName') or u'Custom Carrier').strip()
    if not display_name:
        raise ValueError('Display name is required')
    description = (spec.get('description') or (u'Custom AirCarrier based on %s.' % base['title'])).strip()
    level = max(8, min(11, int(spec.get('level', base['level']))))
    coal_price = max(1, int(spec.get('coalPrice', 100000)))
    gold_price = max(1, int(spec.get('goldPrice', 20000)))
    fkey_norm, fkey_server = _normalize_f_key(spec, allow_burst=False)

    # Hull overrides
    hp = max(5000, int(spec.get('hp', base['hp'])))
    speed = max(10.0, float(spec.get('speed', base['speed'])))
    turn = max(150.0, float(spec.get('turn', base['turn'])))
    rudder = max(1.0, float(spec.get('rudder', base['rudder'])))
    conceal_ship = max(3.0, float(spec.get('concealShip', base['concealShip'])))
    conceal_plane = max(2.0, float(spec.get('concealPlane', base['concealPlane'])))
    aa_mult = max(0.1, min(50.0, float(spec.get('aaMultiplier', 1.0))))

    # Secondaries
    sec_spec = spec.get('secondaries') or {}
    base_sec_slots = base.get('secSlots') or []
    has_sec = bool(base_sec_slots) and bool(sec_spec.get('enabled', True))
    chosen_secs = []
    sec_delay = 5.0
    sec_dist_km = 5.0
    sec_dmg = 1800.0
    sec_spd = 800.0
    sec_fire = 0.05
    if has_sec:
        s0 = base_sec_slots[0]
        sec_delay = max(0.5, float(sec_spec.get('delay', s0['delay'])))
        sec_dist_km = max(2.0, float(sec_spec.get('distanceKm', s0['distanceKm'])))
        sec_dmg = max(100.0, float(sec_spec.get('alphaDamage', s0['alphaDamage'])))
        sec_spd = max(200.0, float(sec_spec.get('bulletSpeed', s0['bulletSpeed'])))
        sec_fire = max(0.0, min(1.0, float(sec_spec.get('burnProb', s0['burnProb']))))
        req_sec_slots = sec_spec.get('slots') or []
        for i, sslot in enumerate(base_sec_slots):
            dkey = (req_sec_slots[i].get('donorKey') if i < len(req_sec_slots) else None) or sslot['donorKey']
            chosen_secs.append((sslot, donor_sec_map.get(dkey)))

    # Deck / Flight Control
    d_def = base['defaultDeck']
    deck_spec = spec.get('deck') or {}
    n_f = max(0, min(8, int(deck_spec.get('fighters', d_def['fighters']))))
    n_tb = max(0, min(8, int(deck_spec.get('bombers', d_def['bombers']))))
    n_db = max(0, min(8, int(deck_spec.get('dives', d_def['dives']))))
    total_sq = n_f + n_tb + n_db
    if total_sq < 1:
        raise ValueError('Deck must have at least 1 squadron (Fighter, Torpedo Bomber, or Dive Bomber)')
    if total_sq > 8:
        raise ValueError('WoWS 0.7.12 RTS UI supports at most 8 total squadrons (hotkeys 2-9); got %d' % total_sq)

    f_size = max(1, min(8, int(deck_spec.get('fighterSize', d_def['fighterSize']))))
    tb_size = max(1, min(9, int(deck_spec.get('bomberSize', d_def['bomberSize']))))
    db_size = max(1, min(8, int(deck_spec.get('diveSize', d_def['diveSize']))))
    req_hangar = max(1, int(deck_spec.get('hangarCapacity', base['hangarCapacity'])))
    launch_delay = max(0.0, min(15.0, float(deck_spec.get('launchDelay', base['launchDelay']))))
    service_factor = max(0.1, min(3.0, float(deck_spec.get('serviceFactor', d_def['serviceFactor']))))
    manual_drop = bool(deck_spec.get('manualDrop', d_def['manualDrop']))
    custom_weights = deck_spec.get('reserveWeights') if isinstance(deck_spec.get('reserveWeights'), dict) else None

    roster = ([['Fighter', f_size]] * n_f) + ([['Bomber', tb_size]] * n_tb) + ([['Dive', db_size]] * n_db)
    hangar_cap, server_weights, sim_pool = _calc_pool_and_weights(req_hangar, roster, custom_weights)
    if hangar_cap != req_hangar:
        warnings.append('Hangar capacity automatically raised from %d to %d to fit active deck squadrons.' % (req_hangar, hangar_cap))

    # Fighter customization
    f_spec = spec.get('fighter') or {}
    f_key = f_spec.get('donorKey') or d_def['fighterKey']
    if f_key not in donor_f_map:
        f_key = cat['donorFighters'][0]['key']
    df = donor_f_map[f_key]
    f_spd = max(50.0, min(600.0, float(f_spec.get('speedMove', df['speedMove']))))
    f_hp = max(100, min(50000, int(f_spec.get('hp', df['hp']))))
    f_dps = max(1.0, min(2000.0, float(f_spec.get('dps', df['dps']))))
    f_ammo = max(5.0, min(2000.0, float(f_spec.get('ammo', df['ammo']))))
    f_svc = max(0.2, min(60.0, float(f_spec.get('serviceTime', df['serviceTime']))))
    f_fuel = max(30.0, min(1800.0, float(f_spec.get('fuelTime', df['fuelTime']))))
    f_str_spd = max(60.0, min(800.0, float(f_spec.get('strafeSpeed', df['strafeSpeed']))))
    f_str_aura = max(1.0, min(100.0, float(f_spec.get('strafeAura', df['strafeAura']))))
    f_str_cost = max(0.1, min(50.0, float(f_spec.get('strafeCost', df['strafeCost']))))
    f_str_time = max(0.5, min(30.0, float(f_spec.get('strafeTime', df['strafeTime']))))
    f_vis_ship = max(3.0, min(30.0, float(f_spec.get('visionShip', df['visionShip']))))
    f_vis_plane = max(3.0, min(25.0, float(f_spec.get('visionPlane', df['visionPlane']))))
    f_det_ship = max(1.0, min(20.0, float(f_spec.get('detectShip', df['detectShip']))))
    f_det_plane = max(1.0, min(20.0, float(f_spec.get('detectPlane', df['detectPlane']))))

    # Torpedo Bomber & Air Torpedo customization
    tb_spec = spec.get('torpBomber') or {}
    tb_key = tb_spec.get('donorKey') or d_def['bomberKey']
    if tb_key not in donor_tb_map:
        tb_key = cat['donorTorpBombers'][0]['key']
    dtb = donor_tb_map[tb_key]
    tb_spd = max(50.0, min(600.0, float(tb_spec.get('speedMove', dtb['speedMove']))))
    tb_spd_l = max(50.0, min(600.0, float(tb_spec.get('speedLoaded', dtb['speedLoaded']))))
    tb_hp = max(100, min(50000, int(tb_spec.get('hp', dtb['hp']))))
    tb_rear = max(0.0, min(1000.0, float(tb_spec.get('rearDps', dtb['rearDps']))))
    tb_svc = max(0.2, min(60.0, float(tb_spec.get('serviceTime', dtb['serviceTime']))))
    tb_fuel = max(30.0, min(1800.0, float(tb_spec.get('fuelTime', dtb['fuelTime']))))
    tb_form = str(tb_spec.get('formation') or dtb['formation'])
    if tb_form not in CAT.TORPEDO_FORMATION_MAX:
        tb_form = 'WideTorpedo'
    if tb_size > CAT.TORPEDO_FORMATION_MAX[tb_form]:
        warnings.append('Torpedo formation %s supports max %d planes; switched to WideTorpedo (max 9) for %d-plane squads.' % (
            tb_form, CAT.TORPEDO_FORMATION_MAX[tb_form], tb_size))
        tb_form = 'WideTorpedo'
    tb_spr_auto = max(1.0, min(120.0, float(tb_spec.get('spreadAuto', dtb['spreadAuto']))))
    tb_spr_man = max(1.0, min(120.0, float(tb_spec.get('spreadManual', dtb['spreadManual']))))
    tb_drop = max(10.0, min(80.0, float(tb_spec.get('dropDist', dtb['dropDist']))))
    tb_adrop = max(10.0, min(80.0, float(tb_spec.get('aimedDropDist', dtb['aimedDropDist']))))
    tb_vis_ship = max(3.0, min(30.0, float(tb_spec.get('visionShip', dtb['visionShip']))))
    tb_vis_plane = max(3.0, min(25.0, float(tb_spec.get('visionPlane', dtb['visionPlane']))))
    tb_det_ship = max(1.0, min(20.0, float(tb_spec.get('detectShip', dtb['detectShip']))))
    tb_det_plane = max(1.0, min(20.0, float(tb_spec.get('detectPlane', dtb['detectPlane']))))

    at_key = tb_spec.get('torpKey') or dtb['torpKey']
    if at_key not in donor_atorp_map:
        at_key = cat['donorAirTorpedoes'][0]['key']
    dat = donor_atorp_map[at_key]
    at_dmg = max(500, min(200000, int(round(float(tb_spec.get('torpDamage', dtb['torpDamage']))))))
    at_spd = max(15.0, min(250.0, float(tb_spec.get('torpSpeed', dtb['torpSpeed']))))
    at_rng_km = max(1.0, min(25.0, float(tb_spec.get('torpRangeKm', dtb['torpRangeKm']))))
    at_arm = max(0.5, min(15.0, float(tb_spec.get('torpArming', dtb['torpArming']))))
    at_flood = max(0.0, min(3.0, float(tb_spec.get('torpFlood', dtb['torpFlood']))))
    at_vis_km = max(0.3, min(5.0, float(tb_spec.get('torpVisibilityKm', dtb['torpVisibilityKm']))))
    at_depth = max(0.05, min(1.0, float(tb_spec.get('torpDepth', dtb['torpDepth']))))

    # Dive Bomber & Bomb customization
    def _num(dct, key, dft, alt_key=None):
        v = dct.get(key)
        if (v is None or v == '') and alt_key:
            v = dct.get(alt_key)
        return float(dft if (v is None or v == '') else v)

    db_spec = spec.get('diveBomber') or {}
    db_key = db_spec.get('donorKey') or d_def['diveKey']
    if db_key not in donor_db_map:
        db_key = cat['donorDiveBombers'][0]['key']
    ddb = donor_db_map[db_key]
    db_spd = max(50.0, min(600.0, _num(db_spec, 'speedMove', ddb['speedMove'])))
    db_spd_l = max(50.0, min(600.0, _num(db_spec, 'speedLoaded', ddb['speedLoaded'])))
    db_hp = max(100, min(50000, int(_num(db_spec, 'hp', ddb['hp']))))
    db_rear = max(0.0, min(1000.0, _num(db_spec, 'rearDps', ddb['rearDps'])))
    db_svc = max(0.2, min(60.0, _num(db_spec, 'serviceTime', ddb['serviceTime'])))
    db_fuel = max(30.0, min(1800.0, _num(db_spec, 'fuelTime', ddb['fuelTime'])))
    db_sc_auto = max(0.1, min(3.0, _num(db_spec, 'salvoAuto', ddb['salvoAuto'], 'scaleAuto')))
    db_sc_man = max(0.1, min(3.0, _num(db_spec, 'salvoManual', ddb['salvoManual'], 'scaleManual')))
    db_sc_def = max(0.1, min(4.0, _num(db_spec, 'salvoDefense', ddb['salvoDefense'], 'scaleDef')))
    db_fall = max(0.05, min(3.0, _num(db_spec, 'bombFallTime', ddb['bombFallTime'], 'fallTime')))
    db_vis_ship = max(3.0, min(30.0, _num(db_spec, 'visionShip', ddb['visionShip'])))
    db_vis_plane = max(3.0, min(25.0, _num(db_spec, 'visionPlane', ddb['visionPlane'])))
    db_det_ship = max(1.0, min(20.0, _num(db_spec, 'detectShip', ddb['detectShip'])))
    db_det_plane = max(1.0, min(20.0, _num(db_spec, 'detectPlane', ddb['detectPlane'])))

    b_key = db_spec.get('bombKey') or ddb['bombKey']
    if b_key not in donor_bomb_map:
        b_key = cat['donorBombs'][0]['key']
    dbomb = donor_bomb_map[b_key]
    b_type = str(db_spec.get('bombType') or dbomb['ammoType']).upper()
    if b_type not in ('HE', 'AP'):
        b_type = 'HE'
    b_dmg = max(500.0, min(200000.0, float(db_spec.get('bombDamage', dbomb['alphaDamage']))))
    b_pen = max(0.0, min(500.0, float(db_spec.get('bombPen', dbomb['alphaPiercingHE']))))
    b_fire = max(0.0, min(5.0, float(db_spec.get('bombFire', dbomb['burnProb']))))
    b_krupp = max(1.0, min(5000.0, float(db_spec.get('bombKrupp', dbomb['bulletKrupp']))))
    b_fuse = max(1.0, min(200.0, float(db_spec.get('bombFuse', dbomb['bulletDetonatorThreshold']))))

    # Consumables
    chosen_cons = _normalize_consumables(spec, base)

    edit_ship_id = spec.get('editShipId')
    bk_folder, copied = _backup_snapshot('install-cv-' + _sanitize_slug(display_name))
    extra_created = []

    try:
        if edit_ship_id:
            delete_custom_ship(int(edit_ship_id), _skip_running_check=True)

        ships = CAT.read_json(os.path.join(DATA, 'ships.json'))
        battle = CAT.read_json(os.path.join(DATA, 'arena_battle.json'))
        items = CAT.read_json(os.path.join(DATA, 'items.json'))
        ext = CAT.read_json(os.path.join(DATA, 'ship-extensions.json'))
        off = CAT.read_json(CAT.OFFLINE_SHIPS_PATH)
        stock_dump = CAT.read_json(CAT.STOCK_DUMP_PATH) if os.path.isfile(CAT.STOCK_DUMP_PATH) else {}

        # Merge stock battle tables with ship-extensions battle tables so T11 superships & shells resolve uniformly
        all_shells_b = dict(battle['shells'])
        all_shells_b.update(ext.get('battle', {}).get('shells', {}))
        def _btable(tbl_name, sid_k):
            v = battle.get(tbl_name, {}).get(sid_k)
            if v is not None:
                return v
            return ext.get('battle', {}).get(tbl_name, {}).get(sid_k)
        stock_dump = CAT.read_json(CAT.STOCK_DUMP_PATH) if os.path.isfile(CAT.STOCK_DUMP_PATH) else {}

        # Collect all used IDs and indices
        used_ids = set(ships.keys()) | set(items.keys())
        used_indices = set()
        for v in ships.values():
            used_indices.add(v.get('index', ''))
            for mid in v.get('modules', {}):
                used_ids.add(str(mid))
        for tbl in ('shells', 'bombs', 'planes', 'control'):
            used_ids.update(battle.get(tbl, {}).keys())
            used_ids.update(ext.get('battle', {}).get(tbl, {}).keys())
        for r in off['records'].values():
            used_ids.add(str(r['id']))
            used_indices.add(r.get('index', ''))

        ids = _allocate_cv_ids(base['nation'], has_sec, used_ids, used_indices)
        slug = _sanitize_slug(display_name)
        ship_rec_name = '%s_%s' % (ids['shipIdx'], slug)
        hull_rec_name = '%s_HULL_%s' % (ids['hullIdx'], slug[:12].upper())
        eng_rec_name = '%s_ENG_%s' % (ids['engIdx'], slug[:12].upper())
        fc_rec_name = '%s_FC_%s' % (ids['fcIdx'], slug[:12].upper())
        f_rec_name = '%s_F_%s' % (ids['fIdx'], slug[:12].upper())
        tb_rec_name = '%s_TB_%s' % (ids['tbIdx'], slug[:12].upper())
        db_rec_name = '%s_DB_%s' % (ids['dbIdx'], slug[:12].upper())

        f_plane_name = '%s_F_%s' % (ids['fPlaneIdx'], slug[:12].upper())
        tb_plane_name = '%s_TB_%s' % (ids['tbPlaneIdx'], slug[:12].upper())
        db_plane_name = '%s_DB_%s' % (ids['dbPlaneIdx'], slug[:12].upper())
        bomb_rec_name = '%s_BOMB_%s' % (ids['bombIdx'], slug[:12].upper())
        atorp_rec_name = '%s_AIRTORP_%s' % (ids['airTorpIdx'], slug[:10].upper())

        ship_sid = str(ids['shipId'])
        hull_mid = str(ids['hullId'])
        eng_mid = str(ids['engId'])
        fc_mid = str(ids['fcId'])
        f_mid = str(ids['fId'])
        tb_mid = str(ids['tbId'])
        db_mid = str(ids['dbId'])
        f_pid = str(ids['fPlaneId'])
        tb_pid = str(ids['tbPlaneId'])
        db_pid = str(ids['dbPlaneId'])
        bomb_id = str(ids['bombId'])
        atorp_id = str(ids['airTorpId'])

        base_stock_ship = ships[base_sid]
        recs = off['records']
        owned_records = []

        # 1a. Create 6 Unit records
        unit_defs = [
            (hull_rec_name, ids['hullId'], ids['hullIdx'], base['hullModName'], 'HullUnit'),
            (eng_rec_name, ids['engId'], ids['engIdx'], base['engModName'], 'EngineUnit'),
            (fc_rec_name, ids['fcId'], ids['fcIdx'], base['fcModName'], 'FlightControlUnit'),
            (f_rec_name, ids['fId'], ids['fIdx'], base['fModName'], 'FighterTypeUnit'),
            (tb_rec_name, ids['tbId'], ids['tbIdx'], base['tbModName'], 'TorpedoBomberTypeUnit'),
            (db_rec_name, ids['dbId'], ids['dbIdx'], base['dbModName'], 'DiveBomberTypeUnit'),
        ]
        for uname, uid, uidx, tpl_u, uspec in unit_defs:
            recs[uname] = {
                '$template': tpl_u,
                'id': uid, 'index': uidx, 'name': uname,
                'costCR': 0, 'costXP': 0,
                'typeinfo': {'nation': base['nation'], 'species': uspec, 'type': 'Unit'},
            }
            owned_records.append(uname)

        # 1b. Create custom Air Torpedo & custom Bomb records
        at_base_dmg = round(max(100.0, at_dmg * 0.10), 1)
        at_alpha = round((at_dmg - at_base_dmg) * 3.0, 1)
        recs[atorp_rec_name] = {
            '$template': dat['name'],
            'id': ids['airTorpId'], 'index': ids['airTorpIdx'], 'name': atorp_rec_name,
            'ammoType': 'torpedo',
            'alphaDamage': at_alpha,
            'damage': at_base_dmg,
            'speed': round(at_spd, 1),
            'maxDist': round(at_rng_km * 1000.0 / 30.0, 1),
            'armingTime': round(at_arm, 2),
            'visibilityFactor': round(at_vis_km, 2),
            'depth': round(at_depth, 2),
            'uwCritical': round(at_flood, 3),
            'costCR': 10,
            'typeinfo': {'nation': base['nation'], 'species': 'Torpedo', 'type': 'Projectile'},
        }
        owned_records.append(atorp_rec_name)

        recs[bomb_rec_name] = {
            '$template': dbomb['name'],
            'id': ids['bombId'], 'index': ids['bombIdx'], 'name': bomb_rec_name,
            'ammoType': b_type,
            'alphaDamage': round(b_dmg, 1),
            'alphaPiercingHE': round(b_pen, 1) if b_type == 'HE' else 0.0,
            'burnProb': round(b_fire, 3) if b_type == 'HE' else 0.0,
            'bulletKrupp': round(b_krupp, 1),
            'bulletDetonatorThreshold': round(b_fuse, 1),
            'bulletSpeed': 500.0,
            'costCR': 10,
            'typeinfo': {'nation': base['nation'], 'species': 'Bomb', 'type': 'Projectile'},
        }
        owned_records.append(bomb_rec_name)

        # 1c. Create optional custom Secondary Shell record (ISA velocity clamped!)
        sec_shell_name = None
        sec_src_sh = None
        cv_sec_disp_ui = cv_sec_disp_b = cv_sec_disp_comp = cv_sec_disp_mount = None
        cv_sec_pen = 21.0
        cv_sec_mass = 25.0
        cv_sec_drag = 0.35
        cv_sec_diam = 0.127
        if has_sec:
            all_shells_cv = dict(battle['shells'])
            all_shells_cv.update(ext.get('battle', {}).get('shells', {}))
            first_sec_donor = chosen_secs[0][1] if chosen_secs else None
            sec_src_id = str((first_sec_donor['ammoId'] if first_sec_donor else base_sec_slots[0]['ammoId']) or '')
            sec_src_sh = all_shells_cv.get(sec_src_id)
            if not sec_src_sh:
                sec_src_id, sec_src_sh = next(
                    (k, v) for k, v in battle['shells'].items() if v.get('ammoType') == 'HE' and v.get('alphaDamage', 0) <= 2500)
            sec_tpl = (first_sec_donor.get('shellTemplate') if first_sec_donor else None)
            if not sec_tpl:
                for sname_k, srec_k in stock_dump.get('shells', {}).items():
                    if str(srec_k.get('id', '')) == sec_src_id:
                        sec_tpl = sname_k
                        break
            sec_tpl = sec_tpl or 'PJPA004_Shell_127mm_HE_Type_0'
            def _cv_opt_f(dct, key, dft, lo, hi, nd=4):
                v = dct.get(key)
                if v is None or v == '':
                    v = dft
                return round(max(lo, min(hi, float(v))), nd)
            cv_sec_pen = _cv_opt_f(sec_spec, 'alphaPiercingHE', float(sec_src_sh.get('alphaPiercingHE', 21.0)), 1.0, 500.0, 1)
            cv_sec_mass = _cv_opt_f(sec_spec, 'bulletMass', float(sec_src_sh.get('bulletMass', 25.0)), 0.5, 5000.0, 2)
            cv_sec_drag = _cv_opt_f(sec_spec, 'bulletAirDrag', float(sec_src_sh.get('bulletAirDrag', 0.35)), 0.05, 2.0, 4)
            cv_sec_diam = float(sec_src_sh.get('bulletDiametr', 0.127))
            sec_safe = safe_max_bullet_speed(cv_sec_mass, cv_sec_diam, cv_sec_drag)
            if sec_spd > sec_safe:
                warnings.append('Secondary shell velocity capped from %.0f to %.0f m/s (0.7.12 ISA 44.3km crash guard).' % (sec_spd, sec_safe))
                sec_spd = sec_safe
            cv_base_secs_raw = battle.get('secondaries', {}).get(base_sid, {}).get(base['hullMid']) or []
            cv_base_sec_disp = (cv_base_secs_raw[0].get('dispersion') or [{}])[0] if cv_base_secs_raw else {}
            cv_sec_disp_ui, cv_sec_disp_b, cv_sec_disp_comp, cv_sec_disp_mount = _normalize_dispersion(
                sec_spec.get('dispersion'), cv_base_sec_disp, is_sec=True)
            sec_shell_name = '%s_SEC_%s' % (ids['secShellIdx'], slug[:10].upper())
            recs[sec_shell_name] = {
                '$template': sec_tpl,
                'id': ids['secShellId'], 'index': ids['secShellIdx'], 'name': sec_shell_name,
                'ammoType': sec_src_sh.get('ammoType', 'HE'),
                'alphaDamage': round(sec_dmg, 1),
                'damage': round(sec_dmg * 0.75, 1),
                'bulletSpeed': round(sec_spd, 1),
                'bulletDiametr': cv_sec_diam,
                'bulletMass': cv_sec_mass,
                'bulletAirDrag': cv_sec_drag,
                'alphaPiercingHE': cv_sec_pen,
                'burnProb': round(sec_fire, 4),
                'costCR': 10,
                'typeinfo': {'nation': base['nation'], 'species': 'Artillery', 'type': 'Projectile'},
            }
            owned_records.append(sec_shell_name)

        # 1d. Create 3 custom Aircraft records (Fighter, TorpBomber, DiveBomber)
        f_vit = round(f_hp / 100.0, 2)
        f_aura = round(f_dps / 100.0, 3)
        recs[f_plane_name] = {
            '$template': df['name'],
            'id': ids['fPlaneId'], 'index': ids['fPlaneIdx'], 'name': f_plane_name,
            'level': level,
            'speedMove': round(f_spd, 1),
            'speedMoveWithBomb': round(f_spd, 1),
            'speedAttack': round(f_spd, 1),
            'speedAttackMove': round(f_spd, 1),
            'speedEscort': round(f_spd, 1),
            'speedDefense': round(f_spd * 0.75, 1),
            'vitalityTime': f_vit,
            'vitalityTimeAir': f_vit,
            'activeAntiAirAura': f_aura,
            'aaAmmoAmount': round(f_ammo, 1),
            'prepareTime': round(f_svc, 2),
            'fuelTime': round(f_fuel, 1),
            'stormingSpeed': round(f_str_spd, 1),
            'stormingAuraCoeff': round(f_str_aura, 2),
            'stormingAmmoSpendCoeff': round(f_str_cost, 2),
            'stormingTime': round(f_str_time, 2),
            'visionToShip': round(f_vis_ship, 1),
            'visionToPlane': round(f_vis_plane, 1),
            'minVisibilityFactor': round(f_det_ship, 1),
            'maxVisibilityFactor': round(f_det_ship, 1),
            'minVisibilityFactorByPlane': round(f_det_plane, 1),
            'maxVisibilityFactorByPlane': round(f_det_plane, 1),
            'typeinfo': {'nation': base['nation'], 'species': 'Fighter', 'type': 'Aircraft'},
        }
        owned_records.append(f_plane_name)

        tb_vit = round(tb_hp / 100.0, 2)
        tb_pass = round(tb_rear / 100.0, 3)
        recs[tb_plane_name] = {
            '$template': dtb['name'],
            'id': ids['tbPlaneId'], 'index': ids['tbPlaneIdx'], 'name': tb_plane_name,
            'level': level,
            'bombName': atorp_rec_name,
            'speedMove': round(tb_spd, 1),
            'speedMoveWithBomb': round(tb_spd_l, 1),
            'speedAttack': round(tb_spd_l, 1),
            'speedAttackMove': round(tb_spd_l, 1),
            'speedEscort': round(tb_spd_l, 1),
            'speedDefense': round(tb_spd_l * 0.75, 1),
            'vitalityTime': tb_vit,
            'vitalityTimeAir': tb_vit,
            'passiveAntiAirAura': tb_pass,
            'prepareTime': round(tb_svc, 2),
            'fuelTime': round(tb_fuel, 1),
            'torpedoSpreading': round(tb_spr_auto, 1),
            'torpedoSpreadingGround': round(tb_spr_man, 1),
            'torpedoSpreadingDefense': round(max(tb_spr_auto * 1.8, tb_spr_man * 2.0), 1),
            'torpedoSpreadingGroundDefense': round(max(tb_spr_auto * 1.8, tb_spr_man * 2.0), 1),
            'bombingAttackPointDistance': round(tb_drop, 1),
            'bombingAttackPointDistanceGround': round(tb_adrop, 1),
            'visionToShip': round(tb_vis_ship, 1),
            'visionToPlane': round(tb_vis_plane, 1),
            'minVisibilityFactor': round(tb_det_ship, 1),
            'maxVisibilityFactor': round(tb_det_ship, 1),
            'minVisibilityFactorByPlane': round(tb_det_plane, 1),
            'maxVisibilityFactorByPlane': round(tb_det_plane, 1),
            'typeinfo': {'nation': base['nation'], 'species': 'Bomber', 'type': 'Aircraft'},
        }
        owned_records.append(tb_plane_name)

        db_vit = round(db_hp / 100.0, 2)
        db_pass = round(db_rear / 100.0, 3)
        recs[db_plane_name] = {
            '$template': ddb['name'],
            'id': ids['dbPlaneId'], 'index': ids['dbPlaneIdx'], 'name': db_plane_name,
            'level': level,
            'bombName': bomb_rec_name,
            'speedMove': round(db_spd, 1),
            'speedMoveWithBomb': round(db_spd_l, 1),
            'speedAttack': round(db_spd_l, 1),
            'speedAttackMove': round(db_spd_l, 1),
            'speedEscort': round(db_spd_l, 1),
            'speedDefense': round(db_spd_l * 0.75, 1),
            'vitalityTime': db_vit,
            'vitalityTimeAir': db_vit,
            'passiveAntiAirAura': db_pass,
            'prepareTime': round(db_svc, 2),
            'fuelTime': round(db_fuel, 1),
            'bombSalvoCoef': [round(db_sc_auto, 2), round(db_sc_auto, 2)],
            'bombSalvoCoefGround': [round(db_sc_man, 2), round(db_sc_man, 2)],
            'bombSalvoCoefDefense': [round(db_sc_def, 2), round(db_sc_def, 2)],
            'bombSalvoCoefGroundDefense': [round(db_sc_def, 2), round(db_sc_def, 2)],
            'bombFallingTime': round(db_fall, 2),
            'bombFallingTimeGround': round(db_fall, 2),
            'visionToShip': round(db_vis_ship, 1),
            'visionToPlane': round(db_vis_plane, 1),
            'minVisibilityFactor': round(db_det_ship, 1),
            'maxVisibilityFactor': round(db_det_ship, 1),
            'minVisibilityFactorByPlane': round(db_det_plane, 1),
            'maxVisibilityFactorByPlane': round(db_det_plane, 1),
            'typeinfo': {'nation': base['nation'], 'species': 'Dive', 'type': 'Aircraft'},
        }
        owned_records.append(db_plane_name)

        # 1e. Build custom AirCarrier Ship record
        hcm = base['hullCompMap']
        hull_comps = {
            'hull': [hcm.get('hull', 'HullDefault')],
            'artillery': [],
            'torpedoes': [],
            'atba': ['A_CustomATBA'] if (has_sec and base.get('atbaComp')) else [],
            'airArmament': ['A_CustomAirArmament'],
            'airDefense': [hcm['airDefense']] if hcm.get('airDefense') else [],
            'directors': [hcm['directors']] if hcm.get('directors') else [],
            'finders': [hcm['finders']] if hcm.get('finders') else [],
            'radars': [hcm['radars']] if hcm.get('radars') else [],
        }
        sui_set = {
            'costCR': 0, 'costXP': 0, 'costGold': gold_price, 'costSaleGold': gold_price,
            hull_rec_name: {
                '$derive': [base['name'], 'ShipUpgradeInfo', base['hullModName']],
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': hull_comps},
            },
            eng_rec_name: {
                '$derive': [base['name'], 'ShipUpgradeInfo', base['engModName']],
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': {'engine': [hcm.get('engine', 'EngineDefault')]}},
            },
            fc_rec_name: {
                '$derive': [base['name'], 'ShipUpgradeInfo', base['fcModName']],
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': {'flightControl': ['A_CustomFlightControl']}},
            },
            f_rec_name: {
                '$derive': [base['name'], 'ShipUpgradeInfo', base['fModName']],
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': {'fighter': ['A_CustomFighter']}},
            },
            tb_rec_name: {
                '$derive': [base['name'], 'ShipUpgradeInfo', base['tbModName']],
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': {'torpedoBomber': ['A_CustomTorpBomber']}},
            },
            db_rec_name: {
                '$derive': [base['name'], 'ShipUpgradeInfo', base['dbModName']],
                '$drop': [],
                '$set': {'prev': '', 'nextShips': [], 'components': {'diveBomber': ['A_CustomDiveBomber']}},
            },
        }
        drop_mods = sorted(set(base.get('allUpgradeNames') or [m['name'] for m in base_stock_ship['modules'].values()]))

        # ShipAbilities (5 slots)
        sa_set = {}
        for si in xrange(5):
            if si < len(chosen_cons):
                cc_item = chosen_cons[si]
                abils_val = [[cc_item['cdef']['abilityName'], cc_item['cdef']['baseVariant']]]
            else:
                abils_val = []
            sa_set['AbilitySlot%d' % si] = {
                '$derive': [base['name'], 'ShipAbilities', 'AbilitySlot%d' % si],
                '$drop': [],
                '$set': {'slot': si, 'abils': abils_val},
            }

        client_reserve_assign = {
            'Fighter': int(server_weights.get('Fighter', 0)),
            'Bomber': int(server_weights.get('Bomber', 0)),
            'Dive': int(server_weights.get('Dive', 0)),
            'Scout': 0,
            'Auxiliary': 0,
        }
        ship_components = {
            'ShipUpgradeInfo': {
                '$derive': [base['name'], 'ShipUpgradeInfo'],
                '$drop': drop_mods,
                '$set': sui_set,
            },
            'ShipAbilities': {
                '$derive': [base['name'], 'ShipAbilities'],
                '$drop': [],
                '$set': sa_set,
            },
            'A_CustomAirArmament': {
                '$derive': [base['name'], base['airArmComp']],
                '$drop': [],
                '$set': {
                    'planesReserveCapacity': int(hangar_cap),
                    'launchPrepareTime': round(launch_delay, 2),
                },
            },
            'A_CustomFlightControl': {
                '$derive': [base['name'], base['fcComp']],
                '$drop': [],
                '$set': {
                    'squadrons': roster,
                    'planesReserveAssignment': client_reserve_assign,
                    'prepareTimeFactor': round(service_factor, 2),
                    'isGroundAttackEnabled': bool(manual_drop),
                },
            },
            'A_CustomFighter': {
                '$derive': [base['name'], base['fComp']],
                '$drop': [],
                '$set': {'planeType': f_plane_name},
            },
            'A_CustomTorpBomber': {
                '$derive': [base['name'], base['tbComp']],
                '$drop': [],
                '$set': {'planeType': tb_plane_name},
            },
            'A_CustomDiveBomber': {
                '$derive': [base['name'], base['dbComp']],
                '$drop': [],
                '$set': {'planeType': db_plane_name},
            },
        }

        if has_sec and base.get('atbaComp'):
            s_set = {'maxDist': round(sec_dist_km * 1000.0, 1)}
            if cv_sec_disp_comp:
                s_set.update(cv_sec_disp_comp)
            for sslot, sdonor in chosen_secs:
                if not sslot.get('hp'):
                    continue
                mount_set = {
                    'ammoList': [sec_shell_name],
                    'shotDelay': round(sec_delay, 2),
                }
                if cv_sec_disp_mount:
                    mount_set.update(cv_sec_disp_mount)
                if sslot.get('horizSector'):
                    mount_set['horizSector'] = list(sslot['horizSector'])
                if 'deadZone' in sslot:
                    mount_set['deadZone'] = list(sslot['deadZone'])
                if sslot.get('position'):
                    mount_set['position'] = list(sslot['position'])
                has_hl = (sdonor.get('hasHitLocationATBA', True) if sdonor is not None else sslot.get('hasHitLocationATBA', True))
                s_set[sslot['hp']] = _build_mount_from_donor(
                    recs, sdonor, mount_set, 'HitLocationATBA' if has_hl else None,
                    fallback_derive=[base['name'], base['atbaComp'], sslot['hp']])
            ship_components['A_CustomATBA'] = {
                '$derive': [base['name'], base['atbaComp']],
                '$drop': [],
                '$set': s_set,
            }

        base_permos = list(base_stock_ship.get('permoflages') or [])
        if not base_permos:
            base_permos = [4168642480]
        permo_id = int(base_permos[0])
        permo_name = items.get(str(permo_id), {}).get('name', 'PCEP120_Permo_Upgr_10_lvl')

        remove_list = list(base.get('dropComps') or [])
        for old_c in (base['airArmComp'], base['fcComp'], base['fComp'], base['tbComp'], base['dbComp']):
            if old_c and old_c not in remove_list:
                remove_list.append(old_c)
        if has_sec and base.get('atbaComp') and base['atbaComp'] not in remove_list:
            remove_list.append(base['atbaComp'])

        recs[ship_rec_name] = {
            '$template': base['name'],
            '$remove': sorted(set(remove_list)),
            'id': ids['shipId'],
            'index': ids['shipIdx'],
            'name': ship_rec_name,
            'level': level,
            'group': 'special',
            'groupCustom': {},
            'isPaperShip': True,
            'canEquipCamouflage': True,
            'maxEquippedFlags': 8,
            'nativePermoflage': '',
            'permoflages': [permo_name],
            'typeinfo': {'nation': base['nation'], 'species': 'AirCarrier', 'type': 'Ship'},
            '$components': ship_components,
        }
        owned_records.append(ship_rec_name)

        write_json(CAT.OFFLINE_SHIPS_PATH, off, compact=True)
        new_sha = sha256_file(CAT.OFFLINE_SHIPS_PATH)

        # 2. Update server/data/ship-extensions.json
        ext['clientSha256'] = new_sha
        ext['items'][ship_sid] = {'kind': 'Ship', 'camo': True, 'maxFlags': 8}
        port_mods = {
            hull_mid: {'name': hull_rec_name, 'type': '_Hull', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0},
            eng_mid: {'name': eng_rec_name, 'type': '_Engine', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0},
            fc_mid: {'name': fc_rec_name, 'type': '_FlightControl', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0},
            f_mid: {'name': f_rec_name, 'type': '_Fighter', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0},
            tb_mid: {'name': tb_rec_name, 'type': '_TorpedoBomber', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0},
            db_mid: {'name': db_rec_name, 'type': '_DiveBomber', 'prev': 0, 'nextShips': [], 'costCR': 0, 'costXP': 0},
        }
        port_abilities = [[c['cdef']['itemId']] for c in chosen_cons]
        while len(port_abilities) < 5:
            port_abilities.append([])

        ext['port'][ship_sid] = {
            'index': ids['shipIdx'],
            'name': ship_rec_name,
            'nation': base['nation'],
            'species': 'AirCarrier',
            'level': level,
            'group': 'special',
            'costGold': gold_price,
            'costCR': 0,
            'costXP': 0,
            'maxEquippedFlags': 8,
            'permoflages': [permo_id],
            'abilities': port_abilities,
            'modules': port_mods,
        }
        ext['assets'][ship_sid] = _pick_valid_assets(ext)
        ext['arena']['health'][ship_sid] = {hull_mid: hp}
        ext['arena']['motion'][ship_sid] = {hull_mid: [round(speed, 2), round(turn, 1), round(rudder, 2)]}

        # 2b. Carrier RTS deck (ext['air'])
        ext.setdefault('air', {})[ship_sid] = {
            'decks': {hull_mid: [int(hangar_cap), round(launch_delay, 2)]},
            'groups': {fc_mid: [roster, server_weights]},
            'icons': {
                f_mid: ['Fighter', ids['fPlaneId'], df['launchPrepareTime'], df['launchDelayTime'],
                        df['launchMeetingTime'], df['flightHeight'], df['flightRadius'], df['speedSpinAround']],
                tb_mid: ['Bomber', ids['tbPlaneId'], dtb['launchPrepareTime'], dtb['launchDelayTime'],
                         dtb['launchMeetingTime'], dtb['flightHeight'], dtb['flightRadius'], dtb['speedSpinAround']],
                db_mid: ['Dive', ids['dbPlaneId'], ddb['launchPrepareTime'], ddb['launchDelayTime'],
                         ddb['launchMeetingTime'], ddb['flightHeight'], ddb['flightRadius'], ddb['speedSpinAround']],
            },
        }

        # 2c. Battle control, planes, bombs, air torpedoes
        ext['battle'].setdefault('control', {})[fc_mid] = {
            'manual': bool(manual_drop),
            'service': round(service_factor, 2),
        }

        # Fighter battle params
        fb_plane = copy.deepcopy(battle['planes'][str(df['id'])])
        fb_plane.update({
            'move': round(f_spd, 1), 'loaded': round(f_spd, 1), 'attack': round(f_spd, 1), 'escort': round(f_spd, 1),
            'vitality': f_vit, 'vitalityAir': f_vit,
            'aura': f_aura, 'ammo': round(f_ammo, 1),
            'service': round(f_svc, 2), 'fuel': round(f_fuel, 1),
            'strafeSpeed': round(f_str_spd, 1), 'strafeAura': round(f_str_aura, 2),
            'strafeCost': round(f_str_cost, 2), 'strafeTime': round(f_str_time, 2),
            'visionShip': round(f_vis_ship, 1), 'visionPlane': round(f_vis_plane, 1),
            'detectShip': round(f_det_ship, 1), 'detectPlane': round(f_det_plane, 1),
        })
        ext['battle'].setdefault('planes', {})[f_pid] = fb_plane

        # Torpedo Bomber battle params
        tbb_plane = copy.deepcopy(battle['planes'][str(dtb['id'])])
        tbb_plane.update({
            'move': round(tb_spd, 1), 'loaded': round(tb_spd_l, 1), 'attack': round(tb_spd_l, 1), 'escort': round(tb_spd_l, 1),
            'vitality': tb_vit, 'vitalityAir': tb_vit,
            'service': round(tb_svc, 2), 'fuel': round(tb_fuel, 1),
            'formation': tb_form,
            'spread': [round(tb_spr_auto, 1), round(tb_spr_man, 1)],
            'disruptedSpread': [round(max(tb_spr_auto * 1.8, tb_spr_man * 2.0), 1), round(max(tb_spr_auto * 1.8, tb_spr_man * 2.0), 1)],
            'drop': round(tb_drop, 1), 'aimedDrop': round(tb_adrop, 1),
            'item': ids['airTorpId'],
            'damage': int(at_dmg),
            'speed': round(at_spd, 1),
            'range': round(at_rng_km * 1000.0 / 30.0, 1),
            'arming': round(at_arm, 2),
            'depth': round(at_depth, 2),
            'visionShip': round(tb_vis_ship, 1), 'visionPlane': round(tb_vis_plane, 1),
            'detectShip': round(tb_det_ship, 1), 'detectPlane': round(tb_det_plane, 1),
        })
        ext['battle']['planes'][tb_pid] = tbb_plane
        ext['battle'].setdefault('floodProjectiles', {})[atorp_id] = round(at_flood, 3)
        ext['battle'].setdefault('torpedoDepth', {})[atorp_id] = round(at_depth, 2)
        ext['battle'].setdefault('torpedoVisibility', {})[atorp_id] = round(at_vis_km, 2)

        # Dive Bomber battle params (keep exact ellipse ratio to bombSalvoCoef)
        dbb_plane = copy.deepcopy(battle['planes'][str(ddb['id'])])
        old_el0 = dbb_plane.get('ellipse', [[4.74, 11.85], [2.844, 7.11]])[0]
        old_sc0 = max(0.05, float(ddb.get('salvoAuto', 1.0)))
        w0, l0 = old_el0[0] / old_sc0, old_el0[1] / old_sc0
        dbb_plane.update({
            'move': round(db_spd, 1), 'loaded': round(db_spd_l, 1), 'attack': round(db_spd_l, 1), 'escort': round(db_spd_l, 1),
            'vitality': db_vit, 'vitalityAir': db_vit,
            'service': round(db_svc, 2), 'fuel': round(db_fuel, 1),
            'ellipse': [
                [round(w0 * db_sc_auto, 3), round(l0 * db_sc_auto, 3)],
                [round(w0 * db_sc_man, 3), round(l0 * db_sc_man, 3)],
            ],
            'disruptedEllipse': [
                [round(w0 * db_sc_def, 3), round(l0 * db_sc_def, 3)],
                [round(w0 * db_sc_def, 3), round(l0 * db_sc_def, 3)],
            ],
            'delay': round(db_fall, 2), 'manual': round(db_fall, 2),
            'item': ids['bombId'],
            'visionShip': round(db_vis_ship, 1), 'visionPlane': round(db_vis_plane, 1),
            'detectShip': round(db_det_ship, 1), 'detectPlane': round(db_det_plane, 1),
        })
        ext['battle']['planes'][db_pid] = dbb_plane

        bb_bomb = copy.deepcopy(battle['bombs'][str(dbomb['id'])])
        bb_bomb.update({
            'ammoType': b_type,
            'alphaDamage': round(b_dmg, 1),
            'alphaPiercingHE': round(b_pen, 1) if b_type == 'HE' else 0.0,
            'bulletKrupp': round(b_krupp, 1),
            'bulletDetonatorThreshold': round(b_fuse, 1),
            'bulletSpeed': 500.0,
        })
        ext['battle'].setdefault('bombs', {})[bomb_id] = bb_bomb
        if b_type == 'HE':
            ext['battle'].setdefault('projectiles', {})[bomb_id] = round(b_fire, 3)

        # Secondary shell battle table
        shell_ids_created = []
        if has_sec:
            sec_b = copy.deepcopy(sec_src_sh)
            sec_b['alphaDamage'] = round(sec_dmg, 1)
            sec_b['bulletSpeed'] = round(sec_spd, 1)
            sec_b['alphaPiercingHE'] = cv_sec_pen
            sec_b['bulletMass'] = cv_sec_mass
            sec_b['bulletAirDrag'] = cv_sec_drag
            sec_b['bulletDiametr'] = cv_sec_diam
            ext['battle'].setdefault('shells', {})[str(ids['secShellId'])] = sec_b
            ext['battle'].setdefault('projectiles', {})[str(ids['secShellId'])] = round(sec_fire, 4)
            shell_ids_created.append(str(ids['secShellId']))

        # Hull battle tables + consumables + AA multiplier + secondaries
        bh = base['hullMid']
        battle_ab = {}
        needs_catapult = False
        for c in chosen_cons:
            battle_ab[str(c['cdef']['itemId'])] = c['battle']
            if c['cdef'].get('consumableType', c['type']) in ('scout', 'fighter'):
                needs_catapult = True
        ext['battle']['abilities'][ship_sid] = battle_ab
        if needs_catapult:
            base_cat = battle.get('catapults', {}).get(base_sid, {}).get(bh, 0)
            ext['battle'].setdefault('catapults', {})[ship_sid] = {hull_mid: base_cat}
        else:
            ext['battle'].get('catapults', {}).pop(ship_sid, None)

        aa_list = copy.deepcopy(battle['antiAir'][base_sid][bh])
        for aura in aa_list:
            if 'strength' in aura:
                aura['strength'] = round(float(aura['strength']) * aa_mult, 4)
        ext['battle']['antiAir'][ship_sid] = {hull_mid: aa_list}
        ext['battle']['armor'][ship_sid] = {hull_mid: copy.deepcopy(battle['armor'][base_sid][bh])}
        ext['battle']['defenses'][ship_sid] = {hull_mid: copy.deepcopy(battle['defenses'][base_sid][bh])}
        ext['battle']['fires'][ship_sid] = {hull_mid: copy.deepcopy(battle['fires'][base_sid][bh])}
        ext['battle']['floods'][ship_sid] = {hull_mid: copy.deepcopy(battle['floods'][base_sid][bh])}
        vis_b = copy.deepcopy(battle['visibility'][base_sid][bh])
        vis_b['ship'] = round(conceal_ship, 2)
        vis_b['plane'] = round(conceal_plane, 2)
        ext['battle']['visibility'][ship_sid] = {hull_mid: vis_b}

        if has_sec:
            base_sec_b = copy.deepcopy(battle.get('secondaries', {}).get(base_sid, {}).get(bh) or [])
            sec_dist_bw = round(sec_dist_km * 1000.0 / 30.0, 2)
            new_sec_b = []
            for idx_s, (sslot, sdonor) in enumerate(chosen_secs):
                sb_tmpl = copy.deepcopy(base_sec_b[idx_s]) if idx_s < len(base_sec_b) else (
                    copy.deepcopy(base_sec_b[0]) if base_sec_b else {
                        'barrels': sslot['barrels'], 'count': 1, 'power': int(sec_dmg / 3),
                        'distance': sec_dist_bw, 'delay': sec_delay, 'ammoTypes': ['HE'],
                        'ammo': [[ids['secShellId'], round(sec_spd, 1), 0, 0]],
                        'dispersion': [{'radiusOnDelim': 0.8, 'radiusOnMax': 1.0, 'normal': True, 'idealRadius': 20, 'taperDist': 50, 'idealDistance': 1000, 'delim': 0.5, 'minRadius': 5.0}],
                    })
                sb_tmpl['barrels'] = int(sdonor['barrels'] if sdonor else sslot['barrels'])
                sb_tmpl['delay'] = round(sec_delay, 2)
                sb_tmpl['distance'] = sec_dist_bw
                sb_tmpl['power'] = int(round(sec_dmg / 3.0))
                sb_tmpl['ammoTypes'] = [sec_src_sh.get('ammoType', 'HE')]
                sb_tmpl['ammo'] = [[ids['secShellId'], round(sec_spd, 1), 0, 0]]
                if cv_sec_disp_b:
                    sb_tmpl['dispersion'] = [copy.deepcopy(cv_sec_disp_b)]
                new_sec_b.append(sb_tmpl)
            ext['battle']['secondaries'][ship_sid] = {hull_mid: new_sec_b}
        else:
            ext['battle']['secondaries'][ship_sid] = {hull_mid: []}

        write_json(os.path.join(DATA, 'ship-extensions.json'), ext, compact=True)

        # 3. Update arena_sections.json, arena_visual_slots.json, arena_skills.json
        base_hull_key = '%s/%s' % (base_sid, bh)
        new_hull_key = '%s/%s' % (ship_sid, hull_mid)
        sec_p = os.path.join(DATA, 'arena_sections.json')
        sec_d = CAT.read_json(sec_p)
        if base_hull_key in sec_d:
            sec_d[new_hull_key] = copy.deepcopy(sec_d[base_hull_key])
            write_json(sec_p, sec_d, compact=True)

        if has_sec:
            vs_p = os.path.join(DATA, 'arena_visual_slots.json')
            vs_d = CAT.read_json(vs_p)
            if base_hull_key in vs_d:
                vs_d[new_hull_key] = copy.deepcopy(vs_d[base_hull_key])
                write_json(vs_p, vs_d, compact=True)

        sk_p = os.path.join(DATA, 'arena_skills.json')
        sk = CAT.read_json(sk_p)
        sk_planes = sk.setdefault('planes', {})
        sk_planes[f_pid] = [level, 0.0]
        sk_planes[tb_pid] = [level, tb_pass]
        sk_planes[db_pid] = [level, db_pass]
        if base_hull_key in sk.get('hulls', {}):
            sk['hulls'][new_hull_key] = copy.deepcopy(sk['hulls'][base_hull_key])
        write_json(sk_p, sk, compact=True)

        # 4. Update global.mo
        mo = CAT.read_mo_raw(CAT.MO_PATH)
        dn_utf = display_name.encode('utf-8')
        desc_utf = description.encode('utf-8')
        mo_add = {
            'IDS_' + ids['shipIdx']: dn_utf,
            'IDS_' + ids['shipIdx'] + '_FULL': dn_utf,
            'IDS_' + ids['shipIdx'] + '_SHORT': dn_utf,
            'IDS_' + ids['shipIdx'] + '_DESCR': desc_utf,
            'IDS_' + ids['shipIdx'] + '_YEAR': b'2026',
            'IDS_' + ids['shipIdx'] + '_NUMBER': b'1',
            'IDS_' + ids['hullIdx']: (display_name + u' (Hull)').encode('utf-8'),
            'IDS_' + ids['engIdx']: (display_name + u' (Engine)').encode('utf-8'),
            'IDS_' + ids['fcIdx']: (u'%s (%d-%d-%d)' % (display_name, n_f, n_tb, n_db)).encode('utf-8'),
            'IDS_' + ids['fIdx']: (df['title'] + u' Custom').encode('utf-8'),
            'IDS_' + ids['tbIdx']: (dtb['title'] + u' Custom').encode('utf-8'),
            'IDS_' + ids['dbIdx']: (ddb['title'] + u' Custom').encode('utf-8'),
            'IDS_' + ids['fPlaneIdx']: (df['title'] + u' Custom').encode('utf-8'),
            'IDS_' + ids['tbPlaneIdx']: (dtb['title'] + u' Custom').encode('utf-8'),
            'IDS_' + ids['dbPlaneIdx']: (ddb['title'] + u' Custom').encode('utf-8'),
            'IDS_' + ids['bombIdx']: (u'%s %s Bomb' % (display_name, b_type)).encode('utf-8'),
            'IDS_' + ids['airTorpIdx']: (display_name + u' Air Torpedo').encode('utf-8'),
        }
        mo.update(mo_add)
        write_mo(CAT.MO_PATH, mo)
        _sync_extra_mo(add_dict=mo_add)

        # 5. Extract base CV GUI icons + write 6-module CV moduletree XML
        extra_created.extend(_extract_gui_icons(base['index'], ids['shipIdx']))
        extra_created.append(_write_cv_moduletree_xml(
            ids['shipIdx'], fc_rec_name, hull_rec_name, f_rec_name, tb_rec_name, db_rec_name, eng_rec_name))

        # 6. Register in custom-armory-offers.json
        co = CAT.read_json(CAT.CUSTOM_OFFERS_PATH) if os.path.isfile(CAT.CUSTOM_OFFERS_PATH) else {'schema': 1, 'offers': []}
        used_oids = set(int(o['id']) for o in co.get('offers', []))
        offer_id = 221
        while offer_id in used_oids:
            offer_id += 1
        co.setdefault('offers', []).append({
            'id': offer_id,
            'ship': ids['shipId'],
            'finish': permo_id,
            'currency': 'coal',
            'price': coal_price,
            'name': display_name,
            'description': description,
        })
        write_json(CAT.CUSTOM_OFFERS_PATH, co, compact=False)
        _ensure_armory_hook()

        # 6b. Save custom consumables
        cc_doc = CAT.read_json(CAT.CUSTOM_CONSUMABLES_PATH) if os.path.isfile(CAT.CUSTOM_CONSUMABLES_PATH) else {'schema': 1, 'ships': {}}
        cc_doc.setdefault('ships', {})[ship_rec_name] = [
            {
                'slot': si,
                'index': ids['shipIdx'],
                'ability': c['cdef']['abilityName'],
                'baseVariant': c['cdef']['baseVariant'],
                'type': c['cdef'].get('consumableType', c['type']),
                'params': c['client'],
            }
            for si, c in enumerate(chosen_cons)
        ]
        write_json(CAT.CUSTOM_CONSUMABLES_PATH, cc_doc, compact=False)

        # 6c. Save custom torpedo bomber formation for client PnFMod (native Python tuple)
        cf_doc = CAT.read_json(CUSTOM_CV_FORMATIONS_PATH) if os.path.isfile(CUSTOM_CV_FORMATIONS_PATH) else {}
        cf_doc[tb_plane_name] = tb_form
        write_json(CUSTOM_CV_FORMATIONS_PATH, cf_doc, compact=False)

        # 6d. Save custom F-Key (Combat Instructions) config for CV
        _save_combat_order(ship_sid, fkey_server)

        spec_saved = copy.deepcopy(spec)
        spec_saved.pop('editShipId', None)
        spec_saved['shipKind'] = 'AirCarrier'
        spec_saved['consumables'] = [{'type': c['type'], 'params': c['norm']} for c in chosen_cons]
        spec_saved['fKey'] = fkey_norm
        if has_sec and isinstance(spec_saved.get('secondaries'), dict):
            spec_saved['secondaries'].update({
                'bulletSpeed': sec_spd,
                'alphaPiercingHE': cv_sec_pen,
                'bulletMass': cv_sec_mass,
                'bulletAirDrag': cv_sec_drag,
                'dispersion': cv_sec_disp_ui,
            })

        # 7. Save in custom-ships-registry.json
        reg = _load_registry()
        reg['ships'].append({
            'shipId': ids['shipId'],
            'index': ids['shipIdx'],
            'recordName': ship_rec_name,
            'displayName': display_name,
            'baseSid': base_sid,
            'baseName': base['name'],
            'baseTitle': base['title'],
            'nation': base['nation'],
            'species': 'AirCarrier',
            'level': level,
            'offerId': offer_id,
            'coalPrice': coal_price,
            'goldPrice': gold_price,
            'fKeyMode': fkey_norm.get('mode', 'none'),
            'createdAt': int(time.time()),
            'ownedRecordNames': owned_records,
            'hullMid': hull_mid,
            'fcMid': fc_mid,
            'planeIds': [f_pid, tb_pid, db_pid],
            'bombIds': [bomb_id],
            'airTorpIds': [atorp_id],
            'shellIds': shell_ids_created,
            'moKeys': sorted(mo_add.keys()),
            'spec': spec_saved,
        })
        write_json(CAT.REGISTRY_PATH, reg, compact=False)

        # 8. Full CV subprocess verification (rolls back automatically if anything fails!)
        ok, log = _verify_cv_in_subprocess(ids['shipId'])
        if not ok:
            raise RuntimeError('CV Verification failed (all changes rolled back):\n' + log)

        return {
            'ok': True,
            'shipId': ids['shipId'],
            'index': ids['shipIdx'],
            'recordName': ship_rec_name,
            'displayName': display_name,
            'offerId': offer_id,
            'backup': bk_folder,
            'warnings': warnings,
            'verifyLog': log,
        }
    except Exception:
        _restore_snapshot(copied, extra_created)
        raise


# ==============================================================================
# Container Queue & Drop-Rate Manager (port_boxes + qa-0712.sqlite3)
# ==============================================================================

DB_PATH = os.path.join(SERVER, 'saves', 'qa-0712.sqlite3')


def _ensure_server_path():
    if SERVER in sys.path:
        sys.path.remove(SERVER)
    sys.path.insert(0, SERVER)


def _read_custom_containers_doc():
    if os.path.isfile(CAT.CUSTOM_CONTAINERS_PATH):
        try:
            doc = CAT.read_json(CAT.CUSTOM_CONTAINERS_PATH)
            if isinstance(doc, dict):
                doc.setdefault('schema', 1)
                doc.setdefault('perType', {})
                return doc
        except Exception:
            pass
    return {'schema': 1, 'perType': {}}


def _backup_save_db():
    stamp = time.strftime('%Y%m%d-%H%M%S')
    folder = os.path.join(BACKUPS_ROOT, 'containers-' + stamp)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    dst = os.path.join(folder, 'qa-0712.sqlite3')
    shutil.copy2(DB_PATH, dst)
    return dst


def get_container_state():
    import sqlite3
    _ensure_server_path()
    import port_boxes
    import port_store

    doc = _read_custom_containers_doc()
    per_type = {}
    for cid in xrange(52):
        cfg = port_boxes.default_container_profile(cid)
        ov = doc.get('perType', {}).get(str(cid))
        if isinstance(ov, dict):
            cfg.update(ov)
        per_type[str(cid)] = cfg

    counts = {}
    total = 0
    cur_box = 0
    mega_pity = {'ship': 0, 'super': 0}
    queue = []
    if os.path.isfile(DB_PATH):
        conn = sqlite3.connect(DB_PATH)
        try:
            state = port_store.read(conn)
            queue = list(port_boxes._queue(state))
            total = len(queue)
            cur_box = queue[-1] if queue else 0
            for cid in queue:
                counts[str(cid)] = counts.get(str(cid), 0) + 1
            mega_pity = state.get('megaPity') or {'ship': 0, 'super': 0}
        finally:
            conn.close()

    return {
        'ok': True,
        'inStorage': total,
        'curBoxType': cur_box,
        'counts': counts,
        'recentTail': queue[-20:],
        'megaPity': mega_pity,
        'perType': per_type,
        'overriddenIds': sorted(int(k) for k in doc.get('perType', {}).keys()),
    }


def _normalize_container_rates(raw, fallback):
    def clamp_f(k, lo, hi, dft):
        try:
            v = float(raw.get(k, dft))
        except Exception:
            v = float(dft)
        return round(max(lo, min(hi, v)), 2)

    def clamp_i(k, lo, hi, dft):
        try:
            v = int(float(raw.get(k, dft)))
        except Exception:
            v = int(dft)
        return max(lo, min(hi, v))

    out = {
        'useStock': bool(raw.get('useStock', fallback.get('useStock', False))),
        'goldRate': clamp_f('goldRate', 0.0, 100.0, fallback['goldRate']),
        'goldPity': clamp_i('goldPity', 0, 500, fallback['goldPity']),
        'superRate': clamp_f('superRate', 0.0, 100.0, fallback['superRate']),
        'superPity': clamp_i('superPity', 0, 500, fallback['superPity']),
        'allowCustomShips': bool(raw.get('allowCustomShips', fallback.get('allowCustomShips', True))),
        'creditsMin': clamp_i('creditsMin', 0, 500000000, fallback['creditsMin']),
        'creditsMax': clamp_i('creditsMax', 0, 500000000, fallback['creditsMax']),
        'goldMin': clamp_i('goldMin', 0, 1000000, fallback['goldMin']),
        'goldMax': clamp_i('goldMax', 0, 1000000, fallback['goldMax']),
        'coalMin': clamp_i('coalMin', 0, 10000000, fallback['coalMin']),
        'coalMax': clamp_i('coalMax', 0, 10000000, fallback['coalMax']),
        'steelMin': clamp_i('steelMin', 0, 10000000, fallback['steelMin']),
        'steelMax': clamp_i('steelMax', 0, 10000000, fallback['steelMax']),
        'freeXPMin': clamp_i('freeXPMin', 0, 10000000, fallback['freeXPMin']),
        'freeXPMax': clamp_i('freeXPMax', 0, 10000000, fallback['freeXPMax']),
        'flagCountMin': clamp_i('flagCountMin', 0, 1000, fallback['flagCountMin']),
        'flagCountMax': clamp_i('flagCountMax', 0, 1000, fallback['flagCountMax']),
        'camoCountMin': clamp_i('camoCountMin', 0, 1000, fallback['camoCountMin']),
        'camoCountMax': clamp_i('camoCountMax', 0, 1000, fallback['camoCountMax']),
        'modCountMin': clamp_i('modCountMin', 0, 100, fallback['modCountMin']),
        'modCountMax': clamp_i('modCountMax', 0, 100, fallback['modCountMax']),
    }
    for lo_k, hi_k in (('creditsMin', 'creditsMax'), ('goldMin', 'goldMax'),
                       ('coalMin', 'coalMax'), ('steelMin', 'steelMax'),
                       ('freeXPMin', 'freeXPMax'), ('flagCountMin', 'flagCountMax'),
                       ('camoCountMin', 'camoCountMax'), ('modCountMin', 'modCountMax')):
        if out[hi_k] < out[lo_k]:
            out[hi_k] = out[lo_k]
    return out


def save_container_rates(payload):
    _ensure_server_path()
    import port_boxes

    doc = _read_custom_containers_doc()
    per_type = doc.setdefault('perType', {})

    reset_ids = payload.get('resetIds') or []
    for raw_id in reset_ids:
        cid = int(raw_id)
        per_type.pop(str(cid), None)

    target_ids = payload.get('containerIds') or []
    raw_rates = payload.get('rates')
    if target_ids and isinstance(raw_rates, dict):
        for raw_id in target_ids:
            cid = int(raw_id)
            if not (0 <= cid <= 51):
                raise ValueError('Invalid container id: %s' % raw_id)
            fb = port_boxes.default_container_profile(cid)
            per_type[str(cid)] = _normalize_container_rates(raw_rates, fb)

    write_json(CAT.CUSTOM_CONTAINERS_PATH, doc, compact=False)
    st = get_container_state()
    st['message'] = 'Container drop rates saved to server/data/custom-containers.json.'
    return st


def add_containers_to_account(payload):
    import sqlite3
    running = running_game_processes()
    if running:
        raise RuntimeError('Close the game/server before modifying containers: ' + ', '.join(running))
    if not os.path.isfile(DB_PATH):
        raise RuntimeError('Save database not found: ' + DB_PATH)

    items = payload.get('items') or []
    added = []
    for row in items:
        cid = int(row.get('id', -1))
        cnt = int(row.get('count', 0))
        if not (0 <= cid <= 51):
            raise ValueError('Invalid container ID: %s' % cid)
        if cnt < 1 or cnt > 500:
            raise ValueError('Container count must be 1..500 (got %s)' % cnt)
        added.extend([cid] * cnt)
    if not added:
        raise ValueError('Select at least one container to add.')
    if len(added) > 2000:
        raise ValueError('Too many containers added at once (max 2000).')

    _ensure_server_path()
    import port_boxes
    import port_store

    bk = _backup_save_db()
    conn = sqlite3.connect(DB_PATH)
    try:
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            state = port_store.read(conn)
            queue = list(port_boxes._queue(state))
            if payload.get('putOnBottom'):
                new_queue = added + queue
            else:
                new_queue = queue + added
            port_boxes._store(state, new_queue)
            state.setdefault('megaPity', {'ship': 0, 'super': 0})
            port_store.save(conn, state)
        check = conn.execute('PRAGMA integrity_check').fetchone()
        if not check or check[0] != 'ok':
            raise RuntimeError('SQLite integrity check failed: %r' % (check,))
    except Exception:
        conn.close()
        shutil.copy2(bk, DB_PATH)
        raise
    conn.close()

    st = get_container_state()
    st['addedCount'] = len(added)
    st['backup'] = bk
    st['message'] = 'Added %d container(s) to account (total in barge: %d).' % (len(added), st['inStorage'])
    return st


def remove_containers_from_account(payload):
    import sqlite3
    running = running_game_processes()
    if running:
        raise RuntimeError('Close the game/server before modifying containers: ' + ', '.join(running))
    if not os.path.isfile(DB_PATH):
        raise RuntimeError('Save database not found: ' + DB_PATH)

    _ensure_server_path()
    import port_boxes
    import port_store

    bk = _backup_save_db()
    conn = sqlite3.connect(DB_PATH)
    removed = 0
    try:
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            state = port_store.read(conn)
            queue = list(port_boxes._queue(state))
            if payload.get('clearAll'):
                removed = len(queue)
                new_queue = []
            elif payload.get('containerId') is not None:
                cid = int(payload['containerId'])
                limit = int(payload.get('count') or 0)
                if limit > 0:
                    # Remove from the top/end first
                    new_queue = []
                    to_drop = limit
                    for x in reversed(queue):
                        if x == cid and to_drop > 0:
                            to_drop -= 1
                            removed += 1
                        else:
                            new_queue.append(x)
                    new_queue.reverse()
                else:
                    new_queue = [x for x in queue if x != cid]
                    removed = len(queue) - len(new_queue)
            else:
                raise ValueError('Specify clearAll or containerId.')
            port_boxes._store(state, new_queue)
            port_store.save(conn, state)
        check = conn.execute('PRAGMA integrity_check').fetchone()
        if not check or check[0] != 'ok':
            raise RuntimeError('SQLite integrity check failed: %r' % (check,))
    except Exception:
        conn.close()
        shutil.copy2(bk, DB_PATH)
        raise
    conn.close()

    st = get_container_state()
    st['removedCount'] = removed
    st['backup'] = bk
    st['message'] = 'Removed %d container(s) (remaining: %d).' % (removed, st['inStorage'])
    return st
