"""1219756 local QA daily containers. Rewards are fixed local test grants."""
import binascii
import cPickle
import struct
import time

# GameEconomicParams._LOOT_PRICES_LIST stores increments. The client adds
# the cumulative price of previously claimed containers to the remaining XP.
PRICES = (2000, 10500, 24500)
ZULU, EQUAL_SPEED, SIERRA_MIKE = 4293750704, 4291653552, 4289556400
DAMAGE_CONTROL, REPAIR_PARTY, DEFENSIVE_AA = 4284653488, 4283604912, 4282556336
CREDITS, FREE_XP = 0, 16
REWARDS = {
    0: (('ResAdd', CREDITS, 100000), ('ResAdd', FREE_XP, 500), ('Item', ZULU, 3)),
    1: (('ResAdd', CREDITS, 50000), ('ResAdd', FREE_XP, 500), ('Item', ZULU, 3)),
    2: (('Item', ZULU, 4), ('Item', EQUAL_SPEED, 4), ('Item', SIERRA_MIKE, 4)),
    3: (('Item', DAMAGE_CONTROL, 3), ('Item', REPAIR_PARTY, 3), ('Item', DEFENSIVE_AA, 3)),
    4: (('ResAdd', FREE_XP, 750),),
    34: (('ResAdd', FREE_XP, 500), ('Item', EQUAL_SPEED, 3), ('Item', ZULU, 3)),
}
for _cid in xrange(52):
    REWARDS.setdefault(_cid, (('ResAdd', CREDITS, 100000),))


def seed(state,grant_test=False):
    """Initialize the timer. Only a new, explicitly isolated QA dock gets free claims."""
    if state.get('qaBoxesInitialized'):
        return state
    boxes = state['lootboxes']
    if grant_test and not boxes['boughtToday'] and not boxes['inStorage']:
        boxes['lootExp'] = max(boxes['lootExp'], sum(PRICES))
    if not boxes['dropAt']:
        tomorrow = time.localtime(time.time() + 86400)
        boxes['dropAt'] = int(time.mktime(tomorrow[:3] + (0, 0, 0, 0, 0, -1)))
    state['qaBoxesInitialized'] = True
    return state


def _queue(state):
    boxes = state['lootboxes']
    queue = state.get('boxQueue', [boxes['curBoxType']] * boxes['inStorage'])
    if len(queue) != boxes['inStorage'] or (queue and queue[-1] != boxes['curBoxType']):
        raise ValueError('Inconsistent container storage')
    return queue


def _store(state, queue):
    state['boxQueue'] = queue
    current = queue[-1] if queue else 0
    state['lootboxes'].update(inStorage=len(queue), curBoxType=current, isLucky=current == 4)


def apply(state, op, args):
    if op != 'BuyLootbox':
        return False
    kind = args.get('type')
    if type(kind) not in (int, long) or kind not in REWARDS:
        raise ValueError('Unavailable container type')
    boxes = state['lootboxes']
    bought = boxes['boughtToday']
    if not 0 <= bought < len(PRICES) or boxes['lootExp'] < PRICES[bought]:
        raise ValueError('Insufficient container XP or daily limit reached')
    _store(state, _queue(state) + [kind])
    boxes['lootExp'] -= PRICES[bought]
    boxes['boughtToday'] += 1
    return True


def _call(name, data):
    return dict(name=name, data=binascii.hexlify(data))


def changes(before, after):
    if before['lootboxes'] != after['lootboxes']:
        return {'lootboxes': after['lootboxes'].copy()}
    return {}


def notifications(before, after):
    boxes = after['lootboxes']
    if boxes['inStorage'] > before['lootboxes']['inStorage']:
        return [_call('onChangeLootbox', struct.pack('<4pBB', 'add', boxes['curBoxType'],
                                                      boxes['isLucky']))]
    # onGetLootboxRewards plays the opening animation. A simultaneous
    # 'remove' notification would lower the platform before it can open.
    return []


def _response(kind, rewards):
    data = cPickle.dumps((kind, rewards), 2)
    if len(data) >= 254:
        raise ValueError('Container callback exceeds single byte frame')
    return [_call('onGetLootboxRewards', chr(len(data)) + data)]


