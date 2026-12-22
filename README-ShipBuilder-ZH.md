# WWS-Offline-0712 ShipBuilder Full Edition（完整版自定义战舰构建器）使用说明

**ShipBuilder Full Edition** 是基于《战舰世界》0.7.12 离线版（`WWS-Offline-0712`）的本地网页版自定义战舰构建器完整版，在原版零覆盖造船器的基础上完整集成 **T11 超级战舰模板**、**F 键作战指令与替代射击/连发模式**、**全炮弹物理与跳弹角/引信参数**、**主副炮散布公式（`A × R + k`）**、**航母（CV）构建器** 以及 **52 种补给箱队列/爆率管理器**。

> **重要提示：** 本完整版包含 **8 个修改后的 `server/*.py` 服务端脚本**（用于支持自定义 F 键技能和箱子爆率），拖入游戏根目录时会**覆盖**原版对应的 8 个 `server/*.py` 文件，请先备份你的 `server\` 目录。
> 如果你只需要不覆盖任何原版服务端脚本的轻量版，请使用旧仓库 [WWS-Offline-0712-ShipBuilder](https://github.com/vladimirkutuzov/WWS-Offline-0712-ShipBuilder)。

---

## 一、安装方法

1. 如果游戏或本地服务器正在运行，请先关闭 **`WorldOfWarships.exe`** 和 **`wws-local-server.exe`**。
2. 建议先备份你的 **`WWS-Offline-0712\server\`** 目录。
3. 将本仓库中的所有文件直接解压/拖入你的 **`WWS-Offline-0712`** 根目录（与 `Start-0712.cmd` 同级目录），提示覆盖 `server\*.py` 时选择覆盖。
   - **不会覆盖客户端原版 `res\` 或 `res_packages\` 文件。**
   - **如果你安装了 `sideload\` 侧载包：** 若 `sideload\modules\` 中已存在同名 `arena_*.py`，请同时将本包中对应的 `server\arena_*.py` 复制过去覆盖，避免侧载旧模块优先加载导致 F 键不生效。
4. 双击根目录下的 **`ShipBuilder.cmd`**，工具会自动启动本地服务并在浏览器打开界面：`http://127.0.0.1:20718/`。

---

## 二、核心功能

1. **全量船体选择（358 艘原版水面舰 + 20 艘 T11 超级战舰 + 19 艘航母）**
   - 首次打开自动从客户端 `GameParams.data` 提取全部原版战舰与航母数据，并将 T11 超级战舰船体与主炮/鱼雷/副炮/炮弹模板置顶分组展示。
2. **F 键机制配置器（第一步二选一：作战指令 / 替代射击连发）**
   - **作战指令（Combat Instructions）：** 支持 11 种蓄力触发条件（主炮/副炮/鱼雷/航弹命中、起火进水、潜在伤害、输出/承伤、击沉、击落飞机、随时间自动蓄力）与 37 项局内实时生效增益（主炮/副炮/鱼雷/航速/转舵/弹射起步/隐蔽/持续回血/直伤及火水减伤/防空/消耗品 CD 与瞬发损管/舰载机）。
   - **替代射击 / 连发模式（Alternative Firing Mode）：** 自定义连发齐射次数、连发间隔、大装填冷却及 15 项连发专属强化。
3. **主炮 / 副炮散布公式与完整炮弹物理参数**
   - 支持常用横向散布表达 **`A × R(km) + k`** 与底层 10 参数双向自动同步，内置多套预设与实时距离散步预览。
   - 主炮支持配置口径（碾压）、弹重、风阻、AP 跳弹起始角/必跳角、转正角、引信时间、引信触发阈值；副炮支持配置 HE 穿深、弹重与风阻，并与 0.7.12 客户端 44.3 km ISA 大气防闪退限幅联动。
4. **鱼雷与消耗品配置器（最多 5 个槽位，含损管与 15 种活动消耗品）**
   - 逐座更换鱼雷管与参数；支持 11 种常规消耗品 + 15 种万圣节/太空战/暮光活动消耗品，自带 `PnFMods/ShipBuilderConsumables/Main.py` 同步客户端显示。
5. **航空母舰（CV）专属构建器**
   - 支持 `0–8` 任意编组（含纯雷击/纯俯冲编队）、三机种与空投雷/航弹全参数自定义、航母副炮与散布公式、防空倍率，自带 `PnFMods/ShipBuilderCVFix/Main.py` 防止客户端编队卡死。
6. **补给箱队列与爆率配置器（52 种箱子 `#0–#51`）**
   - 支持向存档队列增删任意箱子（修改前自动备份 `qa-0712.sqlite3` 并执行 `PRAGMA integrity_check`），自定义各箱子金币船/T11 超战掉率、保底次数与资源范围，并在 `port_boxes.py` 内置圣诞/活动箱单槽视觉保护（防止 `HP_Spawn_2` 港口崩溃）。
7. **自动备份 + 局内实弹/舰载机模拟校验 + 失败自动回滚**
   - 每次安装/编辑/卸载均自动备份到 `server/saves/ship-builder-backups/`，并同步写入简体中文（`zh_cn`）与繁体中文（`zh_tw`）本地化。

---

## 三、包含的文件

- `ShipBuilder.cmd` — 启动脚本
- `README.md` / `README-ShipBuilder.txt` / `README-ShipBuilder-ZH.md` / `AI-HANDOFF.md`
- `tools/ship_builder/{__init__.py, app.py, extract_stock_catalog.py, catalog.py, builder.py, index.html}` — ShipBuilder 完整源码
- `server/client/bin/1219756/res_mods/0.7.12.0/PnFMods/ShipBuilderConsumables/Main.py` — 客户端消耗品同步插件
- `server/client/bin/1219756/res_mods/0.7.12.0/PnFMods/ShipBuilderCVFix/Main.py` — 客户端航母编队修复插件
- **已修改的服务端脚本（会覆盖目标端 `server/` 同名文件）：**
  - `server/port_boxes.py` — 读取 `custom-containers.json` 与圣诞/活动箱防崩溃保护
  - `server/arena_superships.py` — 读取 `custom-combat-orders.json` 的 F 键引擎
  - `server/arena_duel.py`、`server/arena_air.py`、`server/arena_effects.py`、`server/arena_fire.py`、`server/arena_fleet.py`、`server/arena_vision.py` — F 键作战指令与连发模式战斗内增益挂钩
