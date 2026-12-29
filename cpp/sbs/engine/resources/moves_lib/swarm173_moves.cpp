// 官库 effect_info 2197、2424、2546、2357，词条 484、417、239。
#include "limited_skill.h"
#include <effects/duel_defeat.h>
namespace {
using C=BattleContext*;
constexpr auto ok=EffectResult::kOk;
// 和平对抗按方存储，1730010/11 亦由魂印 2443 结算。
constexpr int peace=1730010, snow=1730020, armed=1730030;
bool carries(const Skills& skill,int effect){
    return std::ranges::any_of(skill.rawEffectRecords,[effect](const auto& r){return r.effect_id==effect;});
}
void stack(ShieldBank& bank,int n){
    const int prior=bank.quantity_of(2424);
    if(prior>0)bank.refresh_source(2424,prior+n);
    else bank.add(0,n,2424,0);
}
EffectResult warm(C c,const EffectArgs& a){
    const int s=a.int_args[0];auto& p=c->getPet(s);
    if(p.hp<=0||!std::ranges::any_of(p.skills,[](const Skills& m){return carries(m,2424);}))return ok;
    int before=p.numericalBase[NumericalPropertyIndex::HP];
    int after=g_core->reduce_max_hp_pct(c,s,c->on_stage[s],1,1);
    if(after<=0||after>=before)return ok;
    const int n=before-after;
    c->plugin_storage[snow+s]=any_int_or(c->plugin_storage[snow+s])+n;
    stack(p.shield_bank_,n);stack(p.hood_bank_,n);
    return ok;
}
EffectResult certain(C c,const EffectArgs& a){
    int s=a.int_args[0],i=c->roundChoice[s][1];auto& p=c->getPet(s);
    if(c->roundChoice[s][0]==1&&i>=0&&i<int(p.skills.size())&&carries(p.skills[i],2197)&&!p.hood_bank_.empty())
        c->ws.must_hit_grant[s]=true;
    return ok;
}
void arm(C c,int s,int,int id){
    const bool heat=id==2424;
    if(!c->plugin_storage.emplace(armed+2*int(heat)+s,true).second)return;
    auto state=heat?State::BATTLE_ROUND_START:State::BATTLE_FIRST_MOVE_RIGHT;
    Effect fx(id,0,s,-1,EffectArgs(std::vector<int>{s}),heat?warm:certain);
    auto tick=std::make_unique<ContinuousEffect>(fx,state,s,-1,c->roundCount);
    tick->scope_=EffectScope::TEAM;tick->source_id_=id;
    c->register_skill_effect(state,s,std::move(tick));
    if(!heat)return;
    // 暖雪随队保留。免疫真正命中才消耗，不能在只读的预览查询时扣除。
    constexpr uint64_t mask=(1ULL<<2)|(1ULL<<5)|(1ULL<<15)|(1ULL<<22);
    c->grant_immunity(s,ImmunityType::ANOMALY,coverage_all(),mask,0,snow+s,false,
        EffectScope::TEAM,0,2424,ImmunityTier::Ancient,nullptr,
        [s](C b,int){
            auto& count=b->plugin_storage[snow+s];int n=any_int_or(count);
            if(n<=0)return false;
            count=std::max(0,n-50);return true;
        });
}

EffectResult relic(C ctx,const EffectArgs& a){
    EFFECT_ARG_GUARD(ctx&&a.int_count>=3&&a.int_args[2]>0,2546,a,"缺复活体力");
    const int s=a.int_args[0],slot=ctx->on_stage[s],hp=a.int_args[2];
    auto& p=ctx->getPet(s);
    if(p.hp<=0)return ok;
    // 参照 2344，消耗走死亡结算，切换后才消逝。被消逝的旧队友不占复活名额。
    limited_skill::watch(ctx,s,2546,EventType::EVENT_ENTER_STAGE,WatcherScope::TEAM,0,
        [s,slot,hp](C b,const BattleEvent& e){
            if(e.actor!=s||b->on_stage[s]==slot)return false;
            g_core->vanish_spirit(b,s,slot,s);
            for(int i=0;i<6;i++){
                const auto& q=b->seerRobot[s].elfPets[i];
                if(i==b->on_stage[s]||q.id<=0||q.hp>0||b->is_vanished(s,i))continue;
                if(g_core->revive_pet(b,s,i,hp)>0)break;
            }
            return true;
        });
    p.hp=0;g_core->defeat_pet(ctx,s,slot,1-s,DefeatCause::HP_CONSUME);
    return ok;
}

bool robot(int id){
    // 铁甲小宝 B 机器人及超级形态。裁判与巨人不计。
    return id==4825||id==4826||id==4827||id==4829||id==4830||id==4831||id==4833;
}
EffectResult referee(C c,const EffectArgs& a){
    const int s=a.int_args[0];
    limited_skill::watch(c,s,2357,EventType::EVENT_OPPONENT_DEFEATED,WatcherScope::ON_STAGE,1,
        [s](C b,const BattleEvent& e){
            if(e.actor!=s||e.target!=1-s||e.slot!=b->on_stage[1-s])return false;
            if(duel_defeat::lost_duel(b,s,b->on_stage[s]))return true;
            g_core->heal_amount(b,s,b->getPet(s).numericalBase[NumericalPropertyIndex::HP]);
            auto& counter=b->plugin_storage[peace+s];
            int n=any_int_or(counter);
            if(n>0){
                for(int i=0;i<6;i++)
                    if(!b->is_vanished(s,i)&&robot(b->seerRobot[s].elfPets[i].id))++n;
                counter=n+1;
            }
            return true;
        });
    return ok;
}
}
CARRY_EFFECT(2197,arm)
CARRY_EFFECT(2424,arm)
SKILL_EFFECT(2546,relic)
SKILL_EFFECT(2357,referee)
