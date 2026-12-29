// 727 后出手时返回至上回合结束的能力等级。
// 携带就留快照，不能等第一次用出本招才开始。回合与六项等级同存，换下自然清空。
#include "common.h"
#include <array>
namespace {
constexpr int snapshotKey=1710012;
using Snapshot=std::array<int,7>;
EffectResult remember(BattleContext* c,const EffectArgs& a){
    int s=a.int_args[0];
    Snapshot v{};
    v[0]=c->roundCount;
    for(int i=0;i<6;++i)v[1+i]=c->ability_levels[s][i];
    c->getPet(s).on_stage_storage[snapshotKey]=v;
    return EffectResult::kOk;
}
void arm727(BattleContext* c,int s,int,int){
    constexpr auto st=State::BATTLE_OLD_ROUND_END_2;
    Effect fx(727,0,s,-1,EffectArgs(std::vector<int>{s}),remember);
    auto ce=std::make_unique<ContinuousEffect>(fx,st,s,-1,c->roundCount);
    ce->scope_=EffectScope::TEAM;
    ce->source_id_=727;
    c->passive_effects.register_effect(st,s,std::move(ce),c->round_effect_valid_id[s]);
}
EffectResult restore727(BattleContext* c,const EffectArgs& a){
    int s=a.int_args[0];
    if(!acted_second(c,s))return EffectResult::kOk;
    const auto& mem=c->getPet(s).on_stage_storage;
    auto it=mem.find(snapshotKey);
    if(it==mem.end())return EffectResult::kOk;
    const auto* v=std::any_cast<Snapshot>(&it->second);
    if(v&&v->at(0)==c->roundCount-1)
        for(int i=0;i<6;++i)c->ability_levels[s][i]=c->ws.view_levels[s][i]=v->at(1+i);
    return EffectResult::kOk;
}
}
CARRY_EFFECT(727,arm727)
SKILL_EFFECT(727,restore727)
