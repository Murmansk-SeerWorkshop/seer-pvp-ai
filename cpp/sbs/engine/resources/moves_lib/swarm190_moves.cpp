// effect_info 1288/1846。使用原技能行参，所有携带者同一判定。
#include "limited_skill.h"
namespace {
constexpr auto ok=EffectResult::kOk;
constexpr int priorityLeft=1900030;
EffectResult armor(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=5,1288,a,"次数 概率 异常");
    int s=a.int_args[0],pct=a.int_args[3],status=a.int_args[4];
    // Fight Lab《术语三》穿盔不消耗次数，当次没免住按词条319给补偿。
    int grant=g_core->seal_skill(ctx,s,1-s,1288,false,true,a.int_args[2],0,true,-1,
                                  EffectScope::ON_STAGE,false,100,false);
    limited_skill::watch(ctx,s,1288,EventType::EVENT_SKILL_ARMOR_RESOLVED,WatcherScope::ON_STAGE,0,
        [=](BattleContext* b,const BattleEvent& ev){
            if(ev.grant_id!=grant || ev.actor!=s)return false;
            if(!ev.blocked)g_core->apply_anomaly_checked(b,1-s,status,random_anomaly_duration(),s,pct,ChanceSource::Skill);
            return ev.blocked;
        });
    return ok;
}
EffectResult fast(BattleContext* ctx,const EffectArgs& a){
    int s=a.int_args[0];
    if(any_int_or(ctx->getPet(s).on_stage_storage[priorityLeft])>0)
        ctx->ws.preemptive_level[s]+=a.int_args[1];
    return ok;
}
EffectResult noncrit(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=4,1846,a,"次数 先制");
    int s=a.int_args[0];
    if(ctx->crit_happened[s])return ok;
    ctx->getPet(s).on_stage_storage[priorityLeft]=a.int_args[2];
    const auto st=State::BATTLE_FIRST_MOVE_RIGHT;
    Effect fx(1846,0,s,-1,EffectArgs(std::vector<int>{s,a.int_args[3]}),fast);
    auto node=std::make_unique<ContinuousEffect>(fx,st,s,-1,ctx->roundCount);
    node->source_id_=1846;
    node->scope_=EffectScope::ON_STAGE;
    ctx->register_skill_effect(st,s,std::move(node));
    limited_skill::watch(ctx,s,1846,EventType::EVENT_SKILL_USED,WatcherScope::ON_STAGE,0,
        [s](BattleContext* b,const BattleEvent& e){
            if(e.actor!=s)return false;
            auto& n=b->getPet(s).on_stage_storage[priorityLeft];
            n=any_int_or(n)-1;
            return any_int_or(n)<=0;
        });
    return ok;
}
}
SKILL_EFFECT(1288,armor)
SKILL_EFFECT(1846,noncrit)
