// Modified by twangrbag for DeepSee R Training (2026).
#include <utils/sbs_rand.h>

//
// 家族语义（effect_info 官方模板即权威）：
//   629（arg_count=2）"消除{0}状态，消除成功下回合自身先制+{1}"
//   1495（arg_count=2）"反转对手能力提升状态，反转成功则{0}%令对手随机{1}个技能PP值归零"
//
// 实现口径：
//   - 629 的 param[0] 是 param_type 10（0 对手能力提升、1 自身能力下降）。
//     仅在实际消除时给下一轮先制。
//   - 1495 = stat_boost_reversal 门（J99 778 同款 == REVERSED）→ roll_percent({0})
//     → Fisher-Yates 洗牌取前 {1} 槽 pp_zero_slot（1235/1441 同款本地实现）。
//
// 载体切片（unity 库 json_each 精确匹配 14/13=27；顺序切分 side_effect.arg_count
// 全载体自洽、零剩余，脚本核算 2026-10-03）：
//   629 [状态码,先制]：分散（纯链 瞬迅风牙 16327 [0,1] 物90——消除对手能力提升(0) +1 先制）
//   1495 [概率,槽数]：{100,2} 分散（场景载体 欺诈幻影 33860 [1495,594✓]|[100,2]——
//     594 已实现良性）
//

// ②effect_meta 无行 ③moves_lib/custom overrides 无注册——真缺口。
// 先例：resistance 路径 set_abnormal_status_end_round（battle_primitives [4]）、
//   1204（NextRounds 先制 tick，J18）、778/1110（reversal 门）、1441（洗牌PP归零）。
// 场景回归：test/scenario/scenario_1990_cleanse_prio_reversal_pp.cpp（1990 号段）。

#include "common.h"

namespace {

// 随机挑 want 个不同技能槽 PP 归零（1235/1441 同款洗牌本地实现）。
void j105_zero_random_pp_slots(BattleContext* ctx, int target, int want, int actor) {
    if (!ctx || !g_core || !g_core->pp_zero_slot || want <= 0) {
        return;
    }
    constexpr int kN = 5;   // 技能槽固定 5（elf-pet.h std::array<Skills, 5>）
    int slots[kN] = {0, 1, 2, 3, 4};
    for (int i = kN - 1; i > 0; --i) {
        std::swap(slots[i], slots[choose_skill_range(*ctx, 1495, 1, actor, target, 0, i)]);
    }
    for (int k = 0; k < want && k < kN; ++k) {
        (void)g_core->pp_zero_slot(ctx, target, slots[k], actor);
    }
}

// ── 629 —— 消除{0}状态，消除成功下回合自身先制+{1} ──
// int_args = [owner, target, kind, prio]（args_num=2）。
EffectResult effect_629_cleanse_prio(BattleContext* ctx, const EffectArgs& args) {
    EFFECT_ARG_GUARD(ctx != nullptr, 629, args, "需要 ctx");
    EFFECT_ARG_GUARD(args.int_args != nullptr && args.int_count >= 4, 629, args,
                     "629 布局=[owner,target,状态码,先制]");
    const int owner = args.int_args[0];
    const int opp = args.int_args[1];
    const int kind = args.int_args[2];
    const int prio = args.int_args[3];
    EFFECT_ARG_GUARD(owner >= 0 && owner <= 1 && opp >= 0 && opp <= 1 && owner != opp,
                     629, args, "需要 owner/target ∈ {0,1}");
    EFFECT_ARG_GUARD(kind == 0 || kind == 1, 629, args, "需要 param_type 10");
    EFFECT_ARG_GUARD(prio > 0, 629, args, "需要 先制 > 0");
    const int cleared = kind == 0 ? g_core->clear_stat_boosts_as(ctx, opp, owner)
                                  : g_core->clear_stat_drops(ctx, owner);
    if (cleared <= 0) return EffectResult::kOk;
    // 下回合自身先制 +{1}（1204 通道）。
    register_next_rounds_effect(ctx, State::BATTLE_FIRST_MOVE_RIGHT, owner, 629,
                                /*rounds=*/1, {owner, prio},
                                [](BattleContext* c, const EffectArgs& a) -> EffectResult {
                                    if (!c || !a.int_args || a.int_count < 2) {
                                        return EffectResult::kOk;
                                    }
                                    c->ws.preemptive_level[a.int_args[0]] += a.int_args[1];
                                    return EffectResult::kOk;
                                });
    return EffectResult::kOk;
}

// ── 1495 —— 反转对手能力提升状态，反转成功则{0}%令对手随机{1}个技能PP值归零 ──
// int_args = [owner, target, chance, slots]（args_num=2）。
EffectResult effect_1495_reversal_pp_zero(BattleContext* ctx, const EffectArgs& args) {
    EFFECT_ARG_GUARD(ctx != nullptr, 1495, args, "需要 ctx");
    EFFECT_ARG_GUARD(args.int_args != nullptr && args.int_count >= 4, 1495, args,
                     "1495 布局=[owner,target,概率,槽数]");
    const int owner = args.int_args[0];
    const int opp = args.int_args[1];
    const int chance = args.int_args[2];
    const int slots = args.int_args[3];
    EFFECT_ARG_GUARD(owner >= 0 && owner <= 1 && opp >= 0 && opp <= 1 && owner != opp,
                     1495, args, "需要 owner/target ∈ {0,1}");
    EFFECT_ARG_GUARD(chance > 0 && slots > 0, 1495, args, "需要 概率/槽数 > 0");
    if (!g_core || !g_core->stat_boost_reversal || !g_core->pp_zero_slot) {
        return EffectResult::kOk;
    }
    if (g_core->stat_boost_reversal(ctx, opp) != StatReversalResult::REVERSED) {
        return EffectResult::kOk;   // "反转成功"门槛
    }
    if (roll_skill_percent(*ctx, 1495, 0, owner, opp, chance)) {
        j105_zero_random_pp_slots(ctx, opp, slots, owner);
    }
    return EffectResult::kOk;
}

}  // namespace

SKILL_EFFECT(629, effect_629_cleanse_prio)
SKILL_EFFECT(1495, effect_1495_reversal_pp_zero)
