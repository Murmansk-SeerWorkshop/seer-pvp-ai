// 官库 effect_icon 2441（超级形态）、2365（觉醒）、2031、1958。
// 声明在各自的在场版本内。这里的层数、首用和接棒条件均不公开。
#include "common.h"
#include "../moves_lib/add09_carrier.h"
#include "../add13_drain.h"
#include "../moves_lib/swarm188_maze.cpp"

namespace {
constexpr auto ok = EffectResult::kOk;
constexpr int charges = 1880001, guardEnd = 1880002;
constexpr int doubleFear = 1880003, relay = 1880004;
constexpr int powerBonus = 1880005, usedAt = 1880006;
constexpr int firstHit = 1880007;

template<class F>
void watch(BattleContext* c, int side, EventType kind, F fn) {
    c->event_center_.register_watcher(kind, side, c->roundCount, 0, false, fn,
        WatcherScope::ON_STAGE, c->watcher_valid_id[side], c->getPet(side).soulMark.id,
        BattleCallbackCopy::Audited);
}

bool usedAttack(BattleContext* c, int s) {
    return c->skill_use_seq[s] > c->ws.skill_use_seq_round_start[s]
        && c->ws.skill_type_view[s] != int(SkillType::Attribute);
}

// 2365 的命中时吸强先于本招技效，已命中才触发。抵抗、免疫和转化均视作未害怕。
EffectResult pegasus(BattleContext* c, const SoulNodeArgs& a) {
    const int s=a.owner, t=1-s;
    watch(c,s,EventType::EVENT_HIT,[s,t](BattleContext* b,const BattleEvent& ev){
        if (ev.actor!=t || ev.target!=s) return;
        if (g_core->transfer_stat_boosts_as(b,t,s,s)>0)
            b->grant_immunity(s,ImmunityType::DAMAGE,coverage_all(),0,0,0,true,
                              EffectScope::ON_STAGE,1,2365);
    });
    watch(c,s,EventType::EVENT_ATTACK_RESOLVED,[s,t](BattleContext* b,const BattleEvent& ev){
        if (ev.actor!=s || b->getPet(t).hp<=0 || b->getPet(s).hp<=0) return;
        auto& mem=b->getPet(s).on_stage_storage;
        const int chance=mem.erase(doubleFear)?100:50;
        auto r=g_core->apply_anomaly_checked(b,t,int(AbnormalStatusId::Fear),
                                             random_anomaly_duration(),s,chance,ChanceSource::SoulMark);
        if (!anomaly_triggered(r)) {
            mem[doubleFear]=1;
            g_core->drain_hp(b,s,t,3);
        }
    });
    watch(c,s,EventType::EVENT_OPPONENT_DEFEATED,[s,t](BattleContext* b,const BattleEvent& ev){
        if (ev.target!=t || ev.slot<0 || ev.slot>=6 || ev.slot!=b->on_stage[t]) return;
        const auto& hit=b->last_landed_hit[t][ev.slot];
        const bool extra=hit.valid && hit.round==b->roundCount && hit.actor==s && hit.amount>0;
        if (ev.actor==s || extra) b->getPet(s).on_stage_storage[relay]=1;
    });
    watch(c,s,EventType::EVENT_ENTER_STAGE,[s,t](BattleContext* b,const BattleEvent& ev){
        if (ev.actor!=t || b->getPet(s).hp<=0) return;
        auto& mem=b->getPet(s).on_stage_storage;
        if (!mem.count(relay)) return;
        const bool initial=any_int_or(mem[relay])==1;
        mem.erase(relay);
        auto r=g_core->apply_anomaly(b,t,int(AbnormalStatusId::Fear),random_anomaly_duration(),s);
        if (initial && !anomaly_triggered(r)) {
            for (int i=0;i<6;++i) {
                g_core->stat_drop(b,t,i,1,s);
                g_core->stat_change(b,s,i,1);
            }
            mem[relay]=2;
        }
    });
    return ok;
}

// 2031 仅在回合开始比较当前血量，威力取上限之差。伤害台账在技效之前取基线。
EffectResult auroraStart(BattleContext* c,const SoulNodeArgs& a) {
    auto& me=c->getPet(a.owner);
    const auto& foe=c->getPet(a.opp);
    const auto& db=me.soulMark.args.owned_int_args;
    me.on_stage_storage[powerBonus]=me.hp<foe.hp
        ? std::min(db.at(0),std::abs(resolve_pet_max_hp(me)-resolve_pet_max_hp(foe))) : 0;
    me.on_stage_storage[usedAt]=c->ws.round_taken_attack_damage[a.opp];
    return ok;
}
EffectResult auroraPower(BattleContext* c,const SoulNodeArgs& a) {
    const int s=a.owner;
    const int delta=any_int_or(c->getPet(s).on_stage_storage[powerBonus]);
    if (delta>0 && c->ws.skill_type_view[s]!=int(SkillType::Attribute))
        c->ws.skill_power_view[s]+=delta;
    return ok;
}
EffectResult auroraAfter(BattleContext* c,const SoulNodeArgs& a) {
    const int s=a.owner,t=1-s;
    auto& me=c->getPet(s);
    if (!usedAttack(c,s) || me.hp<=0) return ok;
    auto& mem=me.on_stage_storage;
    const auto& db=me.soulMark.args.owned_int_args;
    const int damage=c->ws.round_taken_attack_damage[t]-any_int_or(mem[usedAt]);
    mem[usedAt]=c->ws.round_taken_attack_damage[t];
    if (damage>0) g_core->heal_amount(c,s,damage*db.at(1)/100);
    if (c->getPet(t).hp>0) g_core->stat_change(c,s,1,db.at(2));
    else {
        // 仅接替被击败者的这一只，封属跟随接替者，换下不再传递。
        const int defeated=c->on_stage[t], count=db.at(3);
        c->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,c->roundCount,0,false,
            [t,defeated,count,epoch=c->watcher_valid_id[t]](BattleContext* b,const BattleEvent& ev){
                if (ev.actor!=t || b->prev_on_stage_slot[t]!=defeated ||
                    b->watcher_valid_id[t]!=epoch+1) return;
                b->rule_center_.grant_seal(t,b->on_stage[t],2031,t,SealKind::SEAL_ATTRIBUTE,
                    count,0,false,EffectScope::ON_STAGE);
            },WatcherScope::TEAM,0,2031,BattleCallbackCopy::Audited);
    }
    return ok;
}

