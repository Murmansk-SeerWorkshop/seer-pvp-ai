# 离线 BP 建议

桌面看板选择「更多 → BP 建议」。Mac 可在项目根目录运行 `.venv/bin/python -B -m liveboard.draft_panel` 打开独立窗口。核心和命令行只用 Python 标准库，界面另需 PySide6。工具只读取本地名单、静态配招和手填信息，不读对战对象、录像、对方隐藏配置或游戏窗口，不执行操作，不生成训练样本。

```sh
python3 -B -m tools.draft --list
python3 -B -m tools.draft --ours 4950 --theirs 4766 --banned 3788 --available 4797,3432,3056 --revealed 4797,3432 --team-size 3 --limit 2
python3 -B -m tools.draft --experimental --season 2026-12-11 --ours 幻影蝶 --theirs 4950 --available 4000,3432,4797 --team-size 3 --json
```

第二行中，我方锁定帝皇之戎，对方锁定灭战神决·盖亚。极渊DS-001 的默认攻击「极渊·荡世」为机械系，对盖亚的静态倍率为 ×2，盖亚反向最高 ×1.25。原有队员对盖亚没有超过 ×1 的攻击，所以极渊能新增一个克制目标。界面选中一行可看同样的依据与各项得分。

## 怎样读结果

- **禁用**只看对方尚可选的候选。未填对方展示时列全池关注榜，无法据此判断对方拥有谁。每条建议独立检查一次全局禁用，保留我方当前能凑齐的人数。准备连续禁多只时，每次把结果填入已禁再重算。
- **首发**只在我方已选中排序。未锁定任何成员时先在可选中预排。没有指定或推测敌方首发，多个已知对手等权比较。
- **选人**列出下一格的备选，**补齐**每次只加入第一名，再检查名额和新增覆盖。后一步的分数反映更新后的局面。补齐次序不决定首发，也没有执行任何建议的禁用。因此同一精灵可能同时出现在禁用和选人建议中。
- **阵容不足**时保留可行的部分，返回 `complete=false`。不会重复成员、放宽分组或跨池补人。各榜默认显示 5 条，`--limit` 不截断补齐步骤。

## 输入与本地规则

| 字段 | 命令行 | 含义 |
| --- | --- | --- |
| `ours`、`theirs` | `--ours`、`--theirs` | 双方已确认锁定，顺序不暗示首发，双方各 1～6 个最终位置，未锁定时可留空 |
| `banned` | `--banned` | 全局已禁，同时约束两方 |
| `available` | `--available` | 限制我方后续可选名单，允许包含已选和已禁，自动过滤 |
| `revealed` | `--revealed` | 对方展示的候选，用于禁用范围，对方尚无锁定时也用于对位参考 |
| `team_size` | `--team-size` | 两方的目标人数，默认各 6 |
| `allow_mirror` | `--allow-mirror` | 默认双方同名互斥。按模拟器的镜像玩法开启后允许两边选同一编号，仍禁止同队重复或全局禁用已锁定成员 |
| `experimental` | `--experimental` | 默认标准 24，可显式启用 241 只试验池。试验池含[未实现效果](../data/roster/README.md)，结果不可用于正式训练或评测 |
| `season` | `--season` | 历史分组快照的起始日期标识。省略或未知时给提示，不附加赛季限制 |

名单可填图鉴编号或精确全名，多个用逗号、顿号或空白分隔。命令行含空白的名单需加引号。每份名单内部重复、池外、锁定与已禁冲突、超过队伍或分组上限时拒绝输入，命令行返回 2。两个候选字段省略或面板留白表示不限，API 显式传空元组或命令行传空字符串表示没有候选。

**赛季分组**仅在选择 `2026-12-11` 快照时应用。[本地摘录](../data/rules/draft/peak_pool.json)来自 [SeerAPI 4c7b35c4 的 peak_pool 分片](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/peak_pool/id/shards/0000.json)，资源哈希 `ee1e6bb8`，分片哈希 `73edecd4`。原始起止时间为北京时间 2026-12-11 10:00 至 2027-01-08 10:00。按每组 `count` 和 `pet[].id` 保留三组，共 3、12、25 只。

