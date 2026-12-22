# WWS-Offline-0712 ShipBuilder (Full Edition)

Base on wws-offline-0712 (https://github.com/TenSir227/wws-offline-0712) by @TenSir227

Standalone local Web UI tool for creating, editing, and installing custom ships (including **T11 Superships**, **F-Key Combat Instructions / Alternative Firing Mode**, **Shell Physics & Dispersion Formulas**, **Aircraft Carriers**, and **Container Queue / Drop-Rate Manager**) in **WWS-Offline-0712** (World of Warships 0.7.12.1219756).

> **Note:** Looking for the older zero-overwrite edition (without F-key / Container server scripts)? See [WWS-Offline-0712-ShipBuilder](https://github.com/vladimirkutuzov/WWS-Offline-0712-ShipBuilder).
> This **Full Edition** includes 8 patched `server/*.py` files required for custom **F-Key Combat Instructions / Burst Fire** and **Containers & Drop Rates**. Back up your `server/` folder before overwriting.

- **Simplified Chinese Guide:** [README-ShipBuilder-ZH.md](README-ShipBuilder-ZH.md)
- **AI Developer Handoff:** [AI-HANDOFF.md](AI-HANDOFF.md)

目前已知问题/说明: 部分极端数值仍可能造成载入卡死或crash；消耗品数值/装填时间显示在部分情况下可能与局内不完全一致。本完整版现已包含 **T11 超级战舰船体与武器模板**、**F 键作战指令（37 项实时增益）与替代射击/连发模式（15 项连发增益）**、**全炮弹物理参数（跳弹角/转正/引信/风阻/弹重）**、**主副炮散布公式（`A × R(km) + k`）**、**航母（CV）构建器**、**活动消耗品** 与 **52 种补给箱队列/爆率配置器**，并同步写入 `zh_cn` / `zh_tw` 本地化。
有能力的人可以直接拿去改，也可以公开分享

---

================================================================
  WWS-Offline-0712 ShipBuilder — Full Edition
================================================================

INSTALLATION
------------
1. Close WorldOfWarships.exe and wws-local-server.exe if running.
2. Back up your existing WWS-Offline-0712\server\ folder first.
3. Extract / drag the contents of this repository directly into your
   WWS-Offline-0712 folder (the same folder as Start-0712.cmd), choosing
   to overwrite the 8 server/*.py files listed below.
   - No client res/ or res_packages/ files are overwritten.
   - If your client uses a sideload\modules\ folder, also copy the 7
     server\arena_*.py files into sideload\modules\ (for whichever
     arena_*.py files already exist there) so sideload does not shadow them.
4. Double-click ShipBuilder.cmd to open the Web UI in your browser
   (http://127.0.0.1:20718/).

NEW IN FULL EDITION
-------------------
- F-Key Special Mechanism Configurator (Step 1 mutually exclusive choice):
  - Combat Instructions (作战指令): 11 trigger conditions (main/secondary/
    torp/bomb hits, fires/floods, potential/dealt/taken damage, kills,
    planes shot down, passive charge) + 37 live battle buffs (guns,
    secondaries, torps, speed/rudder/accel, concealment, HP regen,
    incoming/fire/flood DR, AA, consumables CD & instant DCP, aircraft).
  - Alternative Firing Mode / Burst Fire (替代射击/连发): configurable
    burst shots, inter-shot interval, full reload penalty, and 15 burst
    modifiers (spread, sigma, damage, pen, fire chance, velocity, etc.).
- T11 Supership Support:
  - 20 T11 Supership base hulls + T11 donor main turrets (20), torpedoes
    (10), secondaries (18), and HE/AP shells (19 HE + 20 AP).
- Full Shell Physics & Dispersion Formula Configurators:
  - Main HE/AP caliber (overmatch), mass, air drag; AP start/always
    ricochet angles, normalization, fuse time, and fuse threshold;
    Secondary HE pen, mass, and air drag.
  - Main & Secondary 10-parameter WoWS dispersion formula editor using
    the standard horizontal expression A * range(km) + k with two-way
    sync to engine parameters, presets, and live meter previews.
- Container Queue & Drop-Rate Manager (52 container types, #0-#51):
  - Add/remove containers to your save queue (with automatic SQLite
    backup + PRAGMA integrity_check) and configure per-container drop
    rates, ship pity counters (Gold & T11 Superships), and currency ranges.
  - Includes 1-slot visual guard in port_boxes.py for Christmas/event
    containers to prevent HP_Spawn_2 client barge crashes.

CORE FEATURES
-------------
- Choose any of the 358 stock surface ships, 20 T11 Superships, or 19
  stock Aircraft Carriers extracted directly from GameParams.data.
- Aircraft Carrier (CV) Builder mode:
  - Configure RTS Deck Layout (0-8 total squadrons across Fighter /
    Torpedo Bomber / Dive Bomber groups, including single-class decks),
    hangar capacity, servicing time multiplier, launch delay, and Manual Drop.
  - Customize Fighter, Torpedo Bomber + Air Torpedoes, Dive Bomber +
    HE/AP Bombs, CV secondaries (with dispersion formula), and AA multiplier.
  - Includes PnFMods/ShipBuilderCVFix to normalize Aircraft/FlightControl
    tuples on the client so custom CVs load into battle without crashes.
- Swap Main Battery turrets, Torpedo launchers, and Secondary gun
  mounts one by one from all stock + T11 donors.
- Automatic client ISA ballistic velocity safety guard (prevents the
  0.7.12 precalculate_pitches 44.3km NaN startup crash).
- Consumables Configurator: equip up to 5 distinct consumables (including
  Damage Control / 損管) from 11 standard + 15 Event consumables.
- Transactional installs with automatic backups (server/saves/ship-builder-backups)
  and full battle dry-run verification + atomic rollback on any error.
- Custom ships are automatically added to the in-game Armory (Coal) and
  Premium Shop (Gold), with both zh_cn and zh_tw localization synced.

INCLUDED FILES (FULL SOURCE CODE)
---------------------------------
- ShipBuilder.cmd
- README.md / README-ShipBuilder.txt / README-ShipBuilder-ZH.md
- AI-HANDOFF.md
- tools/ship_builder/__init__.py
- tools/ship_builder/app.py
- tools/ship_builder/catalog.py
- tools/ship_builder/extract_stock_catalog.py
- tools/ship_builder/builder.py
- tools/ship_builder/index.html
- server/client/bin/1219756/res_mods/0.7.12.0/PnFMods/ShipBuilderConsumables/Main.py
- server/client/bin/1219756/res_mods/0.7.12.0/PnFMods/ShipBuilderCVFix/Main.py
- Patched server scripts (overwrite original server/*.py):
  - server/port_boxes.py           (custom-containers.json & event crate crash guard)
  - server/arena_superships.py     (custom-combat-orders.json F-Key engine)
  - server/arena_duel.py           (F-Key Combat Instructions & Burst Fire hooks)
  - server/arena_air.py            (F-Key aircraft speed / prep / ordnance buffs)
  - server/arena_effects.py        (F-Key shell / dispersion / damage modifiers)
  - server/arena_fire.py           (F-Key fire / flood chance modifiers)
  - server/arena_fleet.py          (F-Key survivability / secondary / reload hooks)
  - server/arena_vision.py         (F-Key detectability modifier)