def handle(state, gateway, command, args):
    if (gateway, command) != (1, 25):
        return None
    queue = _queue(state)
    # The client takes a transaction lock before cmdI1, even for a stale
    # selection. A None rewards payload releases it and reports the failure.
    if (not queue or len(args) != 1 or type(args[0]) not in (int, long)
            or args[0] != queue[-1] or args[0] not in REWARDS):
        return _response(0, None)
    kind = queue[-1]
    rewards = [(tag, {'idx' if tag == 'Item' else 'type': key, 'count': count})
               for tag, key, count in REWARDS[kind]]
    calls = _response(kind, rewards)
    for tag, key, count in REWARDS[kind]:
        if tag == 'Item':
            storage = state['storage']
            storage[key] = storage.get(key, 0) + count
        else:
            state['wallet'][{CREDITS: 'credits', FREE_XP: 'freeXP'}[key]] += count
    _store(state, queue[:-1])
    return calls

# --- holiday containers (holiday_full_patch.py) ---
# Rewards for the container types this client already titles on its own. The
# payload keeps to tags port_boxes.handle already understands.
HOLIDAY_REWARDS = {
    7: (('ResAdd', 0, 500000),),
    8: (('ResAdd', 0, 750000),),
    19: (('ResAdd', 0, 300000),),
    41: (('Item', 4284653488, 5),),
    42: (('ResAdd', 0, 400000),),
    5: (('ResAdd', 0, 1000000), ('ResAdd', 16, 5000), ('Item', 4293750704, 10)),
}
REWARDS.update(HOLIDAY_REWARDS)
# --- end holiday containers ---

# --- rich containers (rich_boxes_patch.py) ---
# Opening popups keep to credits, one ensign and one camouflage. Coal and steel
# are credited directly, premium hulls are docked by the helper below.
import random as _rich_random
import time as _rich_time
import bf_boxes as _rich_bf
import crew_max_patch as _rich_crewmax
import port_crew as _rich_crew
import port_items as _rich_items
import port_ships as _rich_ships

_RICH_TYPES = (43, 41, 42, 5)
_RICH_FLAGS = sorted(int(i) for i, row in _rich_items.ITEMS.items()
                     if row.get('kind') == 'Flags')
_RICH_CAMOS = sorted(int(i) for i, row in _rich_items.ITEMS.items()
                     if row.get('kind') == 'Camouflage')
_RICH_CREW_LEVEL = 20
_RICH_NAMES = ((6, 13), (10, 24), (16, 2), (21, 18), (25, 7), (2, 28))


def _rich_pick(seq):
    return seq[_rich_random.randrange(len(seq))] if seq else 0


def _rich_premium_pool(state):
    owned = dict(state['ships'])
    pool = []
    for sid, ship in _rich_ships.SHIPS.items():
        if owned.get(sid, (False,))[0]:
            continue
        if not ship.get('costGold'):
            continue
        pool.append(sid)
    return sorted(pool)


def _rich_drop_ship(state):
    """Dock one premium hull the account does not own. Returns its index."""
    pool = _rich_premium_pool(state)
    if not pool:
        return None
    sid = _rich_pick(pool)
    ship = _rich_ships.SHIPS[sid]
    new = _rich_ships._unfitted(True, 0)
    new[3][0] = _rich_bf.fit(ship)
    _rich_ships._replace(state, sid, new)
    for mid in ship['modules'].keys():
        state['storage'].setdefault(int(mid), 0)
    capacity, crews, (assigned, basket) = state['crews']
    crews = list(crews)
    assigned = dict(assigned)
    next_id = max([state.get('lastCrewID', 0), max([r[0] for r in crews]) if crews else 0]) + 1
    params = _rich_crew.DEFAULT_CREW.get(ship['nation'])
    skills, used = _rich_crewmax.build(ship['species'], _RICH_CREW_LEVEL - 1)
    if params and used == _RICH_CREW_LEVEL - 1:
        room = _rich_crew.PHOTO_COUNTS.get(ship['nation'], 1)
        first, last = _RICH_NAMES[next_id % len(_RICH_NAMES)]
        crews.append([next_id, params, u'\x01%d\x03%d' % (first % 30, last % 30),
                      0, _RICH_CREW_LEVEL, list(skills), sid, (next_id % room),
                      0, 0, 0, [0, 0, 0]])
        assigned[next_id] = sid
        state['crews'] = (capacity, crews, (assigned, basket))
        state['lastCrewID'] = next_id
    state['slots'] = int(state.get('slots', 0)) + 1
    ledger = state.setdefault('richDrops', [])
    ledger.append({'shipID': sid, 'index': ship.get('index'), 'at': int(_rich_time.time())})
    return ship.get('index')


