// effect_info 2129、1184。奇迹之力三项见 effect_icon 697。
#include "common.h"
namespace {
using C = BattleContext;
using A = const EffectArgs&;
constexpr auto ok = EffectResult::kOk;
constexpr int miracleArmed = 1860003, miracleRound = 1860004, miracleEpoch = 1860005, until = 1860017;

EffectResult afterHit(C* ctx,A a) {
    const int s = a.int_args[0], t = 1-s;
    const auto& d = ctx->resolvedDamage;
    if (d.attackerId != s || !d.isRed || d.final <= 0 || ctx->getPet(t).hp <= 0) return ok;
    const int amount = int(int64_t(d.final)*a.int_args[1]/100);
    const int before = ctx->getPet(t).hp;
    g_core->deal_pink_damage(ctx,t,amount,DamageKind::PERCENT_VALUE,s);
    // 2129 看体力有没有减少，护罩全吸也补真伤。
    if (ctx->getPet(t).hp >= before) g_core->deal_true_damage(ctx,t,amount,s);
    return ok;
}
EffectResult dream(C* ctx,A a) {
    EFFECT_ARG_GUARD(a.int_count >= 4,2129,a,"附加比例和先手增量");
    const int s = a.int_args[0];
    const bool second = ctx->is_second_mover(s);
    const auto at = second ? State::BATTLE_SECOND_AFTER_ACTION : State::BATTLE_FIRST_AFTER_ACTION;
    const int pct = a.int_args[2]+(second ? 0 : a.int_args[3]);
    Effect e(2129,0,s,0,EffectArgs(std::vector<int>{s,pct}),afterHit);
    auto node = std::make_unique<ContinuousEffect>(e,at,s,1,ctx->roundCount);
    node->once_ = true;
    node->source_id_ = 2129;
    ctx->register_skill_effect(at,s,std::move(node));
    return ok;
}

bool active(C* ctx,int s) {
    auto& m = ctx->getPet(s).on_stage_storage;
    auto& d = ctx->resolvedDamage;
    return d.attackerId == s && d.isRed && !d.isDirect &&
        any_int_or(m[miracleRound],-1) <= ctx->roundCount &&
        any_int_or(m[until],-1) >= ctx->roundCount &&
        any_int_or(m[miracleEpoch],-1) == ctx->round_effect_valid_id[s];
}
EffectResult empower(C* ctx,A a) {
    const int s = a.int_args[0];
    if (!selected_skill_is_attack(ctx,s)) return ok;
    // 先手预告会重复试算，不在这里写入任何计数。
    const auto& m = ctx->getPet(s).on_stage_storage;
    if (m.contains(until) && any_int_or(m.at(until)) == a.int_args[1])
        ++ctx->ws.preemptive_level[s];
    return ok;
}
EffectResult miracle(C* ctx,A a) {
    EFFECT_ARG_GUARD(a.int_count >= 3,1184,a,"奇迹之力持续回合");
    const int s = a.int_args[0];
    auto& m = ctx->getPet(s).on_stage_storage;
    // 重放第五仍享受本回合旧窗。刷新仅延长终点，不能叠加。
    const int epoch = ctx->round_effect_valid_id[s];
    if (any_int_or(m[until],-1) < ctx->roundCount || any_int_or(m[miracleEpoch],-1) != epoch)
        m[miracleRound] = ctx->roundCount+1;
    m[miracleEpoch] = epoch;
    m[until] = ctx->roundCount+a.int_args[2];
    register_next_rounds_effect(ctx,State::BATTLE_FIRST_MOVE_RIGHT,s,1184,a.int_args[2],
                                {s,ctx->roundCount+a.int_args[2]},empower);
    if (!ctx->getPet(s).on_stage_storage.emplace(miracleArmed,1).second) return ok;
    // Fight Lab《时点一览》14，附伤在旧式减伤后、通用减伤前，翻倍在后段。
    ctx->register_damage_effect(DamagePhase::REDUCE_FLAT,s,DamageEffectCategory::AMP,
        [s](C* b,int) {
            if (active(b,s)) g_core->fixed_damage(b,1-s,max_hp_of(b,s)/3);
        },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    ctx->register_damage_effect(DamagePhase::LATE_AMP,s,DamageEffectCategory::AMP,
        [s](C* b,int) {
            if (active(b,s) && roll_skill_percent(*b,1184,0,s,1-s,50))
                b->resolvedDamage.final *= 2;
        },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    return ok;
}
}
SKILL_EFFECT(2129,dream)
SKILL_EFFECT(1184,miracle)
