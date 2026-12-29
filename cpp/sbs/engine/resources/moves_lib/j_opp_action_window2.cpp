// Modified by twangrbag for DeepSee R Training (2026).
#include "limited_skill.h"
#include <utils/sbs_rand.h>

//
// 家族语义（effect_info 模板即权威；切片脚本核算 2026-10-04）：
//   1118 [rounds,chance,anomaly,down]
//     "{0}回合内对手若使用攻击技能则{1}%{2}，若使用属性技能则全属性-{3}"
//     —— 对手行为二分窗（J97 口径：窗条目挂**对手名下**，对手 after-action 结算）：
//     攻击技分支 roll_percent({1}) → apply_anomaly_checked(对手,{2})（申报制）；
//     属性技分支 → 对手六槽（含命中）逐项 stat_drop {3} 级（749/938 同款、各查免弱）。
//     行为分类 = executed_skill_this_round + executed_skill_is_attack（判据统一
//     §四点五：ws.skill_type_view 实际物化类型，替换技/变型技正确；先分类后掷骰，
//     属性技分支不耗 rand）。
//   1089 [rounds,kinds] "{0}回合内对手使用攻击技能后随机附加给对手{1}种异常状态"
//     —— 同窗攻击技分支：**随机不重复**抽 {1} 个官方异常码（0..9）逐个申报
//     （apply_anomaly_checked chance=100——模板无概率字样；落地由异常系统幂等）。
//
// 载体切片（unity 库 side_effect.arg_count 切分 10+10=20 全载体自洽、零剩余）：
//   1118 [rounds,chance,anomaly,down] ×10：全 [3,100,X,1]（主干确定档）
//     纯链：废油瓦斯 37271 [3,100,10,1]（特140，码 10）
//   1089 [rounds,kinds] ×10：[3,1]×3、[3,2]×5、[4,1]×1、[3,2]…全属性技载体
//     （伴生全已实现；场景取 大海守望 25616 [3,1] / 灵魂绝响 25287 [3,2]，
//     异常**计数**断言免种子校准）
//
// 动工前置三查（2026-10-04 复核工单结论）：①内核 grep 2 id 无行为硬编码

// 先例：J97 1372（对手行为窗挂对手名下）、判据统一 §四点五（executed_* 分类）、
//   749/938（全属性逐槽 stat_drop）、J3 申报制。
// 场景回归：test/scenario/scenario_2510_opp_action_window2.cpp（号段 2510-2519）。

#include "common.h"
#include "foe_bound.h"

#include <abnormal-system/abnormal-types.h>