def _rich_payload(kind):
    credits = _rich_random.randrange(300000, 800001, 50000)
    free = _rich_random.randrange(1000, 3001, 500)
    flag = _rich_pick(_RICH_FLAGS)
    camo = _rich_pick(_RICH_CAMOS)
    flag_count = _rich_random.randint(3, 10)
    camo_count = _rich_random.randint(3, 10)
    coal = _rich_random.randrange(10000, 40001, 5000)
    steel = _rich_random.randrange(2000, 8001, 1000)
    rows = [('ResAdd', 0, credits), ('Item', flag, flag_count), ('Item', camo, camo_count)]
    return rows, coal, steel, free


def _rich_handle(state, gateway, command, args):
    if (gateway, command) != (1, 25):
        return None
    queue = _queue(state)
    if (not queue or len(args) != 1 or type(args[0]) not in (int, long)
            or args[0] != queue[-1] or args[0] not in _RICH_TYPES):
        return None
    kind = queue[-1]
    rows, coal, steel, free = _rich_payload(kind)
    rewards = [(tag, {'idx' if tag == 'Item' else 'type': key, 'count': count})
               for tag, key, count in rows]
    data = cPickle.dumps((kind, rewards), 2)
    if len(data) >= 254:
        raise ValueError('Rich container callback exceeds single byte frame')
    calls = [_call('onGetLootboxRewards', chr(len(data)) + data)]
    for tag, key, count in rows:
        if tag == 'Item':
            storage = state['storage']
            storage[key] = storage.get(key, 0) + count
        else:
            state['wallet'][{0: 'credits', 16: 'freeXP'}[key]] += count
    state['wallet']['coal'] = state['wallet'].get('coal', 0) + coal
    state['wallet']['steel'] = state['wallet'].get('steel', 0) + steel
    state['wallet']['freeXP'] = state['wallet'].get('freeXP', 0) + free
    chance = {43: 45, 5: 60, 41: 25, 42: 25}[kind]
    if _rich_random.randint(1, 100) <= chance:
        _rich_drop_ship(state)
    _store(state, queue[:-1])
    return calls


_rich_previous = handle if 'handle' in globals() else None
if _rich_previous is not None:
    def handle(state, gateway, command, args):
        calls = _rich_handle(state, gateway, command, args)
        if calls is not None:
            return calls
        return _rich_previous(state, gateway, command, args)
# --- end rich containers ---

# --- configurable containers (custom-containers.json + mega_boxes engine) ---
import json as _box_json
import os as _box_os

_CUSTOM_CONTAINERS_PATH = _box_os.path.join(
    _box_os.path.dirname(_box_os.path.abspath(
        __file__.decode('mbcs' if _box_os.name == 'nt' else 'utf-8')
        if isinstance(__file__, bytes) else __file__)),
    'data', 'custom-containers.json')

_STOCK_DAILY_TYPES = frozenset((1, 2, 3, 4, 34))
_MEGA_TYPES = (43, 41, 42, 5)
_MEGA_GOLD_RATE = 18
_MEGA_GOLD_PITY = 8
_MEGA_SUPER_RATE = 3
_MEGA_SUPER_PITY = 25
_MEGA_FLAGS = sorted(int(i) for i, r in _rich_items.ITEMS.items()
                     if r.get('kind') == 'Ensign')
_MEGA_CAMOS = sorted(int(i) for i, r in _rich_items.ITEMS.items()
                     if r.get('kind') in ('Camouflage', 'Permoflage'))
_MEGA_MODS = sorted(int(i) for i, r in _rich_items.ITEMS.items()
                    if r.get('kind') == 'Modernization')
if not _MEGA_FLAGS:
    _MEGA_FLAGS = list(_RICH_FLAGS)
if not _MEGA_CAMOS:
    _MEGA_CAMOS = list(_RICH_CAMOS)

try:
    import ship_extensions as _mega_ext
except ImportError:
    _mega_ext = None
_MEGA_SUPER = []
if _mega_ext is not None:
    _MEGA_SUPER = sorted(int(k) for k in
                         getattr(_mega_ext, 'PACKAGE', {}).get('superShips', {}).keys())

