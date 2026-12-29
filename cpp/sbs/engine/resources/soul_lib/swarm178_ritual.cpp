// effect_icon 1366、2273、2336。常驻计数分别归本次站场、本宠或己方。
#include "common.h"
#include "../absorb.h"
#include "../moves_lib/add09_carrier.h"
namespace {
using C=BattleContext;
using A=const SoulNodeArgs&;
using R=EffectResult;
constexpr auto ok=R::kOk;
constexpr int attacks=1780001, spells=1780002, boost=1780003, lastHP=1780004;
constexpr int needDrain=1780005, first=1780006, fast=1780007, restore=1780008;
constexpr int festival=1780009, barrier=1780010, reserveHP=1780017;
template<class Fn> void listen(C* c,int s,EventType type,int source,Fn fn,bool team=false){
    c->event_center_.register_watcher(type,s,c->roundCount,0,false,fn,
        team?WatcherScope::TEAM:WatcherScope::ON_STAGE,c->watcher_valid_id[s],source,BattleCallbackCopy::Audited);
}
bool here(C* c,A a){return a.host_slot==c->on_stage[a.owner]&&c->getPet(a.owner).hp>0;}
void absorb(C* c,int s){
    auto& p=c->getPet(s);
    auto& row=p.soulMark.args.owned_int_args;
    auto& count=p.on_stage_storage[attacks];
    int pct=std::min(row.at(1),row.at(0)+5*any_int_or(count));
    count=any_int_or(count)+1;
    int amount=resolve_pet_max_hp(c->getPet(1-s))*pct/100;
    absorb_hp::take(c,s,1-s,amount,DamageKind::PERCENT_VALUE);
}
void empower(C* c,int s){
    auto& p=c->getPet(s);
    auto& row=p.soulMark.args.owned_int_args;
    auto& count=p.on_stage_storage[spells];
    p.on_stage_storage[boost]=std::min(row.at(3),row.at(2)+10*any_int_or(count));
    count=any_int_or(count)+1;
}
void parting(C* c,int s){
    auto& p=c->getPet(s);
    auto& row=p.soulMark.args.owned_int_args;
    if(g_core->clear_stat_boosts_as(c,1-s,s)>0&&
       anomaly_triggered(g_core->apply_anomaly_checked(c,1-s,int(AbnormalStatusId::Fear),
           random_anomaly_duration(),s,row.at(4),ChanceSource::SoulMark)))return;
    g_core->deal_pink_damage(c,1-s,resolve_pet_max_hp(p)/row.at(5),DamageKind::FIXED,s);
}
R enterPriest(C* c,A a){
    int s=a.owner;
    listen(c,s,EventType::EVENT_SKILL_USED,1366,[s](C* b,const BattleEvent& e){
        if(e.actor==s&&b->getPet(s).hp>0)(e.used_attribute?empower:absorb)(b,s);
    });
    listen(c,s,EventType::EVENT_DEATH,1366,[s](C* b,const BattleEvent& e){
        if(e.target==s&&e.slot==b->on_stage[s])parting(b,s);
    });
    return ok;
}
R startPriest(C* c,A a){
    if(!here(c,a))return ok;
    auto& m=c->getPet(a.owner).on_stage_storage;
    if(m.count(boost)){c->ws.damage_add_pct[a.owner]+=any_int_or(m[boost]);m.erase(boost);}
    return ok;
}
R endPriest(C* c,A a){
    int s=a.owner;
    if(here(c,a)&&c->getPet(s).soulmark_storage.count(barrier)&&
       c->skill_use_seq[s]==c->ws.skill_use_seq_round_start[s]){
        absorb(c,s);empower(c,s);parting(c,s);
    }
    return ok;
}
R enterHunter(C* c,A a){
    int s=a.owner;
    listen(c,s,EventType::EVENT_HIT,2273,[s](C* b,const BattleEvent& e){
        if(e.actor!=s)return;
        auto& r=b->getPet(s).soulMark.args.owned_int_args;
        if(b->ws.skill_type_view[s]==int(SkillType::Attribute)){
            // effect_des 464：没有另写去向时，回给当次实际使用招。
            int gains=0;
            for(auto& sk:b->getPet(1-s).skills)if(sk.id>0)gains+=std::clamp(sk.pp,0,r.at(2));
            g_core->pp_reduce(b,1-s,r.at(2));
            const int slot=b->executing_skill_slot(s);
            if(gains>0&&slot>=0&&slot<5)g_core->pp_restore_points(b,s,slot,gains);
        }else{
            int order[]={0,1,2,3,4,5};
            for(int i=0;i<std::min(6,r.at(0));++i){
                std::swap(order[i],order[choose_soul_range(*b,2273,i,s,1-s,i,5)]);
                if(g_core->stat_drop(b,1-s,order[i],r.at(1),s)==StatDropResult::SUCCESS)
                    g_core->stat_change(b,s,order[i],r.at(1));
            }
        }
    });
    return ok;
}
R startHunter(C* c,A a){
    if(!here(c,a))return ok;
    int s=a.owner;
    auto& p=c->getPet(s);
    auto& memo=p.on_stage_storage;
    // 首次没有上一回合，按本次体力相等。退场清历史。
    memo[needDrain]=int(memo.count(lastHP)&&p.hp<any_int_or(memo[lastHP]));
    memo[lastHP]=p.hp;
    return ok;
}
R priorityHunter(C* c,A a){
    if(here(c,a)&&!any_int_or(c->getPet(a.owner).on_stage_storage[needDrain])){
        c->ws.preemptive_level[a.owner]+=c->getPet(a.owner).soulMark.args.owned_int_args.at(3);
        c->ws.must_hit_grant[a.owner]=true;
    }
    return ok;
}
R afterHunter(C* c,A a){
    int s=a.owner;
    if(here(c,a)&&any_int_or(c->getPet(s).on_stage_storage[needDrain])&&
       c->skill_use_seq[s]>c->ws.skill_use_seq_round_start[s])
        g_core->drain_hp(c,s,1-s,c->getPet(s).soulMark.args.owned_int_args.at(4));
    return ok;
}
// 时点一览 §5：神祭在命中后、自然扣费前。损失量只看本招。
void sacrifice(C* c,int s){
    int slot=c->executing_skill_slot(s);
    if(slot<0||slot>=5)return;
    auto& p=c->getPet(s);
    auto& sk=p.skills[slot];
    auto& m=p.on_stage_storage;
    const bool repeat=m.count(festival)&&any_int_or(m[festival])>=c->roundCount;
    // 2256「直到 PP 值归零」只消费这次命中时可用的 PP。
    // 2336 是发动成本，与自然扣费一样不发「被削/被清」事件。
    // 否则致死伤害立即投递时，金之肃革会把刚花掉的 PP 补回。
    int left=repeat?sk.pp:1;
    do{
        if(sk.pp<=0)break;
        --sk.pp;
        if(!roll_soul_percent(*c,2336,0,s,1-s,std::min(100,20*(sk.maxPP-sk.pp))))continue;
        if(g_core->has_active_anomaly(c,s,0))
            g_core->set_anomaly_rounds(c,s,0,g_core->get_abnormal_status_end_round(c,s,0)-c->roundCount+1);
        else g_core->apply_anomaly(c,s,0,3,s);
        if(!anomaly_triggered(g_core->apply_anomaly(c,1-s,0,3,s)))
            g_core->deal_pink_damage(c,1-s,70,DamageKind::FIXED,s);
    }while(--left>0&&p.hp>0);
}
R enterElder(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    p.soulmark_storage.erase(restore);
    p.soulmark_storage.erase(reserveHP);
    int full=0;
    for(auto& sk:p.skills)full+=sk.id>0&&sk.pp>0&&sk.pp==sk.maxPP;
    p.on_stage_storage[fast]=full;
    p.on_stage_storage[first]=1;
    c->register_pink_damage_effect(PinkDamagePhase::REDUCE_EXTRA,s,[](C* b,int side){
        auto& d=b->resolvedPink;
        if(d.target==side&&b->getPet(side).on_stage_storage.count(first))d.final=std::min(70,d.final);
    },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    listen(c,s,EventType::EVENT_HIT,2336,[s](C* b,const BattleEvent& e){
        if(e.actor==s)b->getPet(s).on_stage_storage[1780016]=1;
    });
    listen(c,s,EventType::EVENT_BREAK,2336,[s](C* b,const BattleEvent& e){
        if(e.target==s)b->getPet(s).on_stage_storage.erase(festival);
    });
    return ok;
}
R afterElder(C* c,A a){
    if(here(c,a)&&c->getPet(a.owner).on_stage_storage.erase(1780016))sacrifice(c,a.owner);
    return ok;
}
R reserve(C* c,A a){
    int s=a.owner,i=a.host_slot;
    auto& p=c->seerRobot[s].elfPets[i];
    if(p.soulmark_storage.count(1780011))return ok;
    p.soulmark_storage[1780011]=1;
    listen(c,s,EventType::EVENT_SWAP,2336,[s,i](C* b,const BattleEvent& e){
        if(e.actor!=s||b->prev_on_stage_slot[s]!=i)return;
        auto& old=b->seerRobot[s].elfPets[i];
        if(old.hp<=0)return;
        int saved=any_int_or(old.soulmark_storage[reserveHP],old.shield_bank_.total()+old.hood_bank_.total());
        old.hp=std::min(resolve_pet_max_hp(old),old.hp+saved);
        old.soulmark_storage.erase(reserveHP);
        int empty=0;
        for(auto& sk:old.skills)empty+=sk.id>0&&sk.pp==0;
        old.soulmark_storage[restore]=empty;
    },true);
    return ok;
}
// 在操作阶段切换会清掉离场者的盾罩，保留上一决策点的值供主动换宠结算。
R saveShields(C* c,A a){
    if(here(c,a)){
        auto& p=c->getPet(a.owner);
        p.soulmark_storage[reserveHP]=p.shield_bank_.total()+p.hood_bank_.total();
    }
    return ok;
}
R priorityElder(C* c,A a){
    if(here(c,a)&&any_int_or(c->getPet(a.owner).on_stage_storage[fast])>0)
        ++c->ws.preemptive_level[a.owner];
    return ok;
}
R endElder(C* c,A a){
    int s=a.owner;
    auto& p=c->seerRobot[s].elfPets[a.host_slot];
    if(p.hp<=0)return ok;
    if(!here(c,a)){
        auto& n=p.soulmark_storage[restore];
        if(any_int_or(n)>0){
            for(auto& sk:p.skills)if(sk.id>0&&sk.pp>=0&&sk.pp<sk.maxPP)++sk.pp;
            n=any_int_or(n)-1;
        }
        return ok;
    }
    p.on_stage_storage.erase(first);
    auto& left=p.on_stage_storage[fast];left=std::max(0,any_int_or(left)-1);
    constexpr int clock=int(AbnormalStatusId::Overclock);
    if(!g_core->has_active_anomaly(c,s,0)&&!g_core->has_active_anomaly(c,s,clock))return ok;
    int rounds=0;bool convert=false;
    for(int i=0;i<=kOfficialAbnormalStatusMaxId;++i)
        if(g_core->has_active_anomaly(c,s,i)){
            rounds+=std::max(0,g_core->get_abnormal_status_end_round(c,s,i)-c->roundCount-1);
            convert|=i!=clock;
        }
    if(rounds>0){
        if(convert){
            g_core->dispel_active_anomalies(c,s);
            g_core->apply_anomaly_raw(c,s,clock,rounds+1,s);
            rounds=std::max(0,g_core->get_abnormal_status_end_round(c,s,clock)-c->roundCount-1);
        }
        if(p.hp>1)g_core->deal_true_damage(c,s,std::min(70*rounds,p.hp-1),s);
    }
    return ok;
}
}
#define ST(where,fn) SOUL_NODE(State::where,&fn,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(1366,{ST(OPERATION_ENTER_EXIT_STAGE,enterPriest),ST(BATTLE_ROUND_START,startPriest),
                   ST(BATTLE_ROUND_END,endPriest)})
SOUL_PROGRAM(2273,{ST(OPERATION_ENTER_EXIT_STAGE,enterHunter),ST(BATTLE_ROUND_START,startHunter),
                   ST(BATTLE_FIRST_MOVE_RIGHT,priorityHunter),ST(BATTLE_FIRST_AFTER_ACTION,afterHunter),
                   ST(BATTLE_SECOND_AFTER_ACTION,afterHunter)})
SOUL_PROGRAM(2336,{SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&reserve,false,true,SoulScope::ROSTER,true),
                   ST(OPERATION_ENTER_EXIT_STAGE,enterElder),ST(BATTLE_FIRST_MOVE_RIGHT,priorityElder),ST(BATTLE_ROUND_COMPLETION,saveShields),
                   ST(BATTLE_FIRST_AFTER_ACTION,afterElder),ST(BATTLE_SECOND_AFTER_ACTION,afterElder),
                   SOUL_NODE(State::BATTLE_OLD_ROUND_END_2,&endElder,false,false,SoulScope::ROSTER,true)})
#undef ST
