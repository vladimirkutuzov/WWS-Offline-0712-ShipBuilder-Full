# WWS-Offline-0712 ShipBuilder

Base on wws-offline-0712 (https://github.com/TenSir227/wws-offline-0712) by @TenSir227

Standalone local Web UI tool for creating, editing, and installing custom ships in **WWS-Offline-0712** (World of Warships 0.7.12.1219756).

- **Simplified Chinese Guide:** [README-ShipBuilder-ZH.md](README-ShipBuilder-ZH.md)
- **AI Developer Handoff:** [AI-HANDOFF.md](AI-HANDOFF.md)

目前已知问题/说明: 部分极端数值仍可能造成载入卡死或crash；消耗品数值/装填时间显示在部分情况下可能与局内不完全一致。现已新增 **航母（CV）构建器**（支持甲板编组、舰载机/鱼雷/航弹全参数自定义及 `ShipBuilderCVFix` 客户端防卡死插件）与 **活动消耗品** 选项，并同步写入 `zh_cn` / `zh_tw` 本地化。
有能力的人可以直接拿去改，也可以公开分享

---

================================================================
  WWS-Offline-0712 ShipBuilder (Full Source + Portable Package)
================================================================

INSTALLATION
------------
1. Close WorldOfWarships.exe and wws-local-server.exe if running.
2. Extract / drag the contents of this zip directly into your
   WWS-Offline-0712 folder (the same folder as Start-0712.cmd).
   - No existing game files are overwritten.
3. Double-click ShipBuilder.cmd to open the Web UI in your browser
   (http://127.0.0.1:20718/).

FEATURES
--------
- Choose any of the 358 stock surface ships or 19 stock Aircraft Carriers
  extracted directly from GameParams.data as your base hull.
- Aircraft Carrier (CV) Builder mode:
  - Configure RTS Deck Layout first (1-8 total squadrons across Fighter /
    Torpedo Bomber / Dive Bomber groups, planes per squad, hangar capacity,
    servicing time multiplier, launch delay, and Manual Drop toggle).
  - Customize Fighter (57 donors: speed, HP, DPS, ammo, strafe, vision),
    Torpedo Bomber (43 donors + 6 drop formations + 14 air torpedoes:
    speeds, HP, rear DPS, spread, drop distance, torp dmg/speed/range/flood),
    Dive Bomber (44 donors + 18 HE/AP bombs: speeds, HP, ellipse scale,
    fall time, HE/AP bomb damage, pen, fire, Krupp, fuse), plus CV
    secondary mounts and AA multiplier.
  - Includes PnFMods/ShipBuilderCVFix to normalize Aircraft/FlightControl
    tuples on the client so custom CVs load into battle without crashes.
- Swap Main Battery turrets, Torpedo launchers, and Secondary gun
  mounts one by one from all stock donors.
- Customize Hull stats (HP, Speed, Turning Radius, Rudder, Concealment),
  Main/Secondary shell stats (Damage, Velocity, Reload, Range, Sigma,
  Turret Turn Speed, Fire Chance, HE Pen, AP Krupp), and Torpedoes.
- Automatic client ISA ballistic velocity safety guard (prevents the
  0.7.12 precalculate_pitches 44.3km NaN startup crash).
- Consumables Configurator: equip up to 5 distinct consumables (including
  Damage Control / 損管) from 11 standard + 15 Event consumables
  (Halloween / Space Battle / Twilight Battle) with editable Cooldown,
  Duration, Charges (-1 = unlimited), and per-type parameters.
- Transactional installs with automatic backups (server/saves/ship-builder-backups)
  and full battle dry-run verification + atomic rollback on any error.
- Custom ships are automatically added to the in-game Armory (Coal) and
  Premium Shop (Gold), with both zh_cn and zh_tw localization synced.

INCLUDED FILES (FULL SOURCE CODE)
---------------------------------
- ShipBuilder.cmd
- README-ShipBuilder.txt
- README-ShipBuilder-ZH.md                     (Simplified Chinese guide)
- AI-HANDOFF.md                                (Technical handoff guide for AI editors)
- tools/ship_builder/app.py                    (Local Python 2.7 HTTP server)
- tools/ship_builder/catalog.py                (Game data & weapon/consumable catalog)
- tools/ship_builder/extract_stock_catalog.py  (Direct GameParams.data extractor)
- tools/ship_builder/builder.py                (Transactional ship installer/editor/uninstaller)
- tools/ship_builder/index.html                (Standalone Web UI)
- server/client/bin/1219756/res_mods/0.7.12.0/PnFMods/ShipBuilderConsumables/Main.py
                                               (Client PnFMod syncing edited consumable params)
- server/client/bin/1219756/res_mods/0.7.12.0/PnFMods/ShipBuilderCVFix/Main.py
                                               (Client PnFMod normalizing custom CV formation tuples)