// 失心迷阵保存在受术者的在场存储，技能 1806 和魂印共用同一个反噬句柄。
EffectResult foxEnter(BattleContext* c,const SoulNodeArgs& a) {
    c->getPet(a.owner).on_stage_storage[firstHit]=1;
    auto& foe=c->getPet(a.opp);
    if (foe.gender==Gender::MALE)
        swarm188_maze::apply(c,a.opp,c->getPet(a.owner).soulMark.args.owned_int_args.at(5));
    return ok;
}
EffectResult foxBefore(BattleContext* c,const SoulNodeArgs& a) {
    auto& me=c->getPet(a.owner);
    if (me.on_stage_storage.erase(firstHit)) {
        auto r=g_core->apply_anomaly_checked(c,a.opp,int(AbnormalStatusId::Sleep),
            random_anomaly_duration(),a.owner,me.soulMark.args.owned_int_args.at(0),ChanceSource::SoulMark);
        if (!anomaly_triggered(r)) g_core->break_round_effects(c,a.opp);
    }
    return ok;
}
EffectResult foxStart(BattleContext* c,const SoulNodeArgs& a) {
    const int s=a.owner,t=1-s;
    auto& mem=c->getPet(t).on_stage_storage;
    const auto& db=c->getPet(s).soulMark.args.owned_int_args;
    const bool active=mem.count(swarm188_maze::key);
    for (int i:{2,3,5}) {
        if (active) g_core->stat_change(c,s,i,db.at(1));
        else g_core->stat_drop(c,t,i,db.at(3),s);
    }
    if (active) c->ws.damage_reduce_add[s][0]+=db.at(2);
    else c->ws.damage_add_pct[s]+=db.at(4);
    return ok;
}
} // namespace

// 2441 已被基础形态和超级形态共用，只从原登记的超级形态入口接入。
void swarm188_kabuda_enter(BattleContext* c,int s,int periods) {
    auto& mem=c->getPet(s).on_stage_storage;
    mem[guardEnd]=c->roundCount+periods;
    for (auto type:{EventType::EVENT_ANOMALY_IMMUNED,EventType::EVENT_ANOMALY_CONVERTED})
        watch(c,s,type,[s](BattleContext* b,const BattleEvent& ev){
            if (ev.target!=s) return;
            auto& st=b->getPet(s).on_stage_storage;
            if (ev.type==EventType::EVENT_ANOMALY_IMMUNED && ev.amount==int(AbnormalStatusId::Paralysis)
                && b->roundCount<any_int_or(st[guardEnd])) {
                g_core->break_round_effects(b,1-s);
                g_core->clear_stat_boosts_as(b,1-s,s);
            }
            const int n=any_int_or(st[charges]);
            if (n>=4) return;
            st[charges]=n+1;
            if (n+1==4)
                b->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,0,0,true,
                                  EffectScope::ON_STAGE,0,2441);
        });
}
EffectResult swarm188_kabuda_after(BattleContext* c,const EffectArgs& a) {
    const int s=resolve_owner_from_args(c,a);
    if (s<0 || s>1) return ok;
    auto& me=c->getPet(s);
    if (me.id==4829 && me.hp>0 && usedAttack(c,s)) {
        const int pct=20+any_int_or(me.on_stage_storage[charges])*me.soulMark.args.owned_int_args.at(3);
        add13::drainPercent(c,s,resolve_pet_max_hp(c->getPet(1-s))*pct/100);
    }
    return ok;
}

#define AT188(when,fn) SOUL_NODE(State::when,&fn,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(2365,{AT188(OPERATION_ENTER_EXIT_STAGE,pegasus)})
SOUL_PROGRAM(2031,{AT188(BATTLE_ROUND_START,auroraStart),
    AT188(BATTLE_FIRST_SKILL_EFFECT,auroraPower),AT188(BATTLE_SECOND_SKILL_EFFECT,auroraPower),
    AT188(BATTLE_FIRST_AFTER_ACTION,auroraAfter),AT188(BATTLE_SECOND_AFTER_ACTION,auroraAfter)})
SOUL_PROGRAM(1958,{AT188(OPERATION_ENTER_EXIT_STAGE,foxEnter),AT188(BATTLE_ROUND_START,foxStart),
    AT188(BATTLE_FIRST_BEFORE_SKILL_HIT,foxBefore),AT188(BATTLE_SECOND_BEFORE_SKILL_HIT,foxBefore)})
#undef AT188