namespace {

// 对手行为二分 tick：攻击技→概率异常；属性技→全属性降（1118 专用载荷）。
EffectResult j160_1118_tick(BattleContext* ctx, const EffectArgs& args) {
    if (!ctx || !args.int_args || args.int_count < 6 || !g_core
        || !g_core->stat_drop || !g_core->apply_anomaly_checked) {
        return EffectResult::kOk;
    }
    const int self = args.int_args[0];       // 窗主（施放方）
    const int opp = args.int_args[1];        // 行为方（窗条目挂其名下）
    const int chance = args.int_args[2];
    const int anomaly = args.int_args[3];
    const int down = args.int_args[4];
    (void)self;
    if (!executed_skill_this_round(ctx, opp)) {
        return EffectResult::kOk;   // 对手本回合没出手（被控/NONE）
    }
    if (!executed_skill_is_attack(ctx, opp)) {
        for (int i = 0; i < BattleContext::kAbilityLevelSlotCount; ++i) {
            (void)g_core->stat_drop(ctx, opp, i, down, 1 - opp);   // 全属性-{down}
        }
        return EffectResult::kOk;
    }
    (void)g_core->apply_anomaly_checked(ctx, opp, anomaly, random_anomaly_duration(),
                                        1 - opp, chance, ChanceSource::Skill);
    return EffectResult::kOk;
}

// ── 1118 —— 对手用攻击技则{1}%{2}，用属性技则全属性-{3}（{0} 回合窗）──
EffectResult effect_1118_opp_action_branch_window(BattleContext* ctx, const EffectArgs& args) {
    EFFECT_ARG_GUARD(ctx != nullptr, 1118, args, "需要 ctx");
    EFFECT_ARG_GUARD(args.int_args != nullptr && args.int_count >= 6, 1118, args,
                     "1118 布局=[owner,target,rounds,chance,anomaly,down]");
    const int self = args.int_args[0];
    const int opp = args.int_args[1];
    EFFECT_ARG_GUARD(self >= 0 && self <= 1 && opp >= 0 && opp <= 1 && opp != self, 1118,
                     args, "需要 owner/target ∈ {0,1}");
    EFFECT_ARG_GUARD(args.int_args[2] > 0 && args.int_args[3] > 0 && args.int_args[5] > 0,
                     1118, args, "需要 回合/概率/降级 > 0");
    EFFECT_ARG_GUARD(is_valid_abnormal_status_id(args.int_args[4]), 1118, args,
                     "异常码越界（≤43）");
    for (const State st :
         {State::BATTLE_FIRST_AFTER_ACTION, State::BATTLE_SECOND_AFTER_ACTION}) {
        // 挂在受术者的行动后，首回合由施放者的先后手决定。
        foe_bound::round(ctx, self, st, 1118, args.int_args[2],
                              ctx->round_effect_start_round(self, args.int_args[2]),
                              {self, opp, args.int_args[3], args.int_args[4],
                               args.int_args[5], 0},
                              &j160_1118_tick);
    }
    return EffectResult::kOk;
}

// 随机不重复抽 n 个官方异常码 0..9 逐个申报（1089）。
void j160_random_anomalies(BattleContext* ctx, int target, int actor, int n) {
    if (!g_core || !g_core->apply_anomaly_checked || n <= 0) {
        return;
    }
    int picked[10] = {};
    int count = 0;
    int guard = 0;
    while (count < n && guard < 200) {   // 不重复抽 0..9；guard 防死循环（n≤10）
        ++guard;
        const int code = choose_skill_range(*ctx, 1089, 0, actor, target, 0, 9);
        if (picked[code]) {
            continue;
        }
        picked[code] = 1;
        ++count;
        (void)g_core->apply_anomaly_checked(ctx, target, code, random_anomaly_duration(),
                                            actor, 100, ChanceSource::Skill);
    }
}

// ── 1089 tick —— 对手用攻击技后随机附加 {kinds} 种异常 ──
EffectResult j160_1089_tick(BattleContext* ctx, const EffectArgs& args) {
    if (!ctx || !args.int_args || args.int_count < 4 || !g_core
        || !g_core->apply_anomaly_checked) {
        return EffectResult::kOk;
    }
    const int self = args.int_args[0];
    const int opp = args.int_args[1];
    // 用招已触发本击响应。途中断回合只断后续攻击，离场及致死则本击也失效。
    if (ctx->watcher_valid_id[self] != args.int_args[3] ||
        ctx->getPet(self).hp <= 0 || ctx->getPet(opp).hp <= 0) {
        return EffectResult::kOk;
    }
    const int kinds = args.int_args[2];
    if (!executed_skill_this_round(ctx, opp)) {
        return EffectResult::kOk;
    }
    if (!executed_skill_is_attack(ctx, opp)) {
        return EffectResult::kOk;   // 属性技无后缀（模板只写"使用攻击技能后"）
    }
    j160_random_anomalies(ctx, opp, self, kinds);
    return EffectResult::kOk;
}

// ── 1089 —— {0}回合内对手使用攻击技能后随机附加给对手{1}种异常 ──
EffectResult effect_1089_opp_attack_random_anomalies(BattleContext* ctx, const EffectArgs& args) {
    EFFECT_ARG_GUARD(ctx != nullptr, 1089, args, "需要 ctx");
    EFFECT_ARG_GUARD(args.int_args != nullptr && args.int_count >= 4, 1089, args,
                     "1089 布局=[owner,target,rounds,kinds]");
    const int self = args.int_args[0];
    const int opp = args.int_args[1];
    EFFECT_ARG_GUARD(self >= 0 && self <= 1 && opp >= 0 && opp <= 1 && opp != self, 1089,
                     args, "需要 owner/target ∈ {0,1}");
    EFFECT_ARG_GUARD(args.int_args[2] > 0 && args.int_args[3] > 0 && args.int_args[3] <= 10,
                     1089, args, "需要 回合 > 0 且 种数 ∈ [1,10]");
    // 格劳恩斯(觉) M2-4 / 3407-gelaonsi.mjs：绑定自身。施放者持有整个
    // 回合窗，离场即失效。对方换人不影响它。先手含当轮，后手从下轮起。
    const int rounds = args.int_args[2];
    const int start = ctx->round_effect_start_round(self, rounds);
    // 只让施放者持有一份可断的计时状态。监听器只读它，不另计回合或新增公开状态。
    ctx->rule_center_.grant_carrier(self, 1089, rounds, start, EffectScope::ON_STAGE,
                                    ctx->round_effect_valid_id[self]);
    limited_skill::watch(ctx, self, 1089, EventType::EVENT_SKILL_USED, WatcherScope::ON_STAGE, 0,
        [self, opp, start, kinds = args.int_args[3]](BattleContext* c, const BattleEvent& ev) {
            if (c->roundCount < start) return false;
            if (!c->rule_center_.has_carrier(self, 1089, c->roundCount)) return true;
            if (ev.actor != opp) return false;
            // 使用与命中不同。沿用行动后时点再判实际技能类型，保留未命中的响应。
            // 行动只结算一次，不给攻击方增加可断的回合窗。
            const State st = c->is_second_mover(opp) ? State::BATTLE_SECOND_AFTER_ACTION
                                                    : State::BATTLE_FIRST_AFTER_ACTION;
            Effect e(1089, 0, opp, 0, EffectArgs(std::vector<int>{
                self, opp, kinds, c->watcher_valid_id[self]}), &j160_1089_tick);
            auto task = std::make_unique<ContinuousEffect>(e, st, opp, 1, c->roundCount);
            task->source_id_ = 1089;
            task->once_ = true;
            c->register_skill_effect(st, opp, std::move(task));
            return false;
        });
    return EffectResult::kOk;
}

}  // namespace

SKILL_EFFECT(1118, effect_1118_opp_action_branch_window);
SKILL_EFFECT(1089, effect_1089_opp_attack_random_anomalies);
