# WWS-Offline-0712 ShipBuilder — AI Developer Handoff Guide

This document gives another AI coding assistant all architecture details, game-engine constraints, invariants, and verification commands needed to safely modify or extend **ShipBuilder** without breaking the **WWS-Offline-0712** (World of Warships `0.7.12` build `1219756`) client, local server, or player SQLite save.

---

## 1. Runtime Environment & Constraints

- **Python runtime:** Bundled **Python 2.7.18** at `<WWS_ROOT>\tools\python2-2.7.18\tools\python.exe`.
  - **Strict Python 2.7 compatibility is mandatory** across all `.py` files (use `xrange`, `unicode`, `basestring`, `BaseHTTPServer`, `SocketServer`, `cPickle`, `cStringIO`; do **not** use Python 3 syntax such as f-strings, type annotations, `pathlib`, or `http.server`).
  - Windows `cp65001` console encoding crashes Python 2.7 `print()` with `LookupError: unknown encoding: cp65001`. Keep `PYTHONIOENCODING=utf-8` in `ShipBuilder.cmd` and the `codecs.register` alias in `tools/ship_builder/app.py`.
- **Target game client:** 32-bit `WorldOfWarships.exe` (`0.7.12.1219756`), located at `<WWS_ROOT>\server\client\bin\1219756\`.
  - Client crash dumps/logs are written to `<WWS_ROOT>\server\client\bin\1219756\Reports\<timestamp>\` (`*.crash`, `*.dmp`, `python.log`).
- **Target local server:** Python 2.7 scripts in `<WWS_ROOT>\server\`.
  - **Important mod-pack detail:** Many `WWS-Offline-0712` packs include a sideload layer at `<WWS_ROOT>\sideload\modules\*.py` (loaded ahead of `server\*.py` by `sideload\loader.py`). When hooking server modules (like `port_arsenal.py`), check and patch **both** `server\` and `sideload\modules\` if present.

---

## 2. File Map & Responsibilities

| Path (relative to `<WWS_ROOT>`) | Role |
|---|---|
| `ShipBuilder.cmd` | Launcher: sets `PYTHONIOENCODING=utf-8`, invokes bundled Python 2.7 with `-B` on `tools\ship_builder\app.py`. |
| `tools/ship_builder/app.py` | Threaded `BaseHTTPServer` on `127.0.0.1:20718`. Endpoints: `GET /`, `GET /api/status`, `GET /api/catalog`, `GET /api/ships`, `POST /api/install`, `POST /api/delete`, `POST /api/request-redump`. |
| `tools/ship_builder/extract_stock_catalog.py` | Directly reads client `idx/system_data.idx` + `res_packages/system_data_0001.pkg` → `GameParams.data` (raw deflate `-15`, reversed bytes `[::-1]`, zlib decompress, `cPickle`) to build `server/data/stock_weapon_catalog.json` (schema v2: 358 stock surface ships, 203 with ATBA secondaries, 637 shells, 197 torpedoes, stock `ShipAbilities`). |
| `tools/ship_builder/catalog.py` | Merges `stock_weapon_catalog.json` with `server/data/{ships,arena_battle,arena,arena_main_slots,arena_visual_slots,arena_sections,arena_skills}.json`, `offline_ships.json`, and `global.mo` into the structured UI catalog (`baseShips`, `donorMainTurrets`, `donorTorpedoes`, `donorSecondaries`, `donorShellsHE`, `donorShellsAP`, `consumableCatalog`). |
| `tools/ship_builder/builder.py` | Transactional installer, editor, uninstaller, ISA velocity safety clamp, `.mo` binary compiler, `gui_0001.pkg` PNG icon extractor, `port_arsenal.py` auto-hooker, atomic backup/rollback manager, and subprocess battle dry-run verifier. |
| `tools/ship_builder/index.html` | Zero-dependency single-page Web UI (vanilla HTML/CSS/JS). |
| `server/client/bin/1219756/res_mods/0.7.12.0/PnFMods/ShipBuilderConsumables/Main.py` | Portable client PnFMod (zero hardcoded paths). Reads `server/data/custom-consumables.json` at client init and clones per-ship consumable variants (`SB_<INDEX>_S<slot>`) onto `GameParams.data[PCY*]` so edited consumable parameters take effect on client tooltips and battle HUD without affecting stock ships. |

### Data files written/managed by `builder.py` (all backed up before every write)
- `server/client/bin/1219756/res_mods/0.7.12.0/content/offline_ships.json` — Client supplemental `GameParams` records (`$template`, `$derive`, `$set`, `$drop`, `$remove`).
- `server/client/bin/1219756/res_mods/0.7.12.0/texts/zh_cn/LC_MESSAGES/global.mo` — Localized names/descriptions (GNU gettext `.mo` little-endian binary).
- `server/client/bin/1219756/res_mods/0.7.12.0/gui/{ship_bars,ship_icons,ship_own_icons,ship_dead_icons,ship_previews,ship_previews_ds,lobby/moduletree}/...` — Extracted base ship icons + `config.xml` + `moduletree/<INDEX>.xml`.
- `server/data/ship-extensions.json` — Server supplemental ship package validated strictly by `server/ship_extensions.py`.
- `server/data/arena_main_slots.json`, `arena_sections.json`, `arena_skills.json`, `arena_visual_slots.json` — Per-hull battle slot/hitbox/skill mappings.
- `server/data/custom-armory-offers.json` — Dynamic Armory (Coal) offers loaded by the `port_arsenal.py` hook.
- `server/data/custom-consumables.json` — Per-ship edited consumable parameters consumed by `PnFMods/ShipBuilderConsumables/Main.py` (and `ConsumableCDFix/Main.py` if present).
- `server/data/custom-ships-registry.json` — ShipBuilder's own metadata + saved `spec` JSON for editing/uninstalling custom ships.
- Backups live in `server/saves/ship-builder-backups/<YYYYMMDD-HHMMSS>-<tag>/`.

---

## 3. Critical Engine Invariants & Known Pitfalls (DO NOT VIOLATE)

### 3.1 Client Startup OOM Crash (`precalculate_pitches` ISA 44.3 km `NaN` wall)
- At startup, `WorldOfWarships.exe` runs `precalculate_pitches` for every artillery projectile in `GameParams` using ISA atmosphere density:
  $$T(y) = 288.15 - 0.0065\,y, \qquad \rho(y) = \rho_0\left(\frac{T(y)}{288.15}\right)^{4.255876}$$
- **The 0.7.12 binary does NOT clamp $T(y) > 0$.** If a shell's 45° trajectory climbs above $y = 288.15 / 0.0065 = 44{,}330.77\text{ m}$ (for example, heavy BB shell with `bulletSpeed >= 1700 m/s` or 150 mm secondary with `bulletSpeed >= 3100 m/s`), `pow(negative, 4.255876)` returns `NaN`, causing an infinite `std::vector::push_back` loop until the 32-bit client hits ~1 GB allocation failure and crashes before Login.
- **Rule:** Always pass main HE, main AP, and secondary shell velocities through `builder.safe_max_bullet_speed(mass, diam, drag, alt_cap=39000.0)` before writing `offline_ships.json` and `ship-extensions.json`.

### 3.2 GameParams 7-Character Index ↔ 32-Bit ID Encoding
- Every GameParams record uses a 7-character index `P<Nation><Kind><Sub><NNN>` (e.g., `PJSB979`, `PFPA978`) mapped bijectively by `catalog.index_to_id(index)`:
  ```python
  (((0xfff - num) << 20) | ((0x1f - c3) << 15) | ((0x1f - c2) << 10) | ((0x1f - c1) << 5) | (0x1f - c0))
  ```
- Custom ships allocate `num` from `979` down to `810`; custom projectiles from `979` down to `700`. Always check collisions against `ships.json`, `items.json`, `arena_battle.json['shells']`, `ship-extensions.json`, and `offline_ships.json`.

### 3.3 Strict `server/ship_extensions.py` Validation Rules
The server will refuse to boot if `ship_extensions.validate()` fails:
1. `ship-extensions.json['clientSha256']` **must** equal `sha256(offline_ships.json)` — compute it **after** writing `offline_ships.json`!
2. `set(Ship records in offline_ships.json)` must equal `set(ext['port'])`, and every `sid` must exist in `ext['items']` with `kind == 'Ship'`.
3. `group == 'special'` ships require `level >= 8`, `costGold > 0`, and at least 1 valid `permoflages` ID present in `items.json`.
4. `ext['assets'][sid]` must list at least one `.model` and one `.primitives` file that physically exist under `res_mods/0.7.12.0/content/`.
5. Every hull module ID must appear in `ext['arena']['health']`, `ext['arena']['motion']`, and all `BATTLE_FIELDS` (`antiAir`, `armor`, `defenses`, `fires`, `floods`, `secondaries`, `ships`, `visibility`).

### 3.4 Hardpoint Swapping (`Main`, `Torpedo`, `Secondary`)
- In `GameParams.data`, secondary mounts under `A_ATBA` have `typeinfo.species == 'Secondary'` (not `'Auxiliary'`).
- When swapping any mount onto a base hull hardpoint (`HP_*GM_*`, `HP_*GT_*`, `HP_*GS_*`):
  - **Preserve** the base hull's `horizSector`, `deadZone`, and `position` (otherwise swapped turrets inherit the donor ship's firing arcs!).
  - **Clear `splashBoxes: []`** inside `HitLocationArtillery` / `HitLocationTorpedo` / `HitLocationATBA` (donor splash box node names may not exist on the target hull).
  - Canonicalize `donorKey` in `catalog.py` so every slot in `mainSlots`/`torpSlots`/`secSlots` references an exact key present in `donorMainTurrets`/`donorTorpedoes`/`donorSecondaries`.

### 3.5 Consumables Configurator Architecture (Max 5 Slots)
- Every stock surface ship has exactly 5 slots (`AbilitySlot0`–`AbilitySlot4`) in `ShipAbilities`, and `ships[sid]['abilities']` is always a 5-element list (`[[id], ..., []]`).
- `server/arena_consumables.py` keys active consumables by `consumableType` (`crashCrew`, `regenCrew`, `speedBoosters`, `smokeGenerator`, `sonar`, `rls`, `artilleryBoosters`, `airDefenseDisp`, `torpedoReloader`, `scout`, `fighter`). **Duplicate `consumableType` across slots is unsupported** — enforce distinct types in both UI and `builder.py`.
- **Why two-layer sync (`offline_ships.json` + `custom-consumables.json` + PnFMod)?**
  - Putting valid stock `(PCY*, stock_variant)` tuples in `offline_ships.json` guarantees zero startup crashes before PnFMods load and reuses all stock icons/names/inventory IDs cleanly.
  - At Login (before Port/Battle), `PnFMods/ShipBuilderConsumables/Main.py` clones `GameParams.data[PCY*].<baseVariant>` into a per-ship attribute `SB_<INDEX>_S<slot>`, applies the user's custom fields, and rewrites ONLY that custom ship's `AbilitySlot<i>.abils`. Stock ships remain untouched.
- **Catapult planes (`scout`, `fighter`):** `arena_consumables.fitted()` requires `CATALOG['catapults'][sid][hull_mid]` and a valid `plane` ID in `CATALOG['floatplanes']` (`4290182864` for Spotter, `4276977360` for Fighter). `builder.py` automatically populates `ext['battle']['catapults'][ship_sid]` when either is equipped.
- **Distances in `GameParams` & `arena_battle.json`:** BigWorld units = `km * 1000.0 / 30.0` (e.g., 10 km radar → `distShip = 333.33`, 15 units smoke radius = `450 m`).

### 3.6 Editing Already-Owned Custom Ships
- In `builder._verify_in_subprocess()`, always guard `port_ships.buy_special(st, sid)` with `if not dict(st.get('ships', ())).get(sid):` so editing a ship the player already bought in `qa-0712.sqlite3` does not raise `ValueError: Ship already owned`.
- **Never** modify `server/saves/qa-0712.sqlite3` during ShipBuilder installs/dry-runs (`port_store.load_profile()` is read into memory and `copy.deepcopy`'d only).

---

## 4. Verification Checklist After Any Code Change

Run all commands using the bundled Python 2.7 (`tools\python2-2.7.18\tools\python.exe`):

1. **Syntax check (Python 2.7):**
   ```powershell
   & 'tools\python2-2.7.18\tools\python.exe' -m py_compile tools\ship_builder\app.py tools\ship_builder\catalog.py tools\ship_builder\builder.py tools\ship_builder\extract_stock_catalog.py
   ```
2. **Catalog & ISA safety check:**
   ```powershell
   & 'tools\python2-2.7.18\tools\python.exe' -c "import sys, math; sys.path.insert(0, 'tools/ship_builder'); import catalog, builder; cat=catalog.load_catalog(); print(cat['mode'], len(cat['baseShips']), len(cat['donorSecondaries']), len(cat['consumableCatalog']))"
   ```
3. **Verify existing installed custom ships + `ship_extensions` + SQLite:**
   ```powershell
   & 'tools\python2-2.7.18\tools\python.exe' -c "import sys, sqlite3; sys.path.insert(0, 'tools/ship_builder'); import builder, catalog; [print(s['index'], builder._verify_in_subprocess(s['shipId'], bool(s.get('torpMid')))[0]) for s in builder._load_registry()['ships']]; con=sqlite3.connect('server/saves/qa-0712.sqlite3'); print('DB:', con.execute('PRAGMA integrity_check').fetchall())"
   ```
4. **End-to-end install/delete smoke test:** Install a temporary ship via `builder.install_custom_ship(spec)`, inspect generated `offline_ships.json` + `ship-extensions.json` + `custom-consumables.json`, then call `builder.delete_custom_ship(res['shipId'])` and confirm zero leftover entries and matching `clientSha256`.

---

## 5. Safe Extension Ideas

- **Export/Import ship preset JSON:** Export `entry['spec']` from `custom-ships-registry.json` as a downloadable `.json` file and allow importing it into `index.html` (`editCustomShip`-style loader).
- **Per-turret shell caliber/preset mixing:** Keep shared `ammoList` per ship or assign per-turret `ammoList` (note: check `arena_duel.py` which currently assumes one shared `guns['ammo']` pair on the server side—extending per-turret ammo requires updating server `arena_duel.py` too).
- **Armor / AA / Concealment presets:** `ext['battle']['armor'][sid]`, `ext['battle']['antiAir'][sid]`, and `ext['battle']['fires'/'floods'][sid]` are already cloned per ship in `builder.py` and can be safely scaled/edited.
- **Do NOT add `AirCarrier` or `Submarine` without dedicated controllers:** `ship_extensions.py` explicitly rejects `Submarine` and requires `ext['air'][sid]` + RTS deck structures for `AirCarrier`.
