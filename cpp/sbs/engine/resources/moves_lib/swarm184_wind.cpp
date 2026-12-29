// 38186 诉与孤风。百分比吸取按应吸回复，汲取同萨特篇 M2-4，按实际真伤回。
#include "common.h"
#include "../absorb.h"

namespace {
EffectResult windDrain(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(a.int_count>=3 && a.int_args[2]>0,2381,a,"吸取比例");
    const int s=a.int_args[0], t=a.int_args[1];
    auto& p=ctx->getPet(s);
    auto& target=ctx->getPet(t);
    if (target.hp<=0 || p.hp<=0) return EffectResult::kOk;
    const int amount=int(1LL*max_hp_of(ctx,t)*a.int_args[2]/100);
    const int removed=p.shield_bank_.total()+p.hood_bank_.total();
    if (!removed) {
        absorb_hp::take(ctx,s,t,amount,DamageKind::PERCENT_VALUE);
    } else {
        p.shield_bank_.clear();
        p.hood_bank_.clear();
        ctx->event_center_.emit(BattleEvent{EventType::EVENT_SHIELD_BROKEN,s,s,removed});
        const int before=target.hp;
        g_core->deal_true_damage(ctx,t,amount,s);
        const int lost=before-std::max(0,target.hp);
        if (lost>0) g_core->heal_amount(ctx,s,lost);
    }
    return EffectResult::kOk;
}
}
SKILL_EFFECT(2381,windDrain)
