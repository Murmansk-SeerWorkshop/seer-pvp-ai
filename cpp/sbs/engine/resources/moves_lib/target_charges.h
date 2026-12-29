#pragma once
#include "limited_skill.h"

namespace foe_bound {


inline void seal_next_attributes(BattleContext* c, int caster, int effect, int count) {
    const int target = 1 - caster;
    const int grant = c->rule_center_.grant_seal(caster, -1, effect, target,
        SealKind::SEAL_ATTRIBUTE, count, 0, false, EffectScope::TEAM);
    if (!grant) return;
    limited_skill::watch(c, target, effect, EventType::EVENT_ENTER_STAGE, WatcherScope::TEAM, 0,
        [target, grant](BattleContext* b, const BattleEvent& event) {
            if (event.actor != target) return false;
            b->rule_center_.revoke(grant);
            return true;
        });
}
} // namespace foe_bound
