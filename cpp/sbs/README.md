# AstraSeer C++ 离线对战引擎

输入两支阵容和双方已经选好的动作，裁判返回体力、PP、出战位置、合法动作与胜负。命令行程序 `astra_sbs` 同时服务于[文字模拟器](../../pvp/README.md#选择裁判)和固定六对六接口。支持 242 只精灵。它不连接游戏，不替玩家选招。单独使用 Python 验证器、查看 Python 旧档或对局助手读屏无需编译。

神流（4982）的技能、魂印和远古超能系来自 [SeerAPI 增量表](../../data/roster/supplement.json)。固定数据库缺少这些行，裁判用[临时视图](engine/include/astra_shenliu_data.h)在本次连接中补入，磁盘数据库和原摘要不变。参见[逐项判定及待核分支](../../docs/shenliu.md)。

## 从哪里读代码

| 要核对的行为 | 代码入口 |
| --- | --- |
| 回合推进、换人、补位、终局 | [战斗状态机](engine/src/fsm/battleFsm.cpp) 与 [战斗上下文](engine/src/fsm/battleContext.cpp) |
| 伤害、恢复、标记 | [共用结算](engine/src/primitives/battle_primitives.cpp) |
| 精灵创建、技能装配 | [精灵工厂](engine/src/entities/pet_factory.cpp) 与 [技能](engine/src/entities/skills.cpp) |
| 扩展的招式与魂印 | [技能插件](engine/resources/moves_lib/) 与 [魂印插件](engine/resources/soul_lib/) |
| 核对自选阵容、读取文字战报 | [文字协议](text.hpp) · [Python 适配](../../pvp/native.py) |
| 检查双方动作、返回可复现状态 | [会话](session.hpp)、[阵容](roster.hpp)、[JSONL 入口](referee.cpp) |
| 追查具体判定 | [机制用例](tests/mechanics.cpp)、[换人菜单](tests/menu.cpp)、[动作协议](tests/protocol.py) |

[engine/](engine/) 含 1,108 个 C++ 源文件和 187 个头文件。开发时直接修改这里的文件，构建目录中的 `code/` 会由[准备脚本](prepare.py)更新。无需单独下载上游引擎。

[来源清单](upstream.sha256)记录选入的 1,285 个上游文件在本项目修改前的 SHA-256，按 LF 换行计算。另有 10 个本项目新增的引擎文件。联机房间的序列化声明和仅供批量自博弈使用的药品库存辅助头不参与离线对战。展示注册表使用自带的 JSON 库，链接时不依赖服务器。来源和改动范围见 [NOTICE](NOTICE.txt)。

## 第一次构建

需要 Python 3.10 以上、CMake 3.21 以上、Ninja、C++20 编译器和 SQLite 3 开发库。Windows 已用 64 位 LLVM-MinGW 的 Clang 和 Python 3.12 验证。其他系统还需 OpenSSL 的 Crypto 开发库，当前未做跨平台验收。

1. 克隆后即可编译引擎，检查来源并运行展示测试。若要直接运行对局，请按下文[接入数据](#接入对战数据)的说明选择一种数据库输入，配置时一并传入。
2. 在仓库根目录配置并编译。下例假定 Windows 的 SQLite 开发包有 `include`、`lib` 和 `bin` 子目录，路径按本机调整。编译器和 Ninja 应能从 PATH 启动。内存不足可将并行数改为 2。
3. 本机 CMake 3.31.6 从中文工作目录启动时可能直接退出。示例先切到临时目录，完成后自动返回。若临时目录或构建目录也含中文，请将这两个路径换成有写权限的英文目录，仓库名和源码路径可以保留。
4. 运行测试。程序与三个插件、随机数库、数据库及图鉴共用一个构建目录。移动目录后请重新构建。

```powershell
$source = (Resolve-Path -LiteralPath "cpp/sbs").ProviderPath
$build = "$env:LOCALAPPDATA/AstraSeer/sbs-public"
$sqlite = "C:/deps/sqlite"
$env:PATH = "$sqlite/bin;$env:PATH"
$env:CXX = "clang++"
Push-Location -LiteralPath $env:TEMP
try {
    cmake -S $source -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release `
      "-DCMAKE_CXX_FLAGS_RELEASE=-O2" `
      "-DSQLite3_INCLUDE_DIR=$sqlite/include" "-DSQLite3_LIBRARY=$sqlite/lib/sqlite3.lib"
    if ($LASTEXITCODE) { throw "CMake 配置失败" }
    cmake --build $build --parallel 4
    if ($LASTEXITCODE) { throw "编译失败" }
    ctest --test-dir $build --output-on-failure
    if ($LASTEXITCODE) { throw "测试失败" }
} finally {
    Pop-Location
}
```

### 接入对战数据

如已有配套的 `seer_unity.sqlite`，在上述 `cmake -S` 配置命令中增加 `"-DSBS_DATABASE=C:/data/seer_unity.sqlite"` 并重新构建。若使用 [DeepSee-R 17235 发行包](https://github.com/twangrbag/DeepSeer/releases/tag/training-17235)，可改用 `"-DSBS_ARCHIVE=$HOME/Downloads/DeepSee-R-Training-17235.tar.gz"`。两种输入任选一种，切换时请使用新构建目录或清除另一项 CMake 缓存。准备脚本先校验压缩包，只从中提取配套数据库。无论采用哪种方式，均编译仓库中的源码。

旧命令中的 `-DSBS_ENGINE=<原始 engine 目录>` 仍可与 `-DSBS_DATABASE` 搭配，额外比对[固定上游版本](https://github.com/twangrbag/DeepSeer/tree/506749fd23a7d5f425b01c82121bbfb3a06aa192/training/engine)的源文件。上游 Git 源码不含配套数据库。已有本地数据时可全程离线运行。

| 输入 | SHA-256 |
| --- | --- |
| 17235 压缩包 | `ad1e7856a246ca7b5dd41ba71866a5929855d7b00257ca0d888b19823f205cfb` |
| [配套 SQLite](https://github.com/twangrbag/DeepSeer/blob/506749fd23a7d5f425b01c82121bbfb3a06aa192/training/ASSET_AUDIT.md) | `cc3d2cf48661290d38ca42eab1b36bbd53db10141f757cb29612c6560e2ff9b5` |
| 242 只精灵的默认阵容目录 | `34333cf32c5a6470a42d0f8d4983a4be5a85805ad1da1654376ceabcd41a1c8f` |
| 242 只精灵的可选魂印与普通、第五技能编号表 | `36f6e73d127829ecf1bb3e2ba05ed84af1fdd0e8cdaece36eb5b65aecd20bbef` |
| 242 只精灵的全技能表 | `c30729fbd6a433363b9f0a946865efa0f5a5813796c7d3b128f47ee0621716c7` |

### 让文字模拟器使用本次构建

接入数据库并通过测试后，在仓库根目录执行下列命令。请从设置环境变量的同一个终端启动模拟器或桌面程序。

```powershell
$env:ASTRASEER_SBS_BUILD = (Resolve-Path -LiteralPath $build).ProviderPath
python -B -m pvp --engine cpp --auto --limit 3 --trace --save opener.json
python -B -m pvp --replay opener.json --trace
```

`ASTRASEER_SBS_BUILD` 是构建目录的绝对路径。源码版也查找仓库内 `build/sbs`，Windows 另外查找 `%LOCALAPPDATA%/AstraSeer/engines/arena-r17`。请保留原目录及其数据库、动态库、插件、图鉴与 `choices.json`。路径在编译时配对，单独复制可执行文件不足以运行。Windows 看板没有内置第三方数据库。多个版本应分目录构建，旧记录可通过环境变量切回原版。目录名中的 r17 仅标识本机安装位置，Python 规则版本仍为 16。

## 运行一回合

在上述 PowerShell 会话里继续运行下列示例。裁判会加载编译时配对的插件。每行提交一个 JSON 对象，标准输出逐行返回结果，诊断写到标准错误。

```powershell
@'
{"op":"info"}
{"op":"reset","teams":[[4950,3022,3414,4676,3056,4762],[4422,2987,3022,4677,5000,3740]],"seed":991,"limit":50}
{"op":"step","actions":[{"type":"skill","slot":0},{"type":"skill","slot":0}]}
'@ | & "$build/astra_sbs.exe"
```

初始双方首发为 4950 和 4422。示例出招后进入第 2 回合，双方第一格 PP 分别为 19 和 6。要继续对战，请在同一进程输入下一行。

| 请求或字段 | 约定 |
| --- | --- |
| `info`、`catalog` | 只传 `op`。前者返回协议版本，后者列出可用 ID 与未通过装配的原因 |
| `text` | 文字模拟开局，每队 1 至 6 只。另传 `host`、`tie_break` 和 `turn_end_order`。详见下文 |
| `reset` | 两边各六个不同 ID，第一格首发。登场效果可能在第一个菜单前改变出战位置，例如混元天尊的驱逐。种子取 0 到 4294967295 的整数，回合上限为 1 到 50 |
| `reset.equipment` | 可省略。按左右顺序给出两组 [SeerAPI 套装和称号编号](../../pvp/README.md#整队套装与称号)。例如 `[{"suit":447,"title":494},{}]` 仅左队开启。每次 reset 独立配置。 |
| `reset.inventory` | 可省略。按左右顺序给出两个对象，键为药剂 ID，值为非负整数，缺省数量为 0。启用后每次返回双方四种药剂的剩余数量。下次 `reset` 省略此项即关闭用药并省略返回字段 `inventory` |
| `step` | `actions` 有两项，顺序固定为左、右。每项必须出现在该方的 `legal` 列表。仅空菜单传 `null`，单方补位时存活方也要提交动作 |
| `skill`、`switch`、`wait` | 槽位从 0 开始。技能用槽号，换人用队伍位置。允许空过时用 `{"type":"wait","slot":0}` |
| `item` | 使用一份药剂，消耗本回合行动。槽位固定，耗尽后其他药剂的槽位不变。阵亡方选替补时和强制空过时不可用 |
| `switch_first` | 仅双换且已知提交顺序时可选，0 为左方、1 为右方。双方都完成换人后再处理登场效果 |
| `phase` | `turn` 正常行动，`replace` 阵亡补位，`done` 对局结束。补位时仍按菜单提交请求 |
| `active`、`hp`、`max_hp`、`pp` | 出战位置、双方全队当前体力和上限、各自当前精灵的 PP。是否能出招以 `legal` 为准 |
| `alive`、`winner` | 结算存活数。胜者为 0 或 1。未结束、存活相等或人为提前截断时为 `null`。正式回合上限设为 50 |
| `ok: false` | 输入校验失败时本次不推进。若内部结算出错，会丢弃该局，需重新 `reset` |

例如在上例的 `reset` 中加入 `"inventory":[{"300749":1},{"300701":2}]`，双方首回合用药可提交 `{"op":"step","actions":[{"type":"item","slot":1},{"type":"item","slot":0}]}`。下表与 [SeerAPI 药剂清单](../../pvp/items.py) 一致，上限指可携带数量。实战库存需另行确认，实际回血还受禁疗和药剂反噬等效果影响。

| 槽位 | 药剂 ID | 名称 | 上限 | 基础效果 |
| --- | --- | --- | --- | --- |
| 0 | 300701 | 全能恢复药剂 | 99 | 体力 +150，各技能 PP +3 |
| 1 | 300749 | 修的神奇药水 | 5 | 解除异常状态，体力 +170 |
| 2 | 300750 | 龙的振奋药水 | 5 | 解除能力下降，各技能 PP +5 |
| 3 | 300751 | 雷诺的急救包 | 5 | 体力 +330 |

输出供离线裁判复核，包含双方完整体力与动作菜单。固定面板未装配实战刻印和额外抗性，无法直接代替实机读数。默认 242 只均属本接口的试验范围。Python 的标准 24 只模式仍单独保留。

### 文字入口

每局先提交一次 `text`。同一裁判进程继续接收 `step`，每行一个 JSON 对象。原 `reset` 输入输出不变。示例中左方只指定基础面板，右方采用图鉴默认值。

```json
{"op":"text","teams":[[{"id":4950,"stats":[452,339,315,322,360,1040]}],[4422]],"seed":7,"limit":50,"host":0,"tie_break":"random","turn_end_order":"host"}
```

- `host` 取 0 或 1。`tie_break` 可选 `host`、`random`，`turn_end_order` 可选 `host`、`initiative`。回合上限 1 至 1000，正式对照用 50。
- 队员可填编号，或含 `id` 的对象。`stats` 按攻击、特攻、防御、特防、速度、体力给出六个正整数，须在套装和魂印生效之前计算。`moves` 按四个普通技能和一个第五传入，幻影蝶只传前四项。`soul` 是魂印图标 ID。裁判核对所属精灵、技能栏及特殊形态。
- `trait` 接收一项特性的具体星级编号。`resist` 包含 `damage`（暴击、固定、百分比）、`control`、`weak` 两组抗性槽。后两项各为最多三对 `[异常ID,百分数]`，填最终显示的百分数。`equipment`、`inventory` 同上。`standby` 可传两侧各不超过 6 个未出战编号，仅用于待命队员相关条件。
- 返回的 `text.revision` 来自本版裁判源码摘要，`text.tape` 是有事件或状态变化的阶段记录。`text.members` 只含实际队员。`text.sealed` 仅标明是否已锁招，不包含锁定动作。文字存档另含双方选择和完整快照，仅适合离线核对。

### 单方阵亡时的两次输入

1. `phase=replace` 时，阵亡方选择替补。存活方同时锁定下一行动，可选技能、换人或药剂以自己的菜单为准。即使只有一只替补，也要同时提交。此时不扣 PP 或库存。单方补位不能指定 `switch_first`。
2. 替补登场后可以正常选招。已锁定的一方只提交 `{"type":"wait","slot":0}`。裁判恢复锁定的行动，双方正常比较先后手。连续补位时同一存活者沿用原选择。登场令原行动失效时暂按空过处理。

双方同时阵亡时各自补位，无人提前锁招。终局没有补位输入。调用方应始终以各自收到的菜单为准。

## 如何核对机制

幻影蝶（2724）的[魂印 128](https://api.seerapi.com/v1/soulmark/128)使用效果号 349。首次登场前两回合免疫异常，受到致命伤害时保留 1 点体力，主动自爆仍会退场。补位从可行动的首回合计时，换下再上不重置。处于后排时不会触发同号词条的支援回血。该洛西斯双魔盾触发疲惫时，未注明的持续时间仍待实战核实。

[规则 16](../../docs/SETTLEMENT.md)中，无极圣武的英雄之耀固定为五层。此模拟约定只改变开局层数的来源，首发与后排共用一次性加成。旧局复现须使用录制时的 C++ 版本和数据。

未接入数据库时，CTest 仅运行来源与展示测试，对战测试标记为禁用。接入后还会验证换人菜单、206 个结算场景、文字接口的 242 场单挑与 242 场六对六、JSONL 错误恢复及 484 次双侧首发下的 2,414 个合法首回合技能。回归只反映固定版本的行为。可结合[机制实测资料](../../docs/MECHANICS_REFERENCES.md)对照判定依据。与 Python 规则 15 的[复查结果](../../docs/MECHANICS_REFERENCES.md#规则-15-的改动和对照结果)包含连击、禁止附加、致死响应、零血主动回复、汲取、粉伤判定、萨特锁伤与神流下场等场景。已选技能随后被清空 PP 的处理、萨特回 PP 和扣次的顺序仍有差异。发现与客户端不一致的地方，请附双方配置、技能 ID、实际先后手、前后体力、护罩和录像时间点。

可选的全技能核对需要本地 [SeerAPI 数据快照](https://github.com/SeerAPI/api-data/tree/4c7b35c49228fe433658b2287ccb80e8ae56ad65)。在已接入数据库的配置命令中追加 `-DSEERAPI=<快照根目录>` 后重新构建，运行 `ctest --test-dir $build -R learnset -V`。默认图鉴取自本仓库，额外快照仅供此项测试。原快照之外的神流数据由仓库补充。逐项比对 4,758 组精灵与技能的威力、效果号、实参，以及 302 组精灵与魂印。6,078 种交叉组合中有 6,075 种可施放、6,073 种命中。3711 的旧魂印 987 下 38319 无 PP，4657 的 28764、37429 仅携带生效。4364 的 35847 在两枚魂印下均为零命中，另测无效补偿和必中分支。部分跨代组合仅用于触发检查。能执行不代表所有效果符合正式服。

目前优先核对超维·瑞泽低体力目标的反向扣血、龙琰变系与附伤顺序、缔笙施放当次的附伤。请把实测和模拟结果分开记录。

## 来源与授权

战斗内核源自 [simulation-battle-system](https://github.com/deepdiver-997/simulation-battle-system/tree/78049265b49cda9c0df2e118c035fb1fbd2f0e2b)，基于 [DeepSee-R 的固定修订](https://github.com/twangrbag/DeepSeer/blob/506749fd23a7d5f425b01c82121bbfb3a06aa192/training/NOTICE) 继续修改。第三方引擎部分保留 [Apache 2.0](Apache-2.0.txt)，原始归属及 JSON 库许可见 [NOTICE](NOTICE.txt)。AstraSeer 原创部分沿用[仓库许可](../../LICENSE)。游戏名称、数值和说明文字由各自权利人持有。
