// effect_icon 1577、1612、1570。没有给对手导出推定的下一轮条件。
#include "pets_a_stage.h"
#include <effects/spirit_lifecycle.h>
namespace {
constexpr auto ok = EffectResult::kOk;
constexpr int noPriority = 1850001, faster = 1850002, fasterAttr = 1850003;
using Node = const SoulNodeArgs&;

bool due(BattleContext* c, int s, int key) {
    const auto& data = c->getPet(s).on_stage_storage;
    auto i = data.find(key);
    return i != data.end() && any_int_or(i->second) == c->roundCount;
}
void seal(BattleContext* c, int s, int mark, int turns) {
    c->rule_center_.grant_seal(s, c->on_stage[s], mark, 1-s, SealKind::SEAL_ATTRIBUTE,
        0, turns, false, EffectScope::ON_STAGE, nullptr, 0, false, c->roundCount+1);
}

EffectResult tigerEnter(BattleContext* c, Node a) {
    const int s = a.owner;
    c->event_center_.register_watcher(EventType::EVENT_SKILL_USED, s, c->roundCount, 0, false,
        [s](BattleContext* b, const BattleEvent& ev) {
            if (ev.actor == 1-s && !b->is_second_mover(ev.actor))
                b->getPet(s).on_stage_storage[noPriority] = b->roundCount+1;
        }, WatcherScope::ON_STAGE, c->watcher_valid_id[s], 1937, BattleCallbackCopy::Audited);
    return ok;
}
EffectResult tigerPriority(BattleContext* c, Node a) {
    const int s = a.owner, t = 1-s;
    if (due(c,s,faster)) c->ws.preemptive_level[s] += c->getPet(s).soulMark.args.owned_int_args.at(4);
    if (due(c,s,noPriority) && c->roundChoice[t][0] == 1 &&
        c->getPet(t).skills.at(c->roundChoice[t][1]).type != SkillType::Attribute)
        c->ws.priority_nullified[t] = true;
    return ok;
}
EffectResult tigerFirst(BattleContext* c, Node a) {
    const auto& row = c->getPet(a.owner).soulMark.args.owned_int_args;
    const auto& foe = c->getPet(a.opp);
    c->ws.damage_add_pct[a.owner] += row.at(0);
    if (foe.hp * row.at(1) > resolve_pet_max_hp(foe))
        g_core->drain_hp(c, a.owner, a.opp, row.at(2));
    return ok;
}
EffectResult tigerEnd(BattleContext* c, Node a) {
    auto& p = c->getPet(a.owner);
    if (p.hp < c->getPet(a.opp).hp) {
        for (int i=0; i<6; ++i) g_core->stat_change(c,a.owner,i,p.soulMark.args.owned_int_args.at(3));
        p.on_stage_storage[faster] = c->roundCount+1;
    }
    return ok;
}
EffectResult ruinsStart(BattleContext* c, Node a) {
    const int s = a.owner;
    const auto& p = c->getPet(s);
    if (p.hp == resolve_pet_max_hp(p)) {
        c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,1,0,true,EffectScope::ON_STAGE,0,1998);
        c->ws.damage_add_pct[s] += p.soulMark.args.owned_int_args.at(0);
    }
    return ok;
}
EffectResult ruinsEnd(BattleContext* c, Node a) {
    const int s = a.owner;
    const auto& p = c->getPet(s);
    const auto& row = p.soulMark.args.owned_int_args;
    if (c->has_any_active_abnormal_status(s)) {
        g_core->drain_hp(c,s,1-s,row.at(1));
        seal(c,s,1998,row.at(3));
    } else {
        g_core->deal_pink_damage(c,1-s,resolve_pet_max_hp(p)/row.at(2),DamageKind::PERCENT_VALUE,s);
    }
    return ok;
}
EffectResult queenPriority(BattleContext* c, Node a) {
    const int s = a.owner;
    auto& p = c->getPet(s);
    if (due(c,s,fasterAttr) && c->roundChoice[s][0] == 1 &&
        p.skills.at(c->roundChoice[s][1]).type == SkillType::Attribute)
        c->ws.preemptive_level[s] += p.soulMark.args.owned_int_args.at(1);
    return ok;
}
EffectResult queenEnd(BattleContext* c, Node a) {
    const int s = a.owner, t = a.opp;
    auto& p = c->getPet(s);
    const auto& row = p.soulMark.args.owned_int_args;
    const bool attacked = c->skill_use_seq[t] != c->ws.skill_use_seq_round_start[t] &&
                          c->ws.skill_type_view[t] != int(SkillType::Attribute);
    int amount = resolve_pet_max_hp(c->getPet(attacked?s:t)) / row.at(attacked?0:2);
    p.shield_bank_.erase_source(1929);
    p.shield_bank_.add(ShieldBank::kSoulShieldPriority,amount,1929,0);
    if (attacked) {
        g_core->heal_amount(c,s,amount);
        p.on_stage_storage[fasterAttr] = c->roundCount+1;
    } else {
        g_core->stat_change(c,s,2,row.at(3));
        g_core->stat_change(c,s,3,row.at(4));
        seal(c,s,1929,row.at(6));
    }
    return ok;
}
// 离场钩子尚可取得本体等级。等接班者实际登场，再按下场原因决定传递。
void queenExit(BattleContext* c, int s) {
    auto& p = c->getPet(s);
    const int shield = p.shield_bank_.total();
    p.shield_bank_.erase_source(1929);
    if (p.hp<=0 || shield<=p.soulMark.args.owned_int_args.at(5)) return;
    std::array<int,6> positive{};
    for (int i=0;i<6;++i) positive[i]=std::max(0,c->ability_levels[s][i]);
    c->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,c->roundCount,1,false,
        [s,positive,slot=c->on_stage[s]](BattleContext* b,const BattleEvent& e){
            if (e.actor!=s || e.switch_cause!=int(SwitchCause::ACTIVE) ||
                b->prev_on_stage_slot[s]!=slot) return;
            for (int i=0;i<6;++i) if (positive[i]) g_core->stat_change(b,s,i,positive[i]);
        },WatcherScope::TEAM,0,1929,BattleCallbackCopy::Audited);
}
}
#define NODE185(st,fn) SOUL_NODE(State::st,&pets_a::on_stage<fn>,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(1937,{
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&pets_a::on_stage<tigerEnter>,false,false,SoulScope::STAGE,true),
    NODE185(BATTLE_FIRST_MOVE_RIGHT,tigerPriority),
    NODE185(BATTLE_FIRST_BEFORE_SKILL_HIT,tigerFirst),
    NODE185(BATTLE_ROUND_END,tigerEnd)
})
SOUL_PROGRAM(1998,{NODE185(BATTLE_ROUND_START,ruinsStart),NODE185(BATTLE_ROUND_END,ruinsEnd)})
SOUL_PROGRAM(1929,{NODE185(BATTLE_FIRST_MOVE_RIGHT,queenPriority),NODE185(BATTLE_ROUND_END,queenEnd)})
SOUL_MARK_HOOKS(1929,nullptr,&queenExit)
#undef NODE185