_DEFAULT_RICH_PROFILE = {
    'useStock': False,
    'goldRate': 12,
    'goldPity': 10,
    'superRate': 2,
    'superPity': 30,
    'allowCustomShips': True,
    'creditsMin': 500000,
    'creditsMax': 1500000,
    'goldMin': 200,
    'goldMax': 800,
    'coalMin': 20000,
    'coalMax': 80000,
    'steelMin': 5000,
    'steelMax': 20000,
    'freeXPMin': 2000,
    'freeXPMax': 8000,
    'flagCountMin': 10,
    'flagCountMax': 30,
    'camoCountMin': 5,
    'camoCountMax': 20,
    'modCountMin': 1,
    'modCountMax': 3,
}

_BUILTIN_PROFILES = {
    5:  {'goldRate': 18, 'goldPity': 8,  'superRate': 3, 'superPity': 25},
    41: {'goldRate': 18, 'goldPity': 8,  'superRate': 3, 'superPity': 25},
    42: {'goldRate': 18, 'goldPity': 8,  'superRate': 3, 'superPity': 25},
    43: {'goldRate': 18, 'goldPity': 8,  'superRate': 3, 'superPity': 25},
    6:  {'goldRate': 10, 'goldPity': 12, 'superRate': 1, 'superPity': 35,
         'goldMin': 250, 'goldMax': 750, 'coalMin': 10000, 'coalMax': 30000, 'steelMin': 1500, 'steelMax': 6000},
    7:  {'goldRate': 18, 'goldPity': 8,  'superRate': 3, 'superPity': 25,
         'goldMin': 500, 'goldMax': 1500, 'coalMin': 20000, 'coalMax': 60000, 'steelMin': 4000, 'steelMax': 12000},
    8:  {'goldRate': 25, 'goldPity': 5,  'superRate': 6, 'superPity': 15,
         'goldMin': 1000, 'goldMax': 2500, 'coalMin': 30000, 'coalMax': 100000, 'steelMin': 8000, 'steelMax': 25000},
    19: {'goldRate': 15, 'goldPity': 10, 'superRate': 2, 'superPity': 30,
         'goldMin': 300, 'goldMax': 1200},
    51: {'goldRate': 15, 'goldPity': 10, 'superRate': 2, 'superPity': 30,
         'goldMin': 300, 'goldMax': 1200},
}


def default_container_profile(kind):
    cfg = dict(_DEFAULT_RICH_PROFILE)
    if kind in _STOCK_DAILY_TYPES:
        cfg['useStock'] = True
    elif kind in _BUILTIN_PROFILES:
        cfg.update(_BUILTIN_PROFILES[kind])
    return cfg


def _load_container_config(kind):
    cfg = default_container_profile(kind)
    if _box_os.path.isfile(_CUSTOM_CONTAINERS_PATH):
        try:
            with open(_CUSTOM_CONTAINERS_PATH, 'rb') as stream:
                raw = _box_json.loads(stream.read().decode('utf-8-sig'))
            if isinstance(raw, dict):
                if isinstance(raw.get('default'), dict):
                    cfg.update(raw['default'])
                ov = raw.get('perType', {}).get(str(kind))
                if isinstance(ov, dict):
                    cfg.update(ov)
        except Exception:
            pass
    return cfg


def _custom_ship_sids():
    reg_path = _box_os.path.join(_box_os.path.dirname(_CUSTOM_CONTAINERS_PATH), 'custom-ships-registry.json')
    if not _box_os.path.isfile(reg_path):
        return set()
    try:
        with open(reg_path, 'rb') as stream:
            data = _box_json.loads(stream.read().decode('utf-8-sig'))
        return set(int(v['shipId']) for v in data.get('ships', {}).values() if v.get('shipId'))
    except Exception:
        return set()


def _mega_premium_pool(state, allow_custom=True):
    """Premium hulls not in dock, skipping hulls without modules or below T2."""
    owned = dict(state['ships'])
    custom_sids = set() if allow_custom else _custom_ship_sids()
    pool = []
    for sid, ship in _rich_ships.SHIPS.items():
        if not allow_custom and sid in custom_sids:
            continue
        if owned.get(sid, (False,))[0]:
            continue
        if not ship.get('costGold') or int(ship['costGold']) <= 0:
            continue
        if not ship.get('modules'):
            continue
        if int(ship.get('level') or 0) < 2:
            continue
        pool.append(sid)
    return sorted(pool)


def _mega_super_pool(state):
    """T11 hulls from the superShips table that are not in dock yet."""
    owned = dict(state['ships'])
    pool = []
    for sid in _MEGA_SUPER:
        ship = _rich_ships.SHIPS.get(sid)
        if not ship or not ship.get('modules'):
            continue
        if int(ship.get('level') or 0) < 10:
            continue
        if owned.get(sid, (False,))[0]:
            continue
        pool.append(sid)
    return pool


