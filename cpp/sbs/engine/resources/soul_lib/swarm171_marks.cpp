

#include "common.h"
#include <primitives/battle_primitives.h>
#include <effects/burn_perception.h>
namespace {
using C=BattleContext;
using Node=const SoulNodeArgs&;
constexpr auto ok=EffectResult::kOk;
constexpr int flame=1710001, wired=1710003, bind=1710004, kills=1710005,
              quick=1710006, full=1710007, foeHook=1710008, afterHook=1710010;
const auto& args(C* c,int s){return c->getPet(s).soulMark.args.owned_int_args;}
template<class F> void watch(C* c,int s,EventType type,F fn){
    c->event_center_.register_watcher(type,s,c->roundCount,0,false,fn,WatcherScope::ON_STAGE,
        c->watcher_valid_id[s],c->getPet(s).soulMark.id,BattleCallbackCopy::Audited);
}
// 对手行动时点只走行动方的桶，注册一轮，另核宿主槽和登场版本。
// 临时节点与行动方本身的魂印分开，镜像对战也不会互相覆盖。
void once(C* c,int s,int mover,State st,int key,EffectFn fn){
    Effect fx(key+s,0,mover,0,EffectArgs(std::vector<int>{s,c->on_stage[s],c->watcher_valid_id[s],mover}),fn);
    auto node=std::make_unique<ContinuousEffect>(fx,st,mover,1,c->roundCount);
    node->source_id_=c->getPet(s).soulMark.id;
    node->once_=true;
    c->register_soulmark_effect(st,mover,std::move(node));
}
bool live(C* c,const EffectArgs& a){
    int s=a.int_args[0];
    return c->on_stage[s]==a.int_args[1]&&c->watcher_valid_id[s]==a.int_args[2]&&c->getPet(s).hp>0;
}
void status(C* c,int s,int target,AbnormalStatusId id,int turns=random_anomaly_duration()){
    g_core->apply_anomaly_checked(c,target,int(id),turns,s,100,ChanceSource::SoulMark);
}
constexpr int burn=int(AbnormalStatusId::Burn);
int turns(C* c,int s){return std::max(0,g_core->get_abnormal_status_end_round(c,s,burn)-c->roundCount);}
EffectResult fireEnter(C* c,Node a){
    int s=a.owner;
    // 火种写在击败者视角，文中「对方获得」即赫斯提亚队伍。
    watch(c,s,EventType::EVENT_DEATH,[s](C* b,const BattleEvent& e){
        if(e.actor!=1-s||e.target!=s||e.slot!=b->on_stage[s])return;
        g_core->break_round_effects(b,1-s);
        status(b,s,1-s,AbnormalStatusId::Incinerate);
        int n=turns(b,s);
        if(n){
            g_core->cure_anomalies(b,s,&burn,1);
            auto& count=b->plugin_storage[flame+s];
            count=std::min(7,any_int_or(count)+n);
        }
    });
    // effect_des 259 随队伍，提供者死亡或换下后仍要响应。
    auto& mem=c->getPet(s).soulmark_storage;
    if(!mem.count(wired)){
        mem[wired]=1;
        c->event_center_.register_watcher(EventType::EVENT_SKILL_USED,s,c->roundCount,0,false,
            [s](C* b,const BattleEvent& e){
                if(e.actor!=1-s||e.used_attribute||b->getPet(s).id==4627)return;
                int n=any_int_or(b->plugin_storage[flame+s]);
                if(n<=0)return;
                b->plugin_storage[flame+s]=n-1;
                b->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,1,0,true,EffectScope::ON_STAGE,0,2227);
                status(b,s,1-s,AbnormalStatusId::Burn);
            },WatcherScope::TEAM,0,2227,BattleCallbackCopy::Audited);
    }
    return ok;
}
EffectResult fireBefore(C* c,const EffectArgs& a){
    if(!live(c,a))return ok;
    int s=a.int_args[0],t=1-s,i=c->executing_skill_slot(t);
    if(i<0||i>=5||c->getPet(t).skills[i].type==SkillType::Attribute)return ok;
    if(is_burn_effective(c,s)){
        c->ws.hit_rate_mod_attack[t]*=0.30f;
        if(int n=turns(c,s))g_core->set_anomaly_rounds(c,s,burn,std::min(7,n+2));
    }else{
        status(c,s,s,AbnormalStatusId::Burn,3);
        status(c,s,t,AbnormalStatusId::Burn,3);
    }
    return ok;
}
EffectResult fireStart(C* c,Node a){
    int s=a.owner;
    if(int n=turns(c,s))for(int i:{1,4})g_core->stat_change(c,s,i,n);
    c->getPet(s).on_stage_storage[bind]=int(!is_burn_effective(c,1-s));
    for(State st:{State::BATTLE_FIRST_BEFORE_SKILL_HIT,State::BATTLE_SECOND_BEFORE_SKILL_HIT})
        once(c,s,1-s,st,foeHook,fireBefore);
    return ok;
}
EffectResult fireAfter(C* c,Node a){
    int s=a.owner,t=1-s;
    if(any_int_or(c->getPet(s).on_stage_storage[bind])&&c->getPet(t).hp>0){
        status(c,s,t,AbnormalStatusId::Bind);
        for(int i:{3,4})g_core->stat_drop(c,t,i,1,s);
    }
    return ok;
}

