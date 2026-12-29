

#include "add12_common.h"
#include <primitives/battle_primitives.h>
namespace {
using namespace add12;
using C=BattleContext;
using A=const SoulNodeArgs&;
using R=EffectResult;
constexpr R ok=R::kOk;
constexpr auto audit=BattleCallbackCopy::Audited;
constexpr int bite=1820001,scales=1820002,pierce=1820003,spent=1820004,
    converted=1820005,reflected=1820006,rawDamage=1820007,tempHp=1820008,cleanup=1820009;
constexpr int blue=1,gold=2,black=4;
int held(const C* c,int s){
    const auto& m=c->seerRobot[s].elfPets[c->on_stage[s]].soulmark_storage;
    auto i=m.find(scales);
    return i==m.end()?0:any_int_or(i->second);
}
void used(C* c,int s,int color){
    auto& v=c->getPet(s).on_stage_storage[spent];
    v=any_int_or(v)|color;
}
R enter(C* c,A a){
    int s=a.owner,slot=c->on_stage[s];
    // 玄鳞加的临时上限不随切换保留。记录在原槽，切换后再回收。
    if(c->getPet(s).soulmark_storage.emplace(cleanup,1).second)
        c->event_center_.register_watcher(EventType::EVENT_ENTER_STAGE,s,c->roundCount,0,false,
            [s,slot](C* b,const BattleEvent& e){
                if(e.actor!=s||b->on_stage[s]==slot)return;
                auto& st=b->seerRobot[s].elfPets[slot].soulmark_storage;
                if(st.count(tempHp)){
                    g_core->reduce_max_hp_flat(b,s,slot,any_int_or(st.at(tempHp)),1);
                    st.erase(tempHp);
                }
            },WatcherScope::TEAM,0,2462,audit);
    c->grant_immunity(s,ImmunityType::STAT_DROP,coverage_all(),0,0,0,true,EffectScope::ON_STAGE,0,
        2462,ImmunityTier::Ancient,[s](const C* b,int){return bool(held(b,s)&blue);},
        [s](C* b,int){used(b,s,blue);return true;});
    c->register_damage_effect(DamagePhase::BLOCK,s,DamageEffectCategory::BLOCK,
        [](C* b,int side){
            auto& d=b->resolvedDamage;
            if(d.defenderId!=side||!d.isRed||d.isDirect||d.final<=0)return;
            int cap=resolve_pet_max_hp(b->getPet(side));
            int color=d.final>cap?gold:d.final<cap?black:0;
            if(held(b,side)&color){
                used(b,side,color);d.final=0;
            }else if(any_int_or(b->getPet(side).on_stage_storage[converted])){
                int n=d.final;d.final=0;
                g_core->heal_amount(b,side,n);
            }
        },EffectScope::ON_STAGE,audit);
    c->event_center_.register_watcher(EventType::EVENT_TAKE_DAMAGE,s,c->roundCount,0,false,
        [s](C* b,const BattleEvent& e){
            if(e.target!=s||e.actor!=1-s||e.damage_kind!=int(DamageKind::NORMAL)||e.amount<=0)return;
            auto& m=b->getPet(s).on_stage_storage;
            if(!any_int_or(m[converted]))m[reflected]=any_int_or(m[reflected])+e.amount;
        },WatcherScope::ON_STAGE,c->watcher_valid_id[s],1162,audit);
    // 以减伤前后的差值为基数，无视减免不穿锁伤、挡伤。只消费下一次攻击。
    c->register_damage_effect(DamagePhase::REDUCE_FLAT,s,DamageEffectCategory::AMP,
        [](C* b,int side){
            if(b->resolvedDamage.attackerId==side)
                b->getPet(side).on_stage_storage[rawDamage]=b->resolvedDamage.final;
        },EffectScope::ON_STAGE,audit);
    c->register_damage_effect(DamagePhase::REDUCE_END,s,DamageEffectCategory::AMP,
        [](C* b,int side){
            auto& d=b->resolvedDamage;
            // 属性技能也会经过此管线，但 2462 原文限定「下1次攻击」。
            if(d.attackerId!=side||!d.isRed||d.isDirect||!attack(b,side))return;
            auto& st=b->getPet(side).on_stage_storage;
            int n=any_int_or(st[pierce]);
            if(n>0){
                d.final+=std::max(0,any_int_or(st[rawDamage])-d.final)*n/100;
                st.erase(pierce);
            }
        },EffectScope::ON_STAGE,audit);
    return ok;
}
R start(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    auto& m=p.on_stage_storage;
    const auto& r=row(c,s);
    m[reflected]=0;
    m[converted]=int(roll_soul_percent(*c,1162,0,s,s,r.at(2)));
    if(attack(c,s)){
        if(p.hp>c->getPet(1-s).hp){
            c->ws.preemptive_level[s]+=r.at(0);
            c->ws.damage_add_pct[s]+=r.at(1);
        }
        if(any_int_or(m[bite])>0)c->ws.preemptive_level[s]+=1;
    }
    return ok;
}
R before(C* c,A a){
    int s=a.owner;
    if(!attack(c,s))return ok;
    auto& n=c->getPet(s).on_stage_storage[bite];
    if(any_int_or(n)>0){
        n=any_int_or(n)-1;
        g_core->drain_hp_amount(c,s,1-s,choose_soul_range(*c,1162,1,s,1-s,150,300));
    }
    return ok;
}
R end(C* c,A a){
    int s=a.owner,n=any_int_or(c->getPet(s).on_stage_storage[reflected]);
    if(n>0&&c->getPet(s).hp>0&&c->getPet(1-s).hp>0)
        g_core->deal_pink_damage(c,1-s,n,DamageKind::FIXED,s);
    return ok;
}
R unbeaten(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    int flags=any_int_or(p.on_stage_storage[spent]);
    p.on_stage_storage.erase(spent);
    if(!flags||p.hp<=0)return ok;
    p.soulmark_storage[scales]=held(c,s)&~flags;
    if(flags&blue){
        c->getPet(1-s).shield_bank_.clear();
        c->getPet(1-s).hood_bank_.clear();
    }
    int n=resolve_pet_max_hp(p)/5;
    if(flags&gold)g_core->heal_amount(c,s,n);
    if((flags&black)&&g_core->raise_max_hp_flat(c,s,c->on_stage[s],n)>0){
        auto& v=p.soulmark_storage[tempHp];v=any_int_or(v)+n;
    }
    return ok;
}
}
SOUL_PROGRAM(1162,{ADD12_NODE(OPERATION_ENTER_EXIT_STAGE,enter),ADD12_NODE(BATTLE_ROUND_START,start),
    ADD12_USE(before),ADD12_NODE(BATTLE_ROUND_END,end),ADD12_NODE(BATTLE_DEFEAT_STATUS,unbeaten)})
