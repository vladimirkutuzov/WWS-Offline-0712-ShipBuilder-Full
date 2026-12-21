# -*- coding: utf-8 -*-
"""Build the fixed game-extracted catalog of stock ships, turrets, torpedoes, secondaries, and shells.

Uses server/data/stock_weapon_catalog.json (dumped directly from live client GameParams by
PnFMods/StockCatalogDumper) when present for ALL ~358 stock surface ships. Before the first
game launch, automatically falls back to extracting exact component/hardpoint layouts from
offline_ships.json + server/data/* for flagship stock ships so ShipBuilder works immediately.
"""
from __future__ import print_function
import json
import os
import struct

BUILDER_DIR = os.path.dirname(os.path.abspath(
    __file__.decode('mbcs' if os.name == 'nt' else 'utf-8')
    if isinstance(__file__, bytes) else __file__))
ROOT = os.path.dirname(os.path.dirname(BUILDER_DIR))
SERVER = os.path.join(ROOT, 'server')
DATA = os.path.join(SERVER, 'data')
CLIENT = os.path.join(SERVER, 'client', 'bin', '1219756', 'res_mods', '0.7.12.0')

STOCK_DUMP_PATH = os.path.join(DATA, 'stock_weapon_catalog.json')
REGISTRY_PATH = os.path.join(DATA, 'custom-ships-registry.json')
CUSTOM_OFFERS_PATH = os.path.join(DATA, 'custom-armory-offers.json')
CUSTOM_CONSUMABLES_PATH = os.path.join(DATA, 'custom-consumables.json')
OFFLINE_SHIPS_PATH = os.path.join(CLIENT, 'content', 'offline_ships.json')
MO_PATH = os.path.join(CLIENT, 'texts', 'zh_cn', 'LC_MESSAGES', 'global.mo')

# All 11 stock consumables supported by WoWS 0.7.12 client & server (arena_consumables.py)
CONSUMABLE_CATALOG = [
    {
        'type': 'crashCrew',
        'label': u'伤害控制小组 / 損管 (Damage Control Party)',
        'abilityName': 'PCY001_CrashCrew',
        'itemId': 4293042096,
        'baseVariant': 'B_Japan',
        'defaults': {'reloadTime': 60.0, 'workTime': 15.0, 'numConsumables': -1},
        'extraFields': [],
    },
    {
        'type': 'regenCrew',
        'label': u'维修小组 / 大保健 (Repair Party)',
        'abilityName': 'PCY002_RegenCrew',
        'itemId': 4291993520,
        'baseVariant': 'B',
        'defaults': {'reloadTime': 80.0, 'workTime': 28.0, 'numConsumables': 4, 'regenerationHPSpeed': 0.005},
        'extraFields': [
            {'key': 'regenerationHPSpeed', 'label': u'Heal Rate (HP fraction/s, 0.005=0.5%/s, 0.02=2%/s)', 'min': 0.001, 'max': 0.2, 'step': 0.001},
        ],
    },
    {
        'type': 'speedBoosters',
        'label': u'引擎增压 (Engine Boost)',
        'abilityName': 'PCY007_SpeedBooster',
        'itemId': 4286750640,
        'baseVariant': 'Default',
        'defaults': {'reloadTime': 120.0, 'workTime': 120.0, 'numConsumables': 3, 'boostCoeff': 0.08},
        'extraFields': [
            {'key': 'boostCoeff', 'label': u'Speed Boost (0.08=+8%, 0.20=+20%)', 'min': 0.01, 'max': 2.0, 'step': 0.01},
        ],
    },
    {
        'type': 'smokeGenerator',
        'label': u'发烟机 (Smoke Generator)',
        'abilityName': 'PCY006_SmokeGenerator',
        'itemId': 4287799216,
        'baseVariant': 'Default',
        'defaults': {'reloadTime': 160.0, 'workTime': 20.0, 'numConsumables': 3, 'lifeTime': 89.0, 'radius': 15.0},
        'extraFields': [
            {'key': 'lifeTime', 'label': u'Smoke Duration (s)', 'min': 5.0, 'max': 600.0, 'step': 5.0},
            {'key': 'radius', 'label': u'Smoke Radius (units, 15=450m)', 'min': 5.0, 'max': 60.0, 'step': 1.0},
        ],
    },
    {
        'type': 'sonar',
        'label': u'水底搜索 (Hydroacoustic Search)',
        'abilityName': 'PCY008_SonarSearch',
        'itemId': 4285702064,
        'baseVariant': 'Default',
        'defaults': {'reloadTime': 120.0, 'workTime': 100.0, 'numConsumables': 3, 'distShipKm': 5.0, 'distTorpedoKm': 3.5},
        'extraFields': [
            {'key': 'distShipKm', 'label': u'Ship Detect Range (km)', 'min': 1.0, 'max': 20.0, 'step': 0.5},
            {'key': 'distTorpedoKm', 'label': u'Torpedo Detect Range (km)', 'min': 1.0, 'max': 15.0, 'step': 0.5},
        ],
    },
    {
        'type': 'rls',
        'label': u'监视雷达 (Surveillance Radar)',
        'abilityName': 'PCY019_RLSSearch',
        'itemId': 4274167728,
        'baseVariant': 'Default',
        'defaults': {'reloadTime': 120.0, 'workTime': 30.0, 'numConsumables': 3, 'distShipKm': 10.0},
        'extraFields': [
            {'key': 'distShipKm', 'label': u'Radar Range (km)', 'min': 2.0, 'max': 25.0, 'step': 0.5},
        ],
    },
    {
        'type': 'artilleryBoosters',
        'label': u'主炮装填助推器 (Main Battery Reload Booster)',
        'abilityName': 'PCY021_ArtilleryBooster',
        'itemId': 4272070576,
        'baseVariant': 'Default',
        'defaults': {'reloadTime': 120.0, 'workTime': 15.0, 'numConsumables': 3, 'boostCoeff': 0.5},
        'extraFields': [
            {'key': 'boostCoeff', 'label': u'Reload Multiplier (0.5=2× RoF, 0.25=4× RoF)', 'min': 0.1, 'max': 0.95, 'step': 0.05},
        ],
    },
    {
        'type': 'airDefenseDisp',
        'label': u'防御型对空火力 (Defensive AA Fire)',
        'abilityName': 'PCY003_AirDefenseDisp',
        'itemId': 4290944944,
        'baseVariant': 'Default',
        'defaults': {'reloadTime': 120.0, 'workTime': 40.0, 'numConsumables': 3, 'auraCoeff': 3.0},
        'extraFields': [
            {'key': 'auraCoeff', 'label': u'AA DPS Multiplier (e.g. 3.0 = 3× AA)', 'min': 1.1, 'max': 20.0, 'step': 0.5},
        ],
    },
    {
        'type': 'torpedoReloader',
        'label': u'鱼雷装填助推器 (Torpedo Reload Booster)',
        'abilityName': 'PCY017_TorpedoReloader',
        'itemId': 4276264880,
        'baseVariant': 'Jap_DD',
        'defaults': {'reloadTime': 180.0, 'workTime': 1.0, 'numConsumables': 3, 'torpedoReloadTime': 8.0},
        'extraFields': [
            {'key': 'torpedoReloadTime', 'label': u'Compressed Torp Reload (s)', 'min': 1.0, 'max': 60.0, 'step': 1.0},
        ],
    },
    {
        'type': 'scout',
        'label': u'侦察机 (Spotting Aircraft)',
        'abilityName': 'PCY005_Spotter',
        'itemId': 4288847792,
        'baseVariant': 'PJY005_Aichi_E13A1b_Battleship_4',
        'planeId': 4290182864,
        'defaults': {'reloadTime': 240.0, 'workTime': 100.0, 'numConsumables': 4, 'artilleryDistCoeff': 1.2},
        'extraFields': [
            {'key': 'artilleryDistCoeff', 'label': u'Range Multiplier (1.2=+20%)', 'min': 1.05, 'max': 3.0, 'step': 0.05},
        ],
    },
    {
        'type': 'fighter',
        'label': u'弹射式战斗机 (Catapult Fighter)',
        'abilityName': 'PCY004_Fighter',
        'itemId': 4289896368,
        'baseVariant': 'PJY517_Mitsubishi_A6M2_N_Battleship_4',
        'planeId': 4276977360,
        'defaults': {'reloadTime': 120.0, 'workTime': 90.0, 'numConsumables': 4},
        'extraFields': [],
    },
]
CONSUMABLE_BY_TYPE = {c['type']: c for c in CONSUMABLE_CATALOG}