// 1241 按轮初体力分支。受攻在对方使用攻击技时，先于命中、闪避及扣血。
// 对方实际出招才走此节点，一招内的多段共用一次，属性技能不触发。
EffectResult devilBefore(C* c,const EffectArgs& a){
    if(!live(c,a))return ok;
    int s=a.int_args[0],t=1-s,i=c->executing_skill_slot(t);
    if(i<0||i>=5||c->getPet(t).skills[i].type==SkillType::Attribute)return ok;
    auto& p=c->getPet(s);
    if(any_int_or(p.on_stage_storage[full]))p.on_stage_storage[quick]=c->roundCount+1;
    else g_core->heal_amount(c,s,resolve_pet_max_hp(p)/args(c,s).at(1));
    return ok;
}
EffectResult devilEnter(C* c,Node a){
    int s=a.owner;
    // 登记在行动方，两种先后手都响应。对方换宠不撤，本方离场由 live 作废。
    // 重登场以同一来源和节点覆盖旧登记，镜像双方各用自己的行动方桶。
    for(State st:{State::BATTLE_FIRST_BEFORE_SKILL_HIT,State::BATTLE_SECOND_BEFORE_SKILL_HIT}){
        Effect fx(1710013+s,0,1-s,-1,
                  EffectArgs(std::vector<int>{s,c->on_stage[s],c->watcher_valid_id[s]}),devilBefore);
        auto node=std::make_unique<ContinuousEffect>(fx,st,1-s,-1,c->roundCount);
        node->source_id_=1241;
        node->scope_=EffectScope::TEAM;
        c->register_soulmark_effect(st,1-s,std::move(node));
    }
    watch(c,s,EventType::EVENT_OPPONENT_DEFEATED,[s](C* b,const BattleEvent& e){
        if(e.actor!=s||e.target!=1-s)return;
        auto& n=b->getPet(s).soulmark_storage[kills];
        n=any_int_or(n)+1;
    });
    watch(c,s,EventType::EVENT_ATTACK_RESOLVED,[s](C* b,const BattleEvent& e){
        auto& p=b->getPet(s);
        if(p.hp<=0)return;
        const auto& v=args(b,s);
        if(e.actor==s&&b->getPet(1-s).hp>0){
            int pct=v.at(4)+any_int_or(p.soulmark_storage[kills])*v.at(7);
            if(roll_soul_percent(*b,1241,0,s,1-s,pct))g_core->force_hp_to_zero(b,1-s,s);
        }
    });
    return ok;
}
EffectResult devilStart(C* c,Node a){
    int s=a.owner;
    auto& p=c->getPet(s);
    const auto& v=args(c,s);
    int k=any_int_or(p.soulmark_storage[kills]);
    p.on_stage_storage[full]=int(p.hp==resolve_pet_max_hp(p));
    if(any_int_or(p.on_stage_storage[quick],-1)==c->roundCount)c->ws.preemptive_level[s]+=v.at(0);
    c->ws.damage_add_pct[s]+=v.at(2)+v.at(5)*k;
    c->ws.damage_reduce_add[s][0]+=v.at(3)+v.at(6)*k;
    return ok;
}

