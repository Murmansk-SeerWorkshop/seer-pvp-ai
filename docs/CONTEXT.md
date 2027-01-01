# AstraSeer 公开项目上下文

2027-01-02 更新。这里记录当前方向、已验证能力和下一步。按日期查变更和测试结果请看[总控日志](CHANGELOG.md)。各分支先核对 [AGENTS.md](../AGENTS.md) 与[本模块日志](modules/README.md)。

## 公开版要解决什么问题

让玩家在本地重现一场对战，找到关键决定，换一个合法动作重新推演。公开部分提供战斗规则、离线推演、可见战报与证据核对。保留现有看板、手动 BP 和读屏功能。模型与推理继续独立维护，公开版无需依赖它们。

## 已有能力与限制

| 入口 | 当前可用 | 使用边界 |
| --- | --- | --- |
| [文字模拟](../pvp/README.md)与[统一入口](../pvp/text_session.py) | 新局优先 C++，未安装时使用 Python 验证器（规则 16）。无极圣武开局固定五层英雄之耀。标准池 24 只，试验池 242 只，包含神流 | 旧档按存档版本复算。双榜 120 只是历史子集。试验池能选不等于效果都已核实 |
| [我的背包](../pvp/README.md#我的背包) | 桌面版保存多套学习力和刻印方案，整队选择套装、目镜与称号，按顺序载入任一方 | 个人 JSON 位于本机应用数据目录，发布包只含四组刻印与公共装备图鉴。配招和对局历史跟随回放 |
| [可视化推演](../liveboard/text_arena.py) | 本地选择双方动作，保存、载入、回退后改招 | 回退按原始设定和之前的命令重建。比较两种选择时先保存原局，再另存分支 |
| [C++ 离线裁判](../cpp/sbs/README.md) | 供桌面与命令行结算。支持 242 只、自选配置、盲选补位和逐步复算 | `astra-sbs-offline/1` 按原版 C++ 复算，`seer-pvp-*` 由 Python 按原规则复算。两者的随机流和事件不通用 |
| [可见战报](VISIBLE_REPORTS.md)与[录像提取](../replays/extractor/) | 从文字、战斗界面或录像整理可见事件，允许人工校对 | 未露出的招式、顺序和数值保留未知。画面记录不能直接当作完整裁判存档 |

正式服依据按[机制资料](MECHANICS_REFERENCES.md)与[结算节点](SETTLEMENT.md)追溯。幻影蝶锁招后 PP 归零、萨特满 PP 时恢复与扣量的顺序及[神流部分效果](shenliu.md)仍待核。保留分歧，附最小例子，不根据模拟结果自行定案。

## 维护顺序

新增机制先在 C++ 补实际触发和不触发的用例。用 Python 脚本隔离验证有分歧的分支，保留历史版本语义。开局信息、合法动作或战报变更须同时检查文字入口、回放与可视化。勿在界面里再结算一次。

## 下一步建议验收

1. 先用一场固定的六对六离线对局验证保存、复算、定位和改招。用决策序号定位，回合号用于展示。记录初始配置、版本、种子、双方命令和换人顺序等必要条件。
2. 单方阵亡后，存活方先在看不到替补时锁定动作，即使只有一个替补也一样。替补登场后仍能选招，仍在场的锁招者不能重选。若锁招者被登场效果驱逐，另核对原指令的归属。重看锁招时不得提前显示替补或后续事件。
3. 原局始终可重放。新分支保留分叉前的记录，重新判断合法动作，分叉后重新结算。画面来源缺失的条件应先请玩家核对，无法复原时只展示可见战报。

<details>
<summary>复算示例 · 同一局第 26 回合的两种锁招</summary>

在公开仓库根目录运行以下 Python 片段。先生成前 34 次决策，在第 35 次决策换一招。对方补位后指定同一招，仅用于核对机制。这里采用标准池默认面板和规则 15。

```python
from random import Random
from pvp.session import Match

def compare(locked):
    m = Match([4766, 4950, 3788, 3432, 4946, 3586],
              [3673, 3711, 4930, 4500, 3056, 4797], seed=23, rules_version=15)
    rng = Random(23)
    for _ in range(34):
        commands = []
        for side in (0, 1):
            choices = m.battle.actions(side)
            commands.append(rng.choice([x for x in choices if type(x) is int] or choices))
        m.play(*commands)
    assert m.battle.pending == (1,) and m.battle.actions(1) == ['switch:5']
    assert locked in m.battle.actions(0)
    m.play(locked, 'switch:5')
    assert m.battle.actions(0) == ['wait'] and 38020 in m.battle.actions(1)
    m.play('wait', 38020)
    return m

a, b = compare(26057), compare(31894)
assert a.steps[:34] == b.steps[:34]
for m in (a, b):
    print(m.steps[-1]['turn'], m.battle.front(0).hp, m.battle.front(1).hp)
```

原局锁定血色风暴，改招分支锁定赤华断刃。第 27 回合结算后，双方前排体力分别为 `189 / 505` 和 `501 / 0`。这是特定种子下的结算样例，替补身份和应对动作只在事后核对时可见。

</details>

## 换窗口时

按[四窗口分工](modules/README.md)只读与任务相关的模块。这里维护主线现状，实验中的结果留在对应日志，完成联调后再更新此页。交接写明分支和提交、复现入口、验证结果、未核实项、下一步和涉及的接口。历史任务与旧版本命令仅供追溯。
