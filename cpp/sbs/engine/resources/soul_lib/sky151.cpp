// 3697 专属特性 1272 (effect_icon 976)。只在场时看本轮双方实际余血。
// 学习力、刻印按 1272 在培养时合成。单测 25152。
#include "pets_a_stage.h"
namespace {
constexpr auto ok=EffectResult::kOk;
EffectResult speed151(BattleContext* c,const SoulNodeArgs& a){
    int s=a.owner,dead=0;
    if(c->roundChoice[s][0]!=1)return ok;
    for(auto& p:c->seerRobot[s].elfPets)if(p.id>0&&p.hp<=0)++dead;
    auto& row=c->getPet(s).soulMark.args.owned_int_args;
    c->ws.preemptive_level[s]+=std::min(dead,row.at(1))*row.at(0);
    return ok;
}
EffectResult start151(BattleContext* c,const SoulNodeArgs& a){
    int s=a.owner,t=1-s;
    if(c->is_boss_challenge)return ok;
    auto& p=c->getPet(s);
    auto& row=p.soulMark.args.owned_int_args;
    int diff=p.hp-c->getPet(t).hp;
    if(!diff)return ok;
    if(diff>0){
        c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,1,0,true,
            EffectScope::ON_STAGE,0,1272,ImmunityTier::Ancient);
        if(!roll_soul_percent(*c,1272,0,s,t,row.at(2)))return ok;
    }else{
        for(int& v:c->ws.damage_reduce_add[s])if(!v){v=row.at(4);break;}
        p.on_stage_storage[127201]=c->roundCount;
    }
    for(int i=0;i<6;++i)g_core->stat_drop(c,t,i,row.at(diff>0?3:6),s);
    return ok;
}
EffectResult enter151(BattleContext* c,const SoulNodeArgs& a){
    c->register_pink_damage_effect(PinkDamagePhase::REDUCE_EXTRA,a.owner,[](BattleContext* b,int side){
        auto& d=b->resolvedPink;
        auto& pet=b->getPet(side);
        if(d.target!=side||d.tier!=PinkDamageTier::FIXED)return;
        auto& m=pet.on_stage_storage;
        if(m.contains(127201)&&any_int_or(m.at(127201),-1)==b->roundCount)
            d.final=d.final*(100-pet.soulMark.args.owned_int_args.at(4))/100;
    },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    return ok;
}
}
SOUL_PROGRAM(1272,{
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&pets_a::on_stage<enter151>,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_START,&pets_a::on_stage<start151>,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_FIRST_MOVE_RIGHT,&pets_a::on_stage<speed151>,false,false,SoulScope::STAGE,true)
})
