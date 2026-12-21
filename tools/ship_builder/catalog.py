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
    # Event consumables from GameParams.data / items.json (Halloween, Space Battle, Twilight Battle)
    {
        'type': 'pxy_crashCrew_h17',
        'consumableType': 'crashCrew',
        'isEvent': True,
        'label': u'[活动/Event] 伤害控制小组 IV (Halloween DCP)',
        'abilityName': 'PXY113_CrashCrewPremium',
        'itemId': 4175600912,
        'baseVariant': 'H2017_All',
        'defaults': {'reloadTime': 30.0, 'workTime': 10.0, 'numConsumables': -1},
        'extraFields': [],
    },
    {
        'type': 'pxy_crashCrew_h18',
        'consumableType': 'crashCrew',
        'isEvent': True,
        'label': u'[活动/Event] 维修小组 (Twilight DCP)',
        'abilityName': 'PXY316_CrashCrew_PVP',
        'itemId': 3962739984,
        'baseVariant': 'H2018_PVP_Destroyers',
        'defaults': {'reloadTime': 40.0, 'workTime': 10.0, 'numConsumables': -1},
        'extraFields': [],
    },
    {
        'type': 'pxy_regenCrew_h16',
        'consumableType': 'regenCrew',
        'isEvent': True,
        'label': u'[活动/Event] 维修小组 IV (Halloween Repair 3%/s)',
        'abilityName': 'PXY114_RegenCrewPremium',
        'itemId': 4174552336,
        'baseVariant': 'H2016',
        'defaults': {'reloadTime': 30.0, 'workTime': 10.0, 'numConsumables': 2, 'regenerationHPSpeed': 0.03},
        'extraFields': [
            {'key': 'regenerationHPSpeed', 'label': u'Heal Rate (HP fraction/s, 0.03=3%/s)', 'min': 0.001, 'max': 0.5, 'step': 0.001},
        ],
    },
    {
        'type': 'pxy_speedBoosters_h17',
        'consumableType': 'speedBoosters',
        'isEvent': True,
        'label': u'[活动/Event] 污式引擎增压 II (Halloween Speed +300%)',
        'abilityName': 'PXY107_SpeedBoosterPremium',
        'itemId': 4181892368,
        'baseVariant': 'H2017_Kagero',
        'defaults': {'reloadTime': 30.0, 'workTime': 80.0, 'numConsumables': 6, 'boostCoeff': 3.0},
        'extraFields': [
            {'key': 'boostCoeff', 'label': u'Speed Boost (3.0=+300%)', 'min': 0.01, 'max': 5.0, 'step': 0.05},
        ],
    },
    {
        'type': 'pxy_speedBoosters_h18',
        'consumableType': 'speedBoosters',
        'isEvent': True,
        'label': u'[活动/Event] 无敌引擎强化器 (Twilight Speed +50%)',
        'abilityName': 'PXY319_SpeedBooster_PVP',
        'itemId': 3959594256,
        'baseVariant': 'H2018_PVP',
        'defaults': {'reloadTime': 60.0, 'workTime': 30.0, 'numConsumables': 4, 'boostCoeff': 0.5},
        'extraFields': [
            {'key': 'boostCoeff', 'label': u'Speed Boost (0.5=+50%)', 'min': 0.01, 'max': 5.0, 'step': 0.05},
        ],
    },
    {
        'type': 'pxy_smokeGenerator_h16',
        'consumableType': 'smokeGenerator',
        'isEvent': True,
        'label': u'[活动/Event] 烟雾产生器 IV (Halloween Smoke)',
        'abilityName': 'PXY112_SmokeGeneratorPremium',
        'itemId': 4176649488,
        'baseVariant': 'H2016',
        'defaults': {'reloadTime': 135.0, 'workTime': 30.0, 'numConsumables': 3, 'lifeTime': 60.0, 'radius': 15.0},
        'extraFields': [
            {'key': 'lifeTime', 'label': u'Smoke Duration (s)', 'min': 5.0, 'max': 600.0, 'step': 5.0},
            {'key': 'radius', 'label': u'Smoke Radius (units, 15=450m)', 'min': 5.0, 'max': 60.0, 'step': 1.0},
        ],
    },
    {
        'type': 'pxy_smokeGenerator_space',
        'consumableType': 'smokeGenerator',
        'isEvent': True,
        'label': u'[活动/Event] 太空烟雾制造器 (Space Battle Smoke)',
        'abilityName': 'PXY201_SmokeGenerator',
        'itemId': 4083326224,
        'baseVariant': 'Norma',
        'smokeEffects': {
            'spawnPointEffect': 'sfx/spawn_smoke_screen_point_APR.xml',
            'livePointEffect': 'sfx/smoke_screen_point_APR.xml',
        },
        'defaults': {'reloadTime': 160.0, 'workTime': 15.0, 'numConsumables': 3, 'lifeTime': 113.0, 'radius': 20.0},
        'extraFields': [
            {'key': 'lifeTime', 'label': u'Smoke Duration (s)', 'min': 5.0, 'max': 600.0, 'step': 5.0},
            {'key': 'radius', 'label': u'Smoke Radius (units, 20=600m)', 'min': 5.0, 'max': 60.0, 'step': 1.0},
        ],
    },
    {
        'type': 'pxy_smokeGenerator_h18',
        'consumableType': 'smokeGenerator',
        'isEvent': True,
        'label': u'[活动/Event] 蒸汽烟雾生成器 (Twilight Smoke 1200m)',
        'abilityName': 'PXY315_SmokeGenerator_PVP',
        'itemId': 3963788560,
        'baseVariant': 'H2018_PVP',
        'smokeEffects': {
            'spawnPointEffect': 'sfx/spawn_smoke_screen_point_H2018.xml',
            'livePointEffect': 'sfx/smoke_screen_point_H2018.xml',
        },
        'defaults': {'reloadTime': 60.0, 'workTime': 60.0, 'numConsumables': 3, 'lifeTime': 10.0, 'radius': 40.0},
        'extraFields': [
            {'key': 'lifeTime', 'label': u'Smoke Duration (s)', 'min': 5.0, 'max': 600.0, 'step': 5.0},
            {'key': 'radius', 'label': u'Smoke Radius (units, 40=1200m)', 'min': 5.0, 'max': 60.0, 'step': 1.0},
        ],
    },
    {
        'type': 'pxy_sonar_h18',
        'consumableType': 'sonar',
        'isEvent': True,
        'label': u'[活动/Event] 水底搜索 III (Twilight Hydro 5km)',
        'abilityName': 'PXY317_SonarSearch_PVP',
        'itemId': 3961691408,
        'baseVariant': 'H2018_PVP',
        'defaults': {'reloadTime': 60.0, 'workTime': 60.0, 'numConsumables': 5, 'distShipKm': 5.0, 'distTorpedoKm': 5.0},
        'extraFields': [
            {'key': 'distShipKm', 'label': u'Ship Detect Range (km)', 'min': 1.0, 'max': 20.0, 'step': 0.5},
            {'key': 'distTorpedoKm', 'label': u'Torpedo Detect Range (km)', 'min': 1.0, 'max': 15.0, 'step': 0.5},
        ],
    },
    {
        'type': 'pxy_rls_h17',
        'consumableType': 'rls',
        'isEvent': True,
        'label': u'[活动/Event] 监视雷达 IV (Halloween Radar 15km)',
        'abilityName': 'PXY110_RLSSearchPremium',
        'itemId': 4178746640,
        'baseVariant': 'H2017_Chapaev',
        'defaults': {'reloadTime': 45.0, 'workTime': 45.0, 'numConsumables': -1, 'distShipKm': 15.0},
        'extraFields': [
            {'key': 'distShipKm', 'label': u'Radar Range (km)', 'min': 2.0, 'max': 25.0, 'step': 0.5},
        ],
    },
    {
        'type': 'pxy_rls_h18',
        'consumableType': 'rls',
        'isEvent': True,
        'label': u'[活动/Event] 监视雷达 III (Twilight Radar 15km)',
        'abilityName': 'PXY318_RLSSearch_PVP',
        'itemId': 3960642832,
        'baseVariant': 'H2018_PVP',
        'defaults': {'reloadTime': 60.0, 'workTime': 20.0, 'numConsumables': 5, 'distShipKm': 15.0},
        'extraFields': [
            {'key': 'distShipKm', 'label': u'Radar Range (km)', 'min': 2.0, 'max': 25.0, 'step': 0.5},
        ],
    },
    {
        'type': 'pxy_artilleryBoosters_h17',
        'consumableType': 'artilleryBoosters',
        'isEvent': True,
        'label': u'[活动/Event] 反转电荷 II (Halloween Reload 4×)',
        'abilityName': 'PXY108_HolyWeaponPremium',
        'itemId': 4180843792,
        'baseVariant': 'H2017_Chapaev',
        'defaults': {'reloadTime': 45.0, 'workTime': 30.0, 'numConsumables': 6, 'boostCoeff': 0.25},
        'extraFields': [
            {'key': 'boostCoeff', 'label': u'Reload Multiplier (0.25=4× RoF)', 'min': 0.1, 'max': 0.95, 'step': 0.05},
        ],
    },
    {
        'type': 'pxy_artilleryBoosters_h18',
        'consumableType': 'artilleryBoosters',
        'isEvent': True,
        'label': u'[活动/Event] 恢复电荷 (Twilight Reload 4×)',
        'abilityName': 'PXY302_HealShell_PVP',
        'itemId': 3977420048,
        'baseVariant': 'H2018_PVP',
        'defaults': {'reloadTime': 20.0, 'workTime': 20.0, 'numConsumables': 6, 'boostCoeff': 0.25},
        'extraFields': [
            {'key': 'boostCoeff', 'label': u'Reload Multiplier (0.25=4× RoF)', 'min': 0.1, 'max': 0.95, 'step': 0.05},
        ],
    },
    {
        'type': 'pxy_torpedoReloader_h17',
        'consumableType': 'torpedoReloader',
        'isEvent': True,
        'label': u'[活动/Event] 蒸汽式鱼雷推弹器 II (Halloween Torp 1s)',
        'abilityName': 'PXY109_TorpedoReloaderPremium',
        'itemId': 4179795216,
        'baseVariant': 'H2017_Kagero',
        'defaults': {'reloadTime': 90.0, 'workTime': 1.0, 'numConsumables': 4, 'torpedoReloadTime': 1.0},
        'extraFields': [
            {'key': 'torpedoReloadTime', 'label': u'Compressed Torp Reload (s)', 'min': 0.5, 'max': 60.0, 'step': 0.5},
        ],
    },
    {
        'type': 'pxy_torpedoReloader_h18',
        'consumableType': 'torpedoReloader',
        'isEvent': True,
        'label': u'[活动/Event] 鱼雷推弹器 (Twilight Torp 5s)',
        'abilityName': 'PXY320_TorpedoReloader_PVP',
        'itemId': 3958545680,
        'baseVariant': 'H2018_PVP',
        'defaults': {'reloadTime': 120.0, 'workTime': 1.0, 'numConsumables': 3, 'torpedoReloadTime': 5.0},
        'extraFields': [
            {'key': 'torpedoReloadTime', 'label': u'Compressed Torp Reload (s)', 'min': 0.5, 'max': 60.0, 'step': 0.5},
        ],
    },
]
CONSUMABLE_BY_TYPE = {c['type']: c for c in CONSUMABLE_CATALOG}