def _mega_dock(state, sid, tier):
    ship = _rich_ships.SHIPS[sid]
    new = _rich_ships._unfitted(True, 0)
    new[3][0] = _rich_bf.fit(ship)
    _rich_ships._replace(state, sid, new)
    storage = state['storage']
    for mid in ship['modules'].keys():
        storage.setdefault(int(mid), 0)
    capacity, crews, (assigned, basket) = state['crews']
    crews = list(crews)
    assigned = dict(assigned)
    next_id = max([state.get('lastCrewID', 0),
                   max([r[0] for r in crews]) if crews else 0]) + 1
    params = _rich_crew.DEFAULT_CREW.get(ship['nation'])
    skills, used = _rich_crewmax.build(ship['species'], _RICH_CREW_LEVEL - 1)
    if params and used == _RICH_CREW_LEVEL - 1:
        room = _rich_crew.PHOTO_COUNTS.get(ship['nation'], 1)
        first, last = _RICH_NAMES[next_id % len(_RICH_NAMES)]
        crews.append([next_id, params, u'\x01%d\x03%d' % (first % 30, last % 30),
                      0, _RICH_CREW_LEVEL, list(skills), sid, (next_id % room),
                      0, 0, 0, [0, 0, 0]])
        assigned[next_id] = sid
        state['crews'] = (capacity, crews, (assigned, basket))
        state['lastCrewID'] = next_id
    state['slots'] = int(state.get('slots', 0)) + 1
    state.setdefault('megaDrops', []).append(
        {'shipID': sid, 'index': ship.get('index'), 'tier': tier,
         'at': int(_rich_time.time())})
    return ship.get('index')


def _mega_roll(state, cfg=None):
    """Decide whether a hull falls, honouring both pity tracks and configured rates."""
    cfg = cfg or {}
    gold_rate = max(0.0, min(100.0, float(cfg.get('goldRate', _MEGA_GOLD_RATE))))
    gold_pity = max(0, int(cfg.get('goldPity', _MEGA_GOLD_PITY)))
    super_rate = max(0.0, min(100.0, float(cfg.get('superRate', _MEGA_SUPER_RATE))))
    super_pity = max(0, int(cfg.get('superPity', _MEGA_SUPER_PITY)))
    allow_custom = bool(cfg.get('allowCustomShips', True))

    pity = state.get('megaPity') or {}
    ship_miss = int(pity.get('ship', 0)) + 1
    super_miss = int(pity.get('super', 0)) + 1
    super_pool = _mega_super_pool(state)
    gold_pool = _mega_premium_pool(state, allow_custom=allow_custom)
    tier, pool = None, None
    if super_pool and ((super_pity > 0 and super_miss >= super_pity)
                       or (super_rate > 0 and _rich_random.random() * 100.0 < super_rate)):
        tier, pool = 'super', super_pool
    elif gold_pool and ((gold_pity > 0 and ship_miss >= gold_pity)
                        or (gold_rate > 0 and _rich_random.random() * 100.0 < gold_rate)):
        tier, pool = 'premium', gold_pool
    if tier is None:
        state['megaPity'] = {'ship': ship_miss, 'super': super_miss}
        return None, ship_miss, super_miss
    if tier == 'super':
        super_miss = 0
    else:
        ship_miss = 0
    state['megaPity'] = {'ship': ship_miss, 'super': super_miss}
    return pool[_rich_random.randrange(len(pool))], ship_miss, super_miss


def _roll_range(lo, hi):
    lo_i = max(0, int(lo))
    hi_i = max(lo_i, int(hi))
    if lo_i == hi_i:
        return lo_i
    return _rich_random.randint(lo_i, hi_i)