NATION_CODE = {
    'USA': 'A', 'United_Kingdom': 'B', 'France': 'F', 'Germany': 'G',
    'Italy': 'I', 'Japan': 'J', 'Russia': 'R', 'Commonwealth': 'U',
    'Pan_America': 'V', 'Poland': 'W', 'Pan_Asia': 'Z',
}
SPECIES_CODE = {'Battleship': 'B', 'Cruiser': 'C', 'Destroyer': 'D'}


def index_to_id(index):
    """Exact universal Wargaming 0.7.12 GameParams 7-char index -> 32-bit ID encoding."""
    if not isinstance(index, basestring) or len(index) != 7 or not index[4:].isdigit():
        raise ValueError('Invalid 7-char GameParams index: %r' % (index,))
    c0, c1, c2, c3 = [ord(ch) - 65 for ch in index[:4].upper()]
    num = int(index[4:])
    return (((0xfff - num) << 20)
            | ((0x1f - c3) << 15)
            | ((0x1f - c2) << 10)
            | ((0x1f - c1) << 5)
            | (0x1f - c0))


def read_json(path):
    with open(path, 'rb') as f:
        return json.load(f)


def read_mo_raw(path):
    with open(path, 'rb') as f:
        data = f.read()
    magic, rev, n, orig_off, trans_off, _, _ = struct.unpack_from('<7I', data, 0)
    if magic != 0x950412de:
        raise ValueError('Invalid .mo magic')
    out = {}
    for i in xrange(n):
        ol, oo = struct.unpack_from('<2I', data, orig_off + i * 8)
        tl, to = struct.unpack_from('<2I', data, trans_off + i * 8)
        out[data[oo:oo + ol]] = data[to:to + tl]
    return out


def _pick_module(ship_entry, mod_type):
    """Pick the top-tier (latest in chain) module of a given type on a stock ship."""
    mods = [(int(mid), m) for mid, m in ship_entry.get('modules', {}).items() if m.get('type') == mod_type]
    if not mods:
        return None, None
    prevs = set(m.get('prev') for _, m in mods if m.get('prev'))
    tips = [(mid, m) for mid, m in mods if mid not in prevs]
    chosen = sorted(tips or mods, key=lambda x: x[0])[-1]
    return str(chosen[0]), chosen[1]


