// effect_icon 1091、1722、697、1600。所有计数只属于本次上场。
#include "common.h"
#include "../moves_lib/add09_carrier.h"

namespace {
using C = BattleContext;
using Node = const SoulNodeArgs&;
constexpr auto ok = EffectResult::kOk;
constexpr int attacks = 1860006, outgoing = 1860007, incoming = 1860008;
constexpr int damageRound = 1860009, inflicted = 1860010, received = 1860011;
constexpr int lastTurn = 1860012, lastKind = 1860013, breeze = 1860014, solitary = 1860015, cast = 1860016;
constexpr int shielded = 1860018;

EffectResult dreamRate(C* c,Node a) {
    const int s = a.owner, i = c->roundChoice[s][1];
    if (c->roundChoice[s][0] != 1 || i < 0 || i >= 5) return ok;
    auto& p = c->getPet(s);
    const auto& row = p.soulMark.args.owned_int_args;
    const auto& move = p.skills[i];
    if (move.type != SkillType::Attribute) {
        // 原文为“初始致命率为40%”，替换本招基础率，保留外加会心、必暴等。
        int rate = std::min(row.at(1), row.at(0)+10*any_int_or(p.on_stage_storage[attacks]));
        c->ws.crit_rate_add[s] += rate-move.critical_strike_rate;
    }
    return ok;
}
EffectResult dreamAfter(C* c,const EffectArgs& a) {
    const int s = a.int_args[0], t = 1-s;
    if (c->on_stage[s] != a.int_args[1] || c->getPet(s).hp <= 0 ||
        c->getPet(s).soulMark.id != 1399 || c->getPet(t).hp <= 0) return ok;
    auto& p = c->getPet(s);
    const auto& row = p.soulMark.args.owned_int_args;
    const bool own = a.int_args[2] == s;
    auto& bonus = p.on_stage_storage[own ? outgoing : incoming];
    int pct = std::min(100,row.at(2)+any_int_or(bonus));
    auto result = g_core->apply_anomaly_checked(c,t,8,random_anomaly_duration(),s,pct,ChanceSource::SoulMark);
    if (anomaly_triggered(result)) bonus = 0;
    else {
        bonus = std::min(100,pct+row.at(4))-row.at(2);
        if (own) g_core->drain_hp(c,s,t,row.at(3));
        else for (int i=0;i<6;++i) g_core->stat_drop(c,t,i,row.at(5),s);
    }
    return ok;
}
EffectResult dreamEnter(C* c,Node a) {
    const int s = a.owner;
    c->event_center_.register_watcher(EventType::EVENT_SKILL_USED,s,c->roundCount,0,false,
        [s](C* b,const BattleEvent& ev) {
            if (ev.used_attribute || ev.actor < 0 || ev.actor > 1) return;
            if (ev.actor == s) {
                auto& n = b->getPet(s).on_stage_storage[attacks];
                n = any_int_or(n)+1;
            }
            // 已实际用招，在本击伤害及 495 的判定后催眠，不能让惊魂曲同击秒杀。
            const auto at = b->is_second_mover(ev.actor) ? State::BATTLE_SECOND_ACTION_END
                                                         : State::BATTLE_FIRST_ACTION_END;
            Effect e(1399,0,ev.actor,0,EffectArgs(std::vector<int>{s,b->on_stage[s],ev.actor}),dreamAfter);
            auto task = std::make_unique<ContinuousEffect>(e,at,ev.actor,1,b->roundCount);
            task->source_id_ = 1399;
            task->once_ = true;
            b->register_soulmark_effect(at,ev.actor,std::move(task));
        },WatcherScope::ON_STAGE,c->watcher_valid_id[s],1399,BattleCallbackCopy::Audited);
    return ok;
}

EffectResult merlinEnter(C* c,Node a) {
    const int s = a.owner;
    c->event_center_.register_watcher(EventType::EVENT_TAKE_DAMAGE,s,c->roundCount,0,false,
        [s](C* b,const BattleEvent& e) {
            if (e.damage_kind != int(DamageKind::NORMAL) || e.amount <= 0 ||
                (e.actor != s && e.actor != 1-s) || e.target != 1-e.actor) return;
            auto& m = b->getPet(s).on_stage_storage;
            if (any_int_or(m[damageRound],-1) != b->roundCount) {
                m[damageRound] = b->roundCount;
                m[inflicted] = 0;
                m[received] = 0;
            }
            auto& n = m[e.actor == s ? inflicted : received];
            n = any_int_or(n)+e.amount;
        },WatcherScope::ON_STAGE,c->watcher_valid_id[s],2113,BattleCallbackCopy::Audited);
    return ok;
}
EffectResult merlinEnd(C* c,Node a) {
    const int s = a.owner, t = 1-s;
    auto& p = c->getPet(s);
    auto& q = c->getPet(t);
    auto& m = p.on_stage_storage;
    const auto& row = p.soulMark.args.owned_int_args;
    if (p.hp <= 0 || q.hp <= 0) return ok;
    bool higher = false;
    for (int i=0;i<6;++i) higher |= c->ability_level(t,i) > c->ability_level(s,i);
    const bool harder = any_int_or(m[damageRound],-1) == c->roundCount &&
                        any_int_or(m[received]) > any_int_or(m[inflicted]);
    if (int64_t(q.hp)*resolve_pet_max_hp(p) > int64_t(p.hp)*resolve_pet_max_hp(q))
        g_core->drain_hp(c,s,t,row.at(0));
    if (higher) for (int i=0;i<6;++i) {
        g_core->stat_change(c,s,i,row.at(1));
        g_core->stat_drop(c,t,i,row.at(2),s);
    }
    if (harder && q.hp > 0)
        g_core->attach_random_anomalies(c,t,anomaly_pool_all(),row.at(3),100,s,ChanceSource::SoulMark);
    return ok;
}

EffectResult freedomStart(C* c,Node a) {
    const int s = a.owner, t = 1-s;
    // 次免走可扣次的通用保护层，来源仍是魂印。天生魂免层不消耗次数。
    if (c->getPet(s).hp < c->getPet(t).hp && g_core->break_round_effects(c,t) == BreakResult::SUCCESS)
        c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,0,982,false,
                          EffectScope::ON_STAGE,c->getPet(s).soulMark.args.owned_int_args.at(0),982);
    return ok;
}
EffectResult freedomWin(C* c,Node a) {
    const int s = a.owner;
    if (find_defeated_foe_slot(c,s) < 0 || c->getPet(s).hp <= 0) return ok;
    g_core->heal_amount(c,s,resolve_pet_max_hp(c->getPet(s)));
    for (int i=0;i<5;++i) g_core->pp_restore_slot(c,s,c->on_stage[s],i);
    return ok;
}