NATION_CODE = {
    'USA': 'A', 'United_Kingdom': 'B', 'France': 'F', 'Germany': 'G',
    'Italy': 'I', 'Japan': 'J', 'Russia': 'R', 'Commonwealth': 'U',
    'Pan_America': 'V', 'Poland': 'W', 'Pan_Asia': 'Z',
}
SPECIES_CODE = {'Battleship': 'B', 'Cruiser': 'C', 'Destroyer': 'D', 'AirCarrier': 'A'}

TORPEDO_FORMATIONS = [
    {'key': 'WideTorpedo', 'maxPlanes': 9, 'label': u'US Wide Fan / 美系宽扇面 (Max 9 planes)'},
    {'key': 'JapTorpedoMove', 'maxPlanes': 8, 'label': u'IJN Converging / 日系收敛雷 (Max 8 planes)'},
    {'key': 'JapTorpedoMoveKaga', 'maxPlanes': 8, 'label': u'Kaga 2-Wave / 加贺双波次雷 (Max 8 planes)'},
    {'key': 'JapTorpedoMove_PVE', 'maxPlanes': 8, 'label': u'Tight Parallel / 密集平行雷 (Max 8 planes)'},
    {'key': 'USTorpedoNewAttack', 'maxPlanes': 7, 'label': u'US Staggered / 美系交错雷 (Max 7 planes)'},
    {'key': 'GrafTorpedoAttack', 'maxPlanes': 5, 'label': u'Graf Zeppelin / 齐柏林雷阵 (Max 5 planes)'},
]
TORPEDO_FORMATION_MAX = {f['key']: f['maxPlanes'] for f in TORPEDO_FORMATIONS}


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
    if not full_dump or int(full_dump.get('schema', 0)) < 3:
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

    # Build CV catalog: baseCarriers, donorFighters, donorTorpBombers, donorDiveBombers, donorBombs, donorAirTorpedoes
    arena_air = read_json(os.path.join(DATA, 'arena_air.json'))
    arena_skills = read_json(os.path.join(DATA, 'arena_skills.json'))
    skill_planes = arena_skills.get('planes', {})

    def _loc_label(idx_str, fallback_name):
        raw = mo.get(('IDS_' + idx_str).encode('utf-8')) or mo.get(('IDS_' + fallback_name).encode('utf-8'))
        if raw:
            try:
                return raw.decode('utf-8', 'replace')
            except Exception:
                pass
        parts = fallback_name.split('_', 1)
        return parts[1].replace('_', ' ') if len(parts) > 1 else fallback_name

    # Donor Bombs (HE & AP)
    donor_bombs = []
    bomb_by_name = {}
    if full_dump:
        for bname, brec in sorted(full_dump.get('bombs', {}).items()):
            bid = str(brec.get('id', ''))
            bb = battle.get('bombs', {}).get(bid)
            if not bb:
                continue
            btype = str(bb.get('ammoType', brec.get('ammoType', 'HE')))
            b_entry = {
                'key': bname,
                'id': int(brec['id']),
                'index': brec['index'],
                'name': bname,
                'title': _loc_label(brec['index'], bname),
                'nation': brec.get('nation', ''),
                'ammoType': btype,
                'alphaDamage': round(float(bb.get('alphaDamage', brec.get('alphaDamage', 5000.0))), 1),
                'alphaPiercingHE': round(float(bb.get('alphaPiercingHE', brec.get('alphaPiercingHE', 0.0))), 1),
                'burnProb': round(float(battle.get('projectiles', {}).get(bid, brec.get('burnProb', 0.0)) or 0.0), 3),
                'bulletKrupp': round(float(bb.get('bulletKrupp', brec.get('bulletKrupp', 3.0))), 1),
                'bulletDetonatorThreshold': round(float(bb.get('bulletDetonatorThreshold', brec.get('bulletDetonatorThreshold', 2.0))), 1),
                'bulletSpeed': round(float(bb.get('bulletSpeed', 500.0)), 1),
            }
            donor_bombs.append(b_entry)
            bomb_by_name[bname] = b_entry

    # Donor Air Torpedoes + Donor Aircraft (Fighters, TorpBombers, DiveBombers)
    donor_fighters = []
    donor_torp_bombers = []
    donor_dive_bombers = []
    donor_air_torps = []
    air_torp_by_name = {}
    plane_by_id = {}
    all_torps_dump = full_dump.get('torpedoes', {}) if full_dump else {}

    if full_dump:
        for pname, prec in sorted(full_dump.get('aircraft', {}).items()):
            pid = str(prec.get('id', ''))
            pb = battle.get('planes', {}).get(pid)
            if not pb:
                continue
            sp = prec.get('species', '')
            if sp not in ('Fighter', 'Bomber', 'Dive'):
                continue
            sk_info = skill_planes.get(pid, [prec.get('level', 1), prec.get('passiveAntiAirAura', 0.0)])
            p_title = _loc_label(prec['index'], pname)
            base_entry = {
                'key': pname,
                'id': int(prec['id']),
                'index': prec['index'],
                'name': pname,
                'title': p_title,
                'nation': prec.get('nation', ''),
                'species': sp,
                'level': int(prec.get('level', sk_info[0] or 1)),
                'speedMove': round(float(pb.get('move', prec.get('speedMove', 150.0))), 1),
                'speedLoaded': round(float(pb.get('loaded', prec.get('speedMoveWithBomb', 130.0))), 1),
                'speedAttack': round(float(pb.get('attack', prec.get('speedAttack', 130.0))), 1),
                'hp': int(round(float(pb.get('vitality', prec.get('vitalityTime', 15.0))) * 100.0)),
                'vitality': round(float(pb.get('vitality', prec.get('vitalityTime', 15.0))), 2),
                'serviceTime': round(float(pb.get('service', prec.get('prepareTime', 6.0))), 2),
                'fuelTime': round(float(pb.get('fuel', prec.get('fuelTime', 180.0))), 1),
                'visionShip': round(float(pb.get('visionShip', prec.get('visionToShip', 11.0))), 1),
                'visionPlane': round(float(pb.get('visionPlane', prec.get('visionToPlane', 8.0))), 1),
                'detectShip': round(float(pb.get('detectShip', prec.get('minVisibilityFactor', 8.0))), 1),
                'detectPlane': round(float(pb.get('detectPlane', prec.get('minVisibilityFactorByPlane', 7.0))), 1),
                'launchPrepareTime': float(prec.get('launchPrepareTime', 1.5)),
                'launchDelayTime': float(prec.get('launchDelayTime', 0.7)),
                'launchMeetingTime': float(prec.get('launchMeetingTime', 7.0)),
                'flightHeight': float(prec.get('flightHeight', 20.0)),
                'flightRadius': float(prec.get('flightRadius', 40.0)),
                'speedSpinAround': float(prec.get('speedSpinAround', 60.0)),
                'rearDps': round(float(sk_info[1] if len(sk_info) > 1 else prec.get('passiveAntiAirAura', 0.0)) * 100.0, 1),
            }
            if sp == 'Fighter':
                base_entry.update({
                    'dps': round(float(pb.get('aura', prec.get('activeAntiAirAura', 0.5))) * 100.0, 1),
                    'ammo': round(float(pb.get('ammo', prec.get('aaAmmoAmount', 50.0))), 1),
                    'strafeSpeed': round(float(pb.get('strafeSpeed', prec.get('stormingSpeed', 200.0))), 1),
                    'strafeAura': round(float(pb.get('strafeAura', prec.get('stormingAuraCoeff', 10.0))), 2),
                    'strafeCost': round(float(pb.get('strafeCost', prec.get('stormingAmmoSpendCoeff', 4.0))), 2),
                    'strafeTime': round(float(pb.get('strafeTime', prec.get('stormingTime', 5.0))), 2),
                })
                donor_fighters.append(base_entry)
            elif sp == 'Bomber':
                tname = prec.get('bombName', '')
                trec = all_torps_dump.get(tname)
                tid = str(pb.get('item', trec['id'] if trec else 0))
                if not tname and tid in torp_tpl_by_id:
                    tname = torp_tpl_by_id[tid]
                    trec = all_torps_dump.get(tname)
                tdmg = int(round(float(pb.get('damage', 8500.0))))
                tspd = round(float(pb.get('speed', trec.get('bulletSpeed', 35.0) if trec else 35.0)), 1)
                trng = round(float(pb.get('range', trec.get('maxDist', 120.0) if trec else 120.0)) * 30.0 / 1000.0, 2)
                tarm = round(float(pb.get('arming', trec.get('armingTime', 3.5) if trec else 3.5)), 2)
                tflood = round(float(battle.get('floodProjectiles', {}).get(tid, trec.get('uwCritical', 0.5) if trec else 0.5) or 0.5), 3)
                tvis = round(float(battle.get('torpedoVisibility', {}).get(tid, trec.get('visibilityFactor', 1.4) if trec else 1.4) or 1.4), 2)
                tdep = round(float(battle.get('torpedoDepth', {}).get(tid, pb.get('depth', 0.14)) or 0.14), 2)
                if tname and tname not in air_torp_by_name and trec:
                    at_ent = {
                        'key': tname,
                        'id': int(trec['id']),
                        'index': trec['index'],
                        'name': tname,
                        'title': _loc_label(trec['index'], tname),
                        'nation': trec.get('nation', prec.get('nation', '')),
                        'damage': tdmg,
                        'speed': tspd,
                        'rangeKm': trng,
                        'armingTime': tarm,
                        'floodProb': tflood,
                        'visibilityKm': tvis,
                        'depth': tdep,
                    }
                    air_torp_by_name[tname] = at_ent
                    donor_air_torps.append(at_ent)
                form_k = str(pb.get('formation', prec.get('formation', 'WideTorpedo')))
                if form_k not in TORPEDO_FORMATION_MAX:
                    form_k = 'WideTorpedo'
                spr = pb.get('spread', [45.0, 26.0])
                base_entry.update({
                    'formation': form_k,
                    'maxPlanes': TORPEDO_FORMATION_MAX[form_k],
                    'spreadAuto': round(float(spr[0]), 1),
                    'spreadManual': round(float(spr[1] if len(spr) > 1 else spr[0]), 1),
                    'dropDist': round(float(pb.get('drop', prec.get('bombingAttackPointDistance', 35.0))), 1),
                    'aimedDropDist': round(float(pb.get('aimedDrop', prec.get('bombingAttackPointDistanceGround', 37.0))), 1),
                    'torpKey': tname,
                    'torpDamage': tdmg,
                    'torpSpeed': tspd,
                    'torpRangeKm': trng,
                    'torpArming': tarm,
                    'torpFlood': tflood,
                    'torpVisibilityKm': tvis,
                    'torpDepth': tdep,
                })
                donor_torp_bombers.append(base_entry)
            elif sp == 'Dive':
                bname = prec.get('bombName', '')
                bid = str(pb.get('item', 0))
                bent = bomb_by_name.get(bname)
                if not bent:
                    for cand in donor_bombs:
                        if str(cand['id']) == bid:
                            bent = cand
                            bname = cand['key']
                            break
                sc_auto = prec.get('bombSalvoCoef', [1.0, 1.0])
                sc_man = prec.get('bombSalvoCoefGround', [0.6, 0.6])
                sc_def = prec.get('bombSalvoCoefDefense', [1.5, 1.5])
                base_entry.update({
                    'salvoAuto': round(float(sc_auto[0] if isinstance(sc_auto, list) and sc_auto else 1.0), 2),
                    'salvoManual': round(float(sc_man[0] if isinstance(sc_man, list) and sc_man else 0.6), 2),
                    'salvoDefense': round(float(sc_def[0] if isinstance(sc_def, list) and sc_def else 1.5), 2),
                    'bombFallTime': round(float(pb.get('delay', prec.get('bombFallingTime', 0.3))), 2),
                    'bombKey': bname,
                    'bombType': bent['ammoType'] if bent else 'HE',
                    'bombDamage': bent['alphaDamage'] if bent else 7500.0,
                    'bombPen': bent['alphaPiercingHE'] if bent else 80.0,
                    'bombFire': bent['burnProb'] if bent else 1.2,
                    'bombKrupp': bent['bulletKrupp'] if bent else 3.0,
                    'bombFuse': bent['bulletDetonatorThreshold'] if bent else 2.0,
                })
                donor_dive_bombers.append(base_entry)
            plane_by_id[pid] = base_entry

    # Build baseCarriers
    base_carriers = []
    carriers_dump = full_dump.get('carriers', {}) if full_dump else {}
    canon_sec_by_key = {}
    for ds in donor_secs:
        canon_sec_by_key[ds['key']] = ds
    for sid, s in sorted(ships.items(), key=lambda kv: (kv[1].get('nation', ''), -kv[1].get('level', 0), kv[1].get('index', ''))):
        if s.get('species') != 'AirCarrier':
            continue
        if s.get('nation') not in NATION_CODE or s.get('group') == 'demoWithoutStats':
            continue
        sname = s.get('name', '')
        sidx = s.get('index', '')
        if sid not in arena_air or sname not in carriers_dump:
            continue
        c_rec = carriers_dump[sname]
        hull_mid, hull_mod = _pick_module(s, '_Hull')
        eng_mid, eng_mod = _pick_module(s, '_Engine')
        fc_mid, fc_mod = _pick_module(s, '_FlightControl')
        f_mid, f_mod = _pick_module(s, '_Fighter')
        tb_mid, tb_mod = _pick_module(s, '_TorpedoBomber')
        db_mid, db_mod = _pick_module(s, '_DiveBomber')
        if not (hull_mid and eng_mid and fc_mid and f_mid and tb_mid and db_mid):
            continue
        if hull_mid not in battle['armor'].get(sid, {}) or hull_mid not in battle['antiAir'].get(sid, {}):
            continue
        if sid not in arena['health'] or hull_mid not in arena['health'][sid]:
            continue

        title_raw = mo.get(('IDS_' + sidx).encode('utf-8'))
        title = title_raw.decode('utf-8', 'replace') if title_raw else sname
        hp = arena['health'][sid][hull_mid]
        motion = arena['motion'][sid][hull_mid]
        vis_info = battle['visibility'].get(sid, {}).get(hull_mid, {'ship': 13.0, 'plane': 10.0})

        upgs = c_rec.get('upgrades', {})
        hull_u = upgs.get(hull_mod['name'], {}).get('components', {})
        eng_u = upgs.get(eng_mod['name'], {}).get('components', {})
        fc_u = upgs.get(fc_mod['name'], {}).get('components', {})
        f_u = upgs.get(f_mod['name'], {}).get('components', {})
        tb_u = upgs.get(tb_mod['name'], {}).get('components', {})
        db_u = upgs.get(db_mod['name'], {}).get('components', {})

        hull_comp_map = {}
        for slot_k in ('hull', 'airDefense', 'directors', 'finders', 'radars', 'airArmament'):
            vals = hull_u.get(slot_k, [])
            if vals:
                hull_comp_map[slot_k] = vals[0]
        if eng_u.get('engine'):
            hull_comp_map['engine'] = eng_u['engine'][0]

        atba_comp = hull_u['atba'][0] if hull_u.get('atba') else None
        fc_comp = fc_u['flightControl'][0] if fc_u.get('flightControl') else 'A1_FlightControl'
        air_arm_comp = hull_comp_map.get('airArmament', 'A_AirArmament')
        f_comp = f_u['fighter'][0] if f_u.get('fighter') else None
        tb_comp = tb_u['torpedoBomber'][0] if tb_u.get('torpedoBomber') else None
        db_comp = db_u['diveBomber'][0] if db_u.get('diveBomber') else None
        if not (f_comp and tb_comp and db_comp):
            continue

        # Collect secondary slots on this CV hull
        sec_slots_out = []
        atba_dump = c_rec.get('atba', {}).get(atba_comp) if atba_comp else None
        sec_battle = battle.get('secondaries', {}).get(sid, {}).get(hull_mid) or []
        if atba_dump and atba_dump.get('mounts'):
            sb0 = sec_battle[0] if sec_battle else {'barrels': 2, 'delay': 5.0, 'distance': 166.7, 'power': 600, 'ammo': []}
            sa0 = sb0.get('ammo', [])
            sa_id = str(sa0[0][0]) if sa0 else None
            sa_sh = battle['shells'].get(sa_id) if sa_id else None
            seen_cv_sec_sig = {}
            for si, sec_m in enumerate(atba_dump['mounts']):
                hp_name = sec_m['hp']
                sb = sec_battle[si] if si < len(sec_battle) else sb0
                cal = int(round(sec_m.get('barrelDiameter', 0.127) * 1000))
                bar = int(sec_m.get('numBarrels', sb.get('barrels', 2)))
                dly = round(float(sb.get('delay', 5.0)), 2)
                dkm = round(float(sb.get('distance', 166.7)) * 30.0 / 1000.0, 2)
                skey = '%s|%s|%s' % (sname, atba_comp, hp_name)
                sig = (cal, bar, round(dly, 1))
                if sig not in seen_cv_sec_sig:
                    seen_cv_sec_sig[sig] = skey
                    if skey not in canon_sec_by_key:
                        ds_new = {
                            'key': skey,
                            'shipSid': sid,
                            'shipName': sname,
                            'shipIndex': sidx,
                            'title': title,
                            'nation': s['nation'],
                            'level': int(s['level']),
                            'comp': atba_comp,
                            'hp': hp_name,
                            'barrels': bar,
                            'caliberMm': cal,
                            'delay': dly,
                            'distanceKm': dkm,
                            'ammoId': int(sa_id) if sa_id else 0,
                            'ammoType': sa_sh['ammoType'] if sa_sh else 'HE',
                            'alphaDamage': float(sa_sh['alphaDamage']) if sa_sh else 1800.0,
                            'bulletSpeed': float(sa_sh['bulletSpeed']) if sa_sh else 800.0,
                            'burnProb': float(battle['projectiles'].get(sa_id, 0.05) or 0.05) if sa_id else 0.05,
                            'hasHitLocationATBA': bool(sec_m.get('hasHitLocationATBA', True)),
                            'label': u'[T%d %s CV] %s — %dmm ×%d (%.1fs, %.1fkm)' % (
                                int(s['level']), sidx, title, cal, bar, dly, dkm),
                        }
                        donor_secs.append(ds_new)
                        canon_sec_by_key[skey] = ds_new
                canon_skey = seen_cv_sec_sig[sig]
                sec_slots_out.append({
                    'index': si,
                    'hp': hp_name,
                    'barrels': bar,
                    'delay': dly,
                    'distanceKm': dkm,
                    'power': int(sb.get('power', 600)),
                    'caliberMm': cal,
                    'ammoId': int(sa_id) if sa_id else 0,
                    'ammoType': sa_sh['ammoType'] if sa_sh else 'HE',
                    'alphaDamage': float(sa_sh['alphaDamage']) if sa_sh else 1800.0,
                    'bulletSpeed': float(sa_sh['bulletSpeed']) if sa_sh else 800.0,
                    'burnProb': float(battle['projectiles'].get(sa_id, 0.05) or 0.05) if sa_id else 0.05,
                    'horizSector': list(sec_m.get('horizSector', [-150.0, 150.0])),
                    'deadZone': list(sec_m.get('deadZone', [])),
                    'position': list(sec_m.get('position', [float(si + 1), 1.0])),
                    'hasHitLocationATBA': bool(sec_m.get('hasHitLocationATBA', True)),
                    'donorKey': canon_skey,
                })

        # Default deck & aircraft from arena_air.json
        aa_ent = arena_air[sid]
        deck_cap, launch_delay = aa_ent['decks'].get(hull_mid, [60, 0])
        roster, _weights = aa_ent['groups'].get(fc_mid, ([['Fighter', 4], ['Bomber', 4], ['Dive', 4]], {'Fighter': 1, 'Bomber': 1, 'Dive': 1}))
        n_f = sum(1 for k, _ in roster if k == 'Fighter')
        n_tb = sum(1 for k, _ in roster if k == 'Bomber')
        n_db = sum(1 for k, _ in roster if k == 'Dive')
        f_sz = next((c for k, c in roster if k == 'Fighter'), 4)
        tb_sz = next((c for k, c in roster if k == 'Bomber'), 4)
        db_sz = next((c for k, c in roster if k == 'Dive'), 4)

        f_pid = str(aa_ent['icons'][f_mid][1]) if f_mid in aa_ent['icons'] else ''
        tb_pid = str(aa_ent['icons'][tb_mid][1]) if tb_mid in aa_ent['icons'] else ''
        db_pid = str(aa_ent['icons'][db_mid][1]) if db_mid in aa_ent['icons'] else ''
        f_key = plane_by_id[f_pid]['key'] if f_pid in plane_by_id else (donor_fighters[0]['key'] if donor_fighters else '')
        tb_key = plane_by_id[tb_pid]['key'] if tb_pid in plane_by_id else (donor_torp_bombers[0]['key'] if donor_torp_bombers else '')
        db_key = plane_by_id[db_pid]['key'] if db_pid in plane_by_id else (donor_dive_bombers[0]['key'] if donor_dive_bombers else '')
        ctrl_b = battle.get('control', {}).get(fc_mid, {'manual': True, 'service': 1.0})

        # Default consumables for this CV
        cv_cons = []
        ab_specs = battle.get('abilities', {}).get(sid, {})
        seen_ct = set()
        for slot_opts in s.get('abilities', ()):
            if not slot_opts or len(cv_cons) >= 5:
                continue
            sp0 = ab_specs.get(str(slot_opts[0]))
            if not sp0:
                continue
            ct = sp0.get('consumableType')
            if ct not in CONSUMABLE_BY_TYPE or ct in seen_ct:
                continue
            seen_ct.add(ct)
            cdef = CONSUMABLE_BY_TYPE[ct]
            cparams = {
                'reloadTime': round(float(sp0.get('reloadTime', cdef['defaults']['reloadTime'])), 1),
                'workTime': round(float(sp0.get('workTime', cdef['defaults']['workTime'])), 1),
                'numConsumables': int(sp0.get('numConsumables', cdef['defaults']['numConsumables'])),
            }
            if ct == 'airDefenseDisp':
                cparams['auraCoeff'] = round(float(sp0.get('auraCoeff', 3.0)), 2)
            cv_cons.append({'type': ct, 'params': cparams})
        if not cv_cons:
            cv_cons.append({'type': 'crashCrew', 'params': dict(CONSUMABLE_BY_TYPE['crashCrew']['defaults'])})

        keep_comps = set(hull_comp_map.values())
        keep_comps.update(x for x in (atba_comp, fc_comp, air_arm_comp, f_comp, tb_comp, db_comp) if x)
        all_stock_comps = list(c_rec.get('components', ()))
        drop_cv_comps = sorted(set(c for c in all_stock_comps if c not in keep_comps and not c.startswith(('AI', 'Camera', 'DockCamera', 'defaultCrew', 'peculiarity'))))

        base_carriers.append({
            'sid': sid,
            'index': sidx,
            'name': sname,
            'title': title,
            'nation': s['nation'],
            'species': 'AirCarrier',
            'level': int(s['level']),
            'hp': int(hp),
            'speed': float(motion[0]),
            'turn': float(motion[1]),
            'rudder': float(motion[2]),
            'concealShip': float(vis_info.get('ship', 13.0)),
            'concealPlane': float(vis_info.get('plane', 10.0)),
            'hangarCapacity': int(deck_cap),
            'launchDelay': float(launch_delay),
            'hullMid': hull_mid,
            'hullModName': hull_mod['name'],
            'engMid': eng_mid,
            'engModName': eng_mod['name'],
            'fcMid': fc_mid,
            'fcModName': fc_mod['name'],
            'fMid': f_mid,
            'fModName': f_mod['name'],
            'tbMid': tb_mid,
            'tbModName': tb_mod['name'],
            'dbMid': db_mid,
            'dbModName': db_mod['name'],
            'hullCompMap': hull_comp_map,
            'atbaComp': atba_comp,
            'fcComp': fc_comp,
            'airArmComp': air_arm_comp,
            'fComp': f_comp,
            'tbComp': tb_comp,
            'dbComp': db_comp,
            'allUpgradeNames': sorted(upgs.keys()),
            'dropComps': drop_cv_comps,
            'secSlots': sec_slots_out,
            'defaultConsumables': cv_cons,
            'defaultDeck': {
                'fighters': int(n_f),
                'bombers': int(n_tb),
                'dives': int(n_db),
                'fighterSize': int(f_sz),
                'bomberSize': int(tb_sz),
                'diveSize': int(db_sz),
                'fighterKey': f_key,
                'bomberKey': tb_key,
                'diveKey': db_key,
                'serviceFactor': round(float(ctrl_b.get('service', 1.0)), 2),
                'manualDrop': bool(ctrl_b.get('manual', True)),
            },
        })

    return {
        'mode': 'full' if full_dump else 'bootstrap',
        'totalStockSurface': sum(1 for v in ships.values() if v.get('species') in ('Destroyer', 'Cruiser', 'Battleship')),
        'baseShips': base_ships,
        'baseCarriers': base_carriers,
        'donorMainTurrets': sorted(donor_main, key=lambda x: (-x['caliberMm'], -x['barrels'], x['title'])),
        'donorTorpedoes': sorted(donor_torps, key=lambda x: (-x['damage'], -x['rangeKm'], x['title'])),
        'donorSecondaries': sorted(donor_secs, key=lambda x: (-x['caliberMm'], -x['barrels'], x['title'])),
        'donorShellsHE': sorted(donor_shells_he, key=lambda x: (-x['caliberMm'], -x['alphaDamage'])),
        'donorShellsAP': sorted(donor_shells_ap, key=lambda x: (-x['caliberMm'], -x['alphaDamage'])),
        'donorFighters': sorted(donor_fighters, key=lambda x: (-x['level'], -x['speedMove'], x['title'])),
        'donorTorpBombers': sorted(donor_torp_bombers, key=lambda x: (-x['level'], -x['torpDamage'], x['title'])),
        'donorDiveBombers': sorted(donor_dive_bombers, key=lambda x: (-x['level'], -x['bombDamage'], x['title'])),
        'donorBombs': sorted(donor_bombs, key=lambda x: (x['ammoType'], -x['alphaDamage'], x['title'])),
        'donorAirTorpedoes': sorted(donor_air_torps, key=lambda x: (-x['damage'], -x['speed'], x['title'])),
        'torpedoFormations': TORPEDO_FORMATIONS,
        'consumableCatalog': CONSUMABLE_CATALOG,
    }