本工具把三组分别解释为每方最多带 0、2、3 只，双方独立计数。分组中的池外 ID 不会新增候选。选择快照用于复盘指定周期，不读取系统日期或推断当前赛季。快照缺失或格式损坏时拒绝套用。上述分组、全局禁用、镜像开关都不证明正式服的禁选次序、轮数或单边禁用规则，使用前请核对实际赛制。

## 评分如何复算

**排序分不代表胜率。** 权重是可修改的启发式假设，未经实战校准。只比较同一局面同一榜的分数。各项乘下表权重后用 Python 的 `round(value, 2)` 保留两位小数再相加，同分按图鉴编号升序。

| 排名 | 出场 | 禁用 | 进攻 | 防守 | 补缺 | 先制 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 禁用 | 12 | 38 | 28 | 22 | 0 | 0 |
| 首发 | 18 | 7 | 30 | 25 | 0 | 20 |
| 选人和逐步补齐 | 17 | 8 | 20 | 20 | 35 | 0 |

1. **出场和禁用**使用 2026-12-25 第三方全段位竞技赛季总榜，分别取 `10 / (9 + 原榜名次)`。从[图鉴](../data/roster/ranked120/facts.json)的 `ranks.season` 读取，可与[完整 CSV](../data/roster/名单.csv)核对。[排行榜快照](../data/rankings/竞技精灵池.json)中的赛季前百并集仅有 112 只。扩展的 121 只在本地双榜 CSV 中没有赛季总榜名次，名次保留为空，对应单项不加分。它们仍按默认招式计算系别与先制。没有把月榜叠加进来，也没有用出场胜率、旧版权重或池内重排名。
2. **对位**使用 [catalog.loadout 和 effectiveness](../pvp/catalog.py)，只取默认配招里正威力攻击，按招式完整系别计算，不拆双系。取候选对每个目标的最高倍率 `x`，以及反向最高倍率 `y`。进攻取 `min(x, 2) / 2` 的均值，防守取 `1 - min(y, 2) / 2` 的均值。举例显示原始倍率。对位不演算伤害、命中、面板、魂印、变系或特殊公式，试验预设也不代表对方实际配招。
3. **目标**按已锁定信息优先。禁用从候选视角看我方已锁定成员，无锁定则看我方可选，排除也将被全局禁用的同编号。首发与选人比较对方已锁定成员，无锁定则看展示候选或可选池。目标等权，按可否镜像过滤相同编号。没有目标时进攻、防守、补缺均为 0。
4. **补缺**按 `x > 1` 且我方现有成员都不能打出超过 ×1 的目标数除以目标总数。展示示例优先选新增目标，再按正向倍率高、反向倍率低、目标 ID 小的顺序取一例。**先制**只看上述攻击的最高基础先制，截到 0～3 后除以 3，不保证实际行动顺序。

## 代码入口和集成

```python
from pvp.draft import DraftState, recommend

state = DraftState(ours=(4950,), theirs=(4766,), banned=(3788,),
                   available=(4797, 3432, 3056), revealed=(4797, 3432), team_size=3)
result = recommend(state, limit=2)
print(result.team, result.complete)  # (4950, 4797, 3432) True
for row in result.picks:
    print(row.name, row.score, *row.reasons)
```

- `parse_ids(text, experimental=False)` 可供输入框调用。结果含 `bans`、`leads`、`picks`、`completion`、`team`、`complete`、`warnings`、`experimental`、实际套用的 `season` 和 `rank_date`。每条候选含编号、名字、系别、双榜名次、`score`、`points`、`new_targets`、`example` 与 `reasons`。CLI 的 `--json` 输出同一结果。未来重排可沿用规则过滤与逐步补位，在 [scoring.rank](../pvp/draft/scoring.py) 接入单独评分器。现有流程没有模型调用。
- [桌面入口](../liveboard/desktop.py)按需打开独立的 [DraftPanel](../liveboard/draft_panel.py) 窗口。两个池分别保留手填输入，不会读取正在对战的阵容。

```sh
python3 -X utf8 -B -m unittest tests.pvp.test_draft tests.pvp.test_draft_cli tests.pvp.test_draft_panel -q
python3 -X utf8 -B -m unittest discover -s tests/pvp -t . -q
```

无 PySide6 时跳过界面测试。回放用例另核对规则 1～4 保存与复算，BP 不读写回放格式。
