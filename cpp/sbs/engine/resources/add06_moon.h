// Modified by AstraSeer for offline PvP. See cpp/sbs/NOTICE.txt.
#pragma once
// effect_des 573、574。月在阵营，镜在本体。
namespace moon06 {
inline int mirrors(BattleContext *c, int s) {
    return any_int_or(c->getPet(s).soulmark_storage[2555]);
}
inline int left(BattleContext *c, int s) {
    return any_int_or(c->plugin_storage[2555740 + s]);
}
inline void tick(BattleContext *c, int s) {
    int n = left(c, s);
    if (n <= 0)
        return;
    // 阵营的月给本方施加，不能算成对面柯尔霍德主动附加再反射回去。
    // DES 574、575，柯尔霍德 S6-1：按剩余月数授予，魇昧最多五轮。
    g_core->apply_anomaly(c, s, 44, std::min(n, 5), s);
    // 574 is a live prohibition in apply_anomaly, never a round-long immunity.
    // Tick down only if this moon was present when the round started.
    c->plugin_storage[2555744 + s] = c->roundCount + 1;
}
inline void give(BattleContext *c, int s, int n) {
    if (!n)
        return;
    // Count upcoming round starts. On refresh account for this round once,
    // without expiring a mark that is being extended in the same operation.
    int remaining = left(c, s);
    auto& ticked = c->plugin_storage[2555744 + s];
    if (n > 0 && any_int_or(ticked) == c->roundCount + 1) --remaining;
    ticked = 0;
    c->plugin_storage[2555740 + s] = std::clamp(remaining + n, 0, 5);
    if (n < 0 && !left(c, s)) {
        int state = 44;
        g_core->cure_anomalies(c, s, &state, 1);
    }
    // 每方只登记一次。月随阵营计时，施术者和受术者退场都不会停表。
    if (n < 0 || c->plugin_storage.count(2555742 + s))
        return;
    c->plugin_storage[2555742 + s] = true;
    auto step = State::BATTLE_ROUND_START;
    Effect e(574, 0, s, -1, EffectArgs(std::vector<int>{s}), [](BattleContext *w, const EffectArgs &a) {
        tick(w, a.int_args[0]);
        return EffectResult::kOk;
    });
    auto window = std::make_unique<ContinuousEffect>(e, step, s, -1, c->roundCount);
    window->scope_ = EffectScope::TEAM;
    window->source_id_ = 574;
    c->register_skill_effect(step, s, std::move(window));

    auto end = State::BATTLE_ROUND_REDUCTION_ALL_ROUND_MINUS;
    Effect expire(574, 0, s, -1, EffectArgs(std::vector<int>{s}), [](BattleContext *w, const EffectArgs &a) {
        int side = a.int_args[0];
        if (left(w, side) > 0 && any_int_or(w->plugin_storage[2555744 + side]) == w->roundCount + 1)
            give(w, side, -1);
        return EffectResult::kOk;
    });
    auto timer = std::make_unique<ContinuousEffect>(expire, end, s, -1, c->roundCount);
    timer->scope_ = EffectScope::TEAM;
    timer->source_id_ = 574;
    c->register_skill_effect(end, s, std::move(timer));
}
} // namespace moon06
