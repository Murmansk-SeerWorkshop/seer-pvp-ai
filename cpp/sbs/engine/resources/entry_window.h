#pragma once
#include <fsm/battleContext.h>



namespace entry_window {
inline int first(const BattleContext* c) {
    return c->roundCount + int(c->currentState == State::CHOOSE_AFTER_DEATH);
}

inline int first(const BattleContext* c, const BattleEvent& e) {
    return c->roundCount + int(e.switch_cause == static_cast<int>(SwitchCause::DEATH));
}
// 补位当刻就能受到砥砺、害怕、降能力。免疫当场生效，到期按首个行动轮算。
// 仅用于按绝对轮号到期的免疫。反弹、封攻、附加失效按轮末扣，不补时长。
inline void immune(BattleContext* c, int side, ImmunityType type, int rounds,
                   int effect, bool soul, int source = 0, uint64_t mask = 0,
                   int slot = -1, ImmunityTier tier = ImmunityTier::Modern,
                   EffectScope scope = EffectScope::ON_STAGE) {
    c->rule_center_.grant_immune(side, static_cast<int>(type), coverage_all(), mask,
        rounds + (first(c) - c->roundCount), c->roundCount, source, soul,
        scope, slot, 0, effect, static_cast<int>(tier));
}
// 登场前的被动阶段已换好槽位，早于 EVENT_ENTER_STAGE（例如砥砺）。只响应直接接替。
inline void handoff(BattleContext* c,int s,int effect,EffectFn apply,bool once=true) {
    constexpr auto when=State::OPERATION_ENTER_EXIT_STAGE;
    Effect ward(effect,0,s,-1,EffectArgs(std::vector<int>{s,c->on_stage[s]}),apply);
    auto node=std::make_unique<ContinuousEffect>(ward,when,s,-1,c->roundCount);
    node->once_=once;
    node->scope_=EffectScope::TEAM;
    node->source_id_=effect;
    c->passive_effects.register_effect(when,s,std::move(node),c->round_effect_valid_id[s]);
}
}  // namespace entry_window
