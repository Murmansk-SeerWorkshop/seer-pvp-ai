// effect_icon 1733、1860、1842、1598。仅站场生效，私有记录不注册给对方。
#include "common.h"
#include "../add11_shared.h"
#include "../add08_common.h"

namespace {
using add11::local;
using add11::layer;
using add11::attack;
using add11::used;
constexpr auto ok=EffectResult::kOk;
using C=BattleContext;
using Node=const SoulNodeArgs&;
constexpr int fear=1790001,ice=1790002,kills=1790003;
constexpr int countKey=1790010,entry=1790011,firstRecord=1790012; // 12～15 为先进先出队列
constexpr int convertedSlot=1790016,freeRound=1790020;
constexpr int parity=1790030,lastAttack=1790031,protectedRound=1790032,blocked=1790033;
template<class F> void watch(C* c,int s,int mark,EventType type,F fn){
    c->event_center_.register_watcher(type,s,c->roundCount,0,false,fn,WatcherScope::ON_STAGE,
        c->watcher_valid_id[s],mark,BattleCallbackCopy::Audited);
}

// 《时点一览》伤害前通用时点，防守方先判。两只涡锋同场也只处理各自的一半。
EffectResult whirl(C* c,const EffectArgs& a){
    int s=a.int_args[0],m=a.int_args[1];
    auto& p=c->getPet(s);
    if(c->watcher_valid_id[s]!=a.int_args[2]||p.hp<=0||p.soulMark.id!=2129)return ok;
    const auto& row=p.soulMark.args.owned_int_args;
    bool active=m==s;
    auto& doubled=local(p,active?fear:ice);
    auto r=g_core->apply_anomaly_checked(c,1-s,active?6:15,random_anomaly_duration(),s,
        std::min(100,row.at(active?0:2)*(1+doubled)),ChanceSource::SoulMark);
    doubled=!add11::landed(r);
    if(doubled){
        if(active)c->ws.damage_add_pct[s]+=row.at(1);
        else g_core->drain_hp(c,s,1-s,row.at(3));
    }
    return ok;
}
EffectResult shark(C* c,Node a){
    int s=a.owner;
    if(c->currentState==State::BATTLE_FIRST_MOVE_RIGHT){
        if(c->roundChoice[s][0]==1)c->ws.preemptive_level[s]+=layer(c->getPet(s),kills);
        return ok;
    }
    watch(c,s,2129,EventType::EVENT_HIT,[s](C* b,const BattleEvent& e){
        int m=e.actor;
        if(m<0||m>1||b->ws.skill_type_view[m]==int(SkillType::Attribute))return;
        auto st=b->is_second_mover(m)?State::BATTLE_SECOND_ATTACK_DAMAGE:State::BATTLE_FIRST_ATTACK_DAMAGE;
        Effect fx(212910+int(m==s),0,m,0,EffectArgs(std::vector<int>{s,m,b->watcher_valid_id[s]}),whirl);
        auto ce=std::make_unique<ContinuousEffect>(fx,st,m,1,b->roundCount);
        ce->source_id_=2129;
        ce->once_=true;
        b->register_soulmark_effect(st,m,std::move(ce));
    });
    watch(c,s,2129,EventType::EVENT_OPPONENT_DEFEATED,[s](C* b,const BattleEvent& e){
        if(e.actor==s&&e.target==1-s&&e.slot==b->on_stage[1-s]&&add08::abnormal(b,1-s))
            layer(b->getPet(s),kills)+=b->getPet(s).soulMark.args.owned_int_args.at(4);
    });
    return ok;
}

// 1860 旧行参没有更新上限、回血比例。按 tips 的四条和每条 15%。
constexpr int capacity=4;
int records(ElfPet& p){return local(p,countKey);}
EffectResult cubEnter(C* c,Node a){
    int s=a.owner;
    auto& p=c->getPet(s);
    local(p,entry)=c->roundCount+int(c->currentState==State::CHOOSE_AFTER_DEATH);
    for(int id:anomaly_pool_all())if(id!=30)c->anomaly_conversion[s][id]=30;
    // 每次沉默落地先排队。若是转化，紧随其后的转换事件才带有原异常号。
    watch(c,s,2255,EventType::EVENT_ANOMALY_APPLIED,[s](C* b,const BattleEvent& e){
        if(e.target!=s||e.amount!=30)return;
        auto& p=b->getPet(s);
        if(b->roundCount-local(p,entry)>=p.soulMark.args.owned_int_args.at(0))return;
        int& n=local(p,countKey);
        local(p,convertedSlot)=n;
        if(n<capacity)local(p,firstRecord+n++)=30;
        int duration=p.soulMark.args.owned_int_args.at(1);
        if(b->anomaly_duration_cap[s]>0)duration=std::min(duration,b->anomaly_duration_cap[s]);
        g_core->set_anomaly_rounds(b,s,30,duration);
    });
    watch(c,s,2255,EventType::EVENT_ANOMALY_CONVERTED,[s](C* b,const BattleEvent& e){
        if(e.target!=s||e.converted_to!=30)return;
        auto& p=b->getPet(s);
        if(b->roundCount-local(p,entry)>=p.soulMark.args.owned_int_args.at(0))return;
        int index=local(p,convertedSlot);
        if(index<capacity)local(p,firstRecord+index)=e.amount;
    });
    return ok;
}
EffectResult cub(C* c,Node a){
    int s=a.owner;
    auto& p=c->getPet(s);
    int& n=local(p,countKey);
    const auto& row=p.soulMark.args.owned_int_args;
    int age=c->roundCount-local(p,entry);
    switch(c->currentState){
    case State::BATTLE_FIRST_ATTACK_DAMAGE:
    case State::BATTLE_SECOND_ATTACK_DAMAGE:
        if(attack(c,s))c->ws.damage_add_pct[s]+=n*row.at(4);
        break;
    case State::BATTLE_FIRST_AFTER_ACTION:
    case State::BATTLE_SECOND_AFTER_ACTION:
        if(n>0&&age>=row.at(0)&&used(c,s)&&attack(c,s)&&p.hp>0){
            --n;
            for(int i=0;i<n;++i)local(p,firstRecord+i)=local(p,firstRecord+i+1);
            p.on_stage_storage.erase(firstRecord+n);
            g_core->drain_hp(c,s,1-s,row.at(2));
        }
        break;
    case State::BATTLE_OLD_ROUND_END_2:
        if(n>0&&p.hp>0)g_core->heal_amount(c,s,resolve_pet_max_hp(p)*15*n/100);
        if(age+1==row.at(0))
            std::erase_if(c->anomaly_conversion[s],[](const auto& kv){return kv.second==30;});
        break;

    default:break;
    }
    return ok;
}
void cubLeave(C* c,int s){
    auto& p=c->getPet(s);
    int n=records(p);
    if(!n)return;
    std::array<int,capacity> queue{};
    for(int i=0;i<n;++i)queue[i]=local(p,firstRecord+i);
    local(p,countKey)=0;
    c->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,c->roundCount,1,false,
        [s,n,queue,slot=c->on_stage[s],epoch=c->watcher_valid_id[s]](C* b,const BattleEvent& e){
            if(e.actor!=s||b->prev_on_stage_slot[s]!=slot||epoch!=b->watcher_valid_id[s])return;
            for(int i=0;i<n;++i)g_core->apply_anomaly(b,s,queue[i],random_anomaly_duration(),s);
        },WatcherScope::TEAM,0,2255,BattleCallbackCopy::Audited);
}

