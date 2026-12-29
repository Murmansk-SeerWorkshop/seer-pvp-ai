// 官库 effect_icon 1725 / 1553 / 2175 / 1867。私有状态不登记对手可见图标。
#include "pets_a_stage.h"
#include "../moves_lib/add09_carrier.h"
namespace {
using C=BattleContext;
using R=EffectResult;
using A=const SoulNodeArgs&;
constexpr auto ok=R::kOk;
constexpr int snow=2114, king=1912, bone=2585, tiger=2262;
constexpr int snowAmp=1870001, punish=1870002, copyTurn=1870003,
              kingEntry=1870004, kingAmp=1870005, converted=1870006,
              tigerAmp=1870007, fireChance=1870008, burnTurn=1870009;
const auto& row(C* c,int s){return c->getPet(s).soulMark.args.owned_int_args;}
int stage(C* c,int s,int key){return any_int_or(c->getPet(s).on_stage_storage[key],-1);}
bool attacking(C* c,int s){
    int k=c->roundChoice[s][1];
    return c->roundChoice[s][0]==1 && k>=0 && k<5 && c->getPet(s).skills[k].type!=SkillType::Attribute;
}
int atk(C* c,int s){return c->ws.getTempAbilityValue(s,NumericalPropertyIndex::PHYSICAL_ATTACK);}
bool apply(C* c,int s,int t,int id,int turns,int chance=100){
    return anomaly_triggered(g_core->apply_anomaly_checked(c,t,id,turns,s,chance,ChanceSource::SoulMark));
}
template<class F>
void watchUse(C* c,int s,int mark,F fn){
    c->event_center_.register_watcher(EventType::EVENT_SKILL_USED,s,c->roundCount,0,false,fn,
        WatcherScope::ON_STAGE,c->watcher_valid_id[s],mark,BattleCallbackCopy::Audited);
}

// 南霜。Fight Lab 术语八：复制是叠加，不覆盖。逐项检查真实提升才给双方凝滞。
R snowEnter(C* c,A a){
    for(int s:{a.owner,a.opp})for(int i=0;i<6;i++)g_core->stat_change(c,s,i,row(c,a.owner).at(0));
    return ok;
}
R snowHit(C* c,A a){
    const int s=a.owner,t=a.opp;
    if(!attacking(c,s))return ok;
    bool diff=false;
    for(int i=0;i<6;i++)diff|=c->ability_levels[s][i]!=c->ability_levels[t][i];
    if(!diff)return ok;
    c->getPet(s).on_stage_storage[copyTurn]=c->roundCount;
    bool copied=false;
    for(int i=0;i<6;i++){
        int v=c->ability_levels[t][i];
        if(v>0)copied|=g_core->stat_change(c,s,i,v)==StatChangeResult::SUCCESS;
    }
    if(copied)for(int target:{s,t})apply(c,s,target,32,random_anomaly_duration(),row(c,s).at(2));
    return ok;
}
R snowAfter(C* c,A a){
    int s=a.owner;
    if(stage(c,s,copyTurn)!=c->roundCount)return ok;
    c->getPet(s).on_stage_storage.erase(copyTurn);
    int n=0;
    for(int i=0;i<6;i++)n+=std::max(0,c->ability_levels[a.opp][i]);
    if(n)c->getPet(s).hood_bank_.add(ShieldBank::kSoulShieldPriority,n*row(c,s).at(1),snow,0);
    return ok;
}
R snowEnd(C* c,A a){
    int s=a.owner,t=a.opp;
    auto& shield=c->getPet(t).shield_bank_;
    auto& m=c->getPet(s).on_stage_storage;
    const auto& r=row(c,s);
    int n=shield.total();
    m[snowAmp]=n/r.at(3)*r.at(4);
    if(n<r.at(5))return ok;
    shield.clear();
    if(n>r.at(5))shield.add(ShieldBank::kSoulShieldPriority,n-r.at(5),snow,0);
    m[punish]=c->roundCount+1;
    std::vector<int> ids;
    uint64_t mask=0;
    for(int i=0;i<kOfficialAbnormalStatusSlotCount;i++)
        if(is_control_abnormal_status(static_cast<AbnormalStatusId>(i))){
            ids.push_back(i); mask|=1ULL<<i;
        }
    g_core->cure_anomalies(c,s,ids.data(),int(ids.size()));
    c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),mask,2,snow,true,EffectScope::ON_STAGE,0,snow);
    return ok;
}
// MOVE_RIGHT 两席技能先制都写完再封顶，保证房主、挑战方一致。
R capPriority(C* c,const EffectArgs& a){
    int s=a.int_args[0],t=1-s;
    auto& w=c->ws;
    if(stage(c,s,punish)==c->roundCount){
        auto delta=[&](int i){return int(g_core->has_active_anomaly(c,i,35));};
        int limit=(g_core->has_active_anomaly(c,s,28)||w.priority_nullified[s]?0:w.preemptive_level[s])
                   +delta(s)-delta(t);
        w.preemptive_level[t]=std::min(w.preemptive_level[t],limit);
    }
    return ok;
}
R snowStart(C* c,A a){
    int s=a.owner;
    c->ws.damage_add_pct[s]+=std::max(0,stage(c,s,snowAmp));
    if(stage(c,s,punish)!=c->roundCount)return ok;
    if(c->roundChoice[s][0]==1)
        for(auto& v:c->ws.view_levels[a.opp])if(v>0)v=-v;
    auto when=State::BATTLE_FIRST_MOVE_RIGHT;
    Effect e(snow,0,1,0,EffectArgs(std::vector<int>{s}),capPriority);
    auto node=std::make_unique<ContinuousEffect>(e,when,1,1,c->roundCount);
    node->source_id_=snow;node->once_=true;
    c->passive_effects.register_effect(when,1,std::move(node),c->round_effect_valid_id[1]);
    return ok;
}

