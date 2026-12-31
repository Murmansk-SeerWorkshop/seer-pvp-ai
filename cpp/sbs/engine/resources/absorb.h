// Modified by AstraSeer for offline PvP. See cpp/sbs/NOTICE.txt.
#pragma once
#include <primitives/absorb_hp.h>

// 插件侧吸取体力入口：固定点数传 FIXED，按比例传 PERCENT_VALUE。「汲取」使用下方独立入口。
// 用前先包含各库的 common.h（取 g_core）。recover 只给「仅恢复翻倍」一类用，缺省等于应吸的量。
namespace absorb_hp {
inline Result take(BattleContext* ctx, int actor, int target, int amount, DamageKind kind,
                   int recover = -1) {
    if (!ctx || !g_core || actor < 0 || actor > 1 || target != 1 - actor || amount <= 0) return {};
    return settle(ctx, target, recover < 0 ? amount : recover,
        [&] {
            if (kind == DamageKind::TRUE_DMG) g_core->deal_true_damage(ctx, target, amount, actor);
            else g_core->deal_pink_damage(ctx, target, amount, kind, actor);
        },
        [&](int n) { g_core->heal_amount(ctx, actor, n); });
}

// 汲取与普通吸取分开。按保命结算后实际失去的体力返还，最多返还申请量。
// 没有另行指定受益者的条目才由施放者恢复。
inline int siphon_loss(BattleContext* ctx, int actor, int target, int amount) {
    if (!ctx || !g_core || !g_core->deal_true_damage || actor < 0 || actor > 1 ||
        target != 1 - actor || amount <= 0) return 0;
    const auto& foe = ctx->getPet(target);
    const int before = foe.hp;
    if (before <= 0) return 0;
    g_core->deal_true_damage(ctx, target, amount, actor);
    return std::clamp(before - std::max(0, foe.hp), 0, amount);
}

inline void siphon(BattleContext* ctx, int actor, int target, int amount) {
    const int taken = siphon_loss(ctx, actor, target, amount);
    if (taken > 0) g_core->heal_amount(ctx, actor, taken);
}
}  // namespace absorb_hp
