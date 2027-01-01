// Modified by AstraSeer for offline PvP. See cpp/sbs/NOTICE.txt.
// effect_icon 2552，词条 577 / 578。回合开始按实际主位给面板，换位不重复登场。
#include "../entry_window.h"
#include "common.h"
#include "add02_water.h"
#include "../gaia_wudao_runtime.h"
#include "../add20_rong.h"
#include <primitives/battle_primitives.h>
namespace {
using namespace rong20;
using N=NumericalPropertyIndex;
bool active(BattleContext* c,int s){return c->getPet(s).soulMark.id==2552&&c->getPet(s).hp>0;}
EffectResult setup(BattleContext* c,const SoulNodeArgs& a){
    int s=a.owner,k=c->find_mark_in_roster(s,2552);
    if(k<0)return EffectResult::kOk;
    auto& host=c->seerRobot[s].elfPets[k];
    host.soulmark_storage[role]=c->on_stage[s]==k?1:2;

    g_core->register_death_interceptor(c,DeathInterceptor{2552,s,true,
        [s,k](BattleContext* b,int side,int slot,int,DefeatCause cause){
            if(side!=s||slot!=k||b->is_vanished(s,k))return false;
            auto& p=b->seerRobot[s].elfPets[k];
            if(!paired(p))return false;
            // 2026-09-29. A new death after both action windows defeats the group.
            if(b->currentState >= State::BATTLE_OLD_ROUND_END_1 &&
               b->currentState < State::BATTLE_ROUND_COMPLETION) {
                p.soulmark_storage[vacant]=1;
                return false;
            }
            p.soulmark_storage.erase(typeLeft);

            const int earned=any_int_or(p.on_stage_storage[total])/300;
            // 只记录主位本轮被攻击红伤直接击倒。主动换位和消耗体力不走这条。
            const auto& hit=b->last_landed_hit[side][slot];
            if(cause==DefeatCause::DAMAGE && hit.valid && hit.round==b->roundCount &&
               hit.kind==int(DamageKind::NORMAL) && hit.actor==1-side &&
               b->getPet(1-side).soulMark.id==2471)
                p.on_stage_storage[vacant]=b->roundCount;
            exchange(p,true);
            if(earned>0)p.on_stage_storage[total]=earned*300;
            return p.hp>0;
        }});
    // 2586 只折回减伤区间的净削减，保留锁伤、免伤和挡伤。
    c->register_default_damage_effect(DamagePhase::REDUCE_FLAT,s,DamageEffectCategory::AMP,
        [s](BattleContext* b,int){
            auto& p=b->getPet(s);
            if(b->resolvedDamage.attackerId==s&&any_int_or(p.on_stage_storage[attackStamp],-1)==b->roundCount)
                p.on_stage_storage[beforeReduction]=b->resolvedDamage.final;
        },BattleCallbackCopy::Audited);
    c->register_default_damage_effect(DamagePhase::REDUCE_END,s,DamageEffectCategory::AMP,
        [s](BattleContext* b,int){
            auto& p=b->getPet(s);
            auto& d=b->resolvedDamage;
            if(d.attackerId!=s||any_int_or(p.on_stage_storage[attackStamp],-1)!=b->roundCount)return;
            int loss=std::max(0,any_int_or(p.on_stage_storage[beforeReduction])-d.final);
            d.final+=loss*any_int_or(p.on_stage_storage[ignorePct])/100;
            p.on_stage_storage.erase(attackStamp);
        },BattleCallbackCopy::Audited);
    c->register_default_damage_effect(DamagePhase::FINAL_CORRECT,s,DamageEffectCategory::BLOCK,
        [s](BattleContext* b,int){
            if(!active(b,s))return;
            auto& d=b->resolvedDamage;
            auto& p=b->getPet(s);
            if((d.defenderId==s&&d.isCrit&&paired(p))||(d.attackerId==s&&!axe(p)&&
                any_int_or(p.on_stage_storage[execution],-1)==b->roundCount))d.final=0;
        });
    c->event_center_.register_watcher(EventType::EVENT_TAKE_DAMAGE,s,c->roundCount,0,false,
        [s](BattleContext* b,const BattleEvent& e){
            auto& p=b->getPet(s);
            if(p.soulMark.id!=2552 || axe(p))return;


            if(e.target==s && e.actor==1-s && (e.damage_kind==int(DamageKind::NORMAL) ||
                                               e.damage_kind==int(DamageKind::ATTRIBUTE))){
                if(e.lethal_damage && paired(p)){
                    const auto& hit=b->last_landed_hit[s][b->on_stage[s]];
                    if(hit.valid && hit.round==b->roundCount && hit.actor==e.actor &&
                       hit.state==e.state && hit.kind==e.damage_kind)
                        g_core->deal_true_damage(b,1-s,hit.amount,s);
                }else if(p.hp>0){
                    g_core->deal_true_damage(b,1-s,e.amount,s);
                }
                return;
            }
            if(e.actor==s&&e.target==1-s&&paired(p)){

                auto& damage=p.on_stage_storage[total];
                damage=any_int_or(damage)+e.amount;
            }
        },WatcherScope::TEAM,0,2552,BattleCallbackCopy::Audited);
    return EffectResult::kOk;
}
EffectResult enter(BattleContext* c,const SoulNodeArgs& a){
    int s=a.owner;auto& p=c->getPet(s);


    if(!get(p,role)){
        setup(c,a);
        p.soulmark_storage[role]=2;
    }
    p.soulmark_storage[entries]=get(p,entries)+1;
    if(axe(p)&&paired(p)){
        for(int i:{s,1-s})g_core->dispel_active_anomalies(c,i);
        p.on_stage_storage[giftEnd]=entry_window::first(c)+2;
        entry_window::immune(c,s,ImmunityType::ANOMALY,2,2552,true);
    }
    return EffectResult::kOk;
}
EffectResult priority(BattleContext* c,const SoulNodeArgs& a){
    int s=a.owner;auto& p=c->getPet(s);
    if(get(c->getPet(1-s),chain)>0)
        c->grant_immunity(1-s,ImmunityType::HEAL_BLOCK,coverage_all(),0,1,0,false,
                          EffectScope::ON_STAGE,0,578);
    if(any_int_or(p.on_stage_storage[giftEnd])>c->roundCount)c->ws.preemptive_level[s]+=2;
    c->ws.battle_attrs[s][lead_stat(p)]+=lead_bonus;
    int i=c->roundChoice[s][1];
    if(c->roundChoice[s][0]==1&&i>=0&&i<5&&p.skills[i].type!=SkillType::Attribute){
        c->ws.ignore_shield[s]=paired(p)||c->ws.ignore_shield[s];
        if(axe(p)){++c->ws.preemptive_level[s];c->ws.damage_add_pct[s]+=50;}
    }
    return EffectResult::kOk;
}
EffectResult attack(BattleContext* c,const SoulNodeArgs& a){
    int s=a.owner,t=1-s;
    auto& p=c->getPet(s);
    if(c->ws.skill_type_view[s]==int(SkillType::Attribute))return EffectResult::kOk;
    // 2581. Only the attacker's two dual types split into individual
    // types. Each result is compared against the defender's intact type.
    if(get(p,typeLeft)>0) {
        const int alt[2]={axe(p)?16:11,axe(p)?11:20};
        const auto def=c->ws.view_elementalAttributes[t];
        double best=0;
        const auto include=[&](const int* pair) {
            best=std::max<double>(best,g_core->restraint_multiplier(pair,def));
            for(int j:{0,1}) {
                if(pair[j]<=0)continue;
                const int single[2]={pair[j],0};
                best=std::max<double>(best,g_core->restraint_multiplier(single,def));
            }
        };
        include(alt);
        include(c->ws.skill_element_view[s]);
        c->ws.restraint_view[s]=best;
    }
    if(get(p,typeLeft)>0){
        p.soulmark_storage[typeLeft]=get(p,typeLeft)-1;
        // 2581 只改克制。初伤会读取 restraint_view；写威力会让未命中也打伤害，
        // 并让 38566 本次就吃到双倍吸强（D71-1-0- 第三回合）。
    }
    int count=any_int_or(p.on_stage_storage[ignoreLeft]);
    if(count>0){
        p.on_stage_storage[ignoreLeft]=count-1;
        p.on_stage_storage[attackStamp]=c->roundCount;
    }
    return EffectResult::kOk;
}
EffectResult after(BattleContext* c,const SoulNodeArgs& a){
    int s=a.owner,t=1-s;
    if(c->skill_use_seq[s]<=c->ws.skill_use_seq_round_start[s]||
       c->ws.skill_type_view[s]==int(SkillType::Attribute))return EffectResult::kOk;
    auto& p=c->getPet(t);
    for(int i=0;i<6;++i){
        auto& bench=c->seerRobot[t].elfPets[i];
        if(i!=c->on_stage[t]&&bench.hp>0&&get(bench,chain))
            g_core->deal_off_field_true_damage(c,t,i,bench.numericalBase[N::HP]/8,s,1);
    }



    const bool hit=c->ws.skill_exec_result[s]==SkillExecResult::HIT;
    if(paired(c->getPet(s))&&hit) {
        p.on_stage_storage[verdict]=1;


        for(int i=0;i<6;++i) {
            auto& ally=c->seerRobot[t].elfPets[i];
            if(i==c->on_stage[t]||ally.hp<=0||c->is_vanished(t,i))continue;
            const int mark=ally.soulMark.id;
            const bool support=ally.id==4706&&(mark==2291||mark==2344);
            const bool feather=ally.id==4732&&mark==2346;
            if(!support&&!feather)continue;
            // 水印查询也会登记指定，先确认确有场下来源。
            if(c->block_offstage_to_onstage||gaia_bench_target_locked(c,t)||add02_water_blocks(c,t,t))break;
            ally.soulmark_storage[chain]=1;
        }
    }
    if (p.hp > 0 && any_int_or(p.on_stage_storage[verdict]) &&
        c->ws.round_taken_attack_damage[t] == 0)
        g_core->deal_pink_damage(c,t,50,DamageKind::PERCENT,s);
    return EffectResult::kOk;
}
// AstraSeer / 407, 408, 2584. The mid-battle helper grants no opening
// protection and has no selectable slot. This check runs after action end,
// independently of the hit/attack filter used by 577. Recipient restrictions
// follow 2149. Odd-cap rounding still needs a field observation.
EffectResult astra_reinforcement(BattleContext* ctx, const SoulNodeArgs& args) {
    const int side = args.owner;
    if (!active(ctx, side) || ctx->find_mark_in_roster(side, 903) >= 0)
        return EffectResult::kOk;
    for (const auto& spirit : ctx->extra_spirits[side]) {
        if (spirit.source_effect_id != 2584 || spirit.state == ExtraSpiritState::VANISHED)
            continue;
        // 2584 supplies the gift from off stage. Apply the same source/target
        // restrictions as 903, including 2513, 2574, water and miracle I.
        // Query water only after a live source is found (it records targeting).
        if (ctx->block_offstage_to_onstage || gaia_bench_target_locked(ctx, side) ||
            add02_water_blocks(ctx, side, side))
            return EffectResult::kOk;
        auto& actor = ctx->getPet(side);
        const int scale = paired(actor) ? 2 : 1;
        g_core->heal_amount(ctx, side, actor.numericalBase[N::HP] * scale / 8);
        break;
    }
    return EffectResult::kOk;
}
EffectResult end(BattleContext* c,const SoulNodeArgs& a){
    int s=a.owner;auto& p=c->getPet(s);
    int damage=any_int_or(p.on_stage_storage[total]);
    int n=damage/300;
    if(n>0){
        p.on_stage_storage[total]=damage%300;
        std::vector<int> pool;
        for(int i=0;i<kOfficialAbnormalStatusSlotCount;++i){
            auto status=static_cast<AbnormalStatusId>(i);
            // 84 异常状态与能力表：3 是“寄生对手”标志，并非控制。
            if(status!=AbnormalStatusId::ParasitizeOpponent&&is_control_abnormal_status(status)&&
               !is_restriction_abnormal_status(status))pool.push_back(i);
        }
        g_core->attach_random_anomalies(c,1-s,pool,n,100,s,ChanceSource::SoulMark);
    }
    return EffectResult::kOk;
}
}
SOUL_PROGRAM(2552,{
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&setup,true,false,SoulScope::ROSTER,true),
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&enter,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_FIRST_MOVE_RIGHT,&priority,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_FIRST_SKILL_EFFECT,&attack,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_SECOND_SKILL_EFFECT,&attack,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_FIRST_AFTER_ACTION,&after,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_SECOND_AFTER_ACTION,&after,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_FIRST_AFTER_ACTION_END,&astra_reinforcement,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_SECOND_AFTER_ACTION_END,&astra_reinforcement,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_REDUCTION_NEW_ROUND_END,&end,false,false,SoulScope::STAGE,true)
})
