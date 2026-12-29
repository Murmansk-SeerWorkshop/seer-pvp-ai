// effect_info 2146/2147、2386/2387、2221。烧伤扣血档位见 effect_des 2。
#include "limited_skill.h"
#include <effects/burn_perception.h>
#include <primitives/battle_primitives.h>
namespace {
constexpr auto ok=EffectResult::kOk;
// 与魂印 2227 共享的队伍层数。对方只可见实际烧伤、免疫和伤害。
constexpr int flame=1710001; // 1710001 / 1710002
int clear_burn(BattleContext* ctx,int s){
    const int burn=int(AbnormalStatusId::Burn);
    int n=g_core->get_abnormal_status_end_round(ctx,s,burn)-ctx->roundCount;
    if(n<=0)return 0;
    g_core->cure_anomalies(ctx,s,&burn,1);
    return g_core->has_active_anomaly(ctx,s,burn)?0:n;
}
EffectResult kindle(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=4&&a.int_args[2]>0,2146,a,"需要烧伤回合与增伤");
    int s=a.int_args[0],t=1-s;
    auto& n=ctx->plugin_storage[flame+s];
    n=std::min(7,any_int_or(n)+clear_burn(ctx,s));
    int pct=clear_burn(ctx,t)/a.int_args[2]*a.int_args[3];
    if(pct)register_next_rounds_effect(ctx,State::BATTLE_ROUND_START,s,2146,1,{s,t,pct},effect_set_damage_amp);
    return ok;
}
EffectResult consume(BattleContext* ctx,const EffectArgs& a){
    int s=a.int_args[0],t=1-s;
    int n=any_int_or(ctx->plugin_storage[flame+s]);
    ctx->plugin_storage.erase(flame+s);
    const bool burned=is_burn_effective(ctx,t);
    const auto profile=abnormal_damage_profile(AbnormalStatusId::Burn);
    for(int i=0;i<n&&ctx->getPet(t).hp>0;++i){
        if(burned)g_core->deal_true_damage(ctx,t,max_hp_of(ctx,t)*profile.numerator/profile.denominator,s);
        else g_core->drain_hp(ctx,s,t,8);
    }
    return ok;
}
EffectResult drain(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=4&&a.int_args[2]>0,2386,a,"需要吸取分母与增伤");
    int s=a.int_args[0],t=1-s;
    bool immune=(ctx->is_immune(t,ImmunityType::PINK_DAMAGE,ctx->currentState)
                ||ctx->is_immune(t,ImmunityType::PERCENT_DAMAGE,ctx->currentState))
                &&!ctx->rule_center_.has_attach_pierce(ctx,s,kPiercePink,ctx->roundCount)
                &&!ctx->rule_center_.has_attach_pierce(ctx,s,kPiercePercent,ctx->roundCount);
    g_core->drain_hp(ctx,s,t,a.int_args[2]);
    if(immune)ctx->ws.damage_add_pct[s]+=a.int_args[3];
    return ok;
}
EffectResult power(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=4&&a.int_args[2]>0,2387,a,"需要体力百分比步长和威力增幅");
    int s=a.int_args[0],t=1-s;
    auto& v=ctx->ws.skill_power_view[s];
    int steps=100LL*ctx->getPet(t).hp/max_hp_of(ctx,t)/a.int_args[2];
    if(v.value>0&&steps>0)v=v.value*(100+steps*a.int_args[3])/100;
    return ok;
}
EffectResult evade(BattleContext* ctx,const EffectArgs& a){
    ctx->ws.hit_rate_mod_attack[1-a.int_args[0]]*=1.f-a.int_args[1]/100.f;
    return ok;
}
EffectResult tide(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=5&&a.int_args[2]>0,2221,a,"需要轮数、闪避率与技能数");
    int s=a.int_args[0],rounds=a.int_args[2],count=a.int_args[4];
    std::vector<int> args{s,a.int_args[3]};
    int start=register_round_effect(ctx,State::BATTLE_ROUND_START,s,2221,rounds,args,evade);
    if(start==ctx->roundCount)evade(ctx,EffectArgs(args));
    int epoch=ctx->round_effect_valid_id[s];
    limited_skill::watch(ctx,s,2221,EventType::EVENT_HIT,WatcherScope::ON_STAGE,start+rounds-ctx->roundCount,
        [=](BattleContext* b,const BattleEvent& e){
            if(b->round_effect_valid_id[s]!=epoch)return true;
            if(b->roundCount<start||e.actor!=1-s||!executed_skill_is_attack(b,e.actor))return false;
            std::vector<int> slots;
            for(int i=0;i<5;++i)if(b->getPet(e.actor).skills[i].id>0&&b->getPet(e.actor).skills[i].pp>0)slots.push_back(i);
            for(int i=0;i<count&&!slots.empty();++i){
                int j=choose_skill_range(*b,2221,i,s,e.actor,0,int(slots.size())-1);
                g_core->pp_zero_slot(b,e.actor,slots[j],s);
                slots.erase(slots.begin()+j);
            }
            return false;
        });
    return ok;
}
}
SKILL_EFFECT(2146,kindle)
SKILL_EFFECT(2147,consume)
SKILL_EFFECT(2386,drain)
SKILL_EFFECT(2387,power)
SKILL_EFFECT(2221,tide)
