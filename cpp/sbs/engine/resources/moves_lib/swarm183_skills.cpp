// 2307 由 178 提供。effect_info 2338、2464、2465、2474、2475；effect_des 515、517。
#include "add02_common.h"
#include <effects/spirit_lifecycle.h>
namespace {
using namespace add02;
R counter(C* c,A a){
    int s=a.int_args[0];
    const auto& hit=c->last_landed_hit[s][c->on_stage[s]];
    if(acted_second(c,s)&&hit.skill_damage_round==c->roundCount&&hit.round_skill_damage>0)
        g_core->deal_pink_damage(c,1-s,int(1LL*hit.round_skill_damage*a.int_args[2]/100),DamageKind::PERCENT_VALUE,s);
    return ok;
}
bool believes(const ElfPet& p){
    auto it=p.soulmark_storage.find(kFaithTargetStorageKey);
    auto* f=it==p.soulmark_storage.end()?nullptr:std::any_cast<FaithTarget>(&it->second);
    return f&&f->side>=0&&f->slot>=0;
}
bool allFaith(C* c,int t){
    for(int i=0;i<6;i++){
        const auto& p=c->seerRobot[t].elfPets[i];
        if(p.id>0&&!c->is_vanished(t,i)&&!believes(p))return false;
    }
    return true;
}
// 使用时而非命中后判定，兼顾后手行动前由对手暴击写入的信仰。
R credential(C* c,A a){
    int s=a.int_args[0];
    bool all=allFaith(c,1-s);
    for(auto& k:c->getPet(s).skills)
        for(auto& r:k.rawEffectRecords)if(r.effect_id==2474)k.penetration_flags.force_execute=all;
    return ok;
}
void carry(C* c,int s,int,int id){
    if(!c->plugin_storage.emplace(1830006+s,true).second)return;
    for(State st:{State::BATTLE_FIRST_BEFORE_SKILL_HIT,State::BATTLE_SECOND_BEFORE_SKILL_HIT}){
        Effect e(id,0,s,-1,EffectArgs(std::vector<int>{s}),credential);
        auto ce=std::make_unique<ContinuousEffect>(e,st,s,-1,c->roundCount);
        ce->source_id_=id;ce->scope_=EffectScope::TEAM;
        c->register_skill_effect(st,s,std::move(ce));
    }
}
bool unique(C* c,int t,bool faith){
    for(int i=0;i<6;++i){
        const auto& p=c->seerRobot[t].elfPets[i];
        if(i!=c->on_stage[t]&&p.hp>0&&believes(p)==faith)return false;
    }
    return true;
}
R lost(C* c,A a){
    int s=a.int_args[0],t=1-s;
    if(!believes(c->getPet(t))){
        if(unique(c,t,false))g_core->force_hp_to_zero(c,t,s);
        else{
            auto& power=c->ws.skill_power_view[s];
            power=int(power)*(100+a.int_args[2])/100;
        }
    }
    return ok;
}
R embrace(C* c,A a){
    int s=a.int_args[0],t=1-s;
    if(believes(c->getPet(t))){
        if(unique(c,t,true))g_core->force_hp_to_zero(c,t,s);
        else g_core->drain_hp(c,s,t,a.int_args[2]);
    }
    return ok;
}
R crowd(C* c,A a){
    int s=a.int_args[0],t=1-s;
    if(!allFaith(c,t))return ok;
    auto& team=c->seerRobot[t].elfPets;
    for(int i=0;i<6;i++){
        auto& p=team[i];if(p.hp<=0)continue;
        if(i==c->on_stage[t]){
            g_core->heal_amount(c,t,404);
            g_core->deal_pink_damage(c,t,404,DamageKind::FIXED,s);
        }else{
            // 后排没有在场管线，按场下当前体力、满血上限、本体固抗和背包保护处理。
            auto cap=p.numericalBase[NumericalPropertyIndex::HP];
            p.hp=std::min(cap,p.hp+404);
            if(c->off_field_stats_protected(t,i))continue;
            int n=404*(100-std::clamp(p.damage_resist.fixed_pct,0,100))/100;
            if(p.hp>n)p.hp-=n;
            else {p.hp=0;g_core->defeat_pet(c,t,i,s,DefeatCause::DAMAGE);}
        }
    }
    // 先冻结全队损失与频数再结算。全不重复时无众数，并列最高频均为众数。
    int count[6]{},top=1;
    for(int i=0;i<6;++i)if(team[i].hp>0){
        for(auto& p:team)if(p.hp>0&&p.numericalBase[NumericalPropertyIndex::HP]-p.hp==
            team[i].numericalBase[NumericalPropertyIndex::HP]-team[i].hp)++count[i];
        top=std::max(top,count[i]);
    }
    for(int i=0;i<6;i++)if(count[i]&&count[i]<top)g_core->force_hp_to_zero_at(c,t,i,s);
    return ok;
}
}
SKILL_EFFECT(2338,counter)
CARRY_EFFECT(2474,carry)
SKILL_EFFECT(2464,lost)
SKILL_EFFECT(2465,embrace)
SKILL_EFFECT(2475,crowd)
