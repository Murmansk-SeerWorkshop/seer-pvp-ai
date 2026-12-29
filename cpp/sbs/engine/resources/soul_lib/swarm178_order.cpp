// 至序圣华 1897。effect_des 377–383：印记跟宠，处决只有一个目标，剑跟队。
// 4694 段只读写 K416 已有的同一印记、同一圣剑，不另外建副本。
#include "common.h"
namespace {
using C=BattleContext;
using A=const SoulNodeArgs&;
using R=EffectResult;
constexpr auto ok=R::kOk;
constexpr int swords=4694000, marks=4694010;
constexpr int victim=1780100, until=1780102, redo=1780104, forged=1780106,
              reforging=1780108, cap=1780110, ready=1780112;
constexpr int coronation=1780120, order=1780121, pending=1780122;
int get(C* c,int key){
    auto i=c->plugin_storage.find(key);
    return i==c->plugin_storage.end()?0:any_int_or(i->second);
}
int mark(int side,int i){return marks+side*6+i;}
void tag(C* c,int side,int i){
    int key=mark(side,i);
    c->plugin_storage[key]=std::min(2,get(c,key)+1);
}
void sentence(C* c,int s){
    int t=1-s,best=0;
    std::vector<ChanceOption> slots;
    c->plugin_storage.erase(victim+s);
    for(int i=0;i<6;++i){
        auto& p=c->seerRobot[t].elfPets[i];
        if(c->on_stage[t]==i||c->is_vanished(t,i)||p.hp<=0||p.hp<best)continue;
        if(p.hp>best){slots.clear();best=p.hp;}
        slots.push_back({i,1});
    }
    if(slots.empty())return;
    int i=slots.size()==1?slots.front().id:choose_soul_slot(*c,1897,0,s,t,slots);
    tag(c,t,i);
    c->plugin_storage[victim+s]=i+1;
    c->plugin_storage[until+s]=c->roundCount+c->getPet(s).soulMark.args.owned_int_args.at(0);
    c->plugin_storage[cap+s]=best;
}
void protect(C* c,int s){
    int n=get(c,mark(1-s,c->on_stage[1-s]))>=2?2:1;
    c->getPet(s).on_stage_storage[coronation]=c->roundCount+n;
    for(auto kind:{ImmunityType::ANOMALY,ImmunityType::STAT_DROP})
        c->grant_immunity(s,kind,coverage_all(),0,n,0,true,EffectScope::ON_STAGE,0,1897);
}
R enter(C* c,A a){
    int s=a.owner;
    auto& p=c->getPet(s);
    for(auto& sk:p.skills)if(sk.id>0&&sk.pp>=0)sk.pp=1;
    p.on_stage_storage[pending]=1;
    return ok;
}
R roster(C* c,A a){
    int s=a.owner,i=a.host_slot;
    if(get(c,ready+s))return ok;
    c->plugin_storage[ready+s]=1;
    auto watch=[&](EventType type,auto fn){
        c->event_center_.register_watcher(type,s,c->roundCount,0,false,fn,
            WatcherScope::TEAM,0,1897,BattleCallbackCopy::Audited);
    };
    watch(EventType::EVENT_ENTER_STAGE,[s,i](C* b,const BattleEvent& e){
        if(e.actor==1-s&&get(b,victim+s)==b->on_stage[1-s]+1)b->plugin_storage.erase(victim+s);
        if(e.actor==s&&b->prev_on_stage_slot[s]==i){
            b->plugin_storage.erase(victim+s);
            b->plugin_storage.erase(redo+s);
            tag(b,1-s,b->on_stage[1-s]);
        }
    });
    watch(EventType::EVENT_DEATH,[s,i](C* b,const BattleEvent& e){
        if(e.target!=s||e.slot!=i)return;
        b->plugin_storage.erase(victim+s);
        b->plugin_storage.erase(redo+s);
        if(get(b,forged+s))return;
        b->plugin_storage[forged+s]=1;
        b->plugin_storage[reforging+s]=1;
        b->plugin_storage[swords+s]=std::min(3,get(b,swords+s)+1);
    });
    watch(EventType::EVENT_OPPONENT_DEFEATED,[s,i](C* b,const BattleEvent& e){
        if(e.actor!=s||e.target==s||!get(b,reforging+s))return;
        auto& p=b->seerRobot[s].elfPets[i];
        if(p.hp<=0)g_core->revive_pet(b,s,i,resolve_pet_max_hp(p));
    });
    watch(EventType::EVENT_SKILL_USED,[s](C* b,const BattleEvent& e){
        if(e.actor!=s||!get(b,reforging+s))return;
        int n=get(b,swords+s);
        if(n<=0)return;
        b->plugin_storage[swords+s]=n-1;
        g_core->deal_true_damage(b,1-s,50+50*n,s);
    });
    return ok;
}
R arrival(C* c,A a){
    int s=a.owner;
    if(c->on_stage[s]==a.host_slot&&c->getPet(s).on_stage_storage.erase(pending)){
        sentence(c,s);protect(c,s);
    }
    return ok;
}
void lock(C* c,int s){
    int i=get(c,victim+s)-1;
    if(i<0)return;
    auto& p=c->seerRobot[1-s].elfPets[i];
    if(c->roundCount>=get(c,until+s)||c->on_stage[1-s]==i||p.hp<=0){
        c->plugin_storage.erase(victim+s);
        return;
    }
    // 场下没有在场回血管线，二层只保留该宠本次处决期间的最低体力。
    if(get(c,mark(1-s,i))>=2)p.hp=std::min(p.hp,get(c,cap+s));
    c->plugin_storage[cap+s]=p.hp;
}
R start(C* c,A a){
    int s=a.owner;
    if(!get(c,swords+s))c->plugin_storage.erase(reforging+s);
    if(c->on_stage[s]!=a.host_slot||c->getPet(s).hp<=0)return ok;
    if(c->plugin_storage.erase(redo+s))sentence(c,s);
    lock(c,s);
    int i=get(c,victim+s)-1;
    if(i>=0){
        g_core->deal_off_field_true_damage(c,1-s,i,c->getPet(s).soulMark.args.owned_int_args.at(1),s,0);
        lock(c,s);
    }
    return ok;
}
R priority(C* c,A a){
    int s=a.owner;
    if(c->on_stage[s]==a.host_slot&&c->getPet(s).on_stage_storage.erase(order))++c->ws.preemptive_level[s];
    if(!get(c,reforging+s))return ok;
    ++c->ws.preemptive_level[s];
    if(c->roundChoice[s][0]!=1)return ok;
    int n=get(c,swords+s);
    if(n>=2){
        c->ws.boost_pierced[1-s]=true;
        for(int i=0;i<6;i++)c->ws.view_levels[s][i]=std::max(0,c->ws.view_levels[s][i]);
    }
    if(n>=3)c->grant_penetration(s,1,true,false,0,1,RuleCategory::PENETRATE_ATTACK,EffectScope::ON_STAGE,1897);
    return ok;
}
R end(C* c,A a){
    int s=a.owner;
    if(c->on_stage[s]!=a.host_slot||c->getPet(s).hp<=0)return ok;
    auto& p=c->getPet(s);auto& t=c->getPet(1-s);
    if(2*t.hp>resolve_pet_max_hp(t))p.on_stage_storage[order]=1;
    if(2*p.hp<resolve_pet_max_hp(p))
        // 战斗阶段已结束，后续两个完整回合均可免断。不能沿用登场免疫的当前轮起点。
        c->rule_center_.grant_immune(s,int(ImmunityType::BREAK),coverage_all(),0,
            p.soulMark.args.owned_int_args.at(6),c->roundCount+1,0,true,EffectScope::ON_STAGE,-1,0,1897);
    return ok;
}
R retain(C* c,A a){
    int s=a.owner;
    if(c->on_stage[s]!=a.host_slot||c->getPet(s).hp<=0)return ok;
    auto& p=c->getPet(s);
    if(c->roundCount<any_int_or(p.on_stage_storage[coronation]))
        for(auto& sk:p.skills)if(sk.id>0&&sk.pp==0)sk.pp=1;
    lock(c,s);
    return ok;
}
}
#define J(st,fn,scope) SOUL_NODE(State::st,&fn,false,false,SoulScope::scope,true)
SOUL_PROGRAM(1897,{SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&roster,false,true,SoulScope::ROSTER,true),
    J(OPERATION_ENTER_EXIT_STAGE,enter,STAGE),J(OPERATION_ENTER_STAGE,arrival,STAGE),
    J(BATTLE_ROUND_START,start,ROSTER),J(BATTLE_FIRST_MOVE_RIGHT,priority,ROSTER),
    J(BATTLE_ROUND_END,end,STAGE),J(BATTLE_ROUND_REDUCTION_NEW_ROUND_END,retain,STAGE)})
#undef J
