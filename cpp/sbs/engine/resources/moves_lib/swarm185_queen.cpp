// 1781 琬璧之泣，1783 镇灵承钧、水晶之匿。未带回合类效果与免断是不同结果。
#include "common.h"
namespace {
EffectResult shieldGuard(BattleContext* ctx,const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_args && a.int_count>=4,1781,a,"双方、护盾阈值、回合数");
    const int s=a.int_args[0];
    if (ctx->getPet(s).shield_bank_.total()>a.int_args[2])
        ctx->rule_center_.grant_immune(s,int(ImmunityType::BREAK),coverage_all(),0,a.int_args[3],
            ctx->roundCount+1,1781,false,EffectScope::ON_STAGE,ctx->on_stage[s],0,1781);
    return EffectResult::kOk;
}
EffectResult crystal(BattleContext* ctx,const EffectArgs& a) {
    EFFECT_ARG_GUARD(ctx && a.int_args && a.int_count>=4,1783,a,"双方、异常、锁切回合数");
    const int s=a.int_args[0],t=a.int_args[1];
    const auto own=g_core->break_round_effects(ctx,s);
    const auto other=g_core->break_round_effects(ctx,t);
    if (own==BreakResult::SUCCESS || other==BreakResult::SUCCESS)
        for (int u:{s,t}) g_core->apply_anomaly(ctx,u,a.int_args[2],random_anomaly_duration(),s);
    if (own==BreakResult::IMMUNE || other==BreakResult::IMMUNE)
        ctx->rule_center_.grant_switch_lock(s,1783,t,a.int_args[3],ctx->roundCount+1);
    return EffectResult::kOk;
}
}
SKILL_EFFECT(1781,shieldGuard)
SKILL_EFFECT(1783,crystal)
