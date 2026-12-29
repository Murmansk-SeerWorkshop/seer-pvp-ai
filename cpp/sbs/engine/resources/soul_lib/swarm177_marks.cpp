// effect_icon 1258 / 1720 / 1819 / 1886。只把规则状态放在各自宿主上。
#include "pets_a_stage.h"
#include "../moves_lib/add09_carrier.h"
#include <effects/spirit_lifecycle.h>
namespace {
using C = BattleContext;
using A = const SoulNodeArgs&;
using R = EffectResult;
constexpr auto ok = R::kOk;
constexpr int charge=1770001, quick=1770002, charging=1770003;
constexpr int robotLow=1770010, robotHigh=1770011, previous=1770020;
constexpr int relay=1770030, healCount=1770031, boost=1770032, pending=1770033, installed=1770035;
// 阵亡补位在旧轮尾部执行，下一轮才首次参战。首发和主动换入均从当轮算。
// 只用于登场即授予的持续效果；后续轮初、受控转化与出招奖励各自起算。
int entryDuration(const C* c,int rounds){
    return rounds + int(c->currentState==State::CHOOSE_AFTER_DEATH);
}
bool chosen(C* c,int s){
    int i=c->roundChoice[s][1];
    return c->roundChoice[s][0]==1 && i>=0 && i<5 && c->getPet(s).skills[i].type!=SkillType::Attribute;
}
bool used(C* c,int s){
    return c->skill_use_seq[s]>c->ws.skill_use_seq_round_start[s] &&
        c->ws.skill_type_view[s]!=int(SkillType::Attribute);
}
template<class Fn> void listen(C* c,int s,int mark,EventType type,Fn fn){
    c->event_center_.register_watcher(type,s,c->roundCount,0,false,fn,WatcherScope::ON_STAGE,
        c->watcher_valid_id[s],mark,BattleCallbackCopy::Audited);
}
bool apply(C* c,int s,int id,int rounds=0){
    return anomaly_triggered(g_core->apply_anomaly_checked(c,1-s,id,rounds,s,100,ChanceSource::SoulMark));
}
// 御象灵尊。场下轮末才加层，换上当轮不加。
R startCharge(C* c,A a){
    auto& p=c->seerRobot[a.owner].elfPets[a.host_slot];
    // 「每过一回合」：轮初已阵亡、轮末被复活的宿主没有完整的场下回合。
    if(p.hp>0 && a.host_slot!=c->on_stage[a.owner])p.soulmark_storage[charging]=c->roundCount;
    return ok;
}
R reserve(C* c,A a){
    auto& p=c->seerRobot[a.owner].elfPets[a.host_slot];
    auto& v=p.soulmark_storage;
    if(p.hp<=0){v.erase(charge);return ok;}
    if(a.host_slot!=c->on_stage[a.owner] && any_int_or(v[charging],-1)==c->roundCount){
        v.erase(charging);
        v[charge]=std::min(p.soulMark.args.owned_int_args.at(0),any_int_or(v[charge])+1);
    }
    return ok;
}
R elephantEntry(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    if(any_int_or(p.soulmark_storage[charge])>=p.soulMark.args.owned_int_args.at(4))
        c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,entryDuration(c,1),1595,true,
            EffectScope::TEAM,0,1595,ImmunityTier::Modern,
            [s,slot=a.host_slot](const C* b,int){return b->on_stage[s]==slot;});
    listen(c,s,1595,EventType::EVENT_DEATH,[s,slot=a.host_slot](C* b,const BattleEvent& e){
        if(e.target==s && e.slot==slot)b->seerRobot[s].elfPets[slot].soulmark_storage.erase(charge);
    });
    return ok;
}
R ignoreDefense(C* c,const EffectArgs& a){
    c->ws.boost_pierced[1-a.int_args[0]]=true;
    return ok;
}
R elephantReady(C* c,A a){
    int s=a.owner; auto& p=c->getPet(s);
    auto& row=p.soulMark.args.owned_int_args;
    if(any_int_or(p.on_stage_storage[quick],-1)==c->roundCount)c->ws.preemptive_level[s]+=row.at(6);
    if(!chosen(c,s))return ok;
    c->ws.damage_add_pct[s]+=any_int_or(p.soulmark_storage[charge])*row.at(1);
    // 选择时挂可断的本回合效果，在攻击者出手时才忽略正防御等级。
    for(auto st:{State::BATTLE_FIRST_BEFORE_SKILL_HIT,State::BATTLE_SECOND_BEFORE_SKILL_HIT}){
        Effect e(1595,0,s,1,EffectArgs(std::vector<int>{s}),ignoreDefense);
        auto ce=std::make_unique<ContinuousEffect>(e,st,s,1,c->roundCount);
        ce->source_id_=1595;
        c->register_skill_effect(st,s,std::move(ce));
    }
    return ok;
}
R elephantAfter(C* c,A a){
    int s=a.owner;
    if(!used(c,s))return ok;
    auto& p=c->getPet(s);auto& row=p.soulMark.args.owned_int_args;
    int red=c->ws.round_taken_attack_damage[1-s];
    if(red>0 && red<row.at(5))p.on_stage_storage[quick]=c->roundCount+1;
    int n=any_int_or(p.soulmark_storage[charge]);
    if(n>0){
        p.soulmark_storage[charge]=n-row.at(2);
        if(c->getPet(1-s).hp>0)g_core->deal_pink_damage(c,1-s,resolve_pet_max_hp(p)/row.at(3),DamageKind::PERCENT_VALUE,s);
    }
    return ok;
}
// 拉托奥。官库行参只有 1 0，阈值、倍率与时长均取 tips。
R robotEntry(C* c,A a){
    int s=a.owner,cap=resolve_pet_max_hp(c->getPet(s));
    if(c->getPet(s).hp<cap)g_core->heal_amount(c,s,cap/3);
    else c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,entryDuration(c,2),2112,true,EffectScope::ON_STAGE,0,2112);
    return ok;
}
R robotReady(C* c,A a){
    int s=a.owner;
    if(!chosen(c,s))return ok;
    auto& mem=c->getPet(s).on_stage_storage;
    if(any_int_or(mem[robotHigh],-1)==c->roundCount)++c->ws.preemptive_level[s];
    if(any_int_or(mem[robotLow],-1)==c->roundCount)c->ws.damage_add_pct[s]+=100;
    return ok;
}
R robotAfter(C* c,A a){
    int s=a.owner;
    if(!used(c,s))return ok;
    auto& mem=c->getPet(s).on_stage_storage;
    if(c->getPet(1-s).hp>0){
        if(any_int_or(mem[robotLow],-1)==c->roundCount)apply(c,s,int(AbnormalStatusId::Crippled));
        if(any_int_or(mem[robotHigh],-1)==c->roundCount)g_core->drain_hp_amount(c,s,1-s,250);
    }
    mem[c->ws.round_taken_attack_damage[1-s]<250?robotLow:robotHigh]=c->roundCount+1;
    return ok;
}
// 路希菲尔德（神谕）。转移是接收原等级，消弱则按实际清掉的方数计次。
R inherit(C* c,A a){
    auto& mem=c->getPet(a.owner).on_stage_storage;
    auto it=mem.find(previous);
    if(it==mem.end())return ok;
    if(auto* saved=std::any_cast<std::array<int,6>>(&it->second))
        for(int i=0;i<6;i++)if((*saved)[i])g_core->stat_change(c,a.owner,i,(*saved)[i]);
    mem.erase(it);
    return ok;
}
R oracleStart(C* c,A a){
    int s=a.owner,t=1-s;
    const auto& row=c->getPet(s).soulMark.args.owned_int_args;
    int idx[]={0,1,2,3,4,5};
    for(int i=0;i<row.at(0);i++){
        std::swap(idx[i],idx[choose_soul_range(*c,2209,i,s,t,i,5)]);
        g_core->stat_drop(c,t,idx[i],row.at(1),s);
    }
    int down=0;
    for(int side:{s,t})for(int v:c->ability_levels[side])down+=v<0;
    if(down>=row.at(2)){
        g_core->break_round_effects(c,t);
        if(apply(c,s,int(AbnormalStatusId::Fear)))return ok;
    }
    apply(c,s,int(AbnormalStatusId::Silence));
    int count=0;
    for(int side:{s,t})count+=g_core->clear_stat_drops(c,side)>0;
    if(count)c->grant_immunity(s,ImmunityType::DAMAGE,coverage_all(),0,0,2209,false,
        EffectScope::ON_STAGE,count*row.at(4),2209);
    return ok;
}
// 贝利亚。控制转化经原异常判定，避免让被免疫、抵抗的控制也产生诅咒。
int curses(C* c,int s){
    int n=0;
    for(int i=23;i<=26;++i)n+=g_core->has_active_anomaly(c,s,i);
    return n;
}
R darkEntry(C* c,A a){
    int s=a.owner;
    const auto& row=c->getPet(s).soulMark.args.owned_int_args;
    const int end=c->roundCount+entryDuration(c,row.at(0));
    for(int i=24;i<=26;i++)g_core->set_abnormal_status_end_round(c,s,i,end);
    for(int i=0;i<=kOfficialAbnormalStatusMaxId;i++)
        if(is_control_abnormal_status(AbnormalStatusId(i))&&i!=23)c->anomaly_conversion[s][i]=23;
    listen(c,s,2270,EventType::EVENT_ANOMALY_APPLIED,[s,d=row.at(1)](C* b,const BattleEvent& e){
        if(e.target!=s || !is_control_abnormal_status(AbnormalStatusId(e.amount)))return;
        if(e.amount==23){g_core->set_anomaly_rounds(b,s,23,d);return;}
        // 2270 写的是「每次进入」；古早睡眠等绕过施加阶段转化，落地时再处理。
        if(!g_core->has_active_anomaly(b,s,e.amount))return;
        g_core->set_abnormal_status_end_round(b,s,e.amount,0);
        g_core->set_abnormal_status_end_round(b,s,23,b->roundCount+d);
    });
    listen(c,s,2270,EventType::EVENT_SKILL_USED,[s](C* b,const BattleEvent&){
        if(any_int_or(b->getPet(s).on_stage_storage[relay],-1)!=b->roundCount)return;
        for(int id=23;id<=26;id++){
            int left=g_core->get_abnormal_status_end_round(b,s,id)-b->roundCount;
            if(left>0)apply(b,s,id,left);
        }
    });
    listen(c,s,2270,EventType::EVENT_DEATH,[s](C* b,const BattleEvent& e){
        if(e.actor!=s||e.target!=1-s||e.slot!=b->on_stage[1-s])return;
        int n=curses(b,1-s);
        if(!n)return;
        g_core->raise_max_hp_flat(b,s,b->on_stage[s],50*n);
        b->plugin_storage[pending+s]=true;
    });
    // 以队伍为作用域，保留到对方下一只实际登场，主动下场不会复制监听。
    if(c->getPet(s).soulmark_storage.emplace(installed,true).second)
        c->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,c->roundCount,0,false,
            [s](C* b,const BattleEvent& e){
                if(e.actor==1-s && b->plugin_storage.erase(pending+s))apply(b,s,23);
            },WatcherScope::TEAM,c->watcher_valid_id[s],2270,BattleCallbackCopy::Audited);
    return ok;
}
R darkStart(C* c,A a){
    int s=a.owner;
    auto& mem=c->getPet(s).on_stage_storage;
    auto& row=c->getPet(s).soulMark.args.owned_int_args;
    if(curses(c,s))mem[relay]=c->roundCount;
    else c->ws.damage_reduce_add[s][0]+=row.at(2);
    mem[healCount]=curses(c,1-s);
    if(any_int_or(mem[boost],-1)==c->roundCount)c->ws.damage_add_pct[s]+=row.at(4);
    return ok;
}
R darkEnd(C* c,A a){
    auto& p=c->getPet(a.owner);
    int n=any_int_or(p.on_stage_storage[healCount]);
    if(n>0 && p.hp>0){
        g_core->heal_amount(c,a.owner,n*p.soulMark.args.owned_int_args.at(3));
        if(p.hp==resolve_pet_max_hp(p))p.on_stage_storage[boost]=c->roundCount+1;
    }
    return ok;
}
#define ST177(st,fn) SOUL_NODE(State::st,&pets_a::on_stage<fn>,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(1595,{
    SOUL_NODE(State::BATTLE_ROUND_START,&startCharge,false,false,SoulScope::ROSTER,true),
    SOUL_NODE(State::BATTLE_ROUND_REDUCTION_NEW_ROUND_END,&reserve,false,false,SoulScope::ROSTER,true),
    ST177(OPERATION_ENTER_EXIT_STAGE,elephantEntry), ST177(BATTLE_FIRST_MOVE_RIGHT,elephantReady),
    ST177(BATTLE_FIRST_AFTER_ACTION,elephantAfter),ST177(BATTLE_SECOND_AFTER_ACTION,elephantAfter)})
SOUL_PROGRAM(2112,{ST177(OPERATION_ENTER_EXIT_STAGE,robotEntry),ST177(BATTLE_FIRST_MOVE_RIGHT,robotReady),
    ST177(BATTLE_FIRST_AFTER_ACTION,robotAfter),ST177(BATTLE_SECOND_AFTER_ACTION,robotAfter)})
SOUL_PROGRAM(2209,{ST177(OPERATION_ENTER_EXIT_STAGE,inherit),ST177(BATTLE_ROUND_START,oracleStart)})
SOUL_PROGRAM(2270,{ST177(OPERATION_ENTER_EXIT_STAGE,darkEntry),ST177(BATTLE_ROUND_START,darkStart),
    ST177(BATTLE_OLD_ROUND_END_2,darkEnd)})
#undef ST177
}
