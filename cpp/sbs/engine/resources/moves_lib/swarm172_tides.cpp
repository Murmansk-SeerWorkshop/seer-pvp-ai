// 35182、29012、29302。effect_des 133、313、536。
#include "use_window.h"
#include "limited_skill.h"
#include <primitives/battle_primitives.h>

namespace {
constexpr auto ok=EffectResult::kOk;
constexpr int extraCap=1720005, tideCount=1720006, tideHook=1720007;

EffectResult ebb(BattleContext* ctx,const EffectArgs& a){
    int s=a.int_args[0],t=1-s;
    if(!executed_skill_this_round(ctx,s)||ctx->getPet(s).hp<=0)return ok;
    const int hp=max_hp_of(ctx,s),before=ctx->getPet(s).hp;
    g_core->heal_amount(ctx,s,hp/a.int_args[1]);
    const int healed=ctx->getPet(s).hp-before;
    if(healed<=0||ctx->getPet(t).hp<=0)return ok;
    g_core->deal_pink_damage(ctx,t,healed,DamageKind::PERCENT_VALUE,s);
    auto& r=ctx->resolvedPink;
    if(r.target==t&&r.raw>0&&r.final<=0&&r.absorbed==0&&r.true_damage==0&&!r.to_hood)
        g_core->deal_true_damage(ctx,t,hp*a.int_args[2]/100,s);
    return ok;
}
EffectResult flow(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=5&&a.int_args[3]>0,2282,a,"回合、分母、真伤百分比");
    auto v=a.int_args;
    for(auto st:{State::BATTLE_FIRST_AFTER_ACTION,State::BATTLE_SECOND_AFTER_ACTION})
        register_cast_window<ebb>(ctx,st,v[0],2282,v[2],{v[0],v[3],v[4]});
    return ok;
}
int protection(const ElfPet& p){return p.shield_bank_.total()+p.hood_bank_.total();}
EffectResult share(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=5,2283,a,"消耗门槛、消除转化率、叠加上限");
    auto v=a.int_args;
    int s=v[0],slot=ctx->on_stage[s];
    auto& p=ctx->getPet(s);
    auto& other=ctx->getPet(1-s);
    const int cost=std::min(p.hp,protection(p));
    if(cost<=0)return ok;
    p.hp-=cost;
    auto& party=ctx->seerRobot[s].elfPets;
    std::vector<int> live;
    for(int i=0;i<6;++i)
        if(i!=slot&&party[i].hp>0&&!ctx->is_vanished(s,i))live.push_back(i);
    for(int i:live){
        auto& ally=party[i];
        ally.hp=std::min(ally.numericalBase[NumericalPropertyIndex::HP],ally.hp+cost/int(live.size()));
    }
    if(cost>v[2]){
        const int removed=protection(p)+protection(other);
        for(auto* pet:{&p,&other}){
            pet->shield_bank_.clear();
            pet->hood_bank_.clear();
        }
        // 词条536，按原上限限定累计值。下场先清在场存储，故仅在本人槽保留待撤销额。
        auto& cell=p.soulmark_storage[extraCap];
        const int had=any_int_or(cell);
        auto& cap=p.numericalBase[NumericalPropertyIndex::HP];
        const int add=std::clamp((cap-had)*v[4]/100-had,0,removed*v[3]/100);
        cap+=add;
        cell=had+add;
        if(!had&&add>0){
            limited_skill::watch(ctx,s,2283,EventType::EVENT_ENTER_STAGE,WatcherScope::TEAM,0,
                [s,slot](BattleContext* b,const BattleEvent& ev){
                    if(ev.actor!=s||b->on_stage[s]==slot)return false;
                    auto& old=b->seerRobot[s].elfPets[slot];
                    auto& n=old.numericalBase[NumericalPropertyIndex::HP];
                    n=std::max(1,n-any_int_or(old.soulmark_storage[extraCap]));
                    old.hp=std::min(old.hp,n);
                    old.soulmark_storage.erase(extraCap);
                    return true;
                });
        }
    }
    if(p.hp<=0)g_core->defeat_pet(ctx,s,slot,1-s,DefeatCause::HP_CONSUME);
    return ok;
}
EffectResult pierce(BattleContext* ctx,const EffectArgs& a){
    ctx->ws.boost_pierced[1-a.int_args[0]]=true;
    return ok;
}
EffectResult nextAttack(BattleContext* ctx,const EffectArgs& a){
    int s=a.int_args[0];
    auto& m=ctx->getPet(s).on_stage_storage;
    int left=any_int_or(m[tideCount]);
    if(left<=0||!selected_skill_is_attack(ctx,s))return ok;
    m[tideCount]=left-1;
    // 同名的奔涌之潮不重复结算。魂印的「下回合」令牌在战阶末已经确定。
    if(ctx->rule_center_.has_carrier(s,1825,ctx->roundCount))return ok;
    for(auto st:{State::BATTLE_FIRST_BEFORE_SKILL_HIT,State::BATTLE_SECOND_BEFORE_SKILL_HIT})
        register_window_from_now(ctx,st,s,1699,1,{s},pierce);
    limited_skill::watch(ctx,s,1699,EventType::EVENT_ATTACK_RESOLVED,WatcherScope::ON_STAGE,1,
        [s](BattleContext* b,const BattleEvent& e){
            if(e.actor!=s)return false;
            auto& p=b->getPet(s);
            int n=p.shield_bank_.total()/2,h=p.hood_bank_.total();
            if(n)g_core->deal_pink_damage(b,1-s,n,DamageKind::PERCENT_VALUE,s);
            if(h&&p.hp>0)g_core->heal_amount(b,s,h);
            return true;
        });
    return ok;
}
EffectResult awaken(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=3,1699,a,"攻击次数");
    int s=a.int_args[0];
    auto& m=ctx->getPet(s).on_stage_storage;
    m[tideCount]=a.int_args[2];
    if(m.contains(tideHook))return ok;
    m[tideHook]=1;
    constexpr auto st=State::BATTLE_FIRST_MOVE_RIGHT;
    Effect e(1699,0,s,-1,EffectArgs(std::vector<int>{s}),nextAttack);
    auto effect=std::make_unique<ContinuousEffect>(e,st,s,-1,ctx->roundCount);
    effect->source_id_=1699;
    ctx->register_skill_effect(st,s,std::move(effect));
    return ok;
}

