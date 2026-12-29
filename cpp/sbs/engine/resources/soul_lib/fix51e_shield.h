#pragma once
#include "common.h"



namespace soul_shield {
inline void expire_on_leave(BattleContext* ctx, int owner, int source) {
    const int slot = ctx->on_stage[owner];
    for (const auto& [id, w] : ctx->event_center_.watchers())
        if (w.owner == owner && w.source_effect_id == source && w.type == EventType::EVENT_ENTER_STAGE)
            return;
    ctx->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE, owner, ctx->roundCount, 0, false,
        [owner, slot, source](BattleContext* c, const BattleEvent& e) {
            if (e.actor == owner && c->prev_on_stage_slot[owner] == slot)
                c->seerRobot[owner].elfPets[slot].shield_bank_.erase_source(source);
        }, WatcherScope::TEAM, 0, source, BattleCallbackCopy::Audited);
}
}
