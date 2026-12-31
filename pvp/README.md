# 巅峰文字模拟器

从桌面版「更多 → 巅峰文字模拟器」进入。这个窗口只做离线推演，不连接或操纵游戏。使用自定义阵容时请填写自己的面板。默认值未计装备，测试中的高血量仅用于保证多次结算能够完成。

## 核对结算

新局使用[规则 15](../docs/SETTLEMENT.md)。默认操作顺序为选招、换人和登场、回合开始、先制判定、行动、战斗阶段结束或中断、回合结束、回合结束后、击败和补位。创建对战后或收到下一步操作提示时，回合开始效果尚未执行。常规对局只需调用 `Match.play` 或 `Battle.step`。单独调用 `Battle.start()` 会提前执行回合开始，仅供拆开时点核对。

```python
from pvp.session import Match

m = Match([4950, 3788], [4766, 3711], seed=9)
m.play("switch:1", "switch:1", switch_first=0)
print([event["phase"] for event in m.steps[-1]["trace"]["timeline"] if "hook" not in event])
```

## 整队套装与称号

在「阵容与配招」里为左右两队各选一套装备和一个称号。每队六个位置共用本队选择。默认不附加装备。手工输入的面板若已包含加成，请先还原对应数值再启用，否则会重复计算。只填最终面板且保留默认时，套装的战斗效果不会触发。

```python
from pvp.session import Match

match = Match(left=[4950], right=[4422], seed=7,
              equipment=[{"suit": 447, "title": 494}, {}])
```

左队使用晨曦之星与星光之旅，体力上限增加 100，速度增加 85。右队不加装备。每侧字段省略或填整数 0 表示关闭对应项。非零编号取自 SeerAPI，暂不接受表外编号。先加固定值，再计算腐蚀者的双攻百分比，最后处理精灵自己的修正和登场效果。新回放把选择保存在 `setup.equipment`，基础面板与装备分开保存。

| 套装 ID | 主要检查项 |
| --- | --- |
| 365 银翼骑士 | 先手与后手增伤 |
| 387 腐蚀者 | 双攻百分比、受击后的麻痹及失败时削减体力上限 |
| 429 皇御神临 | 队伍记录与本次攻击，多段攻击按同一招计 |
| 446 天光云影 | 登场与暴击、未暴击时的回复 |
| 447 晨曦之星 | 攻击与防守分别判断体力阈值、异常与速度、攻击未命中 |
| 462 影翼裁决 | 已有护罩、额外增伤上限与无罩时的伤害减免 |
| 476 圣芒佑界 | 控制与弱化共同取唯一最高抗性、抵抗后回复、异常时长 |

可选称号为星光之旅 494、岁业祓除 572、神话 300、星光铸就者 591、齐天小圣 236、吉光凤羽 272、洛林卡之星 493、敌月神 564。仅处理这八个称号的六项固定加成。数值见 [equipment.py](equipment.py)，判定依据与待核条件见[实测资料](../docs/MECHANICS_REFERENCES.md)。

## 用药

在「阵容与配招 → 药剂」中分别设置双方库存。新局默认不带药。点击「双方各一份」可以快速体验四种道具。用药与选招、主动换人互斥，占用一个回合，不消耗技能 PP。库存全队共用，换人不会补充。撤销和回放会校验数量。

