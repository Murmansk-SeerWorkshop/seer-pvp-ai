
#include "common.h"
#include "../moves_lib/add09_carrier.h"

namespace {
using Node = const SoulNodeArgs&;
constexpr auto ok = EffectResult::kOk;
constexpr int formUsed=1900001, formEnd=1900002, lowFoe=1900003, highFoe=1900004;
constexpr int immunity=1900005, formImmune=1900006, pending=1900007;

EffectResult enterWu(BattleContext* c, Node a) {
    const int s=a.owner;
    c->grant_immunity(s,ImmunityType::STAT_DROP,coverage_all(),0,0,0,true,EffectScope::ON_STAGE,0,2119);
    const auto mask=(1ULL<<int(AbnormalStatusId::Burn)) | (1ULL<<int(AbnormalStatusId::Incinerate));
    c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),mask,0,immunity,true,EffectScope::ON_STAGE,0,2119,ImmunityTier::Ancient);
    return ok;
}
EffectResult startWu(BattleContext* c, Node a) {
    const int s=a.owner;
    auto& p=c->getPet(s);
    const auto& row=p.soulMark.args.owned_int_args;
    const auto& foe=c->getPet(1-s);
    auto& mem=p.on_stage_storage;
    const int delta=foe.hp*row.at(0)-resolve_pet_max_hp(foe);
    if(delta>0) mem[highFoe]=c->roundCount;
    if(delta<0) {
        mem[lowFoe]=c->roundCount;
        c->ws.preemptive_level[s]+=row.at(3);
    }
    const int max=resolve_pet_max_hp(p);
    if(p.hp>0 && p.hp*row.at(5)<max && !p.soulmark_storage.count(formUsed)){
        for(int i=0;i<kOfficialAbnormalStatusSlotCount;++i){
            if(!g_core->has_active_anomaly(c,s,i))continue;
            p.soulmark_storage[formUsed]=1;
            mem[formEnd]=c->roundCount+3;
            p.hp=max;
            for(int slot=0;slot<5;++slot)g_core->pp_restore_slot(c,s,c->on_stage[s],slot);
            g_core->dispel_active_anomalies(c,s);
            break;
        }
    }
    if(any_int_or(mem[formEnd])>c->roundCount){
        // 每轮重授，避免三轮结束时误删天生免疫。
        c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,1,formImmune,true,EffectScope::ON_STAGE,0,2119);
        c->ws.preemptive_level[s]+=row.at(6);
        c->ws.must_crit[s]=true;
    }
    return ok;
}
EffectResult hitWu(BattleContext* c, Node a){
    const int s=a.owner;
    auto& p=c->getPet(s);
    const auto& row=p.soulMark.args.owned_int_args;
    if(any_int_or(p.on_stage_storage[highFoe],-1)==c->roundCount)
        c->ws.damage_add_pct[s]+=row.at(1)*(c->crit_happened[s]?row.at(2):1);
    return ok;
}
EffectResult afterWu(BattleContext* c, Node a){
    const int s=a.owner;
    auto& p=c->getPet(s);
    if(any_int_or(p.on_stage_storage[lowFoe],-1)==c->roundCount && c->getPet(1-s).hp>0)
        g_core->deal_pink_damage(c,1-s,resolve_pet_max_hp(c->getPet(1-s))/p.soulMark.args.owned_int_args.at(4),
                                DamageKind::PERCENT_VALUE,s);
    return ok;
}

void beastPanel(BattleContext* c,int s,int slot){
    if(c->is_boss_challenge)return;
    auto& p=c->seerRobot[s].elfPets[slot];
    int extra=p.soulMark.args.owned_int_args.at(0);
    p.numericalBase[NumericalPropertyIndex::HP]+=extra;
    p.numericalProperties[NumericalPropertyIndex::HP]+=extra;
}
EffectResult beastEnter(BattleContext* c, Node a){
    const int s=a.owner;
    c->event_center_.register_watcher(EventType::EVENT_SKILL_USED,s,c->roundCount,0,false,
        [s](BattleContext* b,const BattleEvent& ev){
            if(ev.used_attribute || (ev.actor!=s && ev.actor!=1-s))return;
            auto& p=b->getPet(s);
            if(p.hp<=0 || p.soulMark.id!=1169)return;
            const auto& row=p.soulMark.args.owned_int_args;
            const int k=ev.actor==s?1:3;
            auto result=g_core->apply_anomaly_checked(b,1-s,int(AbnormalStatusId::Fear),
                random_anomaly_duration(),s,row.at(k),ChanceSource::SoulMark);
            if(!anomaly_triggered(result)){
                auto& debt=p.on_stage_storage[pending+k];
                debt=b->roundCount;
            }
        },WatcherScope::ON_STAGE,c->watcher_valid_id[s],1169,BattleCallbackCopy::Audited);
    return ok;
}
EffectResult beastEnd(BattleContext* c, Node a){
    const int s=a.owner;
    auto& p=c->getPet(s);
    for(int k:{1,3}){
        auto& debt=p.on_stage_storage[pending+k];
        if(any_int_or(debt,-1)!=c->roundCount || p.hp<=0 || c->getPet(1-s).hp<=0)continue;
        debt=-1;
        g_core->deal_pink_damage(c,1-s,resolve_pet_max_hp(p)/p.soulMark.args.owned_int_args.at(k+1),
                                DamageKind::PERCENT_VALUE,s);
    }
    return ok;
}

