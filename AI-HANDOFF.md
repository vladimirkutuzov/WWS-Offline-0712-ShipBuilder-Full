# WWS-Offline-0712 ShipBuilder Full Edition — AI Developer Handoff Guide

This document describes the architecture, invariants, and server/client dependencies for **WWS-Offline-0712 ShipBuilder (Full Edition)** targeting **WWS-Offline-0712** (World of Warships `0.7.12` build `1219756`).

---

## 1. Runtime Environment & Constraints

- **Python runtime:** Bundled **Python 2.7.18** at `<WWS_ROOT>\tools\python2-2.7.18\tools\python.exe`.
  - Strict Python 2.7 compatibility is mandatory across all `.py` files (no Python 3 syntax).
  - Windows `cp65001` console encoding crashes Python 2.7 `print()` unless `PYTHONIOENCODING=utf-8` is set and `cp65001` is aliased to `utf-8` via `codecs.register`.
- **Target client:** 32-bit `WorldOfWarships.exe` (`0.7.12.1219756`).
- **Sideload caveat:** If the target `WWS-Offline-0712` installation has a `sideload\modules\` layer, `sideload\loader.py` loads `sideload\modules\*.py` ahead of `server\*.py` (except `port_boxes` if `_SERVER_FIRST` includes it). Any modified `server\arena_*.py` must also be synced into `sideload\modules\` if present there.

---

## 2. File Map

| Path (relative to `<WWS_ROOT>`) | Role |
|---|---|
| `ShipBuilder.cmd` | Launcher for bundled Python 2.7 `-B tools\ship_builder\app.py`. |
| `tools/ship_builder/app.py` | Threaded `BaseHTTPServer` on `127.0.0.1:20718` (`/api/status`, `/api/catalog`, `/api/ships`, `/api/install`, `/api/delete`, `/api/request-redump`, `/api/containers`, `/api/containers/rates`, `/api/containers/add`, `/api/containers/remove`). |
| `tools/ship_builder/extract_stock_catalog.py` | Reads `GameParams.data` directly to build `server/data/stock_weapon_catalog.json` (surface ships, CVs, shells with full physics & dispersion, torps, secondaries, aircraft, bombs, consumables). |
| `tools/ship_builder/catalog.py` | Merges stock catalog + `offline_ships.json` + `server/data/*` + `global.mo` into UI catalog, including 20 T11 Supership hulls and T11 donor turrets/torps/secondaries/shells. |
| `tools/ship_builder/builder.py` | Transactional installer/editor/uninstaller for Surface Ships & CVs, `A*R+k` dispersion normalization, ISA velocity safety clamp, `.mo` compiler (`zh_cn` + `zh_tw`), `port_arsenal.py` auto-hooker, `custom-combat-orders.json` writer, Container Queue/Drop-Rate manager, and subprocess battle dry-run verifier. |
| `tools/ship_builder/index.html` | Zero-dependency single-page Web UI (`surface`, `carrier`, `containers` tabs). |
| `server/client/bin/1219756/res_mods/0.7.12.0/PnFMods/ShipBuilderConsumables/Main.py` | Client PnFMod syncing `server/data/custom-consumables.json` into per-ship `GameParams.data[PCY*]` variants. |
| `server/client/bin/1219756/res_mods/0.7.12.0/PnFMods/ShipBuilderCVFix/Main.py` | Client PnFMod normalizing custom CV formation tuples from `server/data/custom-cv-formations.json`. |
| `server/port_boxes.py` | Patched container engine reading `server/data/custom-containers.json`, enforcing 1-slot visual guard (`_visual_slot_limit`) for Christmas/event crates (`HP_Spawn_2` crash prevention), and exposing `default_container_profile()` / `_queue()` / `_store()`. |
| `server/arena_superships.py` | Patched F-Key engine reading `server/data/custom-combat-orders.json` for custom Combat Instructions & Alternative Firing Mode without polluting `PACKAGE['superShips']`. |
| `server/arena_{duel,air,effects,fire,fleet,vision}.py` | Patched battle engine hooks applying all 37 Combat Instructions buffs and 15 Burst Fire modifiers live in battle. |

---

## 3. Critical Engine Invariants

1. **ISA 44.3 km `NaN` OOM Crash:** Always pass main HE, main AP, and secondary `(mass, diam, drag, speed)` through `builder.safe_max_bullet_speed(..., alt_cap=39000.0)` before writing `offline_ships.json` and `ship-extensions.json`.
2. **Dispersion Units (`taperDist`):** `offline_ships.json` stores `taperDist` in **meters**; `ship-extensions.json` (`arena_battle.json` format) stores `taperDist` in **BigWorld units** (`m / 30.0`). Horizontal formula `A * R(km) + k` maps to `minRadius = k / 30.0` and `idealRadius = (A * (idealDistance * 30 / 1000) + k) / 30.0`.
3. **`ship_extensions.py` Strict Validation:** Compute `ext['clientSha256'] = sha256(offline_ships.json)` **after** writing `offline_ships.json`. Ensure all `ShipUpgradeInfo` component names exist on the final `GameParams` ship record.
4. **CV `diveBomber` Legacy Spec Keys:** Older registry specs saved `scaleAuto`/`scaleManual`/`scaleDef`/`fallTime` instead of `salvoAuto`/`salvoManual`/`salvoDefense`/`bombFallTime`; both `index.html` (`editCustomShip`) and `builder.py` (`install_custom_carrier`) handle both sets of keys safely.
5. **Container Barge `HP_Spawn_2` Crash:** Event/Christmas container 3D models only have `HP_Spawn_1`. Keep `_visual_slot_limit(kind) == 1` for non-daily/non-supercontainer crates and `< 254` byte `cPickle` callback frames.
6. **SQLite Safety:** Always guard against running `WorldOfWarships.exe` / `wws-local-server.exe`, back up `server/saves/qa-0712.sqlite3`, and verify `PRAGMA integrity_check` before/after container queue edits.
