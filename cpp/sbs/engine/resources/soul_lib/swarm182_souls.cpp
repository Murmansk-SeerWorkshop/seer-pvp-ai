
#include "add12_common.h"
#include "../moves_lib/add09_carrier.h"
namespace {
using namespace add12;
using C=BattleContext;
using A=const SoulNodeArgs&;
using R=EffectResult;
constexpr R ok=R::kOk;
constexpr auto audit=BattleCallbackCopy::Audited;
constexpr int nextGuard=1820010,entered=1820011,extraHp=1820012;
std::vector<int> states(C* c,int s){
    std::vector<int> v;
    for(int i=0;i<kOfficialAbnormalStatusSlotCount;++i)
        if(g_core->has_active_anomaly(c,s,i))v.push_back(i);
    return v;
}
void reduce(C* c,int s,int pct){
    for(int& v:c->ws.damage_reduce_add[s])if(!v){v=pct;return;}
}
R swapEnd(C* c,A a){
    int s=a.owner,t=1-s;
    auto& p=c->getPet(s);auto& q=c->getPet(t);
    if(p.hp<=0||q.hp<=0)return ok;
    int old=p.hp;
    p.hp=std::min(q.hp,resolve_pet_max_hp(p));
    q.hp=std::min(old,resolve_pet_max_hp(q));
    if(p.hp>q.hp){
        g_core->apply_anomaly_checked(c,t,int(AbnormalStatusId::Silence),random_anomaly_duration(),
                                      s,row(c,s).at(0),ChanceSource::SoulMark);
        auto v=states(c,s);
        if(!v.empty())g_core->cure_anomalies(c,s,v.data(),int(v.size()));
    }else if(p.hp<q.hp)p.on_stage_storage[nextGuard]=c->roundCount+1;
    return ok;
}
R swapEntry(C* c,A a){
    c->register_pink_damage_effect(PinkDamagePhase::REDUCE_EXTRA,a.owner,
        [](C* b,int s){
            auto& d=b->resolvedPink;
            auto& m=b->getPet(s).on_stage_storage;
            if(d.target==s && m.count(nextGuard) && any_int_or(m.at(nextGuard))==b->roundCount)
                d.final=d.final*(100-row(b,s).at(2))/100;
        },EffectScope::ON_STAGE,audit);
    return ok;
}
R guardRound(C* c,A a){
    int s=a.owner;
    auto& m=c->getPet(s).on_stage_storage;
    if(m.count(nextGuard)&&any_int_or(m.at(nextGuard))==c->roundCount){
        if(attack(c,s))c->ws.preemptive_level[s]+=row(c,s).at(1);
        reduce(c,s,row(c,s).at(2));
    }
    return ok;
}
// 1205 的免异常必须在敌方命中前生效，不能等自己行动。
R foeFirst(C* c,const EffectArgs& a){
    int s=a.int_args[0];
    if(c->on_stage[s]!=a.int_args[1]||c->getPet(s).soulMark.id!=1205)return ok;
    c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,1,1205,true,EffectScope::ON_STAGE,0,1205);
    reduce(c,s,row(c,s).at(0));
    return ok;
}
R prepare(C* c,A a){
    int s=a.owner,t=1-s;
    auto st=State::BATTLE_FIRST_BEFORE_SKILL_HIT;
    Effect e(1205,0,t,0,EffectArgs(std::vector<int>{s,c->on_stage[s]}),foeFirst);
    auto node=std::make_unique<ContinuousEffect>(e,st,t,1,c->roundCount);
    node->source_id_=1205;
    node->once_=true;
    c->register_soulmark_effect(st,t,std::move(node));
    return ok;
}
R before(C* c,A a){
    int s=a.owner;
    if(attack(c,s))g_core->break_round_effects(c,1-s);
    if(c->currentState==State::BATTLE_FIRST_BEFORE_SKILL_HIT){
        c->grant_immunity(s,ImmunityType::STAT_DROP,coverage_all(),0,1,1205,true,EffectScope::ON_STAGE,0,1205);
        c->ws.damage_add_pct[s]+=row(c,s).at(1);
    }
    return ok;
}
bool fire(C* c,int t){
    int k=c->roundChoice[t][1];
    return k>=0&&k<5&&c->getPet(t).skills[k].element[0]==3;
}
R firstEntry(C* c,A a){
    int s=a.owner;
    if(!c->getPet(s).soulmark_storage.emplace(entered,1).second)return ok;
    int ticket=c->rule_center_.grant_seal(s,c->on_stage[s],2295,1-s,SealKind::SEAL_ATTACK,
        row(c,s).at(0),0,true,EffectScope::ON_STAGE,
        [](C* b,int t,int,bool){return !fire(b,t);});
    c->event_center_.register_watcher(EventType::EVENT_SKILL_USED,s,c->roundCount,0,false,
        [s,ticket](C* b,const BattleEvent& e){
            if(e.actor==1-s&&!e.used_attribute&&fire(b,e.actor))b->rule_center_.revoke(ticket);
        },WatcherScope::ON_STAGE,c->watcher_valid_id[s],2295,audit);
    return ok;
}
R spore(C* c,A a){
    int s=a.owner,t=1-s;
    const auto& r=row(c,s);
    reduce(c,s,int(states(c,t).size())*r.at(1));
    const int pool[]={1,4,27};
    bool hit=false;
    int count=int(states(c,s).size());
    for(int i=0;i<count;++i){
        int id=pool[choose_soul_range(*c,2295,i,s,t,0,2)];
        hit|=anomaly_triggered(g_core->apply_anomaly_checked(c,t,id,random_anomaly_duration(),s,100,ChanceSource::SoulMark));
    }
    if(!hit){
        auto& v=c->getPet(s).soulmark_storage[extraHp];
        int raised=any_int_or(v),n=std::min(r.at(4),r.at(5)-raised);
        if(n>0&&g_core->raise_max_hp_flat(c,s,c->on_stage[s],n)>0)v=raised+n;
    }
    return ok;
}
}
SOUL_PROGRAM(2012,{ADD12_NODE(OPERATION_ENTER_EXIT_STAGE,swapEntry),ADD12_NODE(BATTLE_FIRST_MOVE_RIGHT,guardRound),ADD12_NODE(BATTLE_ROUND_END,swapEnd)})
SOUL_PROGRAM(1205,{ADD12_NODE(BATTLE_ROUND_START,prepare),ADD12_USE(before)})
SOUL_PROGRAM(2295,{ADD12_NODE(OPERATION_ENTER_EXIT_STAGE,firstEntry),ADD12_NODE(BATTLE_ROUND_START,spore)})
