# coding: utf-8
"""Per-battle XI & custom F-key actions for a local player. No changes to global ship definitions."""
from __future__ import print_function
import json
import math
import os

from arena_codec import select
from arena_effects import PLAYER, BALLISTIC_METRES_PER_UNIT
from ship_extensions import PACKAGE

# Slots beyond the original consumable enum, used only by the offline ShipInput.
SPECIAL, ALTERNATE = 126, 125
NAMES = {
    'main_gun_accuracy': u'主炮精度',
    'main_gun_dist_accuracy': u'主炮射程与精度',
    'atba_firepower': u'副炮火力',
    'survivability': u'损管与防空',
    'he_penetration_boost': u'高爆弹强化',
    'consumables_reload_boost': u'航速与消耗品整备',
}

# Stock XI indices known to OfflineXI/Main.swf XIProfiles for HUD rendering.
_KNOWN_PANEL_SHIPS = frozenset((
    'PASB111', 'PASC011', 'PASC111', 'PASD111', 'PBSC111', 'PFSC111',
    'PGSB111', 'PISB011', 'PJSB111', 'PJSC021', 'PJSD111', 'PRSB111',
    'PRSD111', 'PWSD111',
))
_PANEL_BY_MODE = {
    'main_gun_accuracy': 'PJSB111',
    'main_gun_dist_accuracy': 'PRSB111',
    'atba_firepower': 'PGSB111',
    'survivability': 'PASB111',
    'he_penetration_boost': 'PASC011',
    'consumables_reload_boost': 'PISB011',
    'burst': 'PASC111',
}

_CUSTOM_CACHE = {'path': None, 'mtime': None, 'ships': {}}


def _custom_orders_path():
    here = os.path.dirname(os.path.abspath(
        __file__.decode('mbcs' if os.name == 'nt' else 'utf-8')
        if isinstance(__file__, bytes) else __file__))
    cand1 = os.path.join(here, 'data', 'custom-combat-orders.json')
    if os.path.isfile(cand1):
        return cand1
    cand2 = os.path.join(os.path.dirname(os.path.dirname(here)), 'server', 'data', 'custom-combat-orders.json')
    if os.path.isfile(cand2):
        return cand2
    return cand1


def _load_custom_profiles():
    path = _custom_orders_path()
    if not os.path.isfile(path):
        return {}
    try:
        mtime = os.path.getmtime(path)
        if _CUSTOM_CACHE['path'] == path and _CUSTOM_CACHE['mtime'] == mtime:
            return _CUSTOM_CACHE['ships']
        with open(path, 'rb') as f:
            data = json.load(f)
        ships = data.get('ships', {}) if isinstance(data, dict) else {}
        _CUSTOM_CACHE['path'] = path
        _CUSTOM_CACHE['mtime'] = mtime
        _CUSTOM_CACHE['ships'] = ships
        return ships
    except Exception:
        return _CUSTOM_CACHE.get('ships') or {}


def _get_profile(sid):
    s = str(sid)
    custom = _load_custom_profiles().get(s)
    if custom:
        return custom
    return PACKAGE.get('superShips', {}).get(s, {})


def needs_armor_rules(sid):
    """The arcade scoring path ignores the following XI ability attributes."""
    profile = _get_profile(sid)
    action = profile.get('burst') or profile.get('instructions') or {}
    return any(k in action.get('modifiers', {}) for k in
               ('GMPenetrationCoeffHE', 'GSPenetrationCoeffHE', 'artilleryKruppMultiplier'))