EffectResult windEnter(C* c,Node a) {
    const int s = a.owner;
    c->event_center_.register_watcher(EventType::EVENT_SKILL_USED,s,c->roundCount,0,false,
        [s](C* b,const BattleEvent& e) {
            if (e.actor == s) b->getPet(s).on_stage_storage[cast] = b->roundCount;
        },WatcherScope::ON_STAGE,c->watcher_valid_id[s],1961,BattleCallbackCopy::Audited);
    c->grant_immunity(s,ImmunityType::STAT_DROP,coverage_all(),0,0,1961,true,EffectScope::ON_STAGE,0,1961);
    c->register_damage_effect(DamagePhase::BLOCK,s,DamageEffectCategory::BLOCK,
        [s](C* b,int) {
            auto& d = b->resolvedDamage;
            if (d.defenderId != s || d.attackerId != 1-s || !d.isRed || d.final <= 0) return;
            const int* element = d.skip_routine_block ? d.attribute_element : b->ws.skill_element_view[1-s];
            if (!g_core->native_element(b->ws.view_elementalAttributes[1-s],element))
                try_block_current_red_damage(b,s);
        },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    c->register_pink_damage_effect(PinkDamagePhase::REDUCE_EXTRA,s,
        [s](C* b,int) {
            auto& p = b->getPet(s);
            auto& d = b->resolvedPink;
            if (d.target == s && any_int_or(p.on_stage_storage[shielded],-1) == b->roundCount)
                d.final = d.final*(100-p.soulMark.args.owned_int_args.at(2))/100;
        },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    return ok;
}
EffectResult windStart(C* c,Node a) {
    const int s = a.owner;
    auto& p = c->getPet(s);
    c->ws.force_involve[s] = true;
    c->ws.skill_pp_cost_multiplier[s] = 0;
    if (any_int_or(p.on_stage_storage[breeze],-1) == c->roundCount) {
        // 三次连用会改写下轮标记，本轮减伤保持至结算。
        p.on_stage_storage[shielded] = c->roundCount;
        c->ws.damage_reduce_add[s][0] += p.soulMark.args.owned_int_args.at(2);
        c->ws.preemptive_level[s] += p.soulMark.args.owned_int_args.at(3);
    }
    return ok;
}
EffectResult windUse(C* c,Node a) {
    const int s = a.owner,t = 1-s;
    if (any_int_or(c->getPet(s).on_stage_storage[cast],-1) != c->roundCount || c->getPet(s).hp <= 0) return ok;
    auto& p = c->getPet(s);
    auto& m = p.on_stage_storage;
    const auto& row = p.soulMark.args.owned_int_args;
    const int kind = c->ws.skill_type_view[s] == int(SkillType::Attribute);
    const bool repeated = any_int_or(m[lastTurn],-2) == c->roundCount-1 &&
                          any_int_or(m[lastKind],-1) == kind;
    m[lastTurn] = c->roundCount;
    m[lastKind] = kind;
    if (!repeated) m[solitary] = c->roundCount;
    else if (kind) m[breeze] = c->roundCount+1;
    else if (c->getPet(t).hp > 0) {
        auto r = g_core->apply_anomaly_checked(c,t,8,random_anomaly_duration(),s,row.at(0),ChanceSource::SoulMark);
        if (!anomaly_triggered(r)) {
            g_core->break_round_effects(c,t);
            g_core->drain_hp_amount(c,s,t,row.at(1));
        }
    }
    return ok;
}
EffectResult windEnd(C* c,Node a) {
    const int s = a.owner;
    auto& p = c->getPet(s);
    if (any_int_or(p.on_stage_storage[solitary],-1) == c->roundCount && p.hp > 0 && c->getPet(1-s).hp > 0)
        g_core->deal_true_damage(c,1-s,p.soulMark.args.owned_int_args.at(4),s);
    return ok;
}
}
#define STAGE186(st,fn) SOUL_NODE(State::st,&fn,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(1399,{STAGE186(OPERATION_ENTER_EXIT_STAGE,dreamEnter),STAGE186(BATTLE_FIRST_BEFORE_SKILL_HIT,dreamRate),
    STAGE186(BATTLE_SECOND_BEFORE_SKILL_HIT,dreamRate)})
SOUL_PROGRAM(2113,{STAGE186(OPERATION_ENTER_EXIT_STAGE,merlinEnter),STAGE186(BATTLE_ROUND_END,merlinEnd)})
SOUL_PROGRAM(982,{STAGE186(BATTLE_ROUND_START,freedomStart),STAGE186(BATTLE_OPPONENT_DEFEAT_STATUS,freedomWin)})
SOUL_PROGRAM(1961,{STAGE186(OPERATION_ENTER_EXIT_STAGE,windEnter),STAGE186(BATTLE_ROUND_START,windStart),
    STAGE186(BATTLE_FIRST_AFTER_ACTION,windUse),STAGE186(BATTLE_SECOND_AFTER_ACTION,windUse),
    STAGE186(BATTLE_ROUND_END,windEnd)})
#undef STAGE186
