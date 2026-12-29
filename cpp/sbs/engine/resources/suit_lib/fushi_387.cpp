// Modified by twangrbag for DeepSee R Training (2026).
// 腐蚀者套装（套装 id 387，部件 1300768-1300772 头盔/面具/机甲/束带/胫甲，5 件）
//
// 官方全文（equip.bytes desc；suit.bytes id=387，五件逐件同文）：
//   背包内精灵攻击+10%、特攻+10%；所有攻击技能忽略对手防御值和特防值的15%；
//   受到攻击使下回合对手麻痹1回合，未触发则降低对手最大HP的1/6
//   （仅限赛尔与赛尔间对战）
//
// 拆解（数值部分走 custom_equip_stats 数据层，见 suit.cpp resolve_equipment）：
//   A 攻击+10%、特攻+10%        → 数据层 per_suit 行（不动效果）
//   B 忽略对手防御/特防 15%      → ROUND_START 节点：ws.defense_ignore_pct[对手] = 15
//       （伤害公式 Calculation::calculateDamage 消费；物理吃防御、特殊吃特防，同一字段）
//   C 参照《主流套装解析》：使用攻击技能即记账，下回合开始时才尝试麻痹。
//     换下或阵亡后不传给接替者。补偿的两种解释有冲突，按官方与原引擎保留削上限。
#include "common.h"

namespace {
constexpr int kSuitFushi=387;
constexpr int pending=38701;
EffectResult fushi_install(BattleContext* ctx,const EffectArgs& args){
    const int s=resolve_owner_from_args(ctx,args);
    if(ctx->is_pvp_battle && ctx->plugin_storage.emplace(kSuitFushi*10+s,true).second){
        ctx->event_center_.register_watcher(EventType::EVENT_SKILL_USED,s,ctx->roundCount,0,false,
            [s](BattleContext* c,const BattleEvent& e){
                if(e.actor==1-s && !e.used_attribute)
                    c->getPet(s).on_stage_storage[pending]=c->roundCount+1;
            },WatcherScope::TEAM,0);
    }
    return EffectResult::kOk;
}
EffectResult fushi_round_start(BattleContext* ctx,const EffectArgs& args){
    const int s=resolve_owner_from_args(ctx,args),foe=1-s;
    if(!ctx->is_pvp_battle)return EffectResult::kOk;
    ctx->ws.defense_ignore_pct[foe]=15;
    auto& pet=ctx->getPet(s);
    auto event=pet.on_stage_storage.extract(pending);
    if(event.empty() || any_int_or(event.mapped())!=ctx->roundCount || pet.hp<=0 || ctx->getPet(foe).hp<=0)
        return EffectResult::kOk;
    auto r=g_core->apply_anomaly(ctx,foe,int(AbnormalStatusId::Paralysis),1,s);
    if(r!=ApplyAnomalyResult::SUCCESS && r!=ApplyAnomalyResult::REPLACED_EXISTING &&
       r!=ApplyAnomalyResult::DURATION_EXTENDED)
        g_core->reduce_max_hp_flat(ctx,foe,ctx->on_stage[foe],resolve_pet_max_hp(ctx->getPet(foe))/6,1);
    return EffectResult::kOk;
}
} // namespace
SUIT_PROGRAM(kSuitFushi,
             SoulMarkNodeRef(State::BATTLE_ROUND_START, &fushi_install,
                             /*once=*/false, /*early=*/true),
             SoulMarkNodeRef(State::BATTLE_ROUND_START, &fushi_round_start))
