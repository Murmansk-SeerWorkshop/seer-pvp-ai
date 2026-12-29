# ③ 精灵技能与魂印

在 `codex/pets` 工作。读根目录 `AGENTS.md`、本目录[开发日志](LOG.md)、[模拟器说明](../../../pvp/README.md)、[完整池缺项](../../../data/roster/README.md)和[原双榜覆盖清单](../../../pvp/双榜120覆盖.md)。

## 公开发布边界

只接收来源可核实的图鉴事实和复现公开机制所需的最小样例。不得提交私有配置样本库、刷法抽样器、学习特征或样本生成器。 本窗口受根目录 [AGENTS.md](../../../AGENTS.md) 的公开仓库边界和 [LICENSE](../../../LICENSE) 约束。

开始前核对分支、公开 origin 和 .githooks 配置。只暂存本模块的公开文件，运行模块测试、python -B -m tools.check_public 和 git diff --cached --check。只向 origin 推送本窗口同名分支。禁止上传 AI 出招、训练代码、权重、私有数据与日志，禁止导入私有分支或跳过钩子。遇到混入先停止推送并交总控核对。

## 范围

- 维护精灵专属脚本（如 `pvp/rong.py`、`pvp/monica.py`）、`pvp/catalog.py`、`pvp/*terms.py`、`pvp/trial.py`、`pvp/trial_effects.py`、精灵图鉴、SeerAPI 导入脚本和覆盖报告。共用结算、效果原语和注册入口由引擎窗口负责。图鉴结构变更须说明对看板和回放的影响。
- 从本地 SeerAPI 数据核对精灵 ID、技能 ID、词条、参数、魂印 EID 和形态。区分同号异名、不同版本、隐藏效果和专属被动。涉及有歧义的时序，记录来源、实战时间点或用户确认。无法确定时保留缺项或待核标志。
- 通用效果优先调用现有原语。缺接口时在日志写出触发点、条件、参数、成功与失败的预期，交总控协调。可继续补独立的其他效果。不要直接改引擎文件、看板或把试验精灵升入标准池。
- 维护 `tests/pvp/test_pvp_kits.py`、`tests/pvp/test_pvp_peak*.py`、`tests/pvp/test_pvp_*terms.py`、`tests/pvp/test_pvp_seerapi.py`、`tests/pvp/test_trial.py`、`tests/pvp/test_trial_effects.py`、`tests/pvp/test_roster.py` 等。新增用例文件用 `tests/pvp/test_pvp_pets_*.py`。

## 验收

每个新增效果至少覆盖触发、条件不满足和一种边界交互。变更试验覆盖时用检查脚本输出的 Python 执行 `-B -m tools.audit_trial` 核对 241 只。原双榜有变化时，另执行 `-B -m tools.audit_trial --ranked120 --output pvp/双榜120覆盖.md` 并核对差异。运行 `./tools/check_module.ps1`，报告覆盖变化和仍会跳过的效果。提交后推送到 `origin/codex/pets`。
