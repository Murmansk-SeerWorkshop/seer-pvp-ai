// effect_icon 2006/1668/1149/2084。爵刻与信仰归属都不主动向对面公开。
#include "add06_helpers.h"
#include "../moves_lib/add09_carrier.h"
namespace {
using namespace add06;
using Node = const SoulNodeArgs&;
constexpr int pink=1830001, tokens=1830002, failed=1830003, immunity=1830004, blocked=1830005;
double relation(C* c,int s){
    return g_core->restraint_multiplier(c->ws.view_elementalAttributes[s],c->ws.view_elementalAttributes[1-s]);
}
// 对方行动时点只执行对方的桶。登记在对方，自己切走即失效，对手换人仍在。
void enemyAction(C* c,int s,int mark,State st,EffectFn fn){
    int t=1-s;
    Effect e(mark,0,t,-1,EffectArgs(std::vector<int>{s,c->on_stage[s],mark}),fn);
    auto node=std::make_unique<ContinuousEffect>(e,st,t,-1,c->roundCount);
    node->source_id_=mark;
    node->scope_=EffectScope::TEAM;
    c->register_soulmark_effect(st,t,std::move(node));
}
bool present(C* c,A a){
    int s=a.int_args[0];
    return c->on_stage[s]==a.int_args[1]&&c->getPet(s).soulMark.id==a.int_args[2]&&c->getPet(s).hp>0;
}
R reciprocal(C* c,A a){
    int s=a.int_args[0],t=1-s;
    if(!present(c,a)||!attack(c,t)||relation(c,s)>=1)return ok;
    auto& w=c->ws;
    double r=w.restraint_view[t];
    if(r<0)r=g_core->restraint_multiplier(w.skill_element_view[t],w.view_elementalAttributes[s]);
    if(r>0)w.restraint_view[t]=1.0/r;
    return ok;
}
R nanoEnter(C* c,Node a){
    const int s=a.owner;
    for(auto st:{State::BATTLE_FIRST_SKILL_EFFECT,State::BATTLE_SECOND_SKILL_EFFECT})
        enemyAction(c,s,2431,st,reciprocal);
    c->register_pink_damage_effect(PinkDamagePhase::REDUCE_EXTRA,s,[](C* b,int u){
        auto& x=b->resolvedPink;
        if(x.target==u)x.final=x.final*(100-any_int_or(b->getPet(u).on_stage_storage[pink]))/100;
    },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    c->event_center_.register_watcher(EventType::EVENT_SKILL_USED,s,c->roundCount,0,false,
        [s](C* b,const BattleEvent& ev){
            if(ev.actor!=s||relation(b,s)!=1)return;
            auto r=g_core->apply_anomaly_checked(b,1-s,16,random_anomaly_duration(),s,100,ChanceSource::SoulMark);
            if(!anomaly_triggered(r))g_core->break_round_effects(b,1-s);
        },WatcherScope::ON_STAGE,c->watcher_valid_id[s],2431,BattleCallbackCopy::Audited);
    return ok;
}
R nanoStart(C* c,Node a){
    int s=a.owner,t=1-s;
    bool up=false;
    for(int x:c->ability_levels[t])up|=x>0;
    c->getPet(s).on_stage_storage[pink]=c->getPet(t).gender==Gender::FEMALE?0:(up?60:30);
    return ok;
}
R nanoEnd(C* c,Node a){
    int s=a.owner;
    if(c->currentState==State::BATTLE_ROUND_END){
        if(relation(c,s)>1){
            g_core->pp_restore(c,s,2,false);
            g_core->stat_boost_reversal(c,1-s);
        }
    }else if(relation(c,s)<1)g_core->heal_amount(c,s,hpmax(c,s)/3);
    return ok;
}
// 184 下场保留，按在场精灵的真实使用事件计算一次；属性招也会消耗。
R dukeEnter(C* c,Node a){
    const int s=a.owner;
    auto& p=c->getPet(s);
    if(!c->is_boss_challenge){
        int n=1;
        for(int i=0;i<6;++i){
            auto& q=c->seerRobot[s].elfPets[i];
            if(i!=c->on_stage[s]&&q.hp>0&&q.hp<resolve_pet_max_hp(q))++n;
        }
        auto& v=p.soulmark_storage[tokens];
        v=std::min(6,any_int_or(v)+n);
        g_core->apply_anomaly(c,s,16,n,s);
    }
    c->event_center_.register_watcher(EventType::EVENT_SKILL_USED,s,c->roundCount,0,false,
        [s](C* b,const BattleEvent& ev){
            if(ev.actor!=s||ev.used_attribute)return;
            auto& self=b->getPet(s);
            const auto& v=self.soulMark.args.owned_int_args;
            if(roll_soul_percent(*b,2052,0,s,1-s,v.at(0)))b->ws.damage_add_pct[s]+=v.at(1);
            else self.on_stage_storage[failed]=b->skill_use_seq[s];
        },WatcherScope::ON_STAGE,c->watcher_valid_id[s],2052,BattleCallbackCopy::Audited);
    return ok;
}
R dukePriority(C* c,Node a){
    auto& p=c->getPet(a.owner);
    if(any_int_or(p.soulmark_storage[tokens])>0)c->ws.preemptive_level[a.owner]+=p.soulMark.args.owned_int_args.at(4);
    return ok;
}
R dukeAfter(C* c,Node a){
    int s=a.owner,t=1-s;
    if(!used(c,s))return ok;
    auto& p=c->getPet(s);
    if(any_int_or(p.on_stage_storage[failed],-1)==c->skill_use_seq[s]){
        const auto& v=p.soulMark.args.owned_int_args;
        g_core->drain_hp_amount(c,s,t,choose_soul_range(*c,2052,1,s,t,v.at(2),v.at(3)));
        p.on_stage_storage.erase(failed);
    }
    int n=any_int_or(p.soulmark_storage[tokens]);
    if(n<=0)return ok;
    p.soulmark_storage[tokens]=n-1;
    g_core->drain_hp(c,s,t,3);
    // “所有不在场精灵”包含双方，不复活阵亡者。
    for(int side:{s,t})for(int i=0;i<6;++i){
        auto& q=c->seerRobot[side].elfPets[i];
        if(i!=c->on_stage[side]&&q.hp>0)q.hp=std::min(resolve_pet_max_hp(q),q.hp+100);
    }
    return ok;
}
R flowerCheck(C* c,A a){
    if(!present(c,a))return ok;
    int s=a.int_args[0];auto& p=c->getPet(s);
    if(!used(c,1-s)|| (p.shield_bank_.quantity_of(1467)&&p.hood_bank_.quantity_of(1467)))return ok;
    int n=hpmax(c,s)/p.soulMark.args.owned_int_args.at(4);
    g_core->heal_amount(c,s,n);
    g_core->deal_pink_damage(c,1-s,n,DamageKind::PERCENT_VALUE,s);
    return ok;
}
R flowerStart(C* c,Node a){
    int s=a.owner;
    auto& p=c->getPet(s);auto& q=c->getPet(1-s);
    const auto& v=p.soulMark.args.owned_int_args;
    if(g_core->restraint_multiplier(q.elementalAttributes.data(),p.elementalAttributes.data())>1)
        c->ws.damage_reduce_add[s][0]+=v.at(0);
    if(g_core->restraint_multiplier(p.elementalAttributes.data(),q.elementalAttributes.data())>1)
        c->ws.damage_add_pct[s]+=v.at(1);
    auto refresh=[](ShieldBank& bank,int n){
        if(bank.quantity_of(1467))bank.refresh_source(1467,n);
        else bank.add(ShieldBank::kSoulShieldPriority,n,1467,0);
    };
    refresh(p.shield_bank_,v.at(2));refresh(p.hood_bank_,v.at(3));p.cover=p.hood_bank_.total();
    for(auto st:{State::BATTLE_FIRST_ACTION_END,State::BATTLE_SECOND_ACTION_END})
        enemyAction(c,s,1467,st,flowerCheck);
    return ok;
}
// 517 信仰对象跨下场和阵亡。仅消逝才从全员判定移除。
int believers(C* c,int s,bool& all){
    all=true;int count=0;
    for(int i=0;i<6;++i){
        auto& p=c->seerRobot[1-s].elfPets[i];
        if(!p.id||c->is_vanished(1-s,i))continue;
        auto it=p.soulmark_storage.find(kFaithTargetStorageKey);
        auto* f=it==p.soulmark_storage.end()?nullptr:std::any_cast<FaithTarget>(&it->second);
        if(f&&f->side==s&&f->slot==c->on_stage[s])++count;
        else all=false;
    }
    return count;
}
void protect(C* c,int s){
    for(auto type:{ImmunityType::ANOMALY,ImmunityType::STAT_DROP,ImmunityType::PINK_DAMAGE})
        c->grant_immunity(s,type,coverage_all(),0,0,0,true,EffectScope::ON_STAGE,0,2506);
}
R popeEnter(C* c,Node a){
    int s=a.owner;
    if(c->getPet(s).soulmark_storage.count(immunity))protect(c,s);
    c->register_damage_effect(DamagePhase::AMP,s,DamageEffectCategory::AMP,[](C* b,int u){
        auto& d=b->resolvedDamage;bool all;
        if(d.isRed&&!d.isDirect&&d.attackerId==u)d.addPct+=20*believers(b,u,all);
    },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    c->register_damage_effect(DamagePhase::REDUCE_PCT,s,DamageEffectCategory::MITIGATE,[](C* b,int u){
        auto& d=b->resolvedDamage;bool all;
        if(d.isRed&&!d.isDirect&&d.defenderId==u)d.reduce_general(10*believers(b,u,all));
    },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    c->register_damage_effect(DamagePhase::BLOCK,s,DamageEffectCategory::BLOCK,[](C* b,int u){
        auto& d=b->resolvedDamage;
        if(d.defenderId!=u||!d.isRed||!d.isCrit||d.final<=0||d.skip_routine_block||b->opponent_is_faith_target(1-u))return;
        b->set_faith_target(1-u,u,b->on_stage[u]);
        b->getPet(u).on_stage_storage[blocked]=d.final;
        d.base=d.afterAdd=d.afterMul=d.final=0;
    },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    return ok;
}
R popeStart(C* c,Node a){
    auto& p=c->getPet(a.owner);
    p.on_stage_storage.erase(blocked);
    bool all;
    if(believers(c,a.owner,all)>0&&all&&p.soulmark_storage.emplace(immunity,true).second)protect(c,a.owner);
    return ok;
}
R popeEnd(C* c,Node a){
    int s=a.owner,t=1-s;
    int n=any_int_or(c->getPet(s).on_stage_storage[blocked]);
    if(n>0)g_core->deal_pink_damage(c,t,n,DamageKind::PERCENT_VALUE,s);
    if(!n&&(!attack(c,t)||!c->crit_happened[t]))g_core->heal_amount(c,s,hpmax(c,s)/4);
    return ok;
}
}
SOUL_PROGRAM(2431,{
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&nanoEnter,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_START,&nanoStart,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_END,&nanoEnd,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_OLD_ROUND_END_2,&nanoEnd,false,false,SoulScope::STAGE,true)})
SOUL_PROGRAM(2052,{
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&dukeEnter),
    SOUL_NODE(State::BATTLE_FIRST_MOVE_RIGHT,&dukePriority),
    SOUL_NODE(State::BATTLE_FIRST_AFTER_ACTION,&dukeAfter),
    SOUL_NODE(State::BATTLE_SECOND_AFTER_ACTION,&dukeAfter)})
SOUL_PROGRAM(1467,{SOUL_NODE(State::BATTLE_ROUND_START,&flowerStart,false,false,SoulScope::STAGE,true)})
SOUL_PROGRAM(2506,{
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&popeEnter,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_START,&popeStart,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_END,&popeEnd,false,false,SoulScope::STAGE,true)})
