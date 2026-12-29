// effect_icon 1340 / 1951 / 871 / 1229。只给本次在场者安装响应。
// https://wiki.biligame.com/seer/精灵:4105
// https://wiki.biligame.com/seer/精灵:4748
// https://wiki.biligame.com/seer/精灵:3567
// https://wiki.biligame.com/seer/精灵:3964
#include "pets_a_stage.h"
#include <primitives/battle_primitives.h>
namespace {
using C=BattleContext;
using A=const SoulNodeArgs&;
constexpr auto ok=EffectResult::kOk;
constexpr int eyeBoost=1760001,eyeMirror=1760002,eyeAmp=1760003,
    jadeDrain=1760004,xinEntered=1760005,xinBase=1760006,xinRound=1760007,
    xinLow=1760008,xinHigh=1760009;
// soul_node_shim 的 row 会跳过前两个实参，直接取官库的完整行参。
const auto& row(C* c,int s){return c->getPet(s).soulMark.args.owned_int_args;}
int value(C* c,int s,int k){
    auto& mem=c->getPet(s).on_stage_storage;
    auto it=mem.find(k);
    return it==mem.end()?-1:any_int_or(it->second,-1);
}
bool current(C* c,int s,int k){return value(c,s,k)==c->roundCount;}
bool changed(C* c,int s,int sign){
    for(int v:c->ability_levels[s])if(v*sign>0)return true;
    return false;
}
template<class Fn>
void watch(C* c,int s,EventType event,int id,Fn fn){
    c->event_center_.register_watcher(event,s,c->roundCount,0,false,fn,
        WatcherScope::ON_STAGE,c->watcher_valid_id[s],id,BattleCallbackCopy::Audited);
}
// 通用免疫通道才会同时处理反弹。单独的魂免通道没有回程。
void mirror(C* c,int s,int id){
    c->rule_center_.grant_immune(s,int(ImmunityType::ANOMALY),coverage_all(),0,1,
        c->roundCount,0,false,EffectScope::ON_STAGE,c->on_stage[s],0,id);
    c->rule_center_.grant_reflect(s,c->on_stage[s],id,s,1,EffectScope::ON_STAGE,0,c->roundCount);
}
EffectResult eyeEnter(C* c,A a){
    const int s=a.owner;
    watch(c,s,EventType::EVENT_SKILL_USED,1692,[s,pct=row(c,a.owner).at(2)](C* b,const BattleEvent& e){
        if(e.actor==s&&!e.used_attribute&&!current(b,s,eyeBoost))
            g_core->deal_pink_damage(b,1-s,b->getPet(1-s).hp*pct/100,DamageKind::FIXED,s);
    });
    c->register_damage_effect(DamagePhase::REDUCE_PCT,s,DamageEffectCategory::MITIGATE,
        [pct=row(c,a.owner).at(0)](C* b,int side){
            auto& d=b->resolvedDamage;
            if(d.defenderId==side&&d.isRed&&current(b,side,eyeBoost))d.reduce_general(pct);
        },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    return ok;
}
EffectResult eyeStart(C* c,A a){
    const int s=a.owner;
    if(changed(c,s,1))c->getPet(s).on_stage_storage[eyeBoost]=c->roundCount;
    if(current(c,s,eyeMirror))mirror(c,s,1692);
    if(current(c,s,eyeAmp))c->ws.damage_add_pct[s]+=choose_soul_range(*c,1692,0,s,1-s,row(c,a.owner).at(3),row(c,a.owner).at(4));
    return ok;
}
EffectResult eyeOrder(C* c,A a){
    int s=a.owner,i=c->roundChoice[s][1];
    if(!current(c,s,eyeBoost)&&c->roundChoice[s][0]==1&&i>=0&&i<5&&
       c->getPet(s).skills[i].type!=SkillType::Attribute)c->ws.preemptive_level[s]+=row(c,a.owner).at(1);
    return ok;
}
EffectResult eyeEnd(C* c,A a){
    int s=a.owner;
    auto& mem=c->getPet(s).on_stage_storage;
    if(!changed(c,s,-1))mem[eyeAmp]=c->roundCount+1;
    else if(g_core->stat_reversal(c,s)==StatReversalResult::REVERSED)
        mem[eyeMirror]=c->roundCount+1;
    return ok;
}
// 只取前四格，实时判断。第五招仍可在秩零时使用。
int rankOf(const ElfPet& p){
    const auto& v=p.skills;
    if(v[0].pp*v[3].pp!=v[1].pp*v[2].pp)return 2;
    return v[0].pp||v[1].pp||v[2].pp||v[3].pp?1:0;
}
EffectResult cubeEnter(C* c,A a){
    int s=a.owner;
    c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,0,0,false,EffectScope::ON_STAGE,
        0,2368,ImmunityTier::Modern,[s](const C* b,int){
            return rankOf(b->seerRobot[s].elfPets[b->on_stage[s]])==0;
        });
    c->register_damage_effect(DamagePhase::REDUCE_PCT,s,DamageEffectCategory::MITIGATE,
        [](C* b,int side){
            auto& d=b->resolvedDamage;
            if(d.defenderId==side&&d.isRed&&!d.isDirect&&rankOf(b->getPet(side))==1)
                d.reduce_general(50);
        },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    c->register_damage_effect(DamagePhase::BLOCK,s,DamageEffectCategory::MITIGATE,
        [](C* b,int side){
            auto& d=b->resolvedDamage;
            if(d.defenderId!=side||!d.isRed||d.isDirect||d.final<=0||rankOf(b->getPet(side))!=0||
               b->ws.attack_credential[1-side].ignore_attack_immunity)return;
            const int reflected=d.final;
            d.final=0;
            g_core->deal_pink_damage(b,1-side,reflected,DamageKind::FIXED,side);
        },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    return ok;
}
EffectResult cubeGuard(C* c,A a){
    if(rankOf(c->getPet(a.owner))==0&&!c->rule_center_.has_reflect(a.owner,c->roundCount))
        c->rule_center_.grant_reflect(a.owner,a.host_slot,2368,a.owner,1,EffectScope::ON_STAGE,0,c->roundCount);
    return ok;
}
EffectResult cubeAttack(C* c,A a){
    int s=a.owner;
    if(rankOf(c->getPet(s))==2){
        c->ws.damage_add_pct[s]+=100;
        c->rule_center_.grant_penetrate(s,RuleCategory::PENETRATE_ATTACK,s,1,true,false,0,1,
            c->roundCount,EffectScope::ON_STAGE,2368,c->round_effect_valid_id[s]);
    }
    return ok;
}
EffectResult cubeEnd(C* c,A a){
    int s=a.owner,t=1-s;
    const int r=rankOf(c->getPet(s));
    if(!r){
        g_core->heal_amount(c,s,resolve_pet_max_hp(c->getPet(s)));
        for(int i=0;i<5;++i)g_core->pp_restore_slot(c,s,a.host_slot,i);
    }else if(r==1){
        std::vector<ChanceOption> choices;
        for(int i=0;i<5;++i)if(c->getPet(t).skills[i].pp>0)choices.push_back({i,1});
        if(!choices.empty())g_core->pp_zero_slot(c,t,choose_soul_slot(*c,2368,0,s,t,choices),s);
    }
    return ok;
}
EffectResult jadeEnter(C* c,A a){
    const int s=a.owner;
    watch(c,s,EventType::EVENT_SKILL_USED,1154,[s,pct=row(c,a.owner).at(1)](C* b,const BattleEvent& e){
        if(e.actor!=s||e.used_attribute)return;
        if(changed(b,1-s,-1))b->ws.damage_add_pct[s]+=pct;
        else b->getPet(s).on_stage_storage[jadeDrain]=b->roundCount;
    });
    return ok;
}
EffectResult jadeStart(C* c,A a){
    if(c->getPet(a.owner).hp<c->getPet(a.opp).hp)
        for(int i=0;i<6;++i)g_core->stat_drop(c,a.opp,i,row(c,a.owner).at(0),a.owner);
    return ok;
}
EffectResult jadeEnd(C* c,A a){
    if(current(c,a.owner,jadeDrain))g_core->drain_hp(c,a.owner,a.opp,row(c,a.owner).at(2));
    return ok;
}
EffectResult xinEnter(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    bool first=p.soulmark_storage.emplace(xinEntered,true).second;
    p.on_stage_storage[xinBase]=row(c,a.owner).at(first?0:1);
    watch(c,s,EventType::EVENT_SKILL_USED,1564,[s,bonus=row(c,a.owner).at(4)](C* b,const BattleEvent& e){
        if(e.actor!=s||!current(b,s,xinRound))return;
        int n=value(b,s,xinBase);
        if(current(b,s,xinLow))n+=n*bonus/100;
        g_core->reduce_max_hp_flat(b,1-s,b->on_stage[1-s],n,1);
    });
    watch(c,s,EventType::EVENT_ATTACK_RESOLVED,1564,[s,pct=row(c,a.owner).at(2)](C* b,const BattleEvent& e){
        if(e.target==s&&current(b,s,xinHigh))
            g_core->apply_anomaly_checked(b,1-s,6,random_anomaly_duration(),s,pct,ChanceSource::SoulMark);
    });
    return ok;
}
EffectResult xinStart(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    auto& mem=p.on_stage_storage;
    if(!mem.contains(xinRound))mem[xinRound]=c->roundCount;
    if(p.hp<c->getPet(1-s).hp)mem[xinLow]=c->roundCount;
    if(p.hp>c->getPet(1-s).hp)mem[xinHigh]=c->roundCount;
    return ok;
}
EffectResult xinOrder(C* c,A a){
    if(current(c,a.owner,xinLow))c->ws.preemptive_level[a.owner]+=row(c,a.owner).at(3);
    return ok;
}
#define N176(st,fn) SOUL_NODE(State::st,&pets_a::on_stage<fn>,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(1692,{N176(OPERATION_ENTER_EXIT_STAGE,eyeEnter),N176(BATTLE_ROUND_START,eyeStart),
    N176(BATTLE_FIRST_MOVE_RIGHT,eyeOrder),N176(BATTLE_ROUND_END,eyeEnd)})
SOUL_PROGRAM(2368,{N176(OPERATION_ENTER_EXIT_STAGE,cubeEnter),N176(BATTLE_ROUND_START,cubeGuard),
    N176(BATTLE_FIRST_BEFORE_SKILL_HIT,cubeAttack),N176(BATTLE_SECOND_BEFORE_SKILL_HIT,cubeAttack),
    N176(BATTLE_FIRST_ACTION_END,cubeGuard),N176(BATTLE_SECOND_ACTION_END,cubeGuard),N176(BATTLE_ROUND_END,cubeEnd)})
SOUL_PROGRAM(1154,{N176(OPERATION_ENTER_EXIT_STAGE,jadeEnter),N176(BATTLE_ROUND_START,jadeStart),
    N176(BATTLE_ROUND_END,jadeEnd)})
SOUL_PROGRAM(1564,{N176(OPERATION_ENTER_EXIT_STAGE,xinEnter),N176(BATTLE_ROUND_START,xinStart),
    N176(BATTLE_FIRST_MOVE_RIGHT,xinOrder)})
#undef N176
}
