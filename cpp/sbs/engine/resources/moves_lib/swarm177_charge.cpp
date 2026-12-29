// 御象灵尊，蓄力与魂印 1595 共用同一宿主存储。1544/1547 走选择期路由。
#include "common.h"
namespace {
constexpr int charge=1770001;
constexpr auto ok=EffectResult::kOk;
EffectResult keep(BattleContext* c,const EffectArgs& a){
    int s=a.int_args[0];
    auto& p=c->getPet(s);
    int before=any_int_or(p.soulmark_storage[charge]);
    if(before>0){
        // 不预判红伤是否击杀，等本回合击败归属落定再还原。
        c->event_center_.register_watcher(EventType::EVENT_DEATH,s,c->roundCount,1,false,
            [s,before](BattleContext* b,const BattleEvent& e){
                if(e.actor==s && e.target==1-s && e.slot==b->on_stage[1-s] && b->getPet(s).hp>0)
                    b->getPet(s).soulmark_storage[charge]=before;
            },WatcherScope::ON_STAGE,c->watcher_valid_id[s],1543,BattleCallbackCopy::Audited);
    }
    return ok;
}
EffectResult shieldPriority(BattleContext* c,const EffectArgs& a){
    int s=a.int_args[0];
    if(c->getPet(1-s).shield_bank_.total()>0)++c->ws.preemptive_level[s];
    return ok;
}
EffectResult chargePriority(BattleContext* c,const EffectArgs& a){
    int s=a.int_args[0];
    c->ws.preemptive_level[s]+=any_int_or(c->getPet(s).soulmark_storage[charge])/3;
    return ok;
}
EffectResult sacrifice(BattleContext* c,const EffectArgs& a){
    int s=a.int_args[0];
    auto& p=c->getPet(s);
    // 减少的是当前体力，不改上限。八层免支付，保留按应减量算的真伤。
    int cost=std::min(max_hp_of(c,s)/2,std::max(0,p.hp-1));
    if(any_int_or(p.soulmark_storage[charge])<8)p.hp-=cost;
    if(cost>1)g_core->deal_true_damage(c,1-s,cost*2/3,s);
    return ok;
}
}
SKILL_EFFECT(1543,keep)
SKILL_EFFECT(1544,shieldPriority)
SKILL_EFFECT(1547,chargePriority)
SKILL_EFFECT(1550,sacrifice)
