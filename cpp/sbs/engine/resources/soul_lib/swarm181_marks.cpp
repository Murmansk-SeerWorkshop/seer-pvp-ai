// effect_icon 1433、707、2058、1427，effect_des 319、328、337、480。
#include "pets_a_stage.h"
#include "../damage_amp.h"
#include "../absorb.h"
#include "../moves_lib/add09_carrier.h"
namespace {
using C=BattleContext;
using A=const SoulNodeArgs&;
constexpr auto ok=EffectResult::kOk;
constexpr int opening=1810002, critEnd=1810003, relay=1810004, high=1810005, low=1810006,
              knots=1810007, reverseAt=1810008, guardAt=1810009, registered=1810010, pending=1810014;
template<class F> void watch(C* c,int s,EventType event,F fn){
    c->event_center_.register_watcher(event,s,c->roundCount,0,false,fn,WatcherScope::ON_STAGE,
        c->watcher_valid_id[s],c->getPet(s).soulMark.id,BattleCallbackCopy::Audited);
}
bool inflict(C* c,int s,AbnormalStatusId id,int chance=100){
    return anomaly_triggered(g_core->apply_anomaly_checked(c,1-s,int(id),-1,s,chance,ChanceSource::SoulMark));
}
// 坎贝尔的两种盾分别按来源追踪，别的盾尚存也不能掩盖一次破盾。
EffectResult bullEnter(C* c,A a){
    if(c->is_boss_challenge)return ok;
    int s=a.owner;
    auto& p=c->getPet(s);
    const auto& r=p.soulMark.args.owned_int_args;
    p.on_stage_storage[opening]=true;
    p.shield_bank_.add(ShieldBank::kSoulShieldPriority,r.at(0),1804,0);
    p.hood_bank_.add(ShieldBank::kSoulShieldPriority,r.at(1),1804,0);
    int cap=resolve_pet_max_hp(p);
    if(p.hp==cap)for(int i=0;i<6;i++)g_core->stat_drop(c,1-s,i,r.at(3),s);
    else g_core->heal_amount(c,s,cap/r.at(2));
    if(p.soulmark_storage.emplace(registered,true).second)
        c->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,c->roundCount,0,false,
            [s,slot=a.host_slot](C* b,const BattleEvent& e){
                if(e.actor!=s||b->prev_on_stage_slot[s]!=slot)return;
                auto& old=b->seerRobot[s].elfPets[slot];
                old.shield_bank_.erase_source(1804);
                old.hood_bank_.erase_source(1804);
            },WatcherScope::TEAM,0,1804,BattleCallbackCopy::Audited);
    watch(c,s,EventType::EVENT_SKILL_USED,[s](C* b,const BattleEvent& e){
        int t=1-s;
        if(e.actor!=t||e.used_attribute||b->getPet(s).hp<=0)return;
        const auto& row=b->getPet(s).soulMark.args.owned_int_args;
        int i=b->executing_skill_slot(t);
        if(i<0||i>=5||b->ws.skill_power_view[t]<=row.at(4))return;
        b->ws.must_crit[s]=true;
        b->getPet(s).on_stage_storage[critEnd]=b->roundCount+row.at(6);
        if(inflict(b,s,AbnormalStatusId::Burn,row.at(5)))return;
        auto& pp=b->getPet(t).skills[i].pp;
        if(pp<=0)return;
        int amount=std::min(pp,row.at(7));
        pp-=amount;
        b->event_center_.emit({EventType::EVENT_PP_REDUCED,s,t,amount,int(b->currentState),-1,false,i});
    });
    return ok;
}
EffectResult bullStart(C* c,A a){
    if(any_int_or(c->getPet(a.owner).on_stage_storage[critEnd],-1)>=c->roundCount)
        c->ws.must_crit[a.owner]=true;
    return ok;
}
EffectResult bullEnd(C* c,A a){
    auto& p=c->getPet(a.owner);
    if(p.on_stage_storage.erase(opening)&&p.hp>0&&
       (!p.shield_bank_.quantity_of(1804)||!p.hood_bank_.quantity_of(1804)))
        inflict(c,a.owner,AbnormalStatusId::Incinerate);
    return ok;
}
// 费德约克。对方按回合，接替者按实际使用次数。两个时钟分开。
EffectResult priority(C* c,const EffectArgs& a){
    int s=a.int_args[0],delta=a.int_args[1];
    if(c->roundChoice[s][0]!=1)return ok;
    if(delta>0){
        auto& mem=c->getPet(s).on_stage_storage;
        if(!mem.contains(relay)||any_int_or(mem.at(relay))<=0)return ok;
        amp_extra(c,s,100);
    }else{
        if(c->roundCount<a.int_args[2]||c->roundCount>=a.int_args[3])return ok;
        c->ws.damage_reduce_add[1-s][0]+=50;
    }
    c->ws.preemptive_level[s]+=delta;
    return ok;
}
void grant(C* c,int s,int delta,int first,int end){
    const auto st=State::BATTLE_FIRST_MOVE_RIGHT;
    Effect fx(delta>0?98901:98902,0,s,-1,EffectArgs(std::vector<int>{s,delta,first,end}),priority);
    auto node=std::make_unique<ContinuousEffect>(fx,st,s,-1,c->roundCount);
    node->source_id_=989;
    c->register_soulmark_effect(st,s,std::move(node));
}
EffectResult tankEnter(C* c,A a){
    if(c->is_boss_challenge)return ok;
    int s=a.owner;
    watch(c,s,EventType::EVENT_DEATH,[s](C* b,const BattleEvent& e){
        if(e.target!=s||e.slot!=b->on_stage[s])return;
        const auto& row=b->getPet(s).soulMark.args.owned_int_args;
        b->getPet(s).soulmark_storage[pending]=true;
        grant(b,1-s,-row.at(2),b->roundCount+1,b->roundCount+1+row.at(0));
        // 只挂一个跨换宠监听，复活后再次阵亡可重新发放。
        if(!b->getPet(s).soulmark_storage.emplace(1810015,true).second)return;
        b->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,b->roundCount,0,false,
            [s,n=row.at(0),bonus=row.at(1),slot=e.slot](C* x,const BattleEvent& ev){
                if(ev.actor!=s||x->prev_on_stage_slot[s]!=slot)return;
                auto& old=x->seerRobot[s].elfPets[slot];
                if(!old.soulmark_storage.erase(pending))return;
                x->getPet(s).on_stage_storage[relay]=n;
                grant(x,s,bonus,0,0);
                watch(x,s,EventType::EVENT_SKILL_USED,[s](C* w,const BattleEvent& used){
                    if(used.actor!=s)return;
                    auto& left=w->getPet(s).on_stage_storage[relay];
                    left=std::max(0,any_int_or(left)-1);
                });
            },WatcherScope::TEAM,0,989,BattleCallbackCopy::Audited);
    });
    return ok;
}
// 锢灵·舞。回合开始锁定体力分支，攻击伤害比较落地红伤，400 不封。
EffectResult danceEnter(C* c,A a){
    if(c->is_boss_challenge)return ok;
    int s=a.owner;
    watch(c,s,EventType::EVENT_TAKE_DAMAGE,[s](C* b,const BattleEvent& e){
        if(e.target!=s||e.actor!=1-s||e.damage_kind!=int(DamageKind::NORMAL)||e.amount<=0)return;
        auto& r=b->getPet(s).soulMark.args.owned_int_args;
        if(e.amount>=r.at(0)&&e.amount<=r.at(1))return;
        auto kind=e.amount<r.at(0)?SealKind::SEAL_ATTRIBUTE:SealKind::SEAL_ATTACK;
        b->rule_center_.grant_seal(s,b->on_stage[s],1798,1-s,kind,0,r.at(7),true,
            EffectScope::ON_STAGE,nullptr,0,false,b->roundCount+1);
    });
    watch(c,s,EventType::EVENT_SKILL_USED,[s](C* b,const BattleEvent& e){
        if(e.actor!=s||e.used_attribute||!b->getPet(s).on_stage_storage.contains(high))return;
        auto& r=b->getPet(s).soulMark.args.owned_int_args;
        if(!inflict(b,s,AbnormalStatusId::Bind,r.at(3)))
            g_core->deal_pink_damage(b,1-s,resolve_pet_max_hp(b->getPet(1-s))/r.at(4),DamageKind::PERCENT_VALUE,s);
    });
    return ok;
}
EffectResult danceStart(C* c,A a){
    if(c->is_boss_challenge)return ok;
    auto& p=c->getPet(a.owner);
    const auto& r=p.soulMark.args.owned_int_args;
    p.on_stage_storage.erase(high);p.on_stage_storage.erase(low);
    if(p.hp*r.at(2)>resolve_pet_max_hp(p))p.on_stage_storage[high]=true;
    if(p.hp*r.at(5)<resolve_pet_max_hp(p))p.on_stage_storage[low]=true;
    return ok;
}
EffectResult danceEnd(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    if(p.hp>0&&p.on_stage_storage.erase(low)){
        int before=p.hp;
        g_core->heal_amount(c,s,resolve_pet_max_hp(p)/p.soulMark.args.owned_int_args.at(6));
        if(p.hp>before)g_core->deal_pink_damage(c,1-s,p.hp-before,DamageKind::PERCENT_VALUE,s);
    }
    return ok;
}
// 嘲风。风龙结不是公开状态。战斗开始只发一次，转系更新本体和场上视图。
EffectResult windInit(C* c,A a){
    int slot=c->find_mark_in_roster(a.owner,2479);
    if(slot<0)return ok;
    auto& p=c->seerRobot[a.owner].elfPets[slot];
    if(!c->is_boss_challenge)p.soulmark_storage.emplace(knots,p.soulMark.args.owned_int_args.at(0));
    return ok;
}
void gain(C* c,int s,int pct,bool attempted){
    auto& p=c->getPet(s);
    if(p.hp<=0||pct<=0||p.soulMark.id!=2479)return;
    auto& n=p.soulmark_storage[knots];
    int total=std::min(1000,(any_int_or(n)+50)*100/pct);
    n=total;
    if(attempted&&total>500)g_core->dispel_active_anomalies(c,s);
    if(total<1000||p.elementalAttributes[0]==15)return;
    n=0;
    g_core->heal_amount(c,s,resolve_pet_max_hp(p));
    for(int i=0;i<5;i++)g_core->pp_restore_slot(c,s,c->on_stage[s],i);
    for(int i=0;i<2;i++){
        int id=i?0:15;
        p.elementalAttributes[i]=id;
        c->elf_element_view[s][i]=id;
        c->ws.view_elementalAttributes[s][i]=id;
    }
}
EffectResult windEnter(C* c,A a){
    if(c->is_boss_challenge)return ok;
    int s=a.owner;
    // 与 battle_primitives.cpp 的私有执行通知一致，失败掷点、抵抗、免疫均计一次。
    watch(c,s,EventType::EVENT_ANOMALY_ATTEMPT,[s](C* b,const BattleEvent& e){
        if(e.actor==1-s&&e.target==s)gain(b,s,e.amount,true);
    });
    c->register_pink_damage_effect(PinkDamagePhase::REDUCE_EXTRA,s,[](C* b,int side){
        auto& d=b->resolvedPink;
        if(d.target==side&&any_int_or(b->getPet(side).on_stage_storage[guardAt],-1)==b->roundCount)
            d.final/=2;
    },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    c->register_damage_effect(DamagePhase::REDUCE_PCT,s,DamageEffectCategory::MITIGATE,[](C* b,int side){
        auto& d=b->resolvedDamage;
        auto& self=b->getPet(side);
        if(d.defenderId==side&&d.attackerId==1-side&&d.isRed&&!d.isDirect&&self.elementalAttributes[0]==15&&
           g_core->restraint_multiplier(b->getPet(1-side).elementalAttributes.data(),self.elementalAttributes.data())>1)
            d.reduce_extra(50);
    },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    return ok;
}
EffectResult windStart(C* c,A a){
    if(c->is_boss_challenge)return ok;
    int s=a.owner;
    auto& p=c->getPet(s);
    if(any_int_or(p.on_stage_storage[reverseAt],-1)==c->roundCount){
        if(g_core->stat_boost_reversal(c,1-s)==StatReversalResult::REVERSED)
            p.on_stage_storage[guardAt]=c->roundCount;
        else c->rule_center_.grant_switch_lock(s,2479,1-s,2,c->roundCount+1);
    }
    if(p.hp*2>resolve_pet_max_hp(p))p.on_stage_storage[reverseAt]=c->roundCount+1;
    return ok;
}
EffectResult windEnd(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    if(c->is_boss_challenge||p.hp<=0||2*p.hp>=resolve_pet_max_hp(p))return ok;
    gain(c,s,100,false);
    auto result=absorb_hp::take(c,s,1-s,500,DamageKind::FIXED);
    if(result.immune)inflict(c,s,AbnormalStatusId::Incinerate);
    return ok;
}
#define STAGE181(st,fn) SOUL_NODE(State::st,&pets_a::on_stage<fn>,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(1804,{STAGE181(OPERATION_ENTER_EXIT_STAGE,bullEnter),STAGE181(BATTLE_ROUND_START,bullStart),
                   STAGE181(BATTLE_ROUND_END,bullEnd)})
SOUL_PROGRAM(989,{STAGE181(OPERATION_ENTER_EXIT_STAGE,tankEnter)})
SOUL_PROGRAM(1798,{STAGE181(OPERATION_ENTER_EXIT_STAGE,danceEnter),STAGE181(BATTLE_ROUND_START,danceStart),
                   STAGE181(BATTLE_ROUND_END,danceEnd)})
SOUL_PROGRAM(2479,{SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&windInit,true,false,SoulScope::ROSTER,true),
                   STAGE181(OPERATION_ENTER_EXIT_STAGE,windEnter),STAGE181(BATTLE_ROUND_START,windStart),
                   STAGE181(BATTLE_ROUND_END,windEnd)})
#undef STAGE181
}
