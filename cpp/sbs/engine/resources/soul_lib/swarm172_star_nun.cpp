// effect_icon 1564 星礼（4338，并非霞冠·星礼），1458 浩渺之源·努恩。词条 133。
#include "pets_a_stage.h"
#include <primitives/battle_primitives.h>

namespace {
using Node=const SoulNodeArgs&;
constexpr auto ok=EffectResult::kOk;
constexpr int fullAtStart=1720001, guards=1720002, broken=1720003, tideDue=1720004;
const auto& row(BattleContext* c,int s){return c->getPet(s).soulMark.args.owned_int_args;}
bool attack(BattleContext* c,int s){
    int i=c->roundChoice[s][1];
    return c->roundChoice[s][0]==1&&i>=0&&i<5&&c->getPet(s).skills[i].type!=SkillType::Attribute;
}
int factor(BattleContext* c,int s){
    auto x=c->getPet(s).elementalAttributes.data();
    auto y=c->getPet(1-s).elementalAttributes.data();
    return g_core->restraint_multiplier(x,y)>1||g_core->restraint_multiplier(y,x)<1?2:1;
}
EffectResult starEnter(BattleContext* c,Node a){
    c->register_damage_effect(DamagePhase::REDUCE_PCT,a.owner,DamageEffectCategory::MITIGATE,
        [](BattleContext* b,int s){
            auto& d=b->resolvedDamage;
            if(d.defenderId==s&&d.isRed)d.reduce_general(row(b,s).at(1)*factor(b,s));
        },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    return ok;
}
EffectResult starStart(BattleContext* c,Node a){
    int s=a.owner;
    bool full=true;
    for(int i=0;i<6;++i)full&=c->ability_levels[s][i]>0;
    c->getPet(s).on_stage_storage[fullAtStart]=full?c->roundCount:-1;
    if(!full)for(int i=0;i<6;++i)g_core->stat_change(c,s,i,row(c,s).at(3));
    c->ws.damage_add_pct[s]+=row(c,s).at(0)*factor(c,s);
    return ok;
}
EffectResult starHit(BattleContext* c,Node a){
    int s=a.owner;
    if(attack(c,s)&&any_int_or(c->getPet(s).on_stage_storage[fullAtStart],-1)==c->roundCount)
        c->ws.boost_pierced[1-s]=true;
    return ok;
}
EffectResult starEnd(BattleContext* c,Node a){
    int s=a.owner;
    if(c->getPet(s).hp>0)
        g_core->heal_amount(c,s,resolve_pet_max_hp(c->getPet(s))*row(c,s).at(2)*factor(c,s)/100);
    return ok;
}

int layers(const ElfPet& p){
    return (p.shield_bank_.total()>0?1:0)|(p.hood_bank_.total()>0?2:0);
}
EffectResult nunEnter(BattleContext* c,Node a){
    int s=a.owner;
    c->event_center_.register_watcher(EventType::EVENT_SHIELD_BROKEN,s,c->roundCount,0,false,
        [s](BattleContext* b,const BattleEvent& e){
            if(e.target==s)b->getPet(s).on_stage_storage[broken]=b->roundCount;
        },WatcherScope::ON_STAGE,c->watcher_valid_id[s],1825,BattleCallbackCopy::Audited);
    return ok;
}
EffectResult nunStart(BattleContext* c,Node a){
    int s=a.owner,t=1-s;
    auto& p=c->getPet(s);
    auto& v=row(c,s);
    if(p.shield_bank_.total()==0){
        p.shield_bank_.add(ShieldBank::kSoulShieldPriority,resolve_pet_max_hp(p)/v.at(1),1825,0);
        g_core->pp_restore(c,s,v.at(2),false);
    }else{
        if(p.hood_bank_.total()==0)
            p.hood_bank_.add(ShieldBank::kSoulShieldPriority,resolve_pet_max_hp(c->getPet(t))/v.at(3),1825,0);
        g_core->pp_reduce(c,t,v.at(4));
    }
    p.on_stage_storage[guards]=layers(p);
    if(attack(c,s)&&any_int_or(p.on_stage_storage[tideDue],-1)==c->roundCount)
        c->rule_center_.grant_carrier(s,1825,1,c->roundCount,EffectScope::ON_STAGE,c->round_effect_valid_id[s]);
    return ok;
}
EffectResult nunEnd(BattleContext* c,Node a){
    int s=a.owner;
    auto& p=c->getPet(s);
    auto& m=p.on_stage_storage;
    // 主动消除不发击破事件，仍属「消失」。单纯从未拥有某一层不能触发。
    if(p.hp>0&&((any_int_or(m[guards])&~layers(p))||any_int_or(m[broken],-1)==c->roundCount)){
        // 魂印产出的「下1次」走会扣次数的普通次免，永久魂免查询不会扣次。
        c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,0,0,false,EffectScope::ON_STAGE,
                          row(c,s).at(0),1825);
        m[tideDue]=c->roundCount+1;
    }
    return ok;
}
// 只把「无视提升」作为可断回合效果。护盾及护罩按攻击时的剩余值结算。
EffectResult nunPierce(BattleContext* c,Node a){
    if(c->rule_center_.has_carrier(a.owner,1825,c->roundCount))c->ws.boost_pierced[a.opp]=true;
    return ok;
}
EffectResult nunHit(BattleContext* c,Node a){
    int s=a.owner;
    auto& p=c->getPet(s);
    if(!attack(c,s)||any_int_or(p.on_stage_storage[tideDue],-1)!=c->roundCount)return ok;
    int damage=p.shield_bank_.total()/2, heal=p.hood_bank_.total();
    if(damage)g_core->deal_pink_damage(c,1-s,damage,DamageKind::PERCENT_VALUE,s);
    if(heal)g_core->heal_amount(c,s,heal);
    return ok;
}
#define N172(st,fn,boss) SOUL_NODE(State::st,&pets_a::on_stage<fn>,false,false,SoulScope::STAGE,boss)
SOUL_PROGRAM(1922,{N172(OPERATION_ENTER_EXIT_STAGE,starEnter,false),N172(BATTLE_ROUND_START,starStart,false),
    N172(BATTLE_FIRST_BEFORE_SKILL_HIT,starHit,false),N172(BATTLE_SECOND_BEFORE_SKILL_HIT,starHit,false),
    N172(BATTLE_ROUND_END,starEnd,false)})
SOUL_PROGRAM(1825,{N172(OPERATION_ENTER_EXIT_STAGE,nunEnter,true),N172(BATTLE_ROUND_START,nunStart,true),
    N172(BATTLE_FIRST_BEFORE_SKILL_HIT,nunPierce,true),N172(BATTLE_SECOND_BEFORE_SKILL_HIT,nunPierce,true),
    N172(BATTLE_FIRST_ON_SKILL_HIT,nunHit,true),
    N172(BATTLE_SECOND_ON_SKILL_HIT,nunHit,true),N172(BATTLE_ROUND_END,nunEnd,true)})
#undef N172
}

// effect_icon 2103 的「先制无法高于 0」是上限，不是伤害效果的发动条件。
// 被动桶排在选中技能的基础先制与加成之后。离场按在场版本自动移除。
void swarm172_limit_order(BattleContext* c,int owner){
    constexpr auto when=State::BATTLE_FIRST_MOVE_RIGHT;
    Effect e(2494,0,owner,-1,EffectArgs(std::vector<int>{owner}),
        [](BattleContext* b,const EffectArgs& a){
            int s=a.int_args[0];
            if(onstage_has_soul_mark(b,s,2494)){
                int& priority=b->ws.preemptive_level[s];
                priority=std::min(0,priority);
            }
            return EffectResult::kOk;
        });
    auto node=std::make_unique<ContinuousEffect>(e,when,owner,-1,c->roundCount);
    node->source_id_=2494;
    node->scope_=EffectScope::ON_STAGE;
    c->passive_effects.register_effect(when,owner,std::move(node),c->round_effect_valid_id[owner]);
}
