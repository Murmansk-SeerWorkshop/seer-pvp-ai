// effect_icon 750、1113、1912、1846。只保留场内判定，不发布隐藏计数。
#include "pets_a_stage.h"
#include "../moves_lib/add09_carrier.h"
#include "../swarm66A.h"
namespace {
using C=BattleContext;
using A=const SoulNodeArgs&;
using R=EffectResult;
constexpr auto ok=R::kOk;
constexpr int missed=1890002, priorityRound=1890003, relay=1890004,
              lowRound=1890005, transfer=1890100, minDamage=1890007, freeRound=1890008;
const auto& row(C* c,int s){return c->getPet(s).soulMark.args.owned_int_args;}
template<class Fn> void listen(C* c,int s,EventType type,Fn fn){
    c->event_center_.register_watcher(type,s,c->roundCount,0,false,fn,WatcherScope::ON_STAGE,
        c->watcher_valid_id[s],c->getPet(s).soulMark.id,BattleCallbackCopy::Audited);
}
// 天父·奥丁。随机异常按实际落地判定，结算补偿后再比较血量。
R odinStart(C* c,A a){
    int s=a.owner;
    auto& mem=c->getPet(s).on_stage_storage;
    const auto& v=row(c,s);
    if(any_int_or(mem[priorityRound],-1)==c->roundCount)c->ws.preemptive_level[s]+=v.at(2);
    auto result=g_core->attach_random_anomalies(c,1-s,anomaly_pool_all(),1,v.at(0),s,ChanceSource::SoulMark);
    mem[missed]=result.landed==0 ? c->roundCount : -1;
    return ok;
}
R odinFinish(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    const auto& v=row(c,s);
    if(p.hp<=0)return ok;
    if(any_int_or(p.on_stage_storage[missed],-1)==c->roundCount){
        g_core->heal_amount(c,s,resolve_pet_max_hp(p)/v.at(1));
        p.on_stage_storage[priorityRound]=c->roundCount+1;
    }
    if(p.hp>c->getPet(1-s).hp)
        for(int i=0;i<kOfficialAbnormalStatusSlotCount;++i)
            if(g_core->has_active_anomaly(c,1-s,i))g_core->set_anomaly_rounds(c,1-s,i,v.at(3));
    return ok;
}
R odinEnter(C* c,A a){
    int s=a.owner;
    listen(c,s,EventType::EVENT_ATTACK_RESOLVED,[s](C* b,const BattleEvent& e){
        if(e.actor!=s || b->getPet(s).hp<=0 || b->getPet(1-s).hp<=0)return;
        int n=0;
        for(int i=0;i<kOfficialAbnormalStatusSlotCount;++i)n+=g_core->has_active_anomaly(b,1-s,i);
        if(n)g_core->drain_hp_amount(b,s,1-s,n*row(b,s).at(4));
    });
    return ok;
}
// 战争猎魔。《时点一览》回束后，害怕被免疫也判未触发。
R hunterEnd(C* c,A a){
    const int s=a.owner,t=1-s;
    auto& p=c->getPet(s);
    if(p.hp<=0)return ok;
    if(c->getPet(t).hp<=0){
        p.on_stage_storage[relay]=1;
        return ok;
    }
    const auto& v=row(c,s);
    std::array<int,6> stats{0,1,2,3,4,5};
    for(int i=0;i<v.at(0) && i<6;++i){
        int j=choose_soul_range(*c,1427,1+i,s,s,i,5);
        std::swap(stats[i],stats[j]);
        g_core->stat_change(c,s,stats[i],v.at(1));
    }
    auto inflict=[&](AbnormalStatusId id){
        return g_core->apply_anomaly_checked(c,t,int(id),random_anomaly_duration(),s,v.at(2),ChanceSource::SoulMark);
    };
    if(!anomaly_triggered(inflict(AbnormalStatusId::Fear)))inflict(AbnormalStatusId::Crippled);
    return ok;
}
R hunterEnter(C* c,A a){
    int s=a.owner;
    listen(c,s,EventType::EVENT_ENTER_STAGE,[s](C* b,const BattleEvent& e){
        if(e.actor!=1-s || !b->getPet(s).on_stage_storage.erase(relay))return;
        const auto& v=row(b,s);
        g_core->drain_hp(b,s,1-s,v.at(3));
        for(int i=0;i<6;++i)g_core->stat_change(b,s,i,v.at(4));
    });
    return ok;
}
// 原始预言·吉尼亚斯。开轮定门，使用时判定。交换沿用织焰的比例与取整。
R genStart(C* c,A a){
    auto& p=c->getPet(a.owner);
    p.on_stage_storage[lowRound]=1LL*p.hp*row(c,a.owner).at(0)<resolve_pet_max_hp(p)?c->roundCount:-1;
    return ok;
}
R genEnter(C* c,A a){
    const int s=a.owner,t=1-s;
    listen(c,s,EventType::EVENT_SKILL_USED,[=](C* b,const BattleEvent& e){
        if(e.actor!=s)return;
        auto& p=b->getPet(s);
        auto& q=b->getPet(t);
        if(any_int_or(p.on_stage_storage[lowRound],-1)!=b->roundCount || p.hp<=0 || q.hp<=0)return;
        auto result=g_core->apply_anomaly_checked(b,t,int(AbnormalStatusId::Paralysis),
            random_anomaly_duration(),s,row(b,s).at(1),ChanceSource::SoulMark);
        if(anomaly_triggered(result) || stars66::frostArmor(b,t))return;
        const long long x=resolve_pet_max_hp(p),y=resolve_pet_max_hp(q);
        const int hp=p.hp;
        p.hp=int(std::min(x,q.hp*x/y));
        q.hp=int(std::min(y,hp*y/x));
        for(int side:{s,t})if(b->getPet(side).hp==0)
            g_core->defeat_pet(b,side,b->on_stage[side],1-side,DefeatCause::EFFECT);
    });
    // 末次击败只传下一只。转移保留剩余时长，不当成重新施加。
    // 各状态各占一个整型槽，便于引擎逐局复制。
    listen(c,s,EventType::EVENT_OPPONENT_DEFEATED,[=](C* b,const BattleEvent& e){
        if(e.actor!=s || e.target!=t || e.slot!=b->on_stage[t] ||
           !g_core->has_active_anomaly(b,t,int(AbnormalStatusId::Paralysis)))return;
        auto& mem=b->getPet(s).on_stage_storage;
        for(int i=0;i<kOfficialAbnormalStatusSlotCount;++i)
            if(auto end=b->abnormal_status_end_round[t][i];end>b->roundCount)
                mem[transfer+i]=end-b->roundCount;
    });
    listen(c,s,EventType::EVENT_ENTER_STAGE,[=](C* b,const BattleEvent& e){
        if(e.actor!=t)return;
        auto& mem=b->getPet(s).on_stage_storage;
        for(int i=0;i<kOfficialAbnormalStatusSlotCount;++i){
            auto it=mem.find(transfer+i);
            if(it==mem.end())continue;
            // 阵亡补位在旧轮收尾，下一轮开始才消耗第一轮。
            const int first=b->roundCount+int(e.switch_cause==int(SwitchCause::DEATH));
            g_core->set_abnormal_status_end_round(b,t,i,first+any_int_or(it->second));
            mem.erase(it);
        }
    });
    return ok;
}
// 时钟试炼官·极。零 PP 只放开选择，不赋强制执行。保底战斗级，走原有红伤管线。
R clockStart(C* c,A a){
    int s=a.owner,t=1-s;
    const auto& v=row(c,s);
    auto& p=c->getPet(s);
    const int other=c->getPet(t).hp;
    if(p.hp==other)return ok;
    uint64_t mask=0;
    if(p.hp>other){
        for(int i=0;i<kOfficialAbnormalStatusSlotCount;++i)
            if(abnormal_status_kind(i)==AbnormalStatusKind::Debuff)mask|=uint64_t(1)<<i;
        c->ws.preemptive_level[t]-=v.at(0);
    }else{
        for(auto& slot:c->ws.damage_reduce_add[s])if(slot==0){slot=v.at(1);break;}
    }
    c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),mask,1,2244,true,
                      EffectScope::ON_STAGE,0,2244);
    return ok;
}
R clockEnter(C* c,A a){
    const int s=a.owner;
    listen(c,s,EventType::EVENT_TAKE_DAMAGE,[s](C* b,const BattleEvent& e){
        if(e.actor==s && e.target==1-s && e.damage_kind==int(DamageKind::NORMAL) && e.amount>row(b,s).at(2))
            b->getPet(s).on_stage_storage[freeRound]=b->roundCount+1;
    });
    listen(c,s,EventType::EVENT_SKILL_USED,[s](C* b,const BattleEvent& e){
        if(e.actor!=s || e.used_attribute)return;
        auto& floor=b->ws.damage_floor[s];
        floor=std::max(floor,any_int_or(b->getPet(s).soulmark_storage[minDamage]));
    });
    return ok;
}
R clockAfter(C* c,A a){
    int s=a.owner,slot=c->roundChoice[s][1];
    if(c->roundChoice[s][0]!=1 || slot<0 || slot>=5 ||
       c->skill_use_seq[s]==c->ws.skill_use_seq_round_start[s])return ok;
    auto& p=c->getPet(s);
    const auto& v=row(c,s);
    if(p.skills[slot].pp==v.at(3)){
        auto& floor=p.soulmark_storage[minDamage];
        int previous=any_int_or(floor);
        floor=std::min(v.at(6),previous?previous+v.at(5):v.at(4));
    }
    return ok;
}
R clockNext(C* c,A a){
    int s=a.owner;
    c->ignore_pp[s]=any_int_or(c->getPet(s).on_stage_storage[freeRound],-1)==c->roundCount+1;
    return ok;
}
}
#define NODE189(st,fn) SOUL_NODE(State::st,&pets_a::on_stage<fn>,false,false,SoulScope::STAGE,true)
SOUL_PROGRAM(1034,{NODE189(OPERATION_ENTER_EXIT_STAGE,odinEnter),NODE189(BATTLE_ROUND_START,odinStart),
                   NODE189(BATTLE_ROUND_END,odinFinish)})
SOUL_PROGRAM(1427,{NODE189(OPERATION_ENTER_EXIT_STAGE,hunterEnter),NODE189(BATTLE_OLD_ROUND_END_2,hunterEnd)})
SOUL_PROGRAM(2314,{NODE189(OPERATION_ENTER_EXIT_STAGE,genEnter),NODE189(BATTLE_ROUND_START,genStart)})
SOUL_PROGRAM(2244,{NODE189(OPERATION_ENTER_EXIT_STAGE,clockEnter),NODE189(BATTLE_ROUND_START,clockStart),
                   NODE189(BATTLE_FIRST_ACTION_END,clockAfter),NODE189(BATTLE_SECOND_ACTION_END,clockAfter),
                   NODE189(BATTLE_ROUND_COMPLETION,clockNext)})
#undef NODE189