def _bootstrap_client_meta(off_records, ships_json, battle_json):
    """Extract known client component/hardpoint/shell templates from offline_ships.json.

    Used automatically before the user has launched the game once with StockCatalogDumper.
    """
    stock_by_name = {v['name']: (k, v) for k, v in ships_json.items() if isinstance(v, dict) and 'name' in v}
    ship_comps = {}  # stock_ship_name -> {artillery, torpedoes, atba, hull, fireControl, engine, airDefense, directors, finders, radars, upgrades}
    shell_templates = {}  # shell_id_str -> template_name

    # Collect known stock projectile template names from offline_ships.json
    for rec in off_records.values():
        ti = rec.get('typeinfo', {})
        tpl = rec.get('$template')
        if ti.get('type') == 'Projectile' and tpl:
            idx = tpl.split('_')[0]
            if len(idx) == 7 and idx[4:].isdigit():
                try:
                    tid = str(index_to_id(idx))
                    shell_templates[tid] = tpl
                except Exception:
                    pass

    # Walk all $template / $derive references in offline_ships.json to learn exact stock component & HP names
    def ensure(sname):
        return ship_comps.setdefault(sname, {
            'artillery': {}, 'torpedoes': {}, 'atba': {},
            'components': set(), 'upgrades': {},
        })

    for rec in off_records.values():
        ti = rec.get('typeinfo', {})
        if ti.get('type') != 'Ship':
            continue
        tpl = rec.get('$template')
        if tpl and tpl in stock_by_name:
            info = ensure(tpl)
            for rem in rec.get('$remove', ()):
                info['components'].add(rem)
        comps = rec.get('$components', {})
        if not isinstance(comps, dict):
            continue
        for cname, cval in comps.items():
            if not isinstance(cval, dict):
                continue
            d = cval.get('$derive')
            if isinstance(d, list) and len(d) == 2 and d[0] in stock_by_name:
                sname, sc = d[0], d[1]
                info = ensure(sname)
                info['components'].add(sc)
                cset = cval.get('$set', {})
                if sc == 'ShipUpgradeInfo':
                    for uk in cval.get('$drop', ()):
                        info['upgrades'].setdefault(uk, {})
                for mk, mv in cset.items():
                    if not isinstance(mv, dict):
                        continue
                    md = mv.get('$derive')
                    if isinstance(md, list) and len(md) == 3 and md[0] in stock_by_name:
                        msname, msc, mhp = md
                        minfo = ensure(msname)
                        minfo['components'].add(msc)
                        if 'GM_' in mhp:
                            minfo['artillery'].setdefault(msc, set()).add(mhp)
                        elif 'GT_' in mhp:
                            minfo['torpedoes'].setdefault(msc, set()).add(mhp)
                        elif 'GS_' in mhp:
                            minfo['atba'].setdefault(msc, set()).add(mhp)

    # Known verified stock component mappings for iconic ships (fallback for bootstrap mode)
    known_extra = {
        'PJSD012_Shimakaze_1943': {
            'hull': 'B_Hull', 'artillery': 'AB_127_50', 'torpedoes': 'A2_610',
            'fireControl': 'AB1_FireControl', 'engine': 'EngineDefault',
            'airDefense': 'B_AirDefense', 'directors': 'DirectorsDefault',
            'finders': 'FindersDefault', 'radars': 'RadarsDefault',
            'remove_torps': ['A1_610', 'A3_610'],
            'main_hps': ['HP_JGM_1', 'HP_JGM_2', 'HP_JGM_3'],
            'torp_hps': ['HP_JGT_1', 'HP_JGT_2', 'HP_JGT_3'],
        },
        'PJSB018_Yamato_1944': {
            'hull': 'A_Hull', 'artillery': 'A_Artillery', 'atba': 'A_ATBA',
            'fireControl': 'A_FireControl', 'engine': 'A_Engine',
            'airDefense': 'A_AirDefense', 'directors': 'A_Directors',
            'finders': 'A_Finders', 'radars': 'A_Radars',
            'main_hps': ['HP_JGM_1', 'HP_JGM_2', 'HP_JGM_3'],
        },
        'PASB017_Montana_1945': {
            'hull': 'HullDefault', 'artillery': 'ArtilleryDefault', 'atba': 'ATBADefault',
            'fireControl': 'A1_FireControl', 'engine': 'EngineDefault',
            'airDefense': 'AirDefenseDefault', 'directors': 'DirectorsDefault',
            'finders': 'FindersDefault', 'radars': 'RadarsDefault',
            'main_hps': ['HP_AGM_1', 'HP_AGM_2', 'HP_AGM_3', 'HP_AGM_4'],
        },
        'PASC020_Des_Moines_1948': {
            'hull': 'HullDefault', 'artillery': 'ArtilleryDefault', 'atba': 'ATBADefault',
            'fireControl': 'A1_FireControl', 'engine': 'EngineDefault',
            'airDefense': 'AirDefenseDefault', 'directors': 'DirectorsDefault',
            'radars': 'RadarsDefault',
            'main_hps': ['HP_AGM_1', 'HP_AGM_2', 'HP_AGM_3'],
        },
        'PASD013_Gearing_1945': {
            'hull': 'HullDefault', 'artillery': 'ArtilleryDefault', 'torpedoes': 'A_Torpedoes',
            'fireControl': 'FireControlDefault', 'engine': 'EngineDefault',
            'airDefense': 'AirDefenseDefault', 'directors': 'DirectorsDefault',
            'radars': 'RadarsDefault',
            'main_hps': ['HP_AGM_1', 'HP_AGM_2', 'HP_AGM_3'],
            'torp_hps': ['HP_AGT_1', 'HP_AGT_2'],
        },
        'PGSC110_Hindenburg': {
            'hull': 'HullDefault', 'artillery': 'ArtilleryDefault', 'torpedoes': 'TorpedoesDefault',
            'atba': 'ATBADefault', 'fireControl': 'FireControlDefault', 'engine': 'EngineDefault',
            'airDefense': 'AirDefenseDefault', 'directors': 'DirectorsDefault',
            'finders': 'FindersDefault', 'radars': 'RadarsDefault',
            'main_hps': ['HP_GGM_1', 'HP_GGM_2', 'HP_GGM_3', 'HP_GGM_4'],
            'torp_hps': ['HP_GGT_1', 'HP_GGT_2', 'HP_GGT_3', 'HP_GGT_4'],
        },
        'PGSB110_Grossdeutschland': {
            'hull': 'A_Hull', 'artillery': 'A2_Artillery', 'atba': 'A_ATBA',
            'fireControl': 'A1_FireControl', 'engine': 'A_Engine',
            'airDefense': 'A_AirDefense', 'directors': 'A_Directors',
            'finders': 'A_Finders',
            'main_hps': ['HP_GGM_1', 'HP_GGM_2', 'HP_GGM_3', 'HP_GGM_4'],
        },
        'PBSB110_Conqueror': {
            'hull': 'A_Hull', 'artillery': 'A1_Artillery', 'atba': 'A_ATBA',
            'fireControl': 'A_FireControl', 'engine': 'A_Engine',
            'airDefense': 'A_AirDefense', 'directors': 'A_Directors',
            'radars': 'A_Radars',
            'main_hps': ['HP_BGM_1', 'HP_BGM_2', 'HP_BGM_3', 'HP_BGM_4'],
        },
        'PBSC110_Minotaur': {
            'hull': 'A_Hull', 'artillery': 'A1_Artillery', 'torpedoes': 'A1_Torpedoes',
            'fireControl': 'A1_FireControl', 'engine': 'A_Engine',
            'airDefense': 'A_AirDefense', 'directors': 'A_Directors',
            'radars': 'A_Radars',
            'main_hps': ['HP_BGM_1', 'HP_BGM_2', 'HP_BGM_3', 'HP_BGM_4', 'HP_BGM_5'],
            'torp_hps': ['HP_BGT_1', 'HP_BGT_2'],
        },
        'PFSB110_France': {
            'hull': 'A_Hull', 'artillery': 'A1_Artillery', 'atba': 'A_ATBA',
            'fireControl': 'A1_FireControl', 'engine': 'A_Engine',
            'airDefense': 'A_AirDefense', 'directors': 'A_Directors',
            'radars': 'A_Radars',
            'main_hps': ['HP_FGM_1', 'HP_FGM_2'],
        },
        'PFSC110_Henri_IV': {
            'hull': 'A_Hull', 'artillery': 'A1_Artillery', 'torpedoes': 'A1_Torpedoes',
            'atba': 'A_ATBA', 'fireControl': 'A1_FireControl', 'engine': 'A_Engine',
            'airDefense': 'A_AirDefense', 'directors': 'A_Directors',
            'radars': 'A_Radars',
            'main_hps': ['HP_FGM_1', 'HP_FGM_2', 'HP_FGM_3'],
            'torp_hps': ['HP_FGT_1', 'HP_FGT_2'],
        },
        'PASC210_Worcester': {
            'hull': 'A_Hull', 'artillery': 'A_Artillery',
            'fireControl': 'A1_FireControl', 'engine': 'A_Engine',
            'airDefense': 'A_AirDefense', 'directors': 'A_Directors',
            'radars': 'A_Radars',
            'main_hps': ['HP_AGM_1', 'HP_AGM_2', 'HP_AGM_3', 'HP_AGM_4', 'HP_AGM_5', 'HP_AGM_6'],
        },
    }

    return ship_comps, known_extra, shell_templates


