// 11月20日羁绊、米铃娜。effect_icon 2168–2170，词条 489、599、600。
// 章数挂场上精灵，TEAM 监听在每次入场转给接替者。下场者不保留同一份。
#include "pets_a_stage.h"
#include "add12_common.h"
#include "../absorb.h"
namespace {
using C=BattleContext;
using A=const SoulNodeArgs&;
using R=EffectResult;
constexpr R ok=R::kOk;
constexpr int Corpse=600,Hat=599,Debt=2572001,Start=2573001,Success=2573002,
    HatSpeed=2569001,HatBoost=2569002,HatDodge=2569003;
int count151(const ElfPet& p,int id){
    for(auto& m:p.marks)if(m.id==id)return m.count;
    return 0;
}
void put151(ElfPet& p,int id,int n){
    if(n<=0)remove_mark(p.marks,id);
    else add_mark(p.marks,id,id==Hat?"帽子":"奈落伏尸",std::min(id==Hat?4:6,n));
}
void corpse(C* c,int s){
    auto& p=c->getPet(s);
    int t=1-s,n=count151(p,Corpse);
    if(!n||c->getPet(t).hp<=0)return;
    put151(p,Corpse,n-1);
    int lost=absorb_hp::take(c,s,t,resolve_pet_max_hp(c->getPet(t))/6,DamageKind::PERCENT_VALUE).lost;
    auto& debt=c->getPet(t).soulmark_storage[Debt];
    debt=any_int_or(debt)+lost;
}
R shuraTeam(C* c,A a){
    int s=a.owner,host=a.host_slot;
    if(!c->seerRobot[s].elfPets[host].soulmark_storage.emplace(2572002,1).second)return ok;
    put151(c->getPet(s),Corpse,6);
    c->event_center_.register_watcher(EventType::EVENT_PP_REDUCED,s,c->roundCount,0,false,
        [s](C* b,const BattleEvent& e){
            if(e.target==1-s&&e.slot>=0&&e.slot<5&&e.amount>0&&b->getPet(e.target).skills[e.slot].pp==0)
                corpse(b,s);
        },WatcherScope::TEAM,0,2572,BattleCallbackCopy::Audited);
    c->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,c->roundCount,0,false,
        [s,host](C* b,const BattleEvent& e){
            int t=e.actor,prev=b->prev_on_stage_slot[t];
            if(prev<0||prev>=6)return;
            auto& old=b->seerRobot[t].elfPets[prev];
            if(t==s){
                if(b->on_stage[s]!=host)put151(b->getPet(t),Corpse,count151(old,Corpse));
                remove_mark(old.marks,Corpse);
                return;
            }
            int n=any_int_or(old.soulmark_storage[Debt]);
            old.soulmark_storage.erase(Debt);
            auto& shura=b->seerRobot[s].elfPets[host];
            if(!n||shura.hp<=0)return;
            if(b->on_stage[s]==host)absorb_hp::take(b,s,t,n,DamageKind::FIXED);
            else{
                g_core->deal_pink_damage(b,t,n,DamageKind::FIXED,s);
                shura.hp=std::min(resolve_pet_max_hp(shura),shura.hp+n);
            }
        },WatcherScope::TEAM,0,2572,BattleCallbackCopy::Audited);
    return ok;
}
R shuraEnter(C* c,A a){put151(c->getPet(a.owner),Corpse,6);return ok;}
R shuraStart(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);int top=resolve_pet_max_hp(p);
    if(top<=0)return ok;
    int steps=(top-p.hp)*5/top;
    // 回合开始按血线直接计算。未选招的预告也必须一致，放弃、换人、用药由
    // handle_BattleFirstMoveRight 的 is_skill_action 在比较前排除。
    c->ws.preemptive_level[s]+=3-steps;
    int pct=30*(1+steps/2);
    c->ws.damage_add_pct[s]+=pct;
    for(auto& v:c->ws.damage_reduce_add[s])if(!v){v=pct;break;}
    return ok;
}
R shuraAfter(C* c,A a){
    int s=a.owner,t=1-s;
    if(!add12::acting(c,s)||c->skill_use_seq[s]<=c->ws.skill_use_seq_round_start[s])return ok;
    int hp=c->getPet(t).hp;
    corpse(c,s);
    if(hp>0&&c->getPet(t).hp>=hp)
        g_core->apply_anomaly_checked(c,t,0,random_anomaly_duration(),s,100,ChanceSource::SoulMark);
    return ok;
}
void protect(C* c,int s){
    auto& p=c->getPet(s);
    if(!any_int_or(p.on_stage_storage[Success])){c->ws.optimal_elem_rounds[s]=2;return;}
    c->grant_immunity(s,ImmunityType::STAT_DROP,coverage_all(),0,0,0,true,EffectScope::ON_STAGE,0,2573);
    int slot=c->on_stage[s];
    c->grant_immunity(1-s,ImmunityType::STAT_DROP_LOCK,coverage_all(),0,0,0,true,EffectScope::ON_STAGE,
        0,2573,ImmunityTier::Modern,[s,slot](const C* b,int){return b->on_stage[s]==slot;});
}
R pandoraEnter(C* c,A a){
    bool success=false;
    for(int i=0;i<6;++i)success|=g_core->stat_drop(c,a.opp,i,1,a.owner)==StatDropResult::SUCCESS;
    c->getPet(a.owner).on_stage_storage[Success]=int(success);
    protect(c,a.owner);
    return ok;
}
R pandoraStart(C* c,A a){
    int s=a.owner;auto& p=c->getPet(s);
    p.on_stage_storage[Start]=p.hp;
    protect(c,s);
    if(p.hp>c->getPet(1-s).hp){
        ++c->ws.preemptive_level[s];
        c->ws.damage_add_pct[s]+=50;
    }
    return ok;
}
R pandoraEnd(C* c,A a){
    int s=a.owner;auto& p=c->getPet(s);
    if(p.hp>0&&2*p.hp<any_int_or(p.on_stage_storage[Start])){
        int before=p.hp;
        g_core->heal_amount(c,s,resolve_pet_max_hp(p)/3);
        if(p.hp>before)g_core->deal_pink_damage(c,1-s,p.hp-before,DamageKind::PERCENT_VALUE,s);
    }
    return ok;
}
R mailEntry(C* c,A a){
    int s=a.owner,host=a.host_slot;
    if(c->getPet(s).id!=4969||!c->getPet(s).soulmark_storage.emplace(2569004,1).second)return ok;
    c->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,c->roundCount,0,false,
        [s,host](C* b,const BattleEvent& e){
            int old=b->prev_on_stage_slot[s];
            if(e.actor!=s||old<0||old>=6)return;
            auto& p=b->seerRobot[s].elfPets[old];int n=count151(p,Hat);
            remove_mark(p.marks,Hat);
            if(old==host&&e.switch_cause==0)n+=2;
            put151(b->getPet(s),Hat,n);
        },WatcherScope::TEAM,0,2569,BattleCallbackCopy::Audited);
    c->register_damage_effect(DamagePhase::BLOCK,s,DamageEffectCategory::BLOCK,
        [](C* b,int side){
            auto& d=b->resolvedDamage;
            if(d.defenderId!=side||!d.isRed||d.final<=0)return;
            auto& p=b->getPet(side);int n=count151(p,Hat);if(!n)return;
            bool locked=b->rule_center_.is_switch_locked(side,b->roundCount);
            for(int i=0;i<=kOfficialAbnormalStatusMaxId;++i)
                locked|=abnormal_status_blocks_active_switch(AbnormalStatusId(i))&&g_core->has_active_anomaly(b,side,i);
            if(locked){d.final=0;put151(p,Hat,n-1);}
        },EffectScope::TEAM,BattleCallbackCopy::Audited);
    return ok;
}
R mailStart(C* c,A a){
    if(c->getPet(a.owner).id!=4969)return ok; // 同号 4967 米铃不在本批
    int s=a.owner;auto& p=c->getPet(s);
    if(any_int_or(p.on_stage_storage[HatSpeed],-1)==c->roundCount)
        ++c->ws.preemptive_level[s];
    c->ws.damage_add_pct[s]+=any_int_or(p.soulmark_storage[HatBoost]);
    if(add12::attack(c,1-s))c->ws.dodge_rate[s]+=any_int_or(p.on_stage_storage[HatDodge])/100.f;
    return ok;
}
R mailEnd(C* c,A a){
    if(c->getPet(a.owner).id!=4969)return ok; // 同号 4967 米铃不在本批
    int s=a.owner;auto& p=c->getPet(s);auto& row=p.soulMark.args.owned_int_args;
    if(p.hp<=0)return ok;
    if(p.hp<c->getPet(1-s).hp)p.on_stage_storage[HatSpeed]=c->roundCount+1;
    else if(p.hp>c->getPet(1-s).hp)
        g_core->apply_anomaly_checked(c,1-s,row.at(1),random_anomaly_duration(),s,row.at(0),ChanceSource::SoulMark);
    int first=c->is_second_mover(s)?1-s:s;
    if(c->skill_use_seq[first]>c->ws.skill_use_seq_round_start[first]){
        bool own=first==s;
        auto& n=own?p.soulmark_storage[HatBoost]:p.on_stage_storage[HatDodge];
        n=std::min(row.at(own?3:5),any_int_or(n)+row.at(own?2:4));
    }
    return ok;
}
R mailHeal(C* c,A a){
    if(c->getPet(a.owner).id!=4969)return ok; // 同号 4967 米铃不在本批
    int s=a.owner;auto& p=c->getPet(s);
    if(p.hp>0&&!c->ws.round_taken_attack_damage[s])
        g_core->heal_amount(c,s,resolve_pet_max_hp(p)/p.soulMark.args.owned_int_args.at(6));
    return ok;
}
}
#define L151(st,fn) SOUL_NODE(State::st,&pets_a::on_stage<fn>,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(2572,{
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&shuraTeam,false,true,SoulScope::ROSTER,true),
    L151(OPERATION_ENTER_EXIT_STAGE,shuraEnter),L151(BATTLE_ROUND_START,shuraStart),
    L151(BATTLE_FIRST_AFTER_ACTION,shuraAfter),L151(BATTLE_SECOND_AFTER_ACTION,shuraAfter)})
SOUL_PROGRAM(2573,{L151(OPERATION_ENTER_EXIT_STAGE,pandoraEnter),
    L151(BATTLE_ROUND_START,pandoraStart),L151(BATTLE_ROUND_END,pandoraEnd)})
SOUL_PROGRAM(2569,{L151(OPERATION_ENTER_EXIT_STAGE,mailEntry),L151(BATTLE_ROUND_START,mailStart),
    L151(BATTLE_ROUND_END,mailEnd),L151(BATTLE_OLD_ROUND_END_2,mailHeal)})
#undef L151