class SupershipActions(object):
    def __init__(self, duel, sid):
        self.d = duel
        profile = _get_profile(sid)
        raw_index = PACKAGE.get('port', {}).get(str(sid), {}).get('index', '')
        fmode = profile.get('fKeyMode')
        if fmode == 'burst':
            self.burst = profile.get('burst')
            self.instructions = None
        elif fmode == 'instructions':
            self.burst = None
            self.instructions = profile.get('instructions')
        else:
            self.burst = profile.get('burst')
            self.instructions = profile.get('instructions')
        self.alternate = bool(profile and (duel.tubes or {}).get('ammoPower'))
        self.keys = ('F' if self.burst or self.instructions else '') + ('G' if self.alternate else '')
        if raw_index in _KNOWN_PANEL_SHIPS:
            self.panel_ship = raw_index
        elif profile.get('panelShip') in _KNOWN_PANEL_SHIPS:
            self.panel_ship = profile['panelShip']
        elif self.instructions:
            rmode = self.instructions.get('rageModeName', 'main_gun_accuracy')
            self.panel_ship = _PANEL_BY_MODE.get(rmode, 'PJSB111')
        elif self.burst:
            self.panel_ship = _PANEL_BY_MODE['burst']
        else:
            self.panel_ship = raw_index

        # Some clients deliver both the mapped and raw key to ShipInput in
        # one update. Do not toggle twice or restart the same reload twice.
        self.previous = None
        self.cycle = 0.
        self.last_input = {}
        self.burst_selected = False
        self.pending = []
        self.tube_index = 0
        self.progress = 0.
        self.ends = 0.
        self.decay_at = None
        self.last_tick_clock = 0.
        self.heal_partial = 0.
        self._had_reload_mod = False
        self._had_vis_mod = False

        # Trigger tracking counters
        self.main = self.secondary = self.potential = 0
        self.torpedo = self.bomb = self.fire_flood = 0
        self.dmg_dealt_steps = self.dmg_recv_steps = 0
        self.kills = self.planes_down = 0
        self.potential_step = 2000.
        self.dmg_dealt_step = 2000.
        self.dmg_recv_step = 2000.
        self.gains = {}
        self.name = ''

        if self.instructions:
            rmode = self.instructions.get('rageModeName', 'main_gun_accuracy')
            custom_name = self.instructions.get('customName') or profile.get('customName')
            self.name = custom_name or NAMES.get(rmode, u'作战指令')
            init_p = float(self.instructions.get('initialProgress', 0.) or 0.)
            if init_p > 0.:
                self.progress = min(100., max(0., init_p))
            # 1. Stock GameLogicTrigger* format
            for key, row in self.instructions.items():
                if not key.startswith('GameLogicTrigger'):
                    continue
                action = next((v for k, v in row.items() if k.startswith('Action')), None)
                source = next((v for k, v in row.items() if k.startswith('Activator')), None)
                if not action or not source:
                    continue
                self.gains[action['progressName']] = float(action['progress'])
                if source['type'] == 'PotentialDamageActivator':
                    self.potential_step = max(1., float(source['potentialDamageShift']))
                    duel.effects.track_potential = True
            # 2. Extended custom triggers format
            triggers = self.instructions.get('triggers')
            if isinstance(triggers, dict):
                for tk in ('main_gun_hit', 'atba_hit', 'torpedo_hit', 'bomb_hit',
                           'fire_or_flood', 'kill', 'plane_shot_down', 'passive_per_sec'):
                    val = float(triggers.get(tk, 0.) or 0.)
                    if val > 0.:
                        self.gains[tk] = val
                pot = triggers.get('potential_damage')
                if isinstance(pot, dict) and float(pot.get('progress', 0.) or 0.) > 0.:
                    self.gains['default'] = float(pot['progress'])
                    self.potential_step = max(1., float(pot.get('step', 2000.) or 2000.))
                    duel.effects.track_potential = True
                dd = triggers.get('damage_dealt')
                if isinstance(dd, dict) and float(dd.get('progress', 0.) or 0.) > 0.:
                    self.gains['damage_dealt'] = float(dd['progress'])
                    self.dmg_dealt_step = max(1., float(dd.get('step', 2000.) or 2000.))
                dr = triggers.get('damage_received')
                if isinstance(dr, dict) and float(dr.get('progress', 0.) or 0.) > 0.:
                    self.gains['damage_received'] = float(dr['progress'])
                    self.dmg_recv_step = max(1., float(dr.get('step', 2000.) or 2000.))

    def _hud(self):
        """One small local snapshot. Durations are in simulation seconds."""
        d = self.d
        mode = (self.instructions or {}).get('rageModeName', 'burst' if self.burst else 'torpedo')
        if mode not in NAMES and mode not in ('burst', 'torpedo'):
            mode = 'main_gun_accuracy'
        next_decay = -1 if self.decay_at is None else int(math.ceil(max(0., self.decay_at - d.clock)))
        gun = max(0., min(d.gun_ready or [0.]) - d.clock) if self.burst else 0.
        tube = max(0., min(d.tube_ready or [0.]) - d.clock) if self.alternate else 0.
        # Reconcile the local countdown on each second boundary, not per frame.
        # Repeating an unchanged snapshot is unnecessary, including in a fleet.
        return '|'.join(str(v) for v in (
            self.keys, mode, round(self.progress, 3), int(math.ceil(max(0., self.ends - d.clock))),
            (self.instructions or {}).get('boostDuration', 0), next_decay,
            (self.instructions or {}).get('decrementCount', 0), int(self.burst_selected),
            (self.burst or {}).get('shotsCount', 0), len(self.pending),
            int(math.ceil(gun)), round(self.cycle, 2), self.tube_index,
            round(d.tubes['ammo'][self.tube_index][2] * .03, 1) if self.alternate else 0,
            int(math.ceil(tube)),
            round(d.torp_reload * d.player_reload() * getattr(d, 'torpedo_reload_coef', 1.) * self.torpedo_reload_coef(), 2),
            self.panel_ship))

    def status(self, text=u''):
        current = self._hud()
        if not text and current == self.previous:
            return []
        self.previous = current
        if self.d.trace_battle and text:
            print('XI status', round(self.d.clock, 2), self.keys, text.encode('utf8'))
        return [select(), self.d.w.method('Avatar', 'onChatMessage', [0, 'offline_xi', text, current])]

    def tick(self):
        if not self.keys:
            return []
        out = self._advance()
        if self.d.hp and not self.d.outcome:
            out += self.status()
        return out

    def initial(self):
        parts = []
        if self.burst:
            parts.append(u'F 切换连发（%d 轮 · 间隔 %g 秒 · 装填 %g 秒）' % (
                self.burst['shotsCount'], self.burst['burstReloadTime'], self.burst['fullReloadTime']))
        if self.instructions:
            if self.progress >= 100.:
                parts.append(u'%s · 已就绪，按 F 激活' % self.name)
            else:
                parts.append(u'%s · 指令蓄满后按 F 激活' % self.name)
        if self.alternate:
            parts.append(u'G 切换鱼雷类型')
        return self.status(u'　'.join(parts)) if parts else []

    def modifiers(self):
        if self.instructions and self.ends > self.d.clock:
            return self.instructions.get('modifiers', {})
        return {}

    def secondary_modifiers(self):
        if self.burst_selected and self.burst:
            return {k: v for k, v in self.burst.get('modifiers', {}).iteritems() if k.startswith('GS')}
        return self.modifiers()

    def artillery_reload_coef(self):
        return max(0.05, float(self.modifiers().get('GMShotDelay', 1.)))

    def torpedo_reload_coef(self):
        return max(0.05, float(self.modifiers().get('GTShotDelay', 1.)))

    def _activate(self):
        d = self.d
        self.progress, self.decay_at = 0., None
        self.ends = d.clock + float(self.instructions.get('boostDuration', 30.))
        self.last_tick_clock = d.clock
        self.heal_partial = 0.
        out = self._apply(on_activate=True)
        return out + self.status(u'%s已生效 · %g 秒' % (self.name, self.instructions.get('boostDuration', 30.)))

    def change(self, command):
        d = self.d
        if not d.hp or d.outcome:
            return []
        if command not in (SPECIAL, ALTERNATE) or d.clock - self.last_input.get(command, -1.) < .15:
            return []
        self.last_input[command] = d.clock
        if command == ALTERNATE:
            if not self.alternate:
                return []
            self.tube_index = 1 - self.tube_index
            # Stock setTubeAmmo starts the reload on that tube in this client.
            out = [select(PLAYER)]
            tr = d.torp_reload * d.player_reload() * getattr(d, 'torpedo_reload_coef', 1.) * self.torpedo_reload_coef()
            for index in xrange(len(d.tube_ready)):
                d.tube_ready[index] = d.clock + tr
                out.append(d.w.method('Vehicle', 'setAmmoTorpedoTube', [index, self.tube_index]))
            ammo = d.tubes['ammo'][self.tube_index]
            return out + self.status(u'鱼雷类型 %d · %.1f 公里 · 重新装填' % (
                self.tube_index + 1, ammo[2] * .03))
        if command != SPECIAL:
            return []
        if self.burst:
            if self.pending:
                return self.status(u'连发进行中')
            self.burst_selected = not self.burst_selected
            if not self.burst_selected:
                return self.status(u'已切换为普通射击')
            return self.status(u'已开启连发 · %d 轮 · 装填 %g 秒' % (
                self.burst['shotsCount'], self.burst['fullReloadTime']))
        if not self.instructions:
            return []
        if self.ends > d.clock:
            return self.status(u'%s · 剩余 %d 秒' % (self.name, math.ceil(self.ends - d.clock)))
        if self.progress < 100.:
            return self.status(u'%s · 战斗指令 %d%%' % (self.name, self.progress))
        return self._activate()

    def _apply(self, on_activate=False):
        d = self.d
        mods = self.modifiers()
        out = []

        # Mobility
        d.player.instruction_speed = max(0.1, float(mods.get('speedCoef', 1.)))
        d.player.instruction_rudder = 1. / max(0.1, float(mods.get('rudderTimeCoef', 1.)))
        d.player.instruction_accel = max(0.1, float(mods.get('engineAccelCoef', 1.)))

        # AA & Aircraft
        aa_mod = mods.get('AAAuraDamage', 1.)
        if isinstance(aa_mod, dict):
            d.air.instruction_aa = float(aa_mod.get('Battleship', 1.))
        else:
            d.air.instruction_aa = max(0.1, float(aa_mod))
        d.air.instruction_air_speed = max(0.1, float(mods.get('aircraftSpeedCoef', 1.)))
        d.air.instruction_air_prep = max(0.05, float(mods.get('aircraftPrepCoef', 1.)))
        d.air.instruction_air_damage = max(0.1, float(mods.get('aircraftDamageCoef', 1.)))

        # Main & Torpedo Reload live sync
        gm_delay = float(mods.get('GMShotDelay', 1.))
        gt_delay = float(mods.get('GTShotDelay', 1.))
        has_reload = (abs(gm_delay - 1.) > 1e-4 or abs(gt_delay - 1.) > 1e-4)
        if has_reload or self._had_reload_mod:
            if on_activate:
                if gm_delay < 1. and d.gun_ready:
                    d.gun_ready = [d.clock + (t - d.clock) * gm_delay if t > d.clock else t for t in d.gun_ready]
                if gt_delay < 1. and d.tube_ready:
                    d.tube_ready = [d.clock + (t - d.clock) * gt_delay if t > d.clock else t for t in d.tube_ready]
            if hasattr(d, 'reload_modifiers'):
                bonus = d.player.reload_factor * getattr(d, 'reload_scale', 1.)
                out += [select(PLAYER)] + d.reload_modifiers(bonus) + [select()]
            self._had_reload_mod = has_reload

        # Concealment live sync
        vis_coef = float(mods.get('visibilityCoef', 1.))
        has_vis = abs(vis_coef - 1.) > 1e-4
        if has_vis or self._had_vis_mod:
            if hasattr(d, 'vision'):
                out += d.vision(True)
            self._had_vis_mod = has_vis

        # One-shot effects on activation
        if on_activate:
            cd_reduce = float(mods.get('instantConsumableCooldownSec', 0.) or 0.)
            if cd_reduce > 0. and hasattr(d, 'consumables'):
                for kind, ready_at in d.consumables.ready.items():
                    if ready_at > d.clock:
                        floor_t = max(d.clock, d.consumables.ends.get(kind, d.clock))
                        d.consumables.ready[kind] = max(floor_t, ready_at - cd_reduce)
            if mods.get('instantRepairAll'):
                if hasattr(d, 'fleet') and PLAYER in d.fleet.ships and d.fleet.ships[PLAYER].fire:
                    out += d.fleet.ships[PLAYER].fire.clear(d.clock + 1.)
                elif hasattr(d, 'consumables'):
                    out += d.consumables._player([d.consumables._extinguish()])
                    out += d.player.modules.repair(d.w, d.clock, True)

        return out

    def range(self, normal, burst=False):
        if burst and self.burst:
            mods = self.burst.get('modifiers', {})
            val = normal * float(mods.get('GMMaxDist', 1.))
            cap = mods.get('GMMaxDistAbsoluteCap')
            return min(val, float(cap) / BALLISTIC_METRES_PER_UNIT) if cap else val
        return normal * float(self.modifiers().get('GMMaxDist', 1.))

    def begin(self, mounts, aim):
        """Freeze each burst's selected ammunition, with a cooldown per mount."""
        d = self.d
        interval = float(self.burst['burstReloadTime'])
        count = int(self.burst['shotsCount'])
        reload_time = float(self.burst['fullReloadTime']) * d.guns.get('reloadFactor', 1.)
        end = d.consumables.gun_deadline(
            reload_time * d.player_reload() * getattr(d, 'artillery_reload_coef', 1.)
        ) + (count - 1) * interval
        self.cycle = end - d.clock
        for i in mounts:
            d.gun_ready[i] = end
        for step in xrange(1, count):
            self.pending.append((d.clock + step * interval, mounts, aim, d.ammo, step == count - 1))
        return self._repeat(mounts, aim, d.ammo, False) + self.status()

    def _repeat(self, mounts, aim, ammo, last):
        d = self.d
        reload_time = (float(self.burst['fullReloadTime']) * d.guns.get('reloadFactor', 1.)
                       if last else float(self.burst['burstReloadTime']))
        guns = d.guns
        if 'alternate' in self.burst:
            guns = dict(guns, ammo=self.burst['alternate'])
        return d.fire_group(mounts, aim, guns, ammo, self.burst.get('modifiers', {}), reload_time)

    def _player_kills(self):
        d = self.d
        if hasattr(d, 'fleet') and hasattr(d.fleet, 'kills'):
            return int(d.fleet.kills.get(PLAYER, 0))
        return 1 if getattr(d, 'enemy_hp', 1) <= 0 else 0

    def _advance(self):
        d = self.d
        if d.outcome or not d.hp:
            self.pending = []
            return []
        if self.burst:
            out = []
            while self.pending and self.pending[0][0] <= d.clock + 1.e-7:
                _, mounts, aim, ammo, last = self.pending.pop(0)
                out += self._repeat(mounts, aim, ammo, last)
            return out
        if not self.instructions:
            return []

        dt = max(0., d.clock - self.last_tick_clock)
        self.last_tick_clock = d.clock

        # Read all tracked live battle counters
        main = d.stats.get('mainHits', 0)
        secondary = d.stats.get('secondaryHits', 0)
        torpedo = d.stats.get('torpedoHits', 0)
        bomb = d.stats.get('bombHits', 0)
        fire_flood = d.stats.get('fires', 0) + d.stats.get('floods', 0)
        potential = int(d.effects.potential / self.potential_step) if 'default' in self.gains else 0
        dmg_dealt = int(getattr(d, 'damage', 0) / self.dmg_dealt_step) if 'damage_dealt' in self.gains else 0
        dmg_recv = int(d.stats.get('received', 0) / self.dmg_recv_step) if 'damage_received' in self.gains else 0
        kills = self._player_kills() if 'kill' in self.gains else 0
        planes_down = d.stats.get('planesDown', 0)

        gain = (
            (main - self.main) * self.gains.get('main_gun_hit', 0.) +
            (secondary - self.secondary) * self.gains.get('atba_hit', 0.) +
            (torpedo - self.torpedo) * self.gains.get('torpedo_hit', 0.) +
            (bomb - self.bomb) * self.gains.get('bomb_hit', 0.) +
            (fire_flood - self.fire_flood) * self.gains.get('fire_or_flood', 0.) +
            (potential - self.potential) * self.gains.get('default', 0.) +
            (dmg_dealt - self.dmg_dealt_steps) * self.gains.get('damage_dealt', 0.) +
            (dmg_recv - self.dmg_recv_steps) * self.gains.get('damage_received', 0.) +
            (kills - self.kills) * self.gains.get('kill', 0.) +
            (planes_down - self.planes_down) * self.gains.get('plane_shot_down', 0.)
        )
        self.main, self.secondary, self.potential = main, secondary, potential
        self.torpedo, self.bomb, self.fire_flood = torpedo, bomb, fire_flood
        self.dmg_dealt_steps, self.dmg_recv_steps = dmg_dealt, dmg_recv
        self.kills, self.planes_down = kills, planes_down

        # Active state
        if self.ends:
            out = []
            regen_rate = float(self.modifiers().get('regenHPPerSec', 0.) or 0.)
            if regen_rate > 0. and dt > 0. and d.hp > 0 and d.hp < d.full:
                self.heal_partial += d.full * regen_rate * dt
                amount = min(int(self.heal_partial + 1e-7), d.full - d.hp)
                if amount > 0:
                    self.heal_partial -= amount
                    d.hp += amount
                    if hasattr(d, 'fleet') and PLAYER in d.fleet.ships:
                        d.fleet.ships[PLAYER].hp = d.hp
                    out += [select(PLAYER), d.w.property('Vehicle', 'health', float(d.hp)), select()]
            if d.clock < self.ends:
                return out
            self.ends = 0.
            out += self._apply(on_activate=False)
            return out + self.status(u'%s结束 · 战斗指令重新蓄力' % self.name)

        # Passive charge per second (when not active)
        passive_rate = self.gains.get('passive_per_sec', 0.)
        if passive_rate > 0. and dt > 0.:
            gain += passive_rate * dt

        old = self.progress
        dec_delay = float(self.instructions.get('decrementDelay', 0.) or 0.)
        dec_count = float(self.instructions.get('decrementCount', 0.) or 0.)
        dec_period = max(0.1, float(self.instructions.get('decrementPeriod', 1.) or 1.))
        if gain > 0.:
            self.progress = min(100., round(old + gain, 6))
            if dec_delay > 0. and dec_count > 0.:
                self.decay_at = d.clock + dec_delay
            else:
                self.decay_at = None
        elif self.decay_at is not None and dec_count > 0. and d.clock >= self.decay_at:
            ticks = 1 + int((d.clock - self.decay_at) / dec_period)
            self.progress = max(0., old - ticks * dec_count)
            self.decay_at = self.decay_at + ticks * dec_period if self.progress else None

        if self.progress >= 100. and self.instructions.get('isAutoUsage'):
            return self._activate()
        if old < 100. <= self.progress:
            return self.status(u'%s就绪 · 按 F 激活' % self.name)
        if old == 100. and self.progress < old:
            return self.status(u'战斗指令开始衰减 · %d%%' % self.progress)
        return []