def _mega_payload(kind, cfg=None):
    cfg = cfg or {}
    credits = _roll_range(cfg.get('creditsMin', 500000), cfg.get('creditsMax', 1500000))
    f_cnt = _roll_range(cfg.get('flagCountMin', 10), cfg.get('flagCountMax', 30))
    c_cnt = _roll_range(cfg.get('camoCountMin', 5), cfg.get('camoCountMax', 20))
    rows = [('ResAdd', 0, credits)]
    if f_cnt > 0 and _MEGA_FLAGS:
        rows.append(('Item', _MEGA_FLAGS[_rich_random.randrange(len(_MEGA_FLAGS))], f_cnt))
    if c_cnt > 0 and _MEGA_CAMOS:
        rows.append(('Item', _MEGA_CAMOS[_rich_random.randrange(len(_MEGA_CAMOS))], c_cnt))
    if len(rows) < 4 and (_MEGA_FLAGS or _MEGA_CAMOS):
        pool = _MEGA_FLAGS + _MEGA_CAMOS
        extra_cnt = max(1, min(10, (f_cnt + c_cnt) // 2))
        if extra_cnt > 0:
            rows.append(('Item', pool[_rich_random.randrange(len(pool))], extra_cnt))
    return rows


def _visual_slot_limit(kind):
    """Maximum 3D HP_Spawn_* reward nodes safe to display inside container model."""
    if kind == 5:
        return 4
    if kind in (1, 2, 3, 34):
        return 3
    # Event / Christmas / Black Friday / Halloween / Try-Your-Luck models only
    # guarantee a single center spawn node (HP_Spawn_1); extra visual items throw
    # 'no node HP_Spawn_2 for Loot container <id>' on the client barge.
    return 1


def _encode_rewards(kind, rows):
    limit = _visual_slot_limit(kind)
    # Prefer non-zero items for the visual display slots while still granting all rows.
    nonzero = [r for r in rows if r[2] > 0]
    trimmed = list((nonzero or rows)[:limit])
    while trimmed:
        rewards = [(tag, {'idx' if tag == 'Item' else 'type': key, 'count': count})
                   for tag, key, count in trimmed]
        data = cPickle.dumps((kind, rewards), 2)
        if len(data) < 254:
            return trimmed, data
        trimmed.pop()
    fallback = [('ResAdd', 0, 0)]
    rewards = [('ResAdd', {'type': 0, 'count': 0})]
    return fallback, cPickle.dumps((kind, rewards), 2)


def _mega_handle(state, gateway, command, args):
    if (gateway, command) != (1, 25):
        return None
    queue = _queue(state)
    if (not queue or len(args) != 1 or type(args[0]) not in (int, long)
            or args[0] != queue[-1] or args[0] not in REWARDS):
        return None
    kind = queue[-1]
    cfg = _load_container_config(kind)
    if cfg.get('useStock'):
        return None
    grant_rows = _mega_payload(kind, cfg)
    _, data = _encode_rewards(kind, grant_rows)
    calls = [_call('onGetLootboxRewards', chr(len(data)) + data)]
    for tag, key, count in grant_rows:
        if count <= 0:
            continue
        if tag == 'Item':
            storage = state['storage']
            storage[key] = storage.get(key, 0) + count
        else:
            state['wallet'][{0: 'credits', 16: 'freeXP'}[key]] += count
    wallet = state['wallet']
    coal = _roll_range(cfg.get('coalMin', 20000), cfg.get('coalMax', 80000))
    steel = _roll_range(cfg.get('steelMin', 5000), cfg.get('steelMax', 20000))
    free_xp = _roll_range(cfg.get('freeXPMin', 2000), cfg.get('freeXPMax', 8000))
    gold = _roll_range(cfg.get('goldMin', 200), cfg.get('goldMax', 800))
    if coal > 0:
        wallet['coal'] = wallet.get('coal', 0) + coal
    if steel > 0:
        wallet['steel'] = wallet.get('steel', 0) + steel
    if free_xp > 0:
        wallet['freeXP'] = wallet.get('freeXP', 0) + free_xp
    if gold > 0:
        wallet['gold'] = wallet.get('gold', 0) + gold
    mod_cnt = _roll_range(cfg.get('modCountMin', 1), cfg.get('modCountMax', 3))
    if _MEGA_MODS and mod_cnt > 0:
        mod = _MEGA_MODS[_rich_random.randrange(len(_MEGA_MODS))]
        storage = state['storage']
        storage[mod] = storage.get(mod, 0) + mod_cnt
    sid, ship_miss, super_miss = _mega_roll(state, cfg)
    if sid is not None:
        _mega_dock(state, sid, 'super' if sid in _MEGA_SUPER else 'premium')
    _store(state, queue[:-1])
    return calls


_mega_previous = handle if 'handle' in globals() else None
if _mega_previous is not None:
    def handle(state, gateway, command, args):
        calls = _mega_handle(state, gateway, command, args)
        if calls is not None:
            return calls
        return _mega_previous(state, gateway, command, args)
# --- end configurable containers ---