// 与 seer-robot.cpp 的药剂入口对接。禁回绑定用药方，额外真伤只在触发登场效果当轮。
constexpr int banUntil=1900020, medicineTurn=1900022, nominal=1900024, restored=1900026;
constexpr int trigger=1900028, defeated=1900032;
EffectResult tohTrigger(BattleContext* c, Node a){
    const int s=a.owner,t=1-s;
    const bool ko=c->currentState==State::BATTLE_DEFEAT_STATUS || c->currentState==State::BATTLE_OPPONENT_DEFEAT_STATUS;
    if(ko){
        int victim=c->currentState==State::BATTLE_DEFEAT_STATUS?s:t;
        if(any_int_or(c->getPet(s).on_stage_storage[defeated+victim],-1)!=c->roundCount ||
           c->getPet(victim).hp>0)return ok;
    }else{
        c->event_center_.register_watcher(EventType::EVENT_DEATH,s,c->roundCount,0,false,
            [s](BattleContext* b,const BattleEvent& ev){
                // 1416 直接消耗全部体力，不应把旧伤的来源认作本次击败方。
                if(ev.target<0 || ev.target>1 || ev.actor!=1-ev.target || ev.slot!=b->on_stage[ev.target] ||
                   ev.cause==int(DefeatCause::HP_CONSUME))return;
                b->getPet(s).on_stage_storage[defeated+ev.target]=b->roundCount;
            },WatcherScope::ON_STAGE,c->watcher_valid_id[s],2537,BattleCallbackCopy::Audited);
    }
    auto& mem=c->plugin_storage;
    // 死亡判定或补位时本轮已无用药机会，窗口从下一轮起算。
    int first=c->roundCount+int(ko || c->currentState==State::CHOOSE_AFTER_DEATH);
    mem[banUntil+t]=first+5;
    // 击败判定晚于战斗阶段结束，不能因此把“本回合”真伤移到下一轮。
    mem[trigger+t]=ko?c->roundCount:first;
    if(any_int_or(mem[medicineTurn+t],-1)==first && any_int_or(mem[restored+t])>0){
        // 对方先提交药品，本方随后中切时只撤销实际加上的血，不影响解异常。
        auto& q=c->getPet(t);
        q.hp=std::max(1,q.hp-any_int_or(mem[restored+t]));
        mem[restored+t]=0;
    }
    return ok;
}
EffectResult tohEnd(BattleContext* c, Node a){
    const int s=a.owner,t=1-s;
    auto& mem=c->plugin_storage;
    if(any_int_or(mem[trigger+t],-1)==c->roundCount &&
       any_int_or(mem[medicineTurn+t],-1)==c->roundCount && c->getPet(t).hp>0)
        g_core->deal_true_damage(c,t,2*any_int_or(mem[nominal+t]),s);
    return ok;
}
}
#define NODE190(st,fn) SOUL_NODE(State::st,&fn,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(2119,{
    NODE190(OPERATION_ENTER_EXIT_STAGE,enterWu),NODE190(BATTLE_ROUND_START,startWu),
    NODE190(BATTLE_FIRST_SKILL_EFFECT,hitWu),NODE190(BATTLE_SECOND_SKILL_EFFECT,hitWu),
    NODE190(BATTLE_FIRST_AFTER_ACTION,afterWu),NODE190(BATTLE_SECOND_AFTER_ACTION,afterWu)})
SOUL_PRE_BATTLE(1169,PreBattlePhase::STAT_MODIFY,beastPanel);
SOUL_PROGRAM(1169,{NODE190(OPERATION_ENTER_EXIT_STAGE,beastEnter),NODE190(BATTLE_ROUND_END,beastEnd)})
SOUL_PROGRAM(2537,{
    NODE190(OPERATION_ENTER_EXIT_STAGE,tohTrigger),NODE190(BATTLE_ROUND_END,tohEnd),
    NODE190(BATTLE_DEFEAT_STATUS,tohTrigger),NODE190(BATTLE_OPPONENT_DEFEAT_STATUS,tohTrigger)})
#undef NODE190