// 阿尔斯兰。每次出战单独记首回合，增伤累计在精灵本体。
R kingEnter(C* c,A a){
    c->getPet(a.owner).on_stage_storage[kingEntry]=c->roundCount+int(c->currentState==State::CHOOSE_AFTER_DEATH);
    return ok;
}
R kingStart(C* c,A a){
    int s=a.owner;
    const auto& r=row(c,s);
    if(atk(c,s)>atk(c,a.opp))c->ws.preemptive_level[s]+=r.at(0);
    auto& v=c->getPet(s).soulmark_storage[kingAmp];
    if(c->roundCount>stage(c,s,kingEntry))v=std::min(r.at(3),any_int_or(v)+r.at(2));
    c->ws.damage_add_pct[s]+=any_int_or(v);
    return ok;
}
R kingAfter(C* c,A a){
    int s=a.owner;
    const auto& r=row(c,s);
    if(c->skill_use_seq[s]>c->ws.skill_use_seq_round_start[s] &&
       c->ws.skill_type_view[s]!=int(SkillType::Attribute) && c->ws.round_taken_attack_damage[a.opp]<r.at(4))
        g_core->deal_true_damage(c,a.opp,atk(c,s)*r.at(5)/100,s);
    return ok;
}
R kingEnd(C* c,A a){
    int s=a.owner;
    if(!c->has_any_active_abnormal_status(s) || c->getPet(s).hp<=0)return ok;
    if(100LL*c->getPet(s).hp < 1LL*resolve_pet_max_hp(c->getPet(s))*row(c,s).at(1))
        g_core->break_round_effects(c,a.opp);
    // 不用固定免疫别名。同别名会覆盖异类次免，必须让红、粉各有独立句柄。
    // DES 159 的战魂附体与 1770 共用一份次免，非整招的五轮免控、免弱。
    c->grant_immunity(s,ImmunityType::DAMAGE,coverage_all(),0,0,0,false,EffectScope::ON_STAGE,1,1770);
    auto& ec=c->event_center_;
    for(auto& [id,w]:ec.watchers())if(w.owner==s && w.type==EventType::EVENT_HIT && w.source_effect_id==1770){
        ec.remove_watcher(id); break;
    }
    ec.register_watcher(EventType::EVENT_HIT,s,c->roundCount,0,false,[s](C* b,const BattleEvent& e){
        int t=1-s;
        if(e.actor!=t || !attacking(b,t))return;
        const auto& sk=b->getPet(t).skills[b->roundChoice[t][1]];
        if(sk.pp==sk.maxPP)b->grant_immunity(s,ImmunityType::PINK_DAMAGE,coverage_all(),
            0,0,0,false,EffectScope::ON_STAGE,1,1770);
        for(auto& [id,w]:b->event_center_.watchers())
            if(w.owner==s && w.type==EventType::EVENT_HIT && w.source_effect_id==1770){
                b->event_center_.remove_watcher(id); break;
            }
    },WatcherScope::ON_STAGE,c->watcher_valid_id[s],1770,BattleCallbackCopy::Audited);
    return ok;
}

