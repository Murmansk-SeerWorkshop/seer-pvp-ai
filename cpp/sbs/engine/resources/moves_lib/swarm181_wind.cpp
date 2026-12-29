// 2029 风流浪。天敌方向与 1491 相反，只在实际使用攻击技能时消费。
// 同 1125，必中仍按引擎的命中优先级判定。票属于对手，下场即失。
#include "common.h"
#include <bit>
namespace {
constexpr int ticket=1810011, before=1810012, armed=1810013;
EffectResult arm(BattleContext* ctx,const EffectArgs& a){
    int t=a.int_args[0];
    auto& mem=ctx->getPet(t).on_stage_storage;
    int i=ctx->executing_skill_slot(t);
    if(!mem.contains(ticket)||i<0||i>=5||ctx->getPet(t).skills[i].type==SkillType::Attribute)
        return EffectResult::kOk;
    mem[before]=std::bit_cast<int>(ctx->ws.hit_rate_mod_attack[t]);
    ctx->ws.hit_rate_mod_attack[t]=0;
    return EffectResult::kOk;
}
EffectResult wind(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(ctx&&a.int_args&&a.int_count>=2,2029,a,"施放者和对手");
    const int t=a.int_args[1];
    if(!is_predator(ctx,t))return EffectResult::kOk;
    auto& mem=ctx->getPet(t).on_stage_storage;
    mem[ticket]=true;
    if(!mem.emplace(armed,true).second)return EffectResult::kOk;
    for(auto st:{State::BATTLE_FIRST_BEFORE_SKILL_HIT,State::BATTLE_SECOND_BEFORE_SKILL_HIT}){
        Effect fx(2029,0,t,-1,EffectArgs(std::vector<int>{t}),arm);
        auto node=std::make_unique<ContinuousEffect>(fx,st,t,-1,ctx->roundCount);
        node->source_id_=2029;
        ctx->register_skill_effect(st,t,std::move(node));
    }
    ctx->event_center_.register_watcher(EventType::EVENT_SKILL_USED,t,ctx->roundCount,0,false,
        [t](BattleContext* b,const BattleEvent& e){
            auto& store=b->getPet(t).on_stage_storage;
            if(e.actor!=t||e.used_attribute||!store.erase(ticket))return;
            if(auto saved=store.find(before);saved!=store.end()){
                b->ws.hit_rate_mod_attack[t]=std::bit_cast<float>(any_int_or(saved->second));
                store.erase(saved);
            }
        },WatcherScope::ON_STAGE,ctx->watcher_valid_id[t],2029,BattleCallbackCopy::Audited);
    return EffectResult::kOk;
}
}
SKILL_EFFECT(2029,wind)
