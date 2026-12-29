

#include "common.h"
#include "../thunder151.h"
namespace {
using namespace thunder151;
using C=BattleContext;
using A=const EffectArgs&;
constexpr auto ok=EffectResult::kOk;
EffectResult cancelCrit(C* c,A a){
    int s=a.int_args[0];
    auto& mem=c->getPet(s).on_stage_storage;
    if(c->crit_happened[s]){
        c->crit_happened[s]=false;

        mem[Extra]=read(c->getPet(s),LastBolt)?fromBolt:plainCrit;
    }
    mem[Cancel]=1;
    return ok;
}
EffectResult pierce(C* c,A a){
    c->grant_penetration(a.int_args[0],1,true,false,0,1,RuleCategory::PENETRATE_ATTACK,EffectScope::ON_STAGE,2637);
    return ok;
}
EffectResult bell(C* c,A a){
    const int* v=a.int_args;
    if(add(c->getPet(v[1]),fine,v[2]))
        register_next_rounds_effect(c,State::BATTLE_FIRST_MOVE_RIGHT,v[0],2637,v[3],{v[0]},pierce);
    return ok;
}
EffectResult silence(C* c,A a){
    const int* v=a.int_args;auto& p=c->getPet(v[0]);
    if(read(p,LastBolt))
        g_core->seal_skill(c,v[0],v[1],2655,true,false,0,v[2]+(read(p,Sources)>=v[3]?v[4]:0),
            true,-1,EffectScope::ON_STAGE,false,100,false);
    return ok;
}
EffectResult order(C* c,A a){
    int s=a.int_args[0];
    if(max_hp_of(c,s)>c->getPet(1-s).hp)++c->ws.preemptive_level[s];
    return ok;
}
EffectResult guard(C* c,A a){
    const int* v=a.int_args;int s=v[0];
    int n=read(c->getPet(s),Sources)/v[2]*v[3];
    if(c->crit_happened[s]&&n>0)c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),
        0,0,0,false,EffectScope::ON_STAGE,n,2654);
    return ok;
}
EffectResult refill(C* c,A a){
    int s=a.int_args[0];
    if(g_core->break_round_effects(c,1-s)==BreakResult::SUCCESS)
        for(int i=0;i<5;++i)g_core->pp_restore_slot(c,s,c->on_stage[s],i);
    return ok;
}
EffectResult fifth(C* c,A a){
    // 由本次命中标记资格，在 EVENT_ATTACK_RESOLVED 读最终红伤而非命中前快照。
    c->getPet(a.int_args[0]).on_stage_storage[Fifth]=1;
    return ok;
}
}
SKILL_EFFECT(2635,cancelCrit)
SKILL_EFFECT(2637,bell)
SKILL_EFFECT(2638,order)
SKILL_EFFECT(2639,fifth)
SKILL_EFFECT(2653,refill)
SKILL_EFFECT(2654,guard)
SKILL_EFFECT(2655,silence)