| 可选动作 | 本地结算 | 依据 |
| --- | --- | --- |
| `item:300701` 全能恢复药剂 | 体力 +150，每个技能 PP +3 | [道具 300701](https://api.seerapi.com/v1/item/300701) |
| `item:300749` 修的神奇药水 | 解除异常状态，包括控制与弱化类异常，体力 +170 | [道具 300749](https://api.seerapi.com/v1/item/300749) |
| `item:300750` 龙的振奋药水 | 解除负能力等级，保留正等级，每个技能 PP +5 | [道具 300750](https://api.seerapi.com/v1/item/300750) |
| `item:300751` 雷诺的急救包 | 体力 +330 | [道具 300751](https://api.seerapi.com/v1/item/300751) |

命令行可用 `python3 -B -m pvp --both --items --trace`，或在 `--setup` 文件中提供 `"inventory": [{"300749": 1}, {"300701": 2}]`，分别表示我方带一瓶修、对方带两瓶全能。两种指定方式不能同时使用。库存启用需要规则 5 或更高版本。旧存档未携带药剂，保持原动作集。

数据采用 [SeerAPI 固定快照](https://github.com/SeerAPI/api-data/tree/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/item)。**药剂数量是练习设置。** 表中的持有上限不能推出单局限额或本局实际库存。暂按切换后、技能行动前用药，仅使用技能的一方取得先手权。药剂回复走非技能受疗路径，PP 各自封顶。受控时的可用范围、道具互相克制、禁止回复与精确时点还需独立录像核实。开局没看到背包时，不据此假设对方持有任何药。

试验版中，[孑刃沥血的 69 号效果](https://api.seerapi.com/v1/skill_effect_type/69)命中后，接下来五回合的体力药剂会提示反转。暂按标称体力直接扣除，满血也会扣，护盾和护罩不抵扣。复合药剂仍可回 PP 或解异常，龙的振奋药水不回血，因而不反转。反转致死会中断后续技能并进入补位。这些复合情形仍需实战核对。核验时看“使用药剂”阶段的流水，[圣甲·盖亚](https://api.seerapi.com/v1/soulmark/410)出招过后每回合末可能又回满。

## 242 只精灵的离线对战

打开「阵容与配招」，默认可从[完整名单](../data/roster/reserve.csv)中按名称或编号筛选。双方各选 1 至 6 只，第一只首发。可切回「标准版 · 24 只」。已保存的对局沿用原模式。

- 保留原有 24 只的结算脚本，另有 96 只来自[原双榜试验表](../data/roster/ranked120/trial.json)，121 只来自[扩展表](../data/roster/expansion.json)。两表的种族值、进阶、学习表、第五技能、技能面板和效果参数采用同一版 [SeerAPI](https://github.com/SeerAPI/api-data/tree/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data)。
- [神流](../data/roster/supplement.json)单独使用 SeerAPI ec2cf6bf 的远古超能系（134）、17 招和魂印 2183。新版试验回放带补充表版本和独立开场标记，旧版含波克尔的 242 只名单不能使用神流。
- 「配招」可以更换四个普通技能、独立第五技能、魂印及面板。试验配招按标签、先制、威力等推选，未核实正式服使用频率。龙琰的原标签全指向属性技，普通第四格保留一招直接攻击。金色提示和「查词条」列出缺失效果、编号及参数。相关词取自技能说明，只作查找用。
- 仅幻影蝶（2724）没有独立第五，保留四招。涉及第五剩余次数或系别的判断缺少第五时暂不加成。涂蝶的技能 38236 存在同号异名冲突，不可装备。
- 编号 12 已移出可选阵容。含该成员的旧版 165 和 242 只回放可按原记录复算。桌面版仅供回看，打开阵容编辑器时对应位置留空。
- 规则 15 下，218 只试验精灵的 3,355 个不同技能共列出 7,222 条普通效果，已有 7,216 条能匹配处理分支。6 条未实现，其中默认配招涉及 4 条。273 枚试验魂印仅部分实现，含[神流](../docs/shenliu.md)。查阅[逐项对照](../docs/SETTLEMENT.md)和[选池与缺项](../data/roster/README.md)了解已知边界。未实现项会跳过，未实现的属性招仍可能消耗 PP。
- 命令行新对战默认可以指定全部 242 只。纯标准阵容沿用标准格式，强制试验模式可加 `--experimental`。使用试验配置或读取试验回放时须显式加此参数。Python 的 `Match`、`Battle` 和 `catalog.data` 接口默认只接受标准池，完整池传 `experimental=True`。试验回放为 `seer-pvp-trial/1`，不得用于正式评测。
- 图鉴记录用于离线推演，能执行和复算不能证明正式服结算正确。[原双榜覆盖清单](双榜120覆盖.md)只对照当时的 120 只。可按下列命令生成全池缺项或重新导出资料。导入脚本只写新文件。

```powershell
python -B -m pvp --choose
python -B -m pvp --standard --list
python -B -m pvp --skills 厉魇魔王·咤克斯
python -B -m pvp --auto --left 3665,12 --right 4762,4950 --save 试验局.json
python -B -m pvp --experimental --replay 试验局.json
python -B -m tools.audit_trial
python -B -m tools.audit_trial --ranked120 --output pvp/双榜120覆盖.md
python -B -m tools.import_seerapi_trial ..\api-data\data\v1\sharded_data --output trial.new.json
python -B -m tools.import_seerapi_expansion ..\api-data\data\v1\sharded_data --output expansion.new.json
```

## 操作和核对

- 双方按引擎列出的合法动作手动选招，不会预选推荐动作。命令行直接回车选择列表第一项。
- 单方阵亡后，存活方在看到替补前锁定行动，哪怕对方只剩一只可换。替补登场后可选招，已锁定方提交 `wait`，再按正常先后手结算。锁定时不扣 PP。双方都阵亡时同时补位，双方都只有唯一替补时自动补位。登场再致死则继续处理。旧回放按归档模式复算。
- 双换先完成两方退场和位置切换，再触发登场效果。此目标规则来自玩家确认。规则 6 起双方主动换人或同时手动补位时，可在桌面或命令行指定先换方。Python 传 `switch_first=0` 代表我方先换，`1` 代表对方先换。未知时省略，主动双换暂按非房主先换，补位按待补列表顺序。该选择会写入当前步并参与复算。
- 帝皇之戎主副位分别保存体力和 PP，共占一格。行动期间主位阵亡由存活的副位接替。回合末异常等导致主位死亡时不再保留副位。玩家确认，第四招击败对手后获得的额外星皇仅提供回血，不新开三回合免控、不占格、不参与补位和存活计数。原阵容自带的星皇仍可出战。
- [巅峰 50 回合规则](https://wiki.biligame.com/seer/巅峰圣战)按存活精灵数判定，同数平局。自定义其他上限为练习截断，记作未决。规则 9 起在被击败后效果前锁定全灭结果。最后一只重生之翼的队友即使复活，也不会再触发补位。此时用 `settlement_alive` 读取判定人数，用成员 `hp` 核对后续变化。计数支持带有[黄金万象](https://api.seerapi.com/v1/glossary_entry/523)的观测阵容，持有者再多也只计入一只已阵亡的薇尔诗。试验池中，薇尔诗的魂印 2098 支持发放及消耗黄金万象。规则 6 的「无人生还」只在存活数判定时排除对方带有谋死标记的存活成员。两种标记重叠时的处理待核。

## 可视化推演

点击「回合记录」旁的「可视化推演」。按播放、暂停、上一步、下一步查看行动和结算，可选 0.5、1、2 或 4 倍速。拖动进度条或点左侧的阶段列表定位，右侧显示状态、触发记录和已跳过的试验项。鼠标悬停在上方可查看完整阵容。切换精灵或主副位时改用对应成员的体力，避免把两只精灵的体力差记作伤害。

- **示例 · 规则 4** 展示一场 3 对 3 的十回合离线试验对战，含帝皇之戎主副位接替、必暴与免疫、补位及回血。测试面板和动作固定，由引擎现场结算。
- **本局回放** 使用当前手动对战或已通过校验的模拟回放。每一步按原版本独立复算，阶段视图不会改写原局状态或随机流。
- **本局固定演示** 从已有进度继续，双方分别取合法动作列表的第一项，在独立副本上逐步生成后续行动。拨回进度只查看已生成记录。另存回放会保存该模式下已完成结算的全部步骤，含已生成但尚未播放完的部分。要更改动作，回到文字模拟器选招。

## 逐击记录和回放

勾选「逐击明细」查看分段、护盾、护罩、辛分担、免疫、恢复与合计净扣血。正数表示扣血，负数表示回血。明细中的伤害请求值可能高于实际扣血。复活等连带效果的合计已去重。

保存的 `seer-pvp-offline/2` JSON 按决策记录，包含开局和每一步的阶段、魂印处理入口、效果条件、实际抽取的随机值、PP 变更、体力账目和双方快照。字段详见 [ledger.py](ledger.py) 和 [trace.py](trace.py)。`timeline` 中的 hook 表示引擎调用了处理函数，是否满足效果条件需看 `rules` 及实际状态。执行者与接收者按双方、位置、编号和主副位区分。技能原语覆盖范围可查 [primitives.py](primitives.py)，特殊机制仍有专属脚本。

「打开回放」从阵容和种子重算，遇到首个不一致的步骤会显示字段路径和两边读数，不会用保存值覆盖结果。战报和明细属于裁判信息，不能直接作为单侧策略输入。

标准和试验对局都在 `setup.rules_version` 记录结算规则版本。新局使用规则 15，调整连击、禁止附加、致死响应、汲取和神流下场等结算。[复查表](../docs/MECHANICS_REFERENCES.md#规则-15-的改动和对照结果)列出适用条件与未决项。支持自选库存与药剂，扩展池支持单招穿限、临时攻防等级换算、按实际比例忽略双防和消回合反制等机制。规则 2 至 14 的回放保留原有的技能和魂印覆盖范围。没有版本字段的旧记录按规则 1 复算。更早的 `seer-pvp-offline/1` 文件另保留当时的自动补位、双换和练习上限模式。未知版本或复算差异会报错。

窗口标题标有「旧版规则」时，撤销、重开和继续对战都沿用该版本。「查词条」中的接入说明也随当前回放切换。要体验本版改动，请通过「阵容与配招」新开一局。

## 词条查询

「查词条」默认为我方选中的技能。可切换到对方，或选择编号类型并输入 ID。选中换人或等待时默认显示该方当前魂印。技能、技能效果、魂印、魂印 EID 和术语分属不同编号体系。「术语链接」提供可复制的网址，需联网查看释义。

[SeerAPI](https://github.com/SeerAPI) 社区整理了[三端客户端配置](https://github.com/SeerAPI/config-sources)与[结构化分片](https://github.com/SeerAPI/api-data/tree/main/data/v1/sharded_data)。在公开仓库和 [API 目录](https://api.seerapi.com/v1/)中未找到淘米服务器的结算代码或可调用的战斗接口。对局离线加载[战斗表](../data/roster/ranked120/combat.json)和[效果表](../data/roster/ranked120/effect_refs.json)，依靠本地引擎调度。查询结果会区分面板、已接入的词条和仅供核对的索引。

### 标准池接入范围

| 项目 | 使用的源数据 | 仍由本地决定的部分 |
| --- | --- | --- |
| 技能面板 | 24 只精灵的 463 个不同技能，类别、系别、威力、PP、命中、先制、必中、暴击率 | 学习列表与第五格归属。属性技的空暴击率在计算中视为零 |
| 克制 | 26 个单系的 676 项有向倍率和 139 种系别组合 | 双系合并与本系判定按[客户端帮助 1 至 5](https://github.com/SeerAPI/config-sources/blob/c7a4b0b74afe69c342004e6db39cda0afedd3b2a/unity/helper.json#L4-L57)计算 |
| 技能效果 | [默认 120 招](peak_terms.py) 有 465 条效果，其中 365 条带参、100 条无参。再加旧配招独有的 23 招、备选的 15 招，共 158 招、575 条效果，其中 449 条带参 | 每条带参效果至少有一处读取，未必能解释数组中每个位置。无参项靠效果编号、触发标签和本地规则执行。未将所有可学技能等同于已核实的常用招式 |
| 魂印 | 29 个可选魂印均核对归属和 EID，15 个使用 EID 中能确认语义的数值，包括东辉、混元天尊、瀚宇星皇和混沌魔君索伦森 | 所有触发条件仍需本地实现。其余 14 个只给出 `[1,0]` 或 `[0,0]`，例如[帝皇之戎 2149](https://api.seerapi.com/v1/soulmark/2149)的 EID 2552 没有提供双人切换、反伤、蓄势等逻辑 |

技能的 `analyze_info` 前缀补充了 513 种效果的标签。475 种标为命中，33 种标为固有，3 种标为复合，另 2 种无标签。标签只表示客户端分类。现阶段在戎和东辉等已核对分支中区分命中失效与固有效果。例子是[钺·破夜黎明](https://api.seerapi.com/v1/skill/38567)的命中增伤 2588 和固有回血 2589。复合和未标注项不自动推断时机。

### 结算依据与保留假设

- [客户端帮助 171 至 181](https://github.com/SeerAPI/config-sources/blob/c7a4b0b74afe69c342004e6db39cda0afedd3b2a/unity/helper.json#L1880-L1990)给出了伤害流程。本轮校正了部分普通增减伤的相加、额外提升的独立相乘，以及固定减免、比例减免、限伤、抵挡、转化和护盾的先后。索伦森抵挡保留命中效果，玩家确认同一次抵挡覆盖本招所有攻击段，固伤等命中效果仍能触发。以东辉第五为例，[回归用例](../tests/pvp/test_pvp_soul_terms.py)还会检查盾和转化次数未被消耗。
- 帮助 172 的简式缺少现有基础计算中的除以 50，且未列随机区间与取整。沿用 [base_damage](catalog.py) 的 100 级近似公式和 217 至 255 的浮动整数。帮助 173 提及的二次重算尚未覆盖所有技能。不得把这些假设当作已核实的服务器流程。
- [帮助 82](https://github.com/SeerAPI/config-sources/blob/c7a4b0b74afe69c342004e6db39cda0afedd3b2a/unity/helper.json#L895-L910)用于同先制、同速时随机先手。[战斗阶段结束](https://api.seerapi.com/v1/glossary_entry/317)按行动顺序，[回合结束](https://api.seerapi.com/v1/glossary_entry/330)按被挑战方优先。模拟器将房主映射为被挑战方，保留 `--tie-break host --turn-end-order initiative` 做旧口径对照。旧回放优先采用记录的模式。
- 待实战核对 [星火 738](https://api.seerapi.com/v1/skill_effect_type/738) 对 [静默 1861](https://api.seerapi.com/v1/skill_effect_type/1861) 的影响。当前按攻击伤害和命中效果受抑制处理，单凭星火不会触发整招无效补偿。核对时应确认东辉先用属性技、下回合使用静默，并排除另有攻击免疫。观察戎的回合效果是否被消除以及是否沉默 3 回合。模拟器逐击记录会标为待核对。
- [钺·破夜黎明 2588](https://api.seerapi.com/v1/skill_effect_type/2588)按玩家确认，首次登场先手增伤 200%，以后每次再登场减少 25 个百分点，最低 100%。同一次登场重复用招不再递减。钺主位的 50% 另加，因此首次在无其他修正时为基础伤害的 3.5 倍。
- [失明 18](https://api.seerapi.com/v1/glossary_entry/18)触发时，普通攻击未命中，必中攻击失去攻击伤害和命中效果。[转化 310](https://api.seerapi.com/v1/glossary_entry/310)跳过附加异常的反弹和免疫响应。流血转诅咒、星执异常转换未明示持续时间时暂按 1 回合处理。[反弹 409](https://api.seerapi.com/v1/glossary_entry/409)禁止重复反弹。
- [蚩庸之锁 277](https://api.seerapi.com/v1/glossary_entry/277)比魂印修订说明更详细，米斯蒂克离场后锁仍限制攻击附加异常与弱化。[宁界之律 487](https://api.seerapi.com/v1/glossary_entry/487)的普通减伤先加算，再乘[琼华之庇 488](https://api.seerapi.com/v1/glossary_entry/488)的额外减伤。满五层保护场下体力和 PP。
- 其余待核项包括圣甲·盖亚反击取当回合累计攻击伤害还是致死一击、武道回血的具体时点、雷辰非标准连线和镜像争夺、帝皇铠甲一次登场多项未触发的累计、帝录天锋重复触发次数、萨特克制系数的级数、武心婵解放时机、乾坤破灵阵的随机异常池。现用当回合累计、战斗阶段结束回血、尽可能连成ㄣ、同次累计、按登场计次、克制系数取整、命中解放以及现有控场池，仍须实战区分。

### 离线更新与复核

#### 下载全部分片并逐招复算

在源码根目录运行[分片核对工具](../tools/seerapi_snapshot.py)。首次下载固定的 [SeerAPI 数据提交](https://github.com/SeerAPI/api-data/tree/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data) 需要支持 `clone --revision` 的 Git，本次在 Git for Windows 2.51 上验证。已有缓存时保留路径变量，跳过带 `--fetch` 的命令。下载目录和输出文件都不会覆盖已有路径。

```powershell
$src = '.cache/seerapi/4c7b35c4/data/v1/sharded_data'
python -X utf8 -B -m tools.seerapi_snapshot $src --fetch 4c7b35c49228fe433658b2287ccb80e8ae56ad65
python -X utf8 -B -m tools.seerapi_snapshot $src --simulate --output .cache/seerapi/check.json
```

省略 `--fetch` 时完全离线。工具下载的缓存会按 `source-manifest.json` 逐文件重验。独立检出的上游目录没有该清单，报告中 `commit` 留空。只看新数据时可省略 `--simulate`，保留 `--output`。模拟前会重建并比较已发布的战斗表和试验表，检查技能效果顺序、参数、隐藏效果与魂印映射。数据不一致时停止，不替换项目内的表。

| JSON 字段 | 如何解读 |
| --- | --- |
| `effect_types` | 按效果编号查模板、声明的参数个数、引用次数和不同技能数。技能和效果的双向引用按重复次数核对。 |
| `argument_issues` | 每项依次为技能编号、从 1 开始的词条位置、效果编号、声明的参数个数、原始参数。可能包括重复参数组。 |
| `soul_without_effect`、`soul_argument_issues` | 前者列出缺少映射的魂印编号，后者依次为魂印编号、EID、声明的参数个数、原始参数。 |
| `trial.by_effect` | 仅统计扩展池。按效果编号查每次出现的技能编号、位置、参数和当前规则是否接入。相同编号在不同技能上的支持情况可能不同。 |
| `simulation.results` | 每只精灵的每个可选技能分别对战使用「影球」和「电光火石」的幻影蝶。记录实际出招、顺序、结算后体力、明确触发的效果编号及已知缺项。 |

每场使用固定种子与测试面板，以合法动作出招，保存临时回放并复算，检查随机状态及体力流水。武心婵先消耗鳞片再用第五。幻影蝶的魂印尚未实现，测试面板不代表正式服配置。`skipped` 仅列本次我方试验技能的已知缺项，标准池该字段为 `null`。`triggered` 只统计当次有明确触发记录且归属于该精灵和技能的效果编号，重复编号去重。未记录、未触发和未实现须分别核查。结果仅供离线回归，不计入正式评测或训练。

例如，在 PowerShell 7 查看效果 1304 的定义和每个扩展池技能实际传入的参数。

```powershell
$report = Get-Content -LiteralPath .cache/seerapi/check.json -Raw -Encoding utf8 | ConvertFrom-Json -AsHashtable
$report.effect_types['1304']
$report.trial.by_effect['1304'] | ConvertTo-Json -Depth 5
```

#### 审核和更新已接入的数据

在独立目录检出 `SeerAPI/api-data` 后，使用[导入脚本](../tools/import_seerapi_combat.py)生成新文件。脚本只读取本地分片，按数值 ID 排序，检查技能资源版本、名称、词条序列、实参、隐藏效果、标签冲突和克制矩阵。技能分片的版本变化时，须先复核 `effect_refs.json`，避免混用版本。

```powershell
python -B tools/import_seerapi_combat.py ..\api-data\data\v1\sharded_data --output combat.new.json
git diff --no-index -- data/roster/ranked120/combat.json combat.new.json
python -B -m tools.audit_peak
python -B -m tools.audit_peak --source ..\api-data\data\v1\sharded_data
python -B -m unittest discover -q
```

[配招检查](../tools/audit_peak.py)可独立扫描源码中的参数读取位置。指定 `--source` 时另与 SeerAPI 技能和魂印分片比对。启动时会核对配招、面板、词条顺序、实参、标签、异常编号表以及魂印所属精灵与 EID。版本变更时先审核受影响的脚本和用例，再更新 [REVIEWED](peak_terms.py) 中对应签名。参数读取检查和随机对战都不能证明执行逻辑符合正式服。

逐项确认差异后再替换战斗表并重新运行测试。新回放写入五张源表的资源版本，复算遇到不同版本会报告字段。旧回放没有该字段时仍逐步比较。独立核对直接读取标准池原始图鉴 477 行，再检查标准池额外 9 个强化技能的效果序列，避免将战斗表与自身比较。

技能映射值按来源顺序保存为 `[[效果编号, 参数数组], ...]`。魂印映射值为 `[EID, 参数数组]`。隐藏效果另列。举例说，[技能 38567](https://api.seerapi.com/v1/skill/38567) 的第二条效果 2588 参数为 `[200, 1, 25, 100]`。更新数据时需同时核对技能归属、版本、强化形态和实战表现。表中空数组表示来源未列普通效果。

### 本次数据范围和复查方法

原双榜表之外的[扩展表](../data/roster/expansion.json)新增 646 个独立技能、58 枚魂印。完整池可装备 2,618 招，冲突编号 38236 只保留查询。下列核对数字仅指原双榜表。

2026-12-27 快照覆盖本项目双榜 120 图鉴和增补技能，共 1,973 个技能编号、155 个魂印编号。1,814 个技能带非空普通效果，去重后有 1,393 个技能效果编号。魂印对应 149 个不同 EID。24 宠的 120 个默认配招位均有普通效果编号。计算覆盖率时不把仅有图鉴记录的词条计为已实现。

1. 从 [技能分片目录](https://github.com/SeerAPI/api-data/tree/main/data/v1/sharded_data/skill) 和 [魂印分片目录](https://github.com/SeerAPI/api-data/tree/main/data/v1/sharded_data/soulmark) 的 `id-index.json` 读取 `by_id`，按分片路径找到记录。索引文件头保存了两个 `resource_hash` 以区分数据版次。
2. 核对 `id` 和名称，按原顺序保留 `skill_effect[].effect.id`、`skill_effect[].args`，单独列出 `hide_effect.id`。魂印取 `effect.effect.id` 和 `effect.effect_args`。可与 [SeerAPI 模型定义](https://github.com/SeerAPI/seerapi/tree/main/packages/seerapi-models/seerapi_models) 对照。
3. 与本地 1,955 个图鉴技能交叉核对，17 项补得原表未列的普通效果。另有一项不同名的同号记录。编号 38236 在 [BWIKI](https://wiki.biligame.com/seer/技能:38236) 和本地图鉴中是「混色」，在 [SeerAPI 的对应快照](https://github.com/SeerAPI/api-data/blob/main/data/v1/data/skill/38236/index.json) 是「太息」。查询页标出冲突并保留两种来源，反查按 SeerAPI 单一来源进行。此项不在 24 宠池。
4. 新增或更新词条时，先执行 `python -B -m unittest tests.pvp.test_pvp_terms`。技能描述和资料修订只用于找出差异，不会自动改写战斗规则。

## 运行示例

不加参数时双方由用户选择。`--auto` 只用于固定演示，不对可选动作打分。

在项目根目录用 Python 3.12 运行。Windows 打包版可将下面命令的 `python -B -m pvp` 替换为 `赛尔号战局看板.exe --pvp`。

```powershell
python -B -m pvp --auto --trace --save 本局.json
python -B -m pvp --replay 本局.json --trace
python -B -m pvp --terms skill 38567
python -B -m pvp --terms effect 2588
python -B -m pvp --terms soul 2149
python -B -m pvp --terms eid 2552
python -B -m pvp --terms glossary 523
python -B -m pvp --audit
```

## 正式服证据边界

[录像说明和时间点](../replays/结算核对.md)记录了归山老犬实战的独立读数。每个片段从自己的可见状态重新开始。第 6 回合核对「狂浪之心」消强与随机清空数量，不强求随机命中录像里的同一对技能。只用受击前后的稳定百分比和净扣血约束体力上限，换人或治疗后重新取端点。第 6 至 8 回合来自同一局，不能当作三局独立胜负样本。取整和回血分项仍需新的外部证据。
