// equip 1300955..58；Fight Lab 皇御神临战甲、equipment-cultivation.test.mjs。
// 红伤看保命扣血前；零红不算受击。反伤晚于攻击者的行动后吸血。
#include "common.h"
namespace {
using C=BattleContext;
using R=EffectResult;
constexpr int installed=42900, boost=42910, reflect=42920;
constexpr int first=42901, hit=42902, quiet=42903;
constexpr R ok=R::kOk;
R retaliate(C* c,const EffectArgs& a){
    int s=resolve_owner_from_args(c,a);
    if(c->plugin_storage.erase(reflect+s) && c->getPet(1-s).hp>0)
        g_core->deal_pink_damage(c,1-s,300,DamageKind::FIXED,s);
    return ok;
}
R setup(C* c,const EffectArgs& a){
    if(!c || !c->is_pvp_battle)return ok;
    int s=resolve_owner_from_args(c,a);
    if(!c->plugin_storage.emplace(installed+s,true).second)return ok;
    // 行动桶只执行出招方，反伤挂在对手行动结束，来源仍为受击方。
    for(auto when:{State::BATTLE_FIRST_ACTION_END,State::BATTLE_SECOND_ACTION_END}){
        Effect e(42990,0,1-s,-1,EffectArgs(std::vector<int>{s}),retaliate);
        auto w=std::make_unique<ContinuousEffect>(e,when,1-s,-1,c->roundCount);
        w->source_id_=429;w->scope_=EffectScope::TEAM;
        c->register_suit_effect(when,1-s,std::move(w));
    }
    c->event_center_.register_watcher(EventType::EVENT_ATTACK_RESOLVED,s,c->roundCount,0,false,
        [s](C* b,const BattleEvent& e){
            if(e.target!=s || e.actor!=1-s)return;
            const auto& d=b->resolvedDamage;
            if(!d.isRed || d.final<=0 || d.attackerId!=e.actor)return;
            auto& stage=b->getPet(s).on_stage_storage;
            stage[hit]=b->roundCount;
            if(d.final<300)b->plugin_storage[reflect+s]=true;
            else b->plugin_storage[boost+s]=true;
        },WatcherScope::TEAM,0);
    return ok;
}
R outgoing(C* c,const EffectArgs& a){
    const int s=resolve_owner_from_args(c,a);
    if(c->ws.skill_type_view[s]!=int(SkillType::Attribute) && c->plugin_storage.erase(boost+s))
        c->grant_attack_boost(s,429,1,40,C::BoostConsumption::AfterDamage,C::BoostStage::General);
    return ok;
}
R extra(C* c,const EffectArgs& a){
    const int s=resolve_owner_from_args(c,a);
    auto& p=c->getPet(s);
    auto i=p.on_stage_storage.find(quiet);
    if(i!=p.on_stage_storage.end() && any_int_or(i->second)==c->roundCount &&
       c->ws.skill_exec_result[s]!=SkillExecResult::SKILL_INVALID &&
       c->ws.skill_type_view[s]!=int(SkillType::Attribute) && c->getPet(1-s).hp>0)
        g_core->deal_pink_damage(c,1-s,resolve_pet_max_hp(p)*15/100,DamageKind::PERCENT_VALUE,s);
    return ok;
}
R end(C* c,const EffectArgs& a){
    if(!c->is_pvp_battle)return ok;
    const int s=resolve_owner_from_args(c,a);
    auto& p=c->getPet(s);
    if(p.hp<=0)return ok;
    auto& state=p.on_stage_storage;
    const bool opening=state.emplace(first,c->roundCount).second;
    const auto i=state.find(hit);
    if(i==state.end() || any_int_or(i->second)!=c->roundCount)state[quiet]=c->roundCount+1;
    else if(opening)g_core->heal_amount(c,s,resolve_pet_max_hp(p)/4);
    return ok;
}
}
SUIT_PROGRAM(429,
    SoulMarkNodeRef(State::BATTLE_ROUND_START,&setup,false,true),
    SoulMarkNodeRef(State::BATTLE_FIRST_ATTACK_DAMAGE,&outgoing),
    SoulMarkNodeRef(State::BATTLE_SECOND_ATTACK_DAMAGE,&outgoing),
    SoulMarkNodeRef(State::BATTLE_FIRST_AFTER_ACTION,&extra),
    SoulMarkNodeRef(State::BATTLE_SECOND_AFTER_ACTION,&extra),
    SoulMarkNodeRef(State::BATTLE_ROUND_END,&end))
