> [!IMPORTANT]
> **项目声明**　本项目由玩家独立开发，与《赛尔号》官方无关。AstraSeer 原创部分仅限非商业使用。[第三方引擎代码](cpp/sbs/NOTICE.txt)沿用原许可。游戏名称、角色、素材及第三方数据的权利归各自权利人所有。
>
> 对局助手只读取游戏画面，所有游戏操作由玩家完成。模拟结果可能与正式服存在差异。

# AstraSeer

**赛尔号 PvP 模拟与 AI 研究平台**

在文字模拟器里复现一场对战，回退到关键行动，换招后比较结果。桌面版和命令行优先使用本地 C++ 裁判，Python 用于拆解机制和复算历史对战。

当前公开版包含[文字模拟器](pvp/README.md)、[完整 C++ 离线战斗源码](cpp/sbs/engine/)、对局助手和实战核对工具。AI 出招策略、训练代码和模型权重暂不公开。

[复现一个回合](#复现一个回合) · [我的背包](pvp/README.md#我的背包) · [构建 C++ 引擎](cpp/sbs/README.md#第一次构建) · [读取可见战报](#读取可见战报) · [模块导航](#模块导航) · [研究边界](#覆盖范围与研究边界) · [参与开发](#参与开发)

## 复现一个回合

推荐使用 Python 3.12。安装[配套 C++ 裁判与数据库](cpp/sbs/README.md#接入对战数据)后，桌面和命令行会显示裁判版本。尚未安装时可直接运行 Python 验证器，以下示例只依赖标准库和仓库内的数据。

```sh
git clone https://github.com/Yozakur4/AstraSeer.git
cd AstraSeer
python -B -m pvp --list
python -B -m pvp --choose
```

在「阵容与配招」选择裁判，或在命令行加 `--engine cpp` 强制使用 C++，加 `--engine python` 固定使用 Python。`--engine auto` 按本机安装选择新局裁判。载入记录时按文件格式复算，原裁判不可用或状态不一致时会停止并提示。

在仓库根目录运行下面的 Python 机制验证示例。帝皇之戎使用「御·幻羽神涤」，天奔流·东辉使用「静默」。双方的精灵与技能都用图鉴编号指定。

```python
from pvp.session import Match

match = Match(left=[4950], right=[4422], seed=7)
battle = match.battle

assert 38566 in battle.actions(0)  # 我方
assert 36141 in battle.actions(1)  # 对方

for event in match.play(38566, 36141):
    print(event)

trace = match.steps[-1]["trace"]
for row in trace["net"]:
    print(row["uid"], row["role"] or "—", "净扣血", row["net_loss"])
```

最后三行给出各自的净扣血量。

```text
4950 御 净扣血 0
4950 钺 净扣血 304
4422 — 净扣血 0
```

在规则 13 的默认面板下（未计装备），东辉受到 **174 点攻击伤害**，随后恢复 **174 点体力**，最终净扣血为 **0**。只看回合结束时的血条就会漏掉这次受击。帝皇之戎的「御」和「钺」共用一个队伍位置，账本会分别记录两个形态的体力变化。

[文字模拟器](pvp/README.md#整队套装与称号) 支持双方分别选择套装和称号。[判定资料与双引擎复查](docs/MECHANICS_REFERENCES.md)按来源整理 B 站公告、实测、作者答疑和可复现的数值例子，列出规则 15 已改动的结算与仍有分歧的情形。

要追查某次结算，可以对照[47 个结算节点与 608 条客户端术语](docs/SETTLEMENT.md)。先看 `trace["timeline"]` 中的执行顺序，再看 `trace["rules"]` 中的条件判定，最后用 `trace["net"]` 核对体力收支。

### 保存与复算

```sh
python -B -m pvp --left 4950 --right 4422 --seed 7 --limit 1 --auto --save opener.json
python -B -m pvp --replay opener.json --trace
```

`--auto` 每次取双方合法动作列表的第一项。改用 `--both` 可手动选择双方动作。保存时请使用新文件名，回放留在本地即可。复算会按回放记录的规则版本、初始阵容、种子和操作重新结算，遇到差异时报告第一个不一致的字段。详见[回放格式](pvp/README.md#逐击记录和回放)。

## 读取可见战报

研究单侧决策时，请将裁判掌握的完整信息与玩家能看到的信息分开。模拟器的 `Battle`、`state` 和 `trace` 可用于调试结算。它们可能包含对方尚未暴露的状态，直接用作单侧输入会泄露信息。

下面用一条示例战报解析对手的技能和我方受到的伤害。这个例子独立于上面的模拟对局。

```python
from liveboard.battle_report import parse_report

events = parse_report("第4回合 对方天奔流·东辉释放静默，我方红伤−204")
assert events[0]["skill_id"] == 36141
assert events[1]["side"] == "me" and events[1]["amount"] == 204
```

[可见战报接口](docs/VISIBLE_REPORTS.md)也能接收看板导出的记录和连续识别帧。用 [`BattleReport`](liveboard/battle_report/) 按回合收集事件，换局时调用 `reset()`。`observed` 表示从输入读到，`candidate` 表示仍需核对。

用录像验证机制时，每回合从独立读数重新开始，避免上一回合的模拟偏差影响下一回合。可参考[戎对东辉的八回合实战对照](replays/field/README.md)。

## 模块导航

| 开发目标 | 代码入口 | 说明 |
| --- | --- | --- |
| 新建对战、回放、换人和补位 | [文字入口](pvp/text_session.py) · [C++ 会话](cpp/sbs/session.hpp) | [选择裁判](pvp/README.md#选择裁判) |
| 验证 Python 规则与历史存档 | [`Battle`](pvp/engine.py) · [`Match`](pvp/session.py) | [文字模拟器](pvp/README.md) |
| 用 C++ 重放双方指定的动作 | [战斗状态机](cpp/sbs/engine/src/fsm/battleFsm.cpp) · [JSONL 裁判](cpp/sbs/referee.cpp) | [构建与对战示例](cpp/sbs/README.md) |
| 追踪技能和魂印的生效顺序 | [结算账本](pvp/ledger.py) · [事件记录](pvp/trace.py) | [结算依据与保留假设](pvp/README.md#结算依据与保留假设) |
| 核对精灵、技能和效果词条 | [图鉴](pvp/catalog.py) · [词条](pvp/terms.py) · [SeerAPI 本地数据](data/roster/ranked120/) | [双榜 120 覆盖清单](pvp/双榜120覆盖.md) |
| 查看 242 只可选精灵与赛季分组 | [完整名单](data/roster/reserve.csv) · [离线查询](tools/roster_pool.py) | [机制缺项和核验顺序](data/roster/README.md) |
| 处理读屏和阵容记录 | [OCR 解析](liveboard/reader.py) · [对局记录](liveboard/session.py) | [对局助手](liveboard/README.md) |
| 按公开榜单和手填阵容分析禁选 | [BP 模块](pvp/draft/) · [赛季限制表](data/rules/draft/peak_pool.json) | [评分依据](docs/BP.md) |
| 回归测试、逐招演练与实战复核 | [测试集](tests/) · [实战核对](tools/audit_field.py) | [逐招演练](docs/EXERCISE_ROSTER.md) |

## 覆盖范围与研究边界

文字模拟器默认可选 **242 只精灵**，包括新加入的[神流（4982）](data/roster/README.md#神流)。桌面版点击「阵容与配招」，命令行使用 `--choose` 或直接运行 `python -B -m pvp --both --left 3665 --right 4762`。使用 `--standard` 可限定原 24 只。

Python 验证接口保留严格校验。要使用全部精灵，请显式调用 `Match([3665], [4762], experimental=True)` 或 `catalog.data(experimental=True)`。试验对局会标出并跳过未实现的效果，单独校验回放，不用于正式评测。完整缺项可用 `python -B -m tools.audit_trial` 查看。

需要记录回放时用 `Match.play()`，只需要引擎事件时可直接调用 `Battle.step()`。两者都会推进对局，同一步只选一个入口。

C++ 裁判独立编译，支持同一批 242 只精灵。文字入口可自选技能、魂印、面板、抗性等配置。[神流逐条核对表](docs/shenliu.md)列出了两个引擎的暂定处理和实战依据。克隆后可直接查看和编译离线战斗源码。运行对战需要另备指定版本的 SQLite 数据库。每局只运行所选裁判。两个实现对同一机制给出相同结果时仍需要实战核对。详见[引擎依赖和验证范围](cpp/sbs/README.md)。

单侧对战环境 `BattleEnv` 仍在规划中。当前可以用 `Battle.actions(side)` 查询合法动作，用可见战报构建单侧观测。公开版不提供胜率预测。

## 参与开发

从[当前项目上下文](docs/CONTEXT.md)了解规则版本、离线复算、录像证据与模块分工。

建议从一个能复现的回合开始。提交机制问题时，请附上精灵与技能编号、出招顺序、预期结果和实际结果。能提供公开资料链接、录像时间点或脱敏的最小回放更好。修复时请补充覆盖触发与不触发条件的测试。

```sh
python -B -m pvp --terms effect 2588
python -B -m unittest tests.pvp.test_pvp_play tests.pvp.test_pvp_evidence
python -B -m tools.exercise_roster --smoke --teams 1 --items --steps 12 --repeat 2
```

欢迎通过 [Issues](https://github.com/Yozakur4/AstraSeer/issues) 报告差异，或从自己的 Fork 提交 Pull Request。请勿提交账号信息、个人录像、运行日志或构建产物。维护者请按[协作说明](AGENTS.md)和[首次配置步骤](docs/modules/README.md#首次使用公开工作树)启用 Git 钩子，暂存后运行 `python -B -m tools.check_public`。版本变更见[更新记录](docs/CHANGELOG.md)。

<details>
<summary>Windows 桌面版构建与完整测试</summary>

Windows x64 需要 64 位 CPython 3.12、系统 .NET Framework 编译器、WinMetadata、简体中文 OCR 和支持 `node --test` 的 Node.js。在干净的工作树中用 PowerShell 执行以下命令。

```powershell
python -m venv build\desktop-venv
.\build\desktop-venv\Scripts\python.exe -m pip install "pyinstaller>=6.12,<7" "PySide6-Essentials>=6.8,<6.11" "numpy>=1.24" "Pillow>=9.1"
.\tools\check_module.ps1 -Scope all
.\build_windows.ps1
```

构建前请退出正在运行的看板。脚本会核对[打包资源](tools/public_assets.py)并运行内置测试，全部通过后生成 `dist\赛尔号战局看板.exe`。启动参数包括 `--pvp`、`--web`、`--no-open` 和 `--menu`。

</details>

macOS 可使用[启动器与开发指南](docs/MAC_HANDOFF.md)。图形界面支持[可视化推演](pvp/README.md#可视化推演)，本机网页看板支持[导入录屏与校对](liveboard/README.md#网页版)。
