// 按 moves.side_effect 分派。携带、选择期和命中后的效果分开，不改公共路由表。
#include "common.h"
#include <primitives/battle_primitives.h>
namespace {
using C=BattleContext;
using R=EffectResult;
using A=const EffectArgs&;
constexpr auto ok=R::kOk;
constexpr int barrier=1780010,festival=1780009,armed=1780012;
constexpr int victim=1780100,redo=1780104,forged=1780106,swords=4694000;
int value(C* c,int k){
    auto it=c->plugin_storage.find(k);
    return it==c->plugin_storage.end()?0:any_int_or(it->second);
}
bool has(const Skills& sk,int id){
    for(auto& x:sk.rawEffectRecords)if(x.effect_id==id)return true;
    return false;
}
// 509 缚神结界只处理对方触发的非唯一最高项抗性，作用域为对方全队。
void bind(C* c,int s,int index,int id){
    for(auto& p:c->seerRobot[s].elfPets){
        if(!has(p.skills[index],id))continue;
        p.soulmark_storage[barrier]=1;
        if(p.elementalAttributes[0]==19)std::swap(p.elementalAttributes[0],p.elementalAttributes[1]);
        if(p.elementalAttributes[1]==19)p.elementalAttributes[1]=0;
    }
    if(value(c,armed+s))return;
    c->plugin_storage[armed+s]=1;
    c->event_center_.register_watcher(EventType::EVENT_ANOMALY_RESISTED,s,c->roundCount,0,false,
        [s](C* b,const BattleEvent& e){
            if(e.target!=1-s||!g_core->has_active_anomaly(b,1-s,21))return;
            auto& r=b->getPet(1-s).resistance;
            int highest=0,best=-1;
            auto at=[&](int i){return i<3?r.getControlSlot(i):r.getUncontrolSlot(i-3);};
            for(int i=0;i<6;++i){
                int n=at(i).second;
                if(n>highest){highest=n;best=i;}
                else if(n==highest)best=-1;
            }
            if(best>=0&&at(best).first==e.amount)return;
            int immunity=21;
            g_core->cure_anomalies(b,1-s,&immunity,1);
            g_core->apply_anomaly_raw(b,1-s,int(AbnormalStatusId::Curse),2,s);
            for(int i=0;i<6;++i){
                auto [code,n]=at(i);
                if(i==best||n<=0)continue;
                if(i<3)r.setControlSlot(i,code,std::max(0,n-10));
                else r.setUncontrolSlot(i-3,code,std::max(0,n-10));
            }
        },WatcherScope::TEAM,0,id,BattleCallbackCopy::Audited);
}
// 2261 只处理无止星途。2307 三名携带者统一按各自官库行参判定。
bool selected(C* c,int s,int move){
    int i=c->executing_skill_slot(s);
    return i>=0&&i<5&&c->getPet(s).skills[i].id==move;
}
R lowDamage(C* c,A a){
    int s=a.int_args[0],t=1-s;
    auto& d=c->resolvedDamage;
    if(d.attackerId==s&&d.isRed&&d.final<a.int_args[1]&&c->getPet(t).hp>0)
        g_core->deal_pink_damage(c,t,a.int_args[2],DamageKind::FIXED,s);
    return ok;
}
R weak(C* c,A a){
    int s=a.int_args[0],t=1-s;
    double factor=c->ws.restraint_view[s];
    if(factor<0)factor=g_core->restraint_multiplier(c->ws.skill_element_view[s],c->ws.view_elementalAttributes[t]);
    int amount=a.int_args[3];
    if(factor>0&&factor<1&&!c->ws.no_weakness[s])amount=int(amount/factor);
    auto st=c->is_second_mover(s)?State::BATTLE_SECOND_AFTER_ACTION:State::BATTLE_FIRST_AFTER_ACTION;
    Effect fx(2307,0,s,0,EffectArgs(std::vector<int>{s,a.int_args[2],amount}),lowDamage);
    auto node=std::make_unique<ContinuousEffect>(fx,st,s,1,c->roundCount);
    node->once_=true;node->source_id_=2307;
    c->register_skill_effect(st,s,std::move(node));
    return ok;
}
R decree(C* c,A a){
    int s=a.int_args[0],i=value(c,victim+s)-1;
    if(i<0||value(c,forged+s))return ok;
    auto& p=c->seerRobot[1-s].elfPets[i];
    if(p.hp*2>p.numericalBase[NumericalPropertyIndex::HP])
        c->plugin_storage[swords+s]=std::min(3,value(c,swords+s)+1);
    return ok;
}
R retry(C* c,A a){
    int s=a.int_args[0],i=value(c,victim+s)-1;
    if(i<0||c->seerRobot[1-s].elfPets[i].hp*a.int_args[2]<
            c->seerRobot[1-s].elfPets[i].numericalBase[NumericalPropertyIndex::HP])
        c->plugin_storage[redo+s]=1;
    return ok;
}
R choose(C* c,A a){
    int s=a.int_args[0],i=c->roundChoice[s][1];
    if(c->roundChoice[s][0]!=1||i<0||i>=5)return ok;
    auto& p=c->getPet(s);
    if(has(p.skills[i],2258)&&g_core->has_active_anomaly(c,s,35))
        c->ws.preemptive_level[s]+=p.skills[i].priority;
    if(has(p.skills[i],2259)&&p.hood_bank_.total()>0)c->ws.preemptive_level[s]+=2;
    return ok;
}
void track(C* c,int s,int,int){
    if(value(c,1780014+s))return;
    c->plugin_storage[1780014+s]=1;
    auto st=State::BATTLE_FIRST_MOVE_RIGHT;
    Effect fx(2258,0,s,-1,EffectArgs(std::vector<int>{s}),choose);
    auto node=std::make_unique<ContinuousEffect>(fx,st,s,-1,c->roundCount);
    node->scope_=EffectScope::TEAM;node->source_id_=2258;
    c->register_skill_effect(st,s,std::move(node));
}
R overload(C* c,A a){
    int s=a.int_args[0];
    if(!g_core->has_active_anomaly(c,s,35))return ok;
    int n=a.int_args[2]+std::max(0,g_core->get_abnormal_status_end_round(c,s,35)-c->roundCount-1);
    c->getPet(s).on_stage_storage[festival]=c->round_effect_start_round(s,n,EffectWindowKind::InRounds)+n-1;
    return ok;
}
R lost(C* c,A a){
    if(!selected(c,a.int_args[0],37762))return ok;
    int s=a.int_args[0],n=0;
    for(auto& sk:c->getPet(1-s).skills)if(sk.id>0&&sk.pp>=0)n+=std::max(0,sk.maxPP-sk.pp);
    if(n>0)g_core->deal_pink_damage(c,1-s,n*a.int_args[2],DamageKind::FIXED,s);
    return ok;
}
}
CARRY_EFFECT(2463,bind)
SKILL_EFFECT(2307,weak)
SKILL_EFFECT(1763,decree)
SKILL_EFFECT(1764,retry)
CARRY_EFFECT(2258,track)
CARRY_EFFECT(2259,track)
SKILL_EFFECT(2256,overload)
SKILL_EFFECT(2261,lost)