def load_catalog():
    """Return full structured catalog for ShipBuilder API & builder engine."""
    ships = read_json(os.path.join(DATA, 'ships.json'))
    battle = read_json(os.path.join(DATA, 'arena_battle.json'))
    arena = read_json(os.path.join(DATA, 'arena.json'))
    main_slots_all = read_json(os.path.join(DATA, 'arena_main_slots.json'))
    vis_slots_all = read_json(os.path.join(DATA, 'arena_visual_slots.json'))
    sections_all = read_json(os.path.join(DATA, 'arena_sections.json'))
    skills_all = read_json(os.path.join(DATA, 'arena_skills.json'))
    off = read_json(OFFLINE_SHIPS_PATH)
    mo = read_mo_raw(MO_PATH)

    def loc_name(index, fallback):
        raw = mo.get(('IDS_' + index).encode('ascii'))
        if raw:
            try:
                return raw.decode('utf-8')
            except Exception:
                pass
        return fallback.split('_', 1)[-1].replace('_', ' ')

    full_dump = None
    if os.path.isfile(STOCK_DUMP_PATH):
        try:
            full_dump = read_json(STOCK_DUMP_PATH)
        except Exception:
            full_dump = None
    if not full_dump or int(full_dump.get('schema', 0)) < 2:
        try:
            import extract_stock_catalog
            extract_stock_catalog.extract_to_file(STOCK_DUMP_PATH)
            full_dump = read_json(STOCK_DUMP_PATH)
        except Exception:
            pass

    boot_comps, known_extra, boot_shell_tpls = _bootstrap_client_meta(off['records'], ships, battle)

    # Shell template lookup: shell_id_str -> stock GameParams record name
    shell_tpl_by_id = dict(boot_shell_tpls)
    torp_tpl_by_id = {}
    if full_dump:
        for sname, srec in full_dump.get('shells', {}).items():
            if srec.get('id'):
                shell_tpl_by_id[str(srec['id'])] = sname
        for tname, trec in full_dump.get('torpedoes', {}).items():
            if trec.get('id'):
                torp_tpl_by_id[str(trec['id'])] = tname

    # Build baseShips + donor weapons
    base_ships = []
    donor_main = []
    donor_torps = []
    donor_secs = []
    donor_shells_he = []
    donor_shells_ap = []
    seen_shells = set()

    for sid, s in sorted(ships.items(), key=lambda kv: (kv[1].get('nation', ''), -kv[1].get('level', 0), kv[1].get('index', ''))):
        species = s.get('species')
        if species not in ('Destroyer', 'Cruiser', 'Battleship'):
            continue
        sname = s.get('name', '')
        sidx = s.get('index', '')
        hull_mid, hull_mod = _pick_module(s, '_Hull')
        art_mid, art_mod = _pick_module(s, '_Artillery')
        torp_mid, torp_mod = _pick_module(s, '_Torpedoes')
        suo_mid, suo_mod = _pick_module(s, '_Suo')
        eng_mid, eng_mod = _pick_module(s, '_Engine')
        if not hull_mid or not art_mid:
            continue
        if sid not in battle['ships'] or hull_mid not in battle['ships'][sid]:
            continue
        if art_mid not in battle['ships'][sid][hull_mid]:
            continue
        if '%s/%s' % (sid, hull_mid) not in sections_all:
            continue
        if '%s/%s' % (sid, hull_mid) not in skills_all['hulls']:
            continue
        if '%s/%s/%s' % (sid, hull_mid, art_mid) not in main_slots_all:
            continue

        # Determine client component/hardpoint metadata
        client_ship = None
        if full_dump and sname in full_dump.get('ships', {}):
            client_ship = full_dump['ships'][sname]
        elif sname not in known_extra:
            # In bootstrap mode, only expose ships with verified client component/hardpoint layouts
            continue

        title = loc_name(sidx, sname)
        hp = arena['health'].get(sid, {}).get(hull_mid, 20000)
        motion = arena['motion'].get(sid, {}).get(hull_mid, [30.0, 700.0, 10.0])
        vis_info = battle['visibility'].get(sid, {}).get(hull_mid, {'ship': 10.0, 'plane': 6.0})
        gun_b = battle['ships'][sid][hull_mid][art_mid]
        ms_rows = main_slots_all['%s/%s/%s' % (sid, hull_mid, art_mid)]

        # Resolve exact client artillery/torp/atba component names & hardpoints
        art_comp = None
        main_hp_list = []
        torp_comp = None
        torp_hp_list = []
        atba_comp = None
        sec_hp_list = []
        hull_comp_map = {}
        drop_comps = []

        if client_ship:
            upgrades = client_ship.get('upgrades', {})
            hu = upgrades.get(hull_mod['name'], {})
            au = upgrades.get(art_mod['name'], {})
            tu = upgrades.get(torp_mod['name'], {}) if torp_mod else {}
            su = upgrades.get(suo_mod['name'], {}) if suo_mod else {}
            eu = upgrades.get(eng_mod['name'], {}) if eng_mod else {}
            hcomps = hu.get('components', {})
            hull_comp_map = dict(hcomps)
            # Populate exact fireControl & engine component names from SUO/ENG upgrades!
            fc_list = list(su.get('components', {}).get('fireControl') or [])
            eng_list = list(eu.get('components', {}).get('engine') or [])
            if fc_list:
                hull_comp_map['fireControl'] = fc_list
            if eng_list:
                hull_comp_map['engine'] = eng_list

            # Intersect artillery/torpedo upgrade lists with top hull so multi-hull ships pick top-hull components
            au_art = list(au.get('components', {}).get('artillery') or [])
            hu_art = list(hcomps.get('artillery') or [])
            art_inter = [c for c in au_art if c in hu_art]
            art_list = art_inter or hu_art or au_art
            if art_list:
                art_comp = art_list[0]

            tu_torp = list(tu.get('components', {}).get('torpedoes') or [])
            hu_torp = list(hcomps.get('torpedoes') or [])
            torp_inter = [c for c in tu_torp if c in hu_torp]
            torp_list = torp_inter or tu_torp or hu_torp
            if torp_list:
                torp_comp = torp_list[0]

            atba_list = hcomps.get('atba') or []
            if atba_list:
                atba_comp = atba_list[0]

            if art_comp and art_comp in client_ship.get('artillery', {}):
                main_hp_list = client_ship['artillery'][art_comp]['mounts']
            if torp_comp and torp_comp in client_ship.get('torpedoes', {}):
                torp_hp_list = client_ship['torpedoes'][torp_comp]['mounts']
            if atba_comp and atba_comp in client_ship.get('atba', {}):
                sec_hp_list = client_ship['atba'][atba_comp]['mounts']

            # Components to $remove (all stock artillery/torp variants we replace)
            for ac in client_ship.get('artillery', {}).keys():
                drop_comps.append(ac)
            for tc in client_ship.get('torpedoes', {}).keys():
                if tc != torp_comp:
                    drop_comps.append(tc)
            stock_comp_list = list(client_ship.get('components', []))
        else:
            stock_comp_list = []
            ke = known_extra[sname]
            art_comp = ke['artillery']
            torp_comp = ke.get('torpedoes')
            atba_comp = ke.get('atba')
            hull_comp_map = {
                'hull': [ke['hull']],
                'artillery': [art_comp],
                'torpedoes': [torp_comp] if torp_comp else [],
                'atba': [atba_comp] if atba_comp else [],
                'airDefense': [ke['airDefense']] if ke.get('airDefense') else [],
                'directors': [ke['directors']] if ke.get('directors') else [],
                'finders': [ke['finders']] if ke.get('finders') else [],
                'radars': [ke['radars']] if ke.get('radars') else [],
                'airArmament': [],
                'fireControl': [ke['fireControl']] if ke.get('fireControl') else [],
                'engine': [ke['engine']] if ke.get('engine') else [],
            }
            drop_comps = [art_comp] + list(ke.get('remove_torps', ()))
            # Build synthetic mount descriptors matching server main_slots_all / battle
            mb = gun_b.get('mountBarrels') or [gun_b.get('barrels', 2)] * gun_b['count']
            for i, hp_name in enumerate(ke.get('main_hps', ())):
                row = ms_rows[i] if i < len(ms_rows) else [0., 0., 0., 6.0, -150., 150.]
                main_hp_list.append({
                    'hp': hp_name,
                    'numBarrels': int(mb[i]) if i < len(mb) else int(gun_b.get('barrels', 2)),
                    'shotDelay': float(gun_b['delay']),
                    'rotationSpeed': [float(row[3]), float(row[3])],
                    'horizSector': [float(row[4]), float(row[5])],
                    'deadZone': [],
                    'position': [float(i + 1), 1.0],
                })
            if torp_comp and torp_mid and torp_mid in battle['ships'][sid][hull_mid]:
                tb = battle['ships'][sid][hull_mid][torp_mid]
                for i, hp_name in enumerate(ke.get('torp_hps', ())):
                    l = tb['launchers'][i] if i < len(tb.get('launchers', ())) else {}
                    torp_hp_list.append({
                        'hp': hp_name,
                        'numBarrels': int(l.get('barrels', tb.get('barrels', 5))),
                        'shotDelay': float(l.get('delay', tb.get('delay', 120.0))),
                        'torpedoAngles': list(l.get('arcs', [6.0, 20.0])),
                        'horizSector': list(l.get('sector', [-130.0, 130.0])),
                        'deadZone': list(l.get('closed', [])),
                        'position': [float(i + 2), 1.0],
                    })
            if atba_comp:
                bc_secs = battle['secondaries'].get(sid, {}).get(hull_mid, [])
                # Only populate sec_hp_list in bootstrap if client_ship is known; otherwise count matches server
                # (Full per-HP secondary swap unlocks automatically once StockCatalogDumper runs!)
                if bc_secs and sname in boot_comps and atba_comp in boot_comps[sname]['atba']:
                    for i, hp_name in enumerate(sorted(boot_comps[sname]['atba'][atba_comp])):
                        if i < len(bc_secs):
                            sec_hp_list.append({
                                'hp': hp_name,
                                'numBarrels': int(bc_secs[i].get('barrels', 2)),
                                'shotDelay': float(bc_secs[i].get('delay', 6.0)),
                            })

        if len(main_hp_list) != gun_b['count']:
            # Keep server/client mount count aligned
            if len(main_hp_list) > gun_b['count']:
                main_hp_list = main_hp_list[:gun_b['count']]
            else:
                continue

        # Resolve HE & AP shells for this ship
        he_id, ap_id = None, None
        for row in gun_b.get('ammo', ()):
            aid = str(row[0])
            sh = battle['shells'].get(aid)
            if not sh:
                continue
            if sh['ammoType'] == 'HE' and he_id is None:
                he_id = aid
            elif sh['ammoType'] == 'AP' and ap_id is None:
                ap_id = aid
        he_sh = battle['shells'].get(he_id) if he_id else None
        ap_sh = battle['shells'].get(ap_id) if ap_id else None
        if not he_sh and not ap_sh:
            continue
        primary_sh = ap_sh or he_sh
        caliber_mm = int(round(primary_sh['bulletDiametr'] * 1000.0))

        # Register donor shells if we know their client template name
        for sid_sh, sh_obj, target_list in ((he_id, he_sh, donor_shells_he), (ap_id, ap_sh, donor_shells_ap)):
            if sid_sh and sh_obj and sid_sh not in seen_shells and sid_sh in shell_tpl_by_id:
                seen_shells.add(sid_sh)
                target_list.append({
                    'id': int(sid_sh),
                    'template': shell_tpl_by_id[sid_sh],
                    'ammoType': sh_obj['ammoType'],
                    'label': u'%s (%dmm %s, %d dmg, %d m/s)' % (
                        title, int(round(sh_obj['bulletDiametr'] * 1000)),
                        sh_obj['ammoType'], int(sh_obj['alphaDamage']), int(sh_obj['bulletSpeed'])),
                    'caliberMm': int(round(sh_obj['bulletDiametr'] * 1000)),
                    'alphaDamage': float(sh_obj['alphaDamage']),
                    'bulletSpeed': float(sh_obj['bulletSpeed']),
                    'burnProb': float(battle['projectiles'].get(sid_sh, 0.0) or 0.0),
                    'alphaPiercingHE': float(sh_obj.get('alphaPiercingHE', 0.0)),
                    'bulletKrupp': float(sh_obj.get('bulletKrupp', 0.0)),
                    'bulletMass': float(sh_obj.get('bulletMass', 100.0)),
                    'bulletAirDrag': float(sh_obj.get('bulletAirDrag', 0.3)),
                    'bulletDiametr': float(sh_obj.get('bulletDiametr', 0.15)),
                })

        # Main turret donor entries (one per unique barrel count on this ship)
        disp0 = gun_b['dispersion'][0] if gun_b.get('dispersion') else {'sigma': 2.0, 'idealRadius': 10.0}
        seen_barrels = {}
        default_main_key = None
        for idx_m, m in enumerate(main_hp_list):
            bcount = int(m.get('numBarrels', gun_b.get('barrels', 2)))
            dkey = '%s|%s|%s' % (sname, art_comp, m['hp'])
            if default_main_key is None:
                default_main_key = dkey
            if bcount not in seen_barrels:
                seen_barrels[bcount] = dkey
                rot = float(m['rotationSpeed'][0]) if isinstance(m.get('rotationSpeed'), list) and m['rotationSpeed'] else float(ms_rows[idx_m][3])
                donor_main.append({
                    'key': dkey,
                    'shipSid': sid,
                    'shipName': sname,
                    'shipIndex': sidx,
                    'title': title,
                    'level': s['level'],
                    'nation': s['nation'],
                    'species': species,
                    'comp': art_comp,
                    'hp': m['hp'],
                    'barrels': bcount,
                    'caliberMm': caliber_mm,
                    'delay': float(gun_b['delay']),
                    'rotSpeed': rot,
                    'distanceKm': round(gun_b['distance'] * 30.0 / 1000.0, 2),
                    'sigma': float(disp0.get('sigma', 2.0)),
                    'heId': int(he_id) if he_id else None,
                    'apId': int(ap_id) if ap_id else None,
                    'heTemplate': shell_tpl_by_id.get(he_id),
                    'apTemplate': shell_tpl_by_id.get(ap_id),
                    'label': u'[T%d %s] %s — %dmm ×%d (%.1fs, %.1f°/s)' % (
                        s['level'], sidx, title, caliber_mm, bcount, gun_b['delay'], rot),
                })

        # Torpedo slots & donor torpedo launchers
        torp_slots_out = []
        if torp_comp and torp_mid and torp_mid in battle['ships'][sid][hull_mid] and torp_hp_list:
            tb = battle['ships'][sid][hull_mid][torp_mid]
            launchers = tb.get('launchers', [])
            if len(torp_hp_list) == len(launchers):
                tkey0 = '%s|%s|%s' % (sname, torp_comp, torp_hp_list[0]['hp'])
                for i, tm in enumerate(torp_hp_list):
                    l = launchers[i]
                    ammo = l.get('ammo', {})
                    torp_slots_out.append({
                        'hp': tm['hp'],
                        'barrels': int(l.get('barrels', tm.get('numBarrels', 5))),
                        'delay': float(l.get('delay', tb.get('delay', 120.0))),
                        'speed': float(ammo.get('speed', 65.0)),
                        'rangeKm': round(float(ammo.get('range', 333.0)) * 30.0 / 1000.0, 2),
                        'damage': int(ammo.get('damage', 15000)),
                        'arming': float(ammo.get('arming', 1.0)),
                        'arcs': list(l.get('arcs', [6.0, 20.0])),
                        'sector': list(l.get('sector', [-130.0, 130.0])),
                        'closed': list(l.get('closed', [])),
                        'ammoId': int(ammo.get('id', 0)),
                        'position': tm.get('position', [float(i + 2), 1.0]),
                        'donorKey': tkey0,
                    })
                # Add first launcher as a donor torpedo preset
                l0 = launchers[0]
                a0 = l0.get('ammo', {})
                donor_torps.append({
                    'key': tkey0,
                    'shipSid': sid,
                    'shipName': sname,
                    'shipIndex': sidx,
                    'title': title,
                    'level': s['level'],
                    'comp': torp_comp,
                    'hp': torp_hp_list[0]['hp'],
                    'barrels': int(l0.get('barrels', 5)),
                    'delay': float(l0.get('delay', 120.0)),
                    'speed': float(a0.get('speed', 65.0)),
                    'rangeKm': round(float(a0.get('range', 333.0)) * 30.0 / 1000.0, 2),
                    'damage': int(a0.get('damage', 15000)),
                    'arming': float(a0.get('arming', 1.0)),
                    'arcs': list(l0.get('arcs', [6.0, 20.0])),
                    'ammoId': int(a0.get('id', 0)),
                    'torpTemplate': torp_tpl_by_id.get(str(a0.get('id', ''))),
                    'label': u'[T%d %s] %s — ×%d (%.1fkm, %.0fkt, %d dmg, %.0fs)' % (
                        s['level'], sidx, title, int(l0.get('barrels', 5)),
                        float(a0.get('range', 333.0)) * 30.0 / 1000.0,
                        float(a0.get('speed', 65.0)), int(a0.get('damage', 15000)),
                        float(l0.get('delay', 120.0))),
                })

        # Secondary slots & donor secondaries
        sec_slots_out = []
        bc_secs = battle['secondaries'].get(sid, {}).get(hull_mid, [])
        vis_secs = vis_slots_all.get('%s/%s' % (sid, hull_mid), [])
        if atba_comp and bc_secs and len(bc_secs) == len(vis_secs):
            seen_sec_sig = {}
            for i, sb in enumerate(bc_secs):
                sec_m = sec_hp_list[i] if i < len(sec_hp_list) else {}
                hp_name = sec_m.get('hp')
                sa_id = str(sb['ammo'][0][0]) if sb.get('ammo') else None
                sa_sh = battle['shells'].get(sa_id) if sa_id else None
                cal = int(round(sa_sh['bulletDiametr'] * 1000)) if sa_sh else 127
                skey = ('%s|%s|%s' % (sname, atba_comp, hp_name)) if hp_name else ('SERVER|%s|%d' % (sid, i))
                sig = (cal, int(sb.get('barrels', 2)), round(float(sb.get('delay', 6.0)), 1))
                if sig not in seen_sec_sig and hp_name:
                    seen_sec_sig[sig] = skey
                    donor_secs.append({
                        'key': skey,
                        'shipSid': sid,
                        'shipName': sname,
                        'shipIndex': sidx,
                        'title': title,
                        'level': s['level'],
                        'comp': atba_comp,
                        'hp': hp_name,
                        'barrels': int(sb.get('barrels', 2)),
                        'delay': float(sb.get('delay', 6.0)),
                        'distanceKm': round(float(sb.get('distance', 200.0)) * 30.0 / 1000.0, 2),
                        'power': int(sb.get('power', 500)),
                        'caliberMm': cal,
                        'ammoId': int(sa_id) if sa_id else 0,
                        'shellTemplate': shell_tpl_by_id.get(sa_id),
                        'alphaDamage': float(sa_sh['alphaDamage']) if sa_sh else 1800.0,
                        'bulletSpeed': float(sa_sh['bulletSpeed']) if sa_sh else 800.0,
                        'burnProb': float(battle['projectiles'].get(sa_id, 0.05) or 0.05) if sa_id else 0.05,
                        'hasHitLocationATBA': bool(sec_m.get('hasHitLocationATBA', True)),
                        'label': u'[T%d %s] %s — %dmm ×%d (%.1fs, %.1fkm)' % (
                            s['level'], sidx, title, cal, int(sb.get('barrels', 2)),
                            float(sb.get('delay', 6.0)), float(sb.get('distance', 200.0)) * 30.0 / 1000.0),
                    })
                canon_skey = seen_sec_sig.get(sig, skey)
                sec_slots_out.append({
                    'index': i,
                    'hp': hp_name,
                    'barrels': int(sb.get('barrels', 2)),
                    'delay': float(sb.get('delay', 6.0)),
                    'distanceKm': round(float(sb.get('distance', 200.0)) * 30.0 / 1000.0, 2),
                    'power': int(sb.get('power', 500)),
                    'caliberMm': cal,
                    'ammoId': int(sa_id) if sa_id else 0,
                    'ammoType': sa_sh['ammoType'] if sa_sh else 'HE',
                    'alphaDamage': float(sa_sh['alphaDamage']) if sa_sh else float(sb.get('power', 500) * 3),
                    'bulletSpeed': float(sa_sh['bulletSpeed']) if sa_sh else 800.0,
                    'burnProb': float(battle['projectiles'].get(sa_id, 0.05) or 0.05) if sa_id else 0.05,
                    'horizSector': list(sec_m.get('horizSector', [-150.0, 150.0])),
                    'deadZone': list(sec_m.get('deadZone', [])),
                    'hasHitLocationATBA': bool(sec_m.get('hasHitLocationATBA', True)),
                    'donorKey': canon_skey,
                })

        # Extract default consumables for this base ship (up to 5 slots, first option per slot)
        default_consumables = []
        ab_specs = battle.get('abilities', {}).get(sid, {})
        seen_ctypes = set()
        for slot_opts in s.get('abilities', ()):
            if not slot_opts or len(default_consumables) >= 5:
                continue
            aid0 = str(slot_opts[0])
            sp0 = ab_specs.get(aid0)
            if not sp0:
                continue
            ct = sp0.get('consumableType')
            if ct not in CONSUMABLE_BY_TYPE or ct in seen_ctypes:
                continue
            seen_ctypes.add(ct)
            cdef = CONSUMABLE_BY_TYPE[ct]
            params = {
                'reloadTime': round(float(sp0.get('reloadTime', cdef['defaults']['reloadTime'])), 1),
                'workTime': round(float(sp0.get('workTime', cdef['defaults']['workTime'])), 1),
                'numConsumables': int(sp0.get('numConsumables', cdef['defaults']['numConsumables'])),
            }
            if ct == 'regenCrew':
                params['regenerationHPSpeed'] = round(float(sp0.get('regenerationHPSpeed', 0.005)), 4)
            elif ct == 'speedBoosters':
                params['boostCoeff'] = round(float(sp0.get('boostCoeff', 0.08)), 3)
            elif ct == 'smokeGenerator':
                params['lifeTime'] = round(float(sp0.get('lifeTime', 89.0)), 1)
                params['radius'] = round(float(sp0.get('radius', 15.0)), 1)
            elif ct == 'sonar':
                params['distShipKm'] = round(float(sp0.get('distShip', 150.0)) * 30.0 / 1000.0, 2)
                params['distTorpedoKm'] = round(float(sp0.get('distTorpedo', 105.0)) * 30.0 / 1000.0, 2)
            elif ct == 'rls':
                params['distShipKm'] = round(float(sp0.get('distShip', 300.0)) * 30.0 / 1000.0, 2)
            elif ct == 'artilleryBoosters':
                params['boostCoeff'] = round(float(sp0.get('boostCoeff', 0.5)), 2)
            elif ct == 'airDefenseDisp':
                params['auraCoeff'] = round(float(sp0.get('auraCoeff', 3.0)), 2)
            elif ct == 'torpedoReloader':
                params['torpedoReloadTime'] = round(float(sp0.get('torpedoReloadTime', 8.0)), 1)
            elif ct == 'scout':
                params['artilleryDistCoeff'] = round(float(sp0.get('artilleryDistCoeff', 1.2)), 2)
            default_consumables.append({'type': ct, 'params': params})
        if not default_consumables:
            default_consumables.append({'type': 'crashCrew', 'params': dict(CONSUMABLE_BY_TYPE['crashCrew']['defaults'])})

        # Main slots for UI
        main_slots_out = []
        mb = gun_b.get('mountBarrels') or [gun_b.get('barrels', 2)] * gun_b['count']
        for i, m in enumerate(main_hp_list):
            row = ms_rows[i]
            bcount_i = int(mb[i]) if i < len(mb) else int(m.get('numBarrels', 2))
            main_slots_out.append({
                'index': i,
                'hp': m['hp'],
                'barrels': bcount_i,
                'rotSpeed': float(row[3]),
                'horizSector': [float(row[4]), float(row[5])],
                'position': m.get('position', [float(i + 1), 1.0]),
                'slotRow': list(row),
                'donorKey': seen_barrels.get(bcount_i, default_main_key),
            })

        base_ships.append({
            'sid': sid,
            'index': sidx,
            'name': sname,
            'title': title,
            'nation': s['nation'],
            'species': species,
            'level': int(s['level']),
            'hp': int(hp),
            'speed': float(motion[0]),
            'turn': float(motion[1]),
            'rudder': float(motion[2]),
            'concealShip': float(vis_info.get('ship', 10.0)),
            'concealPlane': float(vis_info.get('plane', 6.0)),
            'hullMid': hull_mid,
            'hullModName': hull_mod['name'],
            'artMid': art_mid,
            'artModName': art_mod['name'],
            'torpMid': torp_mid,
            'torpModName': torp_mod['name'] if torp_mod else None,
            'suoMid': suo_mid,
            'suoModName': suo_mod['name'] if suo_mod else None,
            'engMid': eng_mid,
            'engModName': eng_mod['name'] if eng_mod else None,
            'artComp': art_comp,
            'torpComp': torp_comp,
            'atbaComp': atba_comp,
            'hullCompMap': hull_comp_map,
            'stockComponents': stock_comp_list,
            'dropComps': sorted(set(drop_comps)),
            'mainSlots': main_slots_out,
            'torpSlots': torp_slots_out,
            'secSlots': sec_slots_out,
            'defaultConsumables': default_consumables,
            'guns': {
                'delay': float(gun_b['delay']),
                'distanceKm': round(gun_b['distance'] * 30.0 / 1000.0, 2),
                'sigma': float(disp0.get('sigma', 2.0)),
                'idealRadius': float(disp0.get('idealRadius', 10.0)),
                'caliberMm': caliber_mm,
                'heId': int(he_id) if he_id else None,
                'heTemplate': shell_tpl_by_id.get(he_id),
                'heDamage': float(he_sh['alphaDamage']) if he_sh else 0.0,
                'heSpeed': float(he_sh['bulletSpeed']) if he_sh else 0.0,
                'heFire': float(battle['projectiles'].get(he_id, 0.0) or 0.0) if he_id else 0.0,
                'hePen': float(he_sh.get('alphaPiercingHE', 0.0)) if he_sh else 0.0,
                'apId': int(ap_id) if ap_id else None,
                'apTemplate': shell_tpl_by_id.get(ap_id),
                'apDamage': float(ap_sh['alphaDamage']) if ap_sh else 0.0,
                'apSpeed': float(ap_sh['bulletSpeed']) if ap_sh else 0.0,
                'apKrupp': float(ap_sh.get('bulletKrupp', 2000.0)) if ap_sh else 2000.0,
            },
        })

    return {
        'mode': 'full' if full_dump else 'bootstrap',
        'totalStockSurface': sum(1 for v in ships.values() if v.get('species') in ('Destroyer', 'Cruiser', 'Battleship')),
        'baseShips': base_ships,
        'donorMainTurrets': sorted(donor_main, key=lambda x: (-x['caliberMm'], -x['barrels'], x['title'])),
        'donorTorpedoes': sorted(donor_torps, key=lambda x: (-x['damage'], -x['rangeKm'], x['title'])),
        'donorSecondaries': sorted(donor_secs, key=lambda x: (-x['caliberMm'], -x['barrels'], x['title'])),
        'donorShellsHE': sorted(donor_shells_he, key=lambda x: (-x['caliberMm'], -x['alphaDamage'])),
        'donorShellsAP': sorted(donor_shells_ap, key=lambda x: (-x['caliberMm'], -x['alphaDamage'])),
        'consumableCatalog': CONSUMABLE_CATALOG,
    }
