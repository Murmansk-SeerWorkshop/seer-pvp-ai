#pragma once
// effect_des 289–291。花可毁，危机感在全场保留。共享 int 槽避免插件间私有 any 类型。
#include "entry_window.h"
namespace hope17 {
constexpr int danger = 238692, entryRound = 238693, reflected = 238694, lastBreak = 238695, matured = 238697;
inline int dangerOf(ElfPet &p) { return any_int_or(p.soulmark_storage[danger]); }
inline void entry(BattleContext *c, int s) {
    auto &mem = c->getPet(s).on_stage_storage;
    const int start = entry_window::first(c);
    if (any_int_or(mem[entryRound], -1) == start)
        return;
    mem[entryRound] = start;
    entry_window::immune(c, s, ImmunityType::ANOMALY, 1, 2386, false);
    c->rule_center_.grant_reflect(s, -1, 2386, s, 1, EffectScope::ON_STAGE, 0, c->roundCount);
    c->event_center_.register_watcher(
        EventType::EVENT_ANOMALY_IMMUNED, s, start, 1, false,
        [s,start](BattleContext *b, const BattleEvent &e) {
            if (e.target == s)
                b->getPet(s).on_stage_storage[reflected] = start;
        },
        WatcherScope::ON_STAGE, c->watcher_valid_id[s], 2386, BattleCallbackCopy::Audited);
}
} // namespace hope17