// 多尔西斯。收到使用事件先减伤，红伤在出招者行动后才可读。
// 对手已行动，扣减点过后保留一或两次行动机会。
int length(C* c,int s){
    return 1+(stage(c,s,converted)>0?2:row(c,s).at(0));
}
R boneAfter(C* c,const EffectArgs& a){
    int s=a.int_args[0];
    if(c->on_stage[s]!=a.int_args[1] || c->getPet(s).hp<=0)return ok;
    int n=c->ws.round_taken_attack_damage[s];
    if(n>300)apply(c,s,1-s,19,length(c,s));
    if(n<300)g_core->heal_amount(c,s,resolve_pet_max_hp(c->getPet(s))/4);
    return ok;
}
R boneEnter(C* c,A a){
    int s=a.owner,t=a.opp;
    watchUse(c,s,bone,[s,t](C* b,const BattleEvent& e){
        if(e.actor!=t)return;
        if(e.used_attribute){
            if(!apply(b,s,t,19,length(b,s))){
                g_core->break_round_effects(b,t);
                apply(b,s,t,10,random_anomaly_duration());
            }
            return;
        }
        b->ws.damage_reduce_add[s][0]+=25;
        auto when=b->is_second_mover(t)?State::BATTLE_SECOND_AFTER_ACTION:State::BATTLE_FIRST_AFTER_ACTION;
        Effect fx(bone,0,t,0,EffectArgs(std::vector<int>{s,b->on_stage[s]}),boneAfter);
        auto node=std::make_unique<ContinuousEffect>(fx,when,t,1,b->roundCount);
        node->source_id_=bone;node->once_=true;
        b->register_soulmark_effect(when,t,std::move(node));
    });
    return ok;
}
R boneEnd(C* c,A a){
    int s=a.owner;
    if(!g_core->has_active_anomaly(c,s,19))return ok;
    int left=g_core->get_abnormal_status_end_round(c,s,19)-c->roundCount;
    if(left<=0)return ok;
    // DES 310 转化，不是重新施加，免疫与反弹不拦截。
    g_core->set_abnormal_status_end_round(c,s,19,c->roundCount);
    g_core->set_abnormal_status_end_round(c,s,35,c->roundCount+2*left);
    if(g_core->has_active_anomaly(c,s,35)){
        c->getPet(s).on_stage_storage[converted]=1;
        BattleEvent ev{EventType::EVENT_ANOMALY_CONVERTED,s,s,19};
        ev.converted_to=35;c->event_center_.emit(ev);
    }
    return ok;
}

// 关银屏。增伤随本次出战，满层后的焚烬概率随本场战斗。
R tigerEnter(C* c,A a){
    int s=a.owner;
    watchUse(c,s,tiger,[s](C* b,const BattleEvent& e){
        if(e.actor!=s || e.used_attribute)return;
        const auto& r=row(b,s);
        auto& p=b->getPet(s);
        auto& v=p.on_stage_storage[tigerAmp];
        int prior=any_int_or(v);
        v=std::min(r.at(3),prior?prior+r.at(2):r.at(1));
        b->ws.damage_add_pct[s]+=any_int_or(v);
        if(any_int_or(v)==r.at(3)){
            auto& chance=p.soulmark_storage[fireChance];
            chance=std::min(100,any_int_or(chance,50)+10);
        }
        if(stage(b,s,burnTurn)==b->roundCount)apply(b,s,1-s,2,random_anomaly_duration(),r.at(0));
    });
    return ok;
}
R tigerStart(C* c,A a){
    if(stage(c,a.owner,burnTurn)==c->roundCount)c->ws.preemptive_level[a.owner]+=row(c,a.owner).at(4);
    return ok;
}
R tigerEnd(C* c,A a){
    int s=a.owner,t=a.opp;
    int pct=any_int_or(c->getPet(s).soulmark_storage[fireChance],50);
    if(c->ws.round_taken_attack_damage[t]>0 || !apply(c,s,t,22,random_anomaly_duration(),pct))
        c->getPet(s).on_stage_storage[burnTurn]=c->roundCount+1;
    return ok;
}
}
#define NODE187(state,fn) SOUL_NODE(State::state,&pets_a::on_stage<fn>,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(2114,{NODE187(OPERATION_ENTER_EXIT_STAGE,snowEnter),NODE187(BATTLE_ROUND_START,snowStart),
    NODE187(BATTLE_FIRST_BEFORE_SKILL_HIT,snowHit),NODE187(BATTLE_SECOND_BEFORE_SKILL_HIT,snowHit),
    NODE187(BATTLE_FIRST_AFTER_ACTION,snowAfter),NODE187(BATTLE_SECOND_AFTER_ACTION,snowAfter),
    NODE187(BATTLE_ROUND_END,snowEnd)})
SOUL_PROGRAM(1912,{NODE187(OPERATION_ENTER_EXIT_STAGE,kingEnter),NODE187(BATTLE_ROUND_START,kingStart),
    NODE187(BATTLE_FIRST_AFTER_ACTION,kingAfter),NODE187(BATTLE_SECOND_AFTER_ACTION,kingAfter),
    NODE187(BATTLE_ROUND_END,kingEnd)})
SOUL_PROGRAM(2585,{NODE187(OPERATION_ENTER_EXIT_STAGE,boneEnter),NODE187(BATTLE_ROUND_END,boneEnd)})
SOUL_PROGRAM(2262,{NODE187(OPERATION_ENTER_EXIT_STAGE,tigerEnter),NODE187(BATTLE_ROUND_START,tigerStart),
    NODE187(BATTLE_ROUND_END,tigerEnd)})
#undef NODE187
