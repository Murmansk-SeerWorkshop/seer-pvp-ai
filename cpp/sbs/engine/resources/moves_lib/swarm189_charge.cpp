// 官方 effect_info 1142、2182。场景 22800、22801。
#include "limited_skill.h"
namespace {
constexpr int remainingHits = 1890001;
EffectResult discharge(BattleContext* ctx, const EffectArgs& a) {
    const int* v=a.int_args;
    auto& p=ctx->getPet(v[0]);
    if (ctx->on_stage[v[0]]!=v[1] || p.hp<=v[2]) return EffectResult::kOk;
    int lost=p.hp-v[2];
    p.hp=v[2]; // 自降不是攻击或粉伤，不吃自身护盾、抗性。
    g_core->deal_pink_damage(ctx,1-v[0],int(1LL*lost*v[3]/100),DamageKind::PERCENT_VALUE,v[0]);
    return EffectResult::kOk;
}
EffectResult armDischarge(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(a.int_count>=4,1142,a,"需要目标血量与附伤比例");
    const auto v=a.int_args;
    const int s=v[0];
    constexpr auto st=State::BATTLE_ROUND_REDUCTION_NEW_ROUND_END;
    Effect fx(1142,0,s,-1,EffectArgs(std::vector<int>{s,ctx->on_stage[s],v[2],v[3]}),discharge);
    auto node=std::make_unique<ContinuousEffect>(fx,st,s,-1,ctx->roundCount);
    node->source_id_=1142;
    node->once_=true;
    ctx->register_skill_effect(st,s,std::move(node));
    return EffectResult::kOk;
}
EffectResult armCharge(BattleContext* ctx, const EffectArgs& a) {
    EFFECT_ARG_GUARD(a.int_count>=5 && a.int_args[3]>0,2182,a,"需要次数、单位和增幅");
    const auto v=a.int_args;
    const int s=v[0], unit=v[3], pct=v[4];
    ctx->getPet(s).on_stage_storage[remainingHits]=v[2];
    // 只在之后的攻击命中时消费。重施刷新，换下清除，属性技、无效攻击不领用。
    limited_skill::watch(ctx,s,2182,EventType::EVENT_HIT,WatcherScope::ON_STAGE,0,
        [=](BattleContext* b,const BattleEvent& e){
            if(e.actor!=s || !executed_skill_is_attack(b,s))return false;
            int slot=b->roundChoice[s][1];
            if(slot<0 || slot>=5)return false;
            auto& pet=b->getPet(s);
            auto& count=pet.on_stage_storage[remainingHits];
            int left=any_int_or(count);
            if(left<=0)return true;
            count=left-1;
            auto& move=pet.skills[slot];
            const int before=move.pp;
            if(before>0)g_core->pp_zero_slot(b,s,slot,s);
            int n=(before-move.pp)/unit;
            int power=b->ws.skill_power_view[s];
            if(n>0 && power>0)b->ws.skill_power_view[s]=power+power*n*pct/100;
            return left==1;
        });
    return EffectResult::kOk;
}
}
SKILL_EFFECT(1142,armDischarge)
SKILL_EFFECT(2182,armCharge)
