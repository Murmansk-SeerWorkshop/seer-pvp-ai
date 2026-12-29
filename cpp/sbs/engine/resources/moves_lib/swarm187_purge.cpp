// 官库 effect_info 2008、1157。使用通用词条，含所有载体。
#include "limited_skill.h"

namespace {
EffectResult protect(BattleContext* ctx,const EffectArgs& a) {
    EFFECT_ARG_GUARD(a.int_count>=4,2008,a,"需要双方、窗口、次数");
    const int s=a.int_args[0], count=a.int_args[3];
    limited_skill::during(ctx,s,2008,EventType::EVENT_STAT_BOOSTS_LOST,a.int_args[2],
        [s,count](BattleContext* b,const BattleEvent& e) {
            if(e.target!=s || (e.stat_loss_kind!=0 && e.stat_loss_kind!=1))return;
            b->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,0,2008,
                              false,EffectScope::ON_STAGE,count,2008);
        });
    return EffectResult::kOk;
}
EffectResult purge(BattleContext* ctx,const EffectArgs& a) {
    EFFECT_ARG_GUARD(a.int_count>=3,1157,a,"需要双方、次数");
    const int s=a.int_args[0], t=a.int_args[1];
    int cleared=0;
    for(int side:{s,t}) {
        cleared+=g_core->clear_stat_boosts_as(ctx,side,s);
        cleared+=g_core->clear_stat_drops(ctx,side);
    }
    // 次数封技不属于回合类效果。幽骨崩解紧接着断双方回合，不能连这张票一起断。
    if(cleared>0)ctx->rule_center_.grant_seal(s,ctx->on_stage[s],1157,t,SealKind::SEAL_ALL,
                                           a.int_args[2],0,false);
    return EffectResult::kOk;
}
}
SKILL_EFFECT(2008,protect)
SKILL_EFFECT(1157,purge)

namespace {
bool raised187(BattleContext* c,int t) {
    for(int i=0;i<6;i++)if(c->ability_levels[t][i]>0)return true;
    return false;
}
// 折服与幕下睡魇共用。无强化分支必须真正断成才能追加异常。
EffectResult tryBreak(BattleContext* ctx,const EffectArgs& a) {
    EFFECT_ARG_GUARD(a.int_count>=3,2002,a,"需要双方、异常");
    int s=a.int_args[0],t=a.int_args[1];
    if(!raised187(ctx,t)&&g_core->break_round_effects(ctx,t)==BreakResult::SUCCESS)
        g_core->apply_anomaly_checked(ctx,t,a.int_args[2],random_anomaly_duration(),s,100,ChanceSource::Skill);
    return EffectResult::kOk;
}
EffectResult bonus(BattleContext* ctx,const EffectArgs& a) {
    EFFECT_ARG_GUARD(a.int_count>=3,2003,a,"需要双方、增伤");
    int s=a.int_args[0],t=a.int_args[1];
    if(raised187(ctx,t))ctx->ws.damage_add_pct[s]+=a.int_args[2]*(ctx->is_second_mover(s)?1:2);
    return EffectResult::kOk;
}
}
SKILL_EFFECT(2002,tryBreak)
SKILL_EFFECT(2003,bonus)
