

#include "pets_a_stage.h"
#include "add12_common.h"
#include "../thunder151.h"
#include "../damage_amp.h"
namespace {
using namespace thunder151;
using C=BattleContext;
using A=const SoulNodeArgs&;
constexpr auto ok=EffectResult::kOk;
void electric(C* c,int s){
    for(int i=0;i<2;++i)c->ws.view_elementalAttributes[s][i]=c->elf_element_view[s][i]=i?0:5;
    c->elf_element_view_bound_slot[s]=c->on_stage[s];
}
void gain(C* c,int s){
    auto& p=c->getPet(s);
    add(p,bolt,1);
    if(count(p,bolt)==6)electric(c,s);
}
EffectResult delayed(C* c,const EffectArgs& a){
    const int* v=a.int_args;
    for(int i=0;i<v[2]&&c->getPet(1-v[0]).hp>0;++i)pink(c,v[0],v[1]);
    return ok;
}
void punish(C* c,const BattleEvent& e){
    int s=e.actor,t=1-s;
    if(s<0||s>1||!c->crit_happened[s])return;
    auto& from=c->getPet(s);
    auto& victim=c->getPet(t);
    int damage=c->ws.round_taken_attack_damage[t];
    if(damage<=0)return;
    if(read(from,LastBolt)&&read(from,Ready)){
        add(victim,fine,1);
        from.on_stage_storage[Loaded]=1;
    }
    if(!count(victim,fine))return;
    int times=1;
    if(read(from,Fifth)&&read(from,LastBolt)&&!read(from,Used)){
        from.on_stage_storage[Used]=1;
        times+=read(from,Sources);
    }
    // 606 的自然触发和 2639 每个来源的追加触发分开计数。
    // 层数只限制能扣掉多少层，不截断本次已经触发的伤害或延后次数。
    add(victim,fine,-std::min(times,count(victim,fine)));
    if(victim.hp<=0&&read(from,Fifth)){
        auto st=State::BATTLE_ROUND_END;
        Effect fx(2639,0,s,1,EffectArgs(std::vector<int>{s,damage/5,times}),delayed);
        auto ce=std::make_unique<ContinuousEffect>(fx,st,s,1,c->roundCount+1);
        ce->source_id_=2639;ce->scope_=EffectScope::TEAM;ce->once_=true;
        c->register_skill_effect(st,s,std::move(ce));
    }else if(victim.hp>0){
        for(int n=0;n<times&&victim.hp>0;++n)pink(c,s,damage/5);
    }
}
// 606 跟随持有者。它受致死伤害时只影响本轮余下恢复及百分伤。
EffectResult undo(C* c,const EffectArgs& a){
    int t=a.int_args[0];
    if(c->on_stage[t]==a.int_args[1])c->heal_mod_pct[t]+=40;
    return ok;
}
void lethal(C* c,const BattleEvent& e){
    int t=e.target;
    if(t<0||t>1||!count(c->getPet(t),fine))return;
    auto& p=c->getPet(t);
    if(read(p,Window)==c->roundCount+1)return;
    p.on_stage_storage[Window]=c->roundCount+1;
    c->heal_mod_pct[t]-=40;
    auto st=State::BATTLE_OLD_ROUND_END_2;
    Effect fx(2579,0,t,1,EffectArgs(std::vector<int>{t,c->on_stage[t]}),undo);
    auto ce=std::make_unique<ContinuousEffect>(fx,st,t,1,c->roundCount);
    ce->once_=true;ce->source_id_=2579;
    c->register_soulmark_effect(st,t,std::move(ce));
}
EffectResult arrive(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    gain(c,s);
    p.on_stage_storage[Charges]=1+count(p,bolt)/3;
    c->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,c->roundCount,0,false,
        [s](C* b,const BattleEvent& e){
            if(e.actor!=1-s||b->getPet(s).hp<=0)return;
            int old=b->prev_on_stage_slot[1-s];
            if(old>=0&&old<6)add(b->seerRobot[1-s].elfPets[old],fine,read(b->getPet(s),Charges));
        },WatcherScope::ON_STAGE,c->watcher_valid_id[s],soul,BattleCallbackCopy::Audited);
    // 两侧都有格劳瑞也只安装一次。换下后，对面已持有的罚仍然会响应。
    if(c->plugin_storage.emplace(2579151,1).second){
        auto listen=[&](EventType type,auto fn){
            c->event_center_.register_watcher(type,s,c->roundCount,0,false,fn,
                WatcherScope::TEAM,0,soul,BattleCallbackCopy::Audited);
        };
        listen(EventType::EVENT_ATTACK_RESOLVED,punish);
        listen(EventType::EVENT_HP_EXHAUSTED,lethal);
        listen(EventType::EVENT_LETHAL_DAMAGE_TAKEN,lethal);
        for(int t:{0,1})c->register_pink_damage_effect(PinkDamagePhase::AMP,t,[](C* b,int i){
            auto& d=b->resolvedPink;
            if(d.target==i&&d.tier==PinkDamageTier::PERCENT&&read(b->getPet(i),Window)==b->roundCount+1)
                d.final+=d.final*3/10;
        },EffectScope::TEAM,BattleCallbackCopy::Audited);
    }
    return ok;
}
EffectResult beginTurn(C* c,A a){
    auto& p=c->getPet(a.owner);
    int delta=2*p.hp-resolve_pet_max_hp(p);
    p.on_stage_storage[Half]=(delta>0)-(delta<0);
    if(count(p,bolt)==6||read(p,Spent))electric(c,a.owner);
    return ok;
}
EffectResult before(C* c,A a){
    int s=a.owner;
    if(!add12::acting(c,s)||!add12::attack(c,s))return ok;
    auto& p=c->getPet(s);
    auto& mem=p.on_stage_storage;
    const int extra=read(p,Extra);
    const bool fresh=count(p,bolt)==6||(!read(p,Spent)&&count(p,bolt)>0);
    // 转交的必暴只有取消前含雷才带雷。它只算一个来源，也不再消耗一次战斗系。
    const bool thunder=fresh||extra==fromBolt;
    int n=read(p,Charges);
    const auto& skill=p.skills[c->roundChoice[s][1]];
    // 607 包括技能本身的致命率、独立引爆和会心。不能按叠加后的概率反推个数。
    int sources=int(n>0)+int(fresh)+int(extra>0)+int(c->ws.must_crit[s])
        +int(skill.critical_strike_rate>100.f/16)+int(c->ws.crit_rate_add[s]>0)
        +int(bool(c->effective_common_trait(s,TraitKind::CritBoost)));
    mem[Loaded]=0;mem[LastBolt]=int(thunder);mem[Sources]=sources;mem[Fifth]=0;mem[Cancel]=0;
    if(n>0)mem[Charges]=n-1;
    if(fresh){mem[Spent]=1;electric(c,s);}
    if(fresh||n>0||extra>0)c->ws.must_crit[s]=true;
    mem[Extra]=0;
    int pct=(!c->is_second_mover(s)||sources>=3)?120:60;

    if(read(p,Half)>0)amp_extra(c,s,pct);
    mem[Rider]=read(p,Half)<0?pct:0;
    mem[Ready]=1;
    return ok;
}
EffectResult after(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    if(!add12::acting(c,s)||!read(p,Ready))return ok;
    p.on_stage_storage[Ready]=0;
    int t=1-s;
    if(read(p,LastBolt)&&!read(p,Loaded)){
        if(c->ws.round_taken_attack_damage[t]>0)add(c->getPet(t),fine,1);
        else gain(c,s);
    }
    if(read(p,Cancel)&&read(p,LastBolt))pink(c,s,resolve_pet_max_hp(c->getPet(t))*3/10);
    if(read(p,Rider)>0)pink(c,s,(resolve_pet_max_hp(p)-p.hp)*read(p,Rider)/100);
    return ok;
}
#define T151(st,fn) SOUL_NODE(State::st,&pets_a::on_stage<fn>,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(2579,{T151(OPERATION_ENTER_EXIT_STAGE,arrive),T151(BATTLE_ROUND_START,beginTurn),
    T151(BATTLE_FIRST_BEFORE_SKILL_HIT,before),T151(BATTLE_SECOND_BEFORE_SKILL_HIT,before),
    T151(BATTLE_FIRST_AFTER_ACTION,after),T151(BATTLE_SECOND_AFTER_ACTION,after)})
#undef T151
}
