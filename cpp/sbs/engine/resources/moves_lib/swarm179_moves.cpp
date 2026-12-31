// Modified by AstraSeer for offline PvP. See cpp/sbs/NOTICE.txt.
// 1810、2032 涡锋，2170、2172、2174、2160、1866 西叶。参数取 effect_info。
#include "common.h"
#include "../absorb.h"
#include "../add08_common.h"

namespace {
constexpr auto ok=EffectResult::kOk;

// 官库没有两条选择期路由。沿用 2559 的携带节点，只处理实际选中的技能。
// 同队两招都能带 2170，所以每方每个效果只装一次。
EffectResult priority(BattleContext* ctx,const EffectArgs& a){
    const int s=a.int_args[0],id=a.int_args[1],slot=ctx->roundChoice[s][1];
    if(ctx->roundChoice[s][0]!=1||slot<0||slot>=5)return ok;
    for(const auto& r:ctx->getPet(s).skills[slot].rawEffectRecords){
        if(r.effect_id!=id)continue;
        if(id==1810 && is_predator(ctx,s))ctx->ws.preemptive_level[s]+=3;
        if(id==2170 && !add08::abnormal(ctx,1-s)){
            ++ctx->ws.preemptive_level[s];
            ctx->ws.must_hit_grant[s]=true;
        }
        break;
    }
    return ok;
}
void carry(BattleContext* ctx,int s,int,int id){
    int key=(id==1810?1790100:1790102)+s;
    if(!ctx->plugin_storage.try_emplace(key,1).second)return;
    const auto st=State::BATTLE_FIRST_MOVE_RIGHT;
    Effect e(id,0,s,-1,EffectArgs(std::vector<int>{s,id}),priority);
    auto ce=std::make_unique<ContinuousEffect>(e,st,s,-1,ctx->roundCount);
    ce->scope_=EffectScope::TEAM;
    ce->source_id_=id;
    ctx->register_skill_effect(st,s,std::move(ce));
}
EffectResult hunt(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=4,2032,a,"全属性、死亡加成概率");
    int s=a.int_args[0],t=1-s,dead=0;
    for(int i=0;i<6;++i){
        const auto& p=ctx->seerRobot[t].elfPets[i];
        if(i!=ctx->on_stage[t] && p.id>0 && p.hp<=0 && !ctx->is_vanished(t,i))++dead;
    }
    int chance=std::min(100,dead*a.int_args[3]);
    int delta=a.int_args[2]*((chance>0&&roll_skill_percent(*ctx,2032,0,s,s,chance))?2:1);
    for(int i=0;i<6;++i)g_core->stat_change(ctx,s,i,delta);
    return ok;
}
EffectResult infection(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=4,2172,a,"概率、异常");
    const int s=a.int_args[0];
    if(ctx->getPet(s).hp<max_hp_of(ctx,s))
        g_core->apply_anomaly_checked(ctx,1-s,a.int_args[3],random_anomaly_duration(),s,a.int_args[2],ChanceSource::Skill);
    return ok;
}
EffectResult emptySlots(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=3,2174,a,"每格吸取量");
    const int s=a.int_args[0];
    int n=0;
    for(int side:{s,1-s})for(const auto& sk:ctx->getPet(side).skills)
        if(sk.id>0&&sk.pp==0)++n;
    if(!n)return ok;
    int amount=n*a.int_args[2];
    const auto taken=absorb_hp::take(ctx,s,1-s,amount,DamageKind::FIXED);
    if(taken.unreceived)g_core->deal_true_damage(ctx,1-s,amount,s);
    return ok;
}
EffectResult fallen(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=7,1866,a,"四种异常和抽取数");
    int s=a.int_args[0];
    std::vector<int> pool(a.int_args+2,a.int_args+6);
    g_core->attach_random_anomalies(ctx,s,pool,a.int_args[6],100,s,ChanceSource::Skill);
    return ok;
}
EffectResult scatter(BattleContext* ctx,const EffectArgs& a){
    int s=a.int_args[0];
    if(!executed_skill_this_round(ctx,s))return ok;
    auto& stamp=ctx->getPet(s).on_stage_storage[1790104];
    if(any_int_or(stamp,-1)==ctx->roundCount)return ok;
    stamp=ctx->roundCount;
    auto pool=anomaly_pool_all();
    std::erase_if(pool,[](int i){return is_restriction_abnormal_status(AbnormalStatusId(i));});
    g_core->attach_random_anomalies(ctx,1-s,pool,a.int_args[1],100,s,ChanceSource::Skill);
    return ok;
}
EffectResult maple(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=4,2160,a,"回合、抽取数");
    int s=a.int_args[0];
    for(auto st:{State::BATTLE_FIRST_ATTACK_DAMAGE,State::BATTLE_SECOND_ATTACK_DAMAGE})
        register_round_effect(ctx,st,s,2160,a.int_args[2],{s,a.int_args[3]},scatter);
    return ok;
}
}
CARRY_EFFECT(1810,carry)
CARRY_EFFECT(2170,carry)
SKILL_EFFECT(2032,hunt)
SKILL_EFFECT(2172,infection)
SKILL_EFFECT(2174,emptySlots)
SKILL_EFFECT(1866,fallen)
SKILL_EFFECT(2160,maple)