// 1265 先手伤害在命中前看双方血量，回血只取特殊攻击的实际红伤。
EffectResult dragonEntry(C* c,Node a){
    int s=a.owner;
    watch(c,s,EventType::EVENT_TAKE_DAMAGE,[s](C* b,const BattleEvent& e){
        if(e.actor==s&&e.target==1-s&&e.damage_kind==int(DamageKind::NORMAL)
           &&b->ws.skill_type_view[s]==int(SkillType::Special)&&e.amount>0)
            g_core->heal_amount(b,s,e.amount*args(b,s).at(0)/100);
    });
    return ok;
}
EffectResult dragonFoe(C* c,const EffectArgs& a){
    if(!live(c,a))return ok;
    int s=a.int_args[0],t=1-s;
    if(c->cannot_act_round[t])return ok;
    for(int i=0;i<=kOfficialAbnormalStatusMaxId;++i)
        if(is_control_abnormal_status(AbnormalStatusId(i))&&g_core->has_active_anomaly(c,t,i)
           &&(i!=int(AbnormalStatusId::Fanaticism)||c->opponent_is_faith_target(t)))return ok;
    const auto& v=args(c,s);
    if(c->getPet(s).hp<c->getPet(t).hp)for(int i=0;i<6;++i)g_core->stat_change(c,s,i,v.at(3));
    if(!c->is_second_mover(t)){
        g_core->deal_pink_damage(c,t,resolve_pet_max_hp(c->getPet(t))/v.at(2),DamageKind::PERCENT_VALUE,s);
        if(c->getPet(t).hp<=0){
            g_core->break_round_effects(c,t);
            c->cannot_act_round[t]=true;
        }
    }
    return ok;
}
EffectResult dragonOrder(C* c,Node a){
    int s=a.owner,i=c->executing_skill_slot(s);
    if(i>=0&&i<5&&c->getPet(s).skills[i].type==SkillType::Special)c->ws.must_hit_grant[s]=true;
    if(!c->is_boss_challenge)
        for(State st:{State::BATTLE_FIRST_ACTION_START,State::BATTLE_SECOND_ACTION_START})
            once(c,s,1-s,st,foeHook,dragonFoe);
    return ok;
}
EffectResult dragonFirst(C* c,Node a){
    int s=a.owner;
    c->ws.damage_add_pct[s]+=args(c,s).at(1)*(c->getPet(s).hp<c->getPet(1-s).hp?2:1);
    return ok;
}

// 2279 自己和对手都只在实际使用技能后结算，未命中及属性技走零攻伤分支。
EffectResult starAfter(C* c,const EffectArgs& a){
    if(!live(c,a))return ok;
    int s=a.int_args[0],t=1-s,m=a.int_args[3];
    if(c->ws.raw_attack_damage[m]>0||c->getPet(t).hp<=0)return ok;
    if(m==s)g_core->deal_pink_damage(c,t,resolve_pet_max_hp(c->getPet(t))/args(c,s).at(1),DamageKind::PERCENT_VALUE,s);
    else{
        std::vector<int> slots;
        for(int i=0;i<5;++i)if(c->getPet(t).skills[i].id>0&&c->getPet(t).skills[i].pp>0)slots.push_back(i);
        if(!slots.empty())g_core->pp_zero_slot(c,t,slots[choose_soul_range(*c,2279,0,s,t,0,int(slots.size())-1)],s);
    }
    return ok;
}
EffectResult starEntry(C* c,Node a){
    int s=a.owner;
    watch(c,s,EventType::EVENT_SKILL_USED,[s](C* b,const BattleEvent& e){
        if(e.actor<0||e.actor>1)return;
        State st=b->is_second_mover(e.actor)?State::BATTLE_SECOND_AFTER_ACTION:State::BATTLE_FIRST_AFTER_ACTION;
        once(b,s,e.actor,st,afterHook,starAfter);
    });
    return ok;
}
EffectResult starStart(C* c,Node a){
    int s=a.owner;
    if(c->getPet(s).hp%2)c->ws.damage_add_pct[s]+=args(c,s).at(0);
    else c->rule_center_.grant_hit_invalid(s,c->on_stage[s],2279,int(HitInvalidMode::kEffectsOnly),
        0,false,EffectScope::ON_STAGE,c->round_effect_valid_id[s],1,c->roundCount);
    return ok;
}
}
#define NODE171(st,fn) SOUL_NODE(State::st,&fn,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(2227,{NODE171(OPERATION_ENTER_EXIT_STAGE,fireEnter),NODE171(BATTLE_ROUND_START,fireStart),
    NODE171(BATTLE_FIRST_AFTER_ACTION,fireAfter),NODE171(BATTLE_SECOND_AFTER_ACTION,fireAfter)})
SOUL_PROGRAM(1241,{NODE171(OPERATION_ENTER_EXIT_STAGE,devilEnter),NODE171(BATTLE_ROUND_START,devilStart)})
SOUL_PROGRAM(1265,{NODE171(OPERATION_ENTER_EXIT_STAGE,dragonEntry),NODE171(BATTLE_FIRST_BEFORE_SKILL_HIT,dragonFirst),
    SOUL_NODE(State::BATTLE_FIRST_MOVE_RIGHT,&dragonOrder,false,false,SoulScope::STAGE,false)})
SOUL_PROGRAM(2279,{NODE171(OPERATION_ENTER_EXIT_STAGE,starEntry),NODE171(BATTLE_ROUND_START,starStart)})
#undef NODE171