int conditions(C* c,int s){
    int n=0;
    for(int i=0;i<=kOfficialAbnormalStatusMaxId;++i)
        if(g_core->has_active_anomaly(c,s,i))++n;
    return n;
}
int mitigation(C* c,int s){
    return std::min(100,conditions(c,s)*c->getPet(s).soulMark.args.owned_int_args.at(2));
}
EffectResult leafEnter(C* c,Node a){
    int s=a.owner;
    const auto& row=c->getPet(s).soulMark.args.owned_int_args;
    int turns=row.at(0);
    for(int side:{0,1})for(int slot=0;slot<6;++slot){
        const auto& p=c->seerRobot[side].elfPets[slot];
        if(p.id>0&&p.hp<=0&&!c->is_vanished(side,slot))turns+=row.at(1);
    }
    for(int id:{4,16})g_core->apply_anomaly(c,s,id,turns,s);
    for(int side:{s,1-s}){
        int gain=0;
        for(int i=0;i<5;++i)gain+=g_core->pp_restore_slot(c,side,c->on_stage[side],i);
        if(gain>0)g_core->heal_amount(c,side,gain*50);
    }
    c->register_damage_effect(DamagePhase::REDUCE_PCT,s,DamageEffectCategory::MITIGATE,
        [](C* b,int side){
            auto& d=b->resolvedDamage;
            if(d.defenderId==side&&d.isRed)d.reduce_general(mitigation(b,side));
        },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    c->register_pink_damage_effect(PinkDamagePhase::REDUCE_EXTRA,s,[](C* b,int side){
        auto& d=b->resolvedPink;
        if(d.target==side)
            d.final=d.final*(100-mitigation(b,side))/100;
    },EffectScope::ON_STAGE,BattleCallbackCopy::Audited);
    return ok;
}
EffectResult leafEnd(C* c,Node a){
    int s=a.owner;
    auto& p=c->getPet(s);
    if(p.hp<=0)return ok;
    int weak=0;
    for(int id=0;id<=kOfficialAbnormalStatusMaxId;++id)
        if(abnormal_status_kind(id)==AbnormalStatusKind::Debuff&&g_core->has_active_anomaly(c,s,id))++weak;
    if(weak)for(int id=0;id<=kOfficialAbnormalStatusMaxId;++id){
        if(!is_control_abnormal_status(AbnormalStatusId(id))||!g_core->has_active_anomaly(c,s,id))continue;
        int left=g_core->get_abnormal_status_end_round(c,s,id)-c->roundCount;
        if(left>1)g_core->set_anomaly_rounds(c,s,id,std::max(1,left-weak));
    }
    if(conditions(c,s)>=p.soulMark.args.owned_int_args.at(6)){
        g_core->break_round_effects(c,1-s);
        g_core->dispel_active_anomalies(c,s);
        local(p,freeRound)=c->roundCount+1;
        c->ignore_pp[s]=true;
    }
    return ok;
}
EffectResult leafStart(C* c,Node a){
    int s=a.owner;
    if(any_int_or(c->getPet(s).on_stage_storage[freeRound],-1)==c->roundCount&&attack(c,s))
        c->grant_penetration(s,1,true,true,0,1,RuleCategory::PENETRATE_ATTACK,EffectScope::ON_STAGE,2240);
    return ok;
}
EffectResult leafExpiry(C* c,Node a){
    int s=a.owner;
    auto& store=c->getPet(s).on_stage_storage;
    if(any_int_or(store[freeRound],-1)==c->roundCount){
        c->ignore_pp[s]=false;
        store.erase(freeRound);
    }
    return ok;
}

// 切换时激活入口的 currentState 是选宠时点，直接用独立登场节点。
EffectResult danceEnter(C* c,Node a){
    int s=a.owner;
    local(c->getPet(s),lastAttack)=-2;
    watch(c,s,1959,EventType::EVENT_SKILL_USED,[s](C* b,const BattleEvent& e){
        if(e.actor==s&&!e.used_attribute)local(b->getPet(s),lastAttack)=b->roundCount;
    });
    return ok;
}
EffectResult dance(C* c,Node a){
    int s=a.owner;
    auto& p=c->getPet(s);
    const auto& row=p.soulMark.args.owned_int_args;
    switch(c->currentState){
    case State::BATTLE_ROUND_START:
        local(p,blocked)=0;
        if(local(p,lastAttack)!=c->roundCount-1){
            local(p,protectedRound)=c->roundCount;
            // 仅当异常结算走到这份魂免时记账，排除龙舞·罠先行挡下的情形。
            c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),0,1,0,true,EffectScope::ON_STAGE,
                0,1959,ImmunityTier::Modern,nullptr,[s](C* b,int){
                    ++local(b->getPet(s),blocked);
                    return true;
                });
        }
        break;
    case State::BATTLE_FIRST_MOVE_RIGHT:
        if(attack(c,s)){
            int& odd=local(p,parity);
            odd^=1;
            c->ws.preemptive_level[s]+=odd?-row.at(0):row.at(2);
            if(odd)c->ws.damage_add_pct[s]+=row.at(1);
        }
        break;
    case State::BATTLE_FIRST_AFTER_ACTION:
    case State::BATTLE_SECOND_AFTER_ACTION:
        if(p.hp>0&&!local(p,parity)&&used(c,s)&&attack(c,s))g_core->drain_hp(c,s,1-s,row.at(3));
        break;
    case State::BATTLE_ROUND_END:
        if(p.hp>0&&local(p,protectedRound)==c->roundCount){
            int n=local(p,blocked);
            if(n)g_core->heal_amount(c,s,resolve_pet_max_hp(p)*n/row.at(6));
            else for(int i=0;i<5;++i)if(p.skills[i].id>0&&p.skills[i].type!=SkillType::Attribute)
                g_core->pp_restore_points(c,s,i,row.at(4));
        }
        break;
    default:break;
    }
    return ok;
}
}
#define STAGE179(st,fn) SOUL_NODE(State::st,&fn,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(2129,{STAGE179(OPERATION_ENTER_EXIT_STAGE,shark),STAGE179(BATTLE_FIRST_MOVE_RIGHT,shark)})
SOUL_PROGRAM(2255,{STAGE179(OPERATION_ENTER_EXIT_STAGE,cubEnter),
    STAGE179(BATTLE_FIRST_ATTACK_DAMAGE,cub),STAGE179(BATTLE_SECOND_ATTACK_DAMAGE,cub),
    STAGE179(BATTLE_FIRST_AFTER_ACTION,cub),STAGE179(BATTLE_SECOND_AFTER_ACTION,cub),
    STAGE179(BATTLE_OLD_ROUND_END_2,cub)})
SOUL_MARK_HOOKS(2255,nullptr,cubLeave)
SOUL_PROGRAM(2240,{STAGE179(OPERATION_ENTER_EXIT_STAGE,leafEnter),STAGE179(BATTLE_ROUND_END,leafEnd),
    STAGE179(BATTLE_FIRST_MOVE_RIGHT,leafStart),STAGE179(BATTLE_ROUND_REDUCTION_NEW_ROUND_END,leafExpiry)})
SOUL_PROGRAM(1959,{STAGE179(OPERATION_ENTER_EXIT_STAGE,danceEnter),STAGE179(BATTLE_ROUND_START,dance),
    STAGE179(BATTLE_FIRST_MOVE_RIGHT,dance),STAGE179(BATTLE_FIRST_AFTER_ACTION,dance),
    STAGE179(BATTLE_SECOND_AFTER_ACTION,dance),STAGE179(BATTLE_ROUND_END,dance)})
#undef STAGE179
