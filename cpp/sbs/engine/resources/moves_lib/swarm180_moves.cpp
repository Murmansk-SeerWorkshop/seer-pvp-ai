// 180 组三只新载体，海瑟薇的五招复用已有词条。数值依 effect_info、moves。
#include "limited_skill.h"
#include "foe_recovery.h"
#include "add09_carrier.h"
#include "swarm180_flower.cpp"

namespace {
using C = BattleContext;
using A = const EffectArgs &;
using R = EffectResult;
constexpr auto ok = R::kOk;
void armor(C *ctx, int s, int id, int count) {
    g_core->seal_skill(ctx, s, 1 - s, id, false, true, count, 0, true, -1, EffectScope::ON_STAGE, false, 100,
                       false);
}
R poison(C *ctx, A a) {
    EFFECT_ARG_GUARD(ctx && a.int_args && a.int_count >= 7, 1569, a,
                     "施放方、对手、概率、寄生、增伤次数、自身异常、免攻次数");
    const auto v = a.int_args;
    const int s = v[0], t = v[1];
    if (anomaly_triggered(g_core->apply_anomaly_checked(ctx, t, v[3], random_anomaly_duration(), s, v[2],
                                                        ChanceSource::Skill))) {
        // 出招才消耗一次。属性、换下、空过不能误用增伤。
        ctx->getPet(s).on_stage_storage[1800004] = v[4];
        limited_skill::watch(ctx, s, 1569, EventType::EVENT_SKILL_USED, WatcherScope::ON_STAGE, 0,
                             [s](C *b, const BattleEvent &e) {
                                 if (e.actor != s || e.used_attribute)
                                     return false;
                                 auto &n = b->getPet(s).on_stage_storage[1800004];
                                 b->ws.damage_add_pct[s] += 100;
                                 int left = any_int_or(n) - 1;
                                 n = left;
                                 return left <= 0;
                             });
    } else {
        g_core->apply_anomaly_checked(ctx, s, v[5], random_anomaly_duration(), s, 100, ChanceSource::Skill);
        armor(ctx, s, 1569, v[6]);
    }
    return ok;
}
R equalLevels(C *ctx, A a) {
    EFFECT_ARG_GUARD(ctx && a.int_args && a.int_count >= 2, 1982, a, "施放方、对手");
    for (int i = 0; i < 6; ++i)
        if (ctx->ability_levels[0][i] != ctx->ability_levels[1][i])
            return ok;
    ctx->ws.damage_add_pct[a.int_args[0]] += 100;
    return ok;
}
R restore(C *ctx, A a) {
    auto v = a.int_args;
    for (int i : {2, 3, 4})
        if (v[i + 1] > 0 && ctx->ws.view_levels[v[0]][i] == -v[i + 1])
            ctx->ws.view_levels[v[0]][i] = v[i + 1];
    return ok;
}
R mirror(C *ctx, A a) {
    EFFECT_ARG_GUARD(ctx && a.int_args && a.int_count >= 2, 1881, a, "施放方、对手");
    int s = a.int_args[0], t = 1 - s;
    if (!ctx->has_any_active_abnormal_status(t))
        return ok;
    // 与 1767 同为本次攻击视图，不能永久反转对手的面板。
    std::vector<int> old{t};
    for (int i = 0; i < 6; ++i) {
        auto &n = ctx->ws.view_levels[t][i];
        old.push_back(n);
        if (i >= 2 && i <= 4 && n > 0)
            n = -n;
    }
    State st = ctx->is_second_mover(s) ? State::BATTLE_SECOND_AFTER_ACTION : State::BATTLE_FIRST_AFTER_ACTION;
    Effect fx(1881, 0, s, 0, EffectArgs(old), restore);
    auto node = std::make_unique<ContinuousEffect>(fx, st, s, 1, ctx->roundCount);
    node->once_ = true;
    node->source_id_ = 1881;
    ctx->register_skill_effect(st, s, std::move(node));
    return ok;
}
R flower(C *ctx, A a) {
    EFFECT_ARG_GUARD(ctx && a.int_args && a.int_count >= 2, 2288, a, "施放方、对手");
    flower180::apply(ctx, a.int_args[0], 3, g_core);
    return ok;
}
R cover(C *ctx, A a) {
    EFFECT_ARG_GUARD(ctx && a.int_args && a.int_count >= 6, 1879, a, "施放方、对手、基础、追加、概率、异常");
    auto v = a.int_args;
    int s = v[0], pct = v[4], status = v[5];
    auto defenses = [ctx](int i) {
        return ctx->ws.getTempAbilityValue(i, NumericalPropertyIndex::DEFENSE) +
               ctx->ws.getTempAbilityValue(i, NumericalPropertyIndex::SPECIAL_DEFENSE);
    };
    ctx->getPet(s).hood_bank_.add(0, v[2] + (defenses(s) > defenses(1 - s) ? v[3] : 0), 1879, 0);
    limited_skill::watch(ctx, s, 1879, EventType::EVENT_SHIELD_BROKEN, WatcherScope::ON_STAGE, 0,
                         [=](C *b, const BattleEvent &e) {
                             if (e.target != s || b->getPet(s).hood_bank_.total() > 0)
                                 return false;
                             g_core->apply_anomaly_checked(b, 1 - s, status, random_anomaly_duration(), s, pct,
                                                           ChanceSource::Skill);
                             return true;
                         });
    return ok;
}
R purge(C *ctx, A a) {
    EFFECT_ARG_GUARD(ctx && a.int_args && a.int_count >= 2, 2363, a, "施放方、对手");
    int t = a.int_args[1];
    if (std::ranges::any_of(ctx->ability_levels[t], [](int x) { return x > 0; }))
        g_core->clear_stat_boosts_as(ctx, t, 1 - t);
    else
        g_core->break_round_effects(ctx, t);
    return ok;
}
R forbid(C *ctx, A a) {
    EFFECT_ARG_GUARD(ctx && a.int_args && a.int_count >= 4, 2364, a, "施放方、对手、回合、免攻次数");
    int s = a.int_args[0], n = a.int_args[2], count = a.int_args[3];
    int handle = g_core->seal_skill(ctx, s, 1 - s, 2364, true, false, 0, n, true, -1, EffectScope::ON_STAGE,
                                    false, 100, false);
    if (handle > 0)
        limited_skill::watch(ctx, s, 2364, EventType::EVENT_SKILL_ARMOR_RESOLVED, WatcherScope::ON_STAGE,
                             ctx->round_effect_start_round(s, n) + n - ctx->roundCount,
                             [=](C *b, const BattleEvent &e) {
                                 if (e.grant_id == handle && e.blocked)
                                     armor(b, s, 2364, count);
                                 return false;
                             });
    return ok;
}
R high(C *ctx, A a) {
    EFFECT_ARG_GUARD(ctx && a.int_args && a.int_count >= 5, 2366, a, "施放方、对手、门槛、回合、减疗");
    const int s = a.int_args[0], threshold = a.int_args[2], n = a.int_args[3], pct = a.int_args[4];
    limited_skill::watch(ctx, s, 2366, EventType::EVENT_ATTACK_RESOLVED, WatcherScope::ON_STAGE, 1,
                         [=](C *b, const BattleEvent &e) {
                             if (e.actor != s)
                                 return false;
                             if (b->ws.raw_attack_damage[s] > threshold)
                                 foe_bound::reduce_recovery(b, 1 - s, 1800005, n, pct);
                             return true;
                         });
    return ok;
}
} // namespace
SKILL_EFFECT(1569, poison)
SKILL_EFFECT(1982, equalLevels)
SKILL_EFFECT(1881, mirror)
SKILL_EFFECT(2288, flower)
SKILL_EFFECT(1879, cover)
SKILL_EFFECT(2363, purge)
SKILL_EFFECT(2364, forbid)
SKILL_EFFECT(2366, high)