EffectResult slow(BattleContext* ctx,const EffectArgs& a){
    int t=1-a.int_args[0];
    if(ctx->roundChoice[t][0]==1&&!selected_skill_is_attack(ctx,t))ctx->ws.preemptive_level[t]-=a.int_args[1];
    return ok;
}
EffectResult afterRound(BattleContext* ctx,const EffectArgs& a){
    int s=a.int_args[0],t=1-s;
    if(executed_skill_this_round(ctx,t)&&executed_skill_is_attack(ctx,t)
        &&ctx->ws.skill_exec_result[t]!=SkillExecResult::SKILL_INVALID)return ok;
    register_next_rounds_effect(ctx,State::BATTLE_FIRST_MOVE_RIGHT,s,1778,a.int_args[1],
                               {s,a.int_args[2]},slow);
    return ok;
}
EffectResult peace(BattleContext* ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(a.int_count>=4,1778,a,"回合、降先制");
    auto v=a.int_args;
    register_window_from_now(ctx,State::BATTLE_OLD_ROUND_END_2,v[0],1778,1,
                             {v[0],v[2],v[3]},afterRound);
    return ok;
}
SKILL_EFFECT(1699,awaken)
SKILL_EFFECT(2282,flow)
SKILL_EFFECT(2283,share)
SKILL_EFFECT(1778,peace)
}
