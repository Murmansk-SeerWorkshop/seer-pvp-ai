// AstraSeer offline PvP. See cpp/sbs/NOTICE.txt.
#include "limited_skill.h"
#include "../entry_window.h"
#include <astra_shenliu.h>

namespace {
namespace sl = shenliu;
constexpr auto ok = EffectResult::kOk;

void anomaly_pair(BattleContext* c, int s, int first, int fallback) {
    if (c->getPet(1-s).hp > 0 &&
        g_core->apply_anomaly_checked(c,1-s,first,1,s,100,ChanceSource::Skill)
                != ApplyAnomalyResult::SUCCESS)
        g_core->apply_anomaly_checked(c,1-s,fallback,1,s,100,ChanceSource::Skill);
}

// Counted by the common round-effect remover. The epoch and end are also
// queried outside the action phase, including when building the legal menu.
EffectResult window_tick(BattleContext*, const EffectArgs&) { return ok; }
void protect(BattleContext* c, int s, int id, int turns, int key, int epoch) {
    if (!turns) return;
    sl::extend(c,s,key,epoch,turns);
    register_round_effect(c,State::BATTLE_OLD_ROUND_END_1,s,id,turns,{s},window_tick);
}
EffectResult tide(BattleContext* c, const EffectArgs& a) {
    const int s=a.int_args[0], t=1-s;
    auto& p=c->getPet(s);
    auto& q=c->getPet(t);
    if (p.hp<=0 || q.hp<=0 || !sl::window(c,s,sl::tide_until,sl::tide_epoch)) return ok;
    auto& m=p.on_stage_storage;
    if (sl::get(m,sl::tide_processed)==c->roundCount+1) return ok;
    m[sl::tide_processed]=c->roundCount+1;
    const bool immune=c->is_immune(t,ImmunityType::PINK_DAMAGE,c->currentState)
                   || c->is_immune(t,ImmunityType::PERCENT_DAMAGE,c->currentState);
    const int before=q.hp;
    const int amount=max_hp_of(c,t)*(p.hp*a.int_args[2]<max_hp_of(c,s) ? 2 : 1)/a.int_args[1];
    g_core->deal_pink_damage(c,t,amount,DamageKind::PERCENT_VALUE,s);
    if (immune && before==q.hp) {
        sl::extend(c,s,sl::dodge_until,sl::dodge_epoch,a.int_args[3]+1);
    } else if (before>q.hp && p.hp>0) {
        g_core->heal_amount(c,s,before-q.hp);
    }
    return ok;
}
template<int Id, int N>
EffectResult skill(BattleContext* c, const EffectArgs& a) {
    auto* ctx=c;
    EFFECT_ARG_GUARD(c && a.int_count==N+2,Id,a,"unexpected Shenliu arguments");
    const int s=a.int_args[0], t=1-s;
    auto& p=c->getPet(s);
    auto& q=c->getPet(t);
    if (!sl::owner(p) || p.hp<=0) return ok;
    const int* x=a.int_args+2;
    const int points=sl::code(p);
    if constexpr (Id==144) {
        const int duration=x[0];
        limited_skill::watch(c,s,Id,EventType::EVENT_ENTER_STAGE,WatcherScope::TEAM,0,
            [=](BattleContext* b,const BattleEvent& e) {
                if (e.actor!=s) return false;
                b->rule_center_.grant_immune(s,int(ImmunityType::ANOMALY),coverage_all(),0,
                    duration,entry_window::first(b,e),Id,false,EffectScope::ON_STAGE,b->on_stage[s],0,Id);
                return true;
            });
        p.hp=0;
        g_core->defeat_pet(c,s,c->on_stage[s],t,DefeatCause::HP_CONSUME);
    } else if constexpr (Id==2640) {
        const int shield=q.shield_bank_.total(), hood=q.hood_bank_.total();
        if (shield+hood>0) g_core->heal_amount(c,s,shield+hood);
        if (shield>0 && shield==hood) {
            q.shield_bank_.clear();
            q.hood_bank_.clear();
            g_core->deal_pink_damage(c,t,shield,DamageKind::FIXED,s);
        }
    } else if constexpr (Id==2641) {
        const int n=sl::count(points,1);
        protect(c,s,Id,n*x[1],sl::water_until,sl::water_epoch);
        if (n && q.hp>0) g_core->deal_pink_damage(c,t,max_hp_of(c,t)*n*x[0]/100,DamageKind::PERCENT_VALUE,s);
    } else if constexpr (Id==2642 || Id==2675) {
        const int turns=Id==2642 ? x[0] : 4;
        const int first=Id==2642 ? x[2] : 1;
        const int fallback=Id==2642 ? x[3] : 27;
        limited_skill::during(c,s,Id,EventType::EVENT_SKILL_USED,turns,
            [=](BattleContext* b,const BattleEvent& e) {
                if (e.actor==t && e.used_attribute==(Id==2675) && b->getPet(s).hp>0)
                    anomaly_pair(b,s,first,fallback);
            });
    } else if constexpr (Id==2643) {
        const int n=sl::count(points,3);
        if (n) {
            g_core->heal_amount(c,s,max_hp_of(c,s)*n/x[0]);
            protect(c,s,Id,1+n*x[1],sl::grass_until,sl::grass_epoch);
        }
    } else if constexpr (Id==2644) {
        sl::extend(c,s,sl::tide_until,sl::tide_epoch,x[0]);
        register_round_effect(c,State::BATTLE_OLD_ROUND_END_1,s,Id,x[0],{s,x[1],x[2],x[3]},tide);
    } else if constexpr (Id==2645) {
        if (g_core->dispel_active_anomalies(c,s)>0) {
            const int amount=x[0]+sl::count(points,3)*x[1];
            for (auto& ally : c->seerRobot[s].elfPets)
                if (&ally!=&p && ally.hp>0 && ally.id>0)
                    ally.hp=std::min(ally.numericalBase[sl::I::HP],ally.hp+amount);
        }
    } else if constexpr (Id==2646) {
        sl::open(c,s,c->roundCount,false);
    } else if constexpr (Id==2647 || Id==2674) {
        if (c->is_second_mover(s)==(Id==2674)) anomaly_pair(c,s,x[1],x[2]);
    } else if constexpr (Id==2648) {
        const int n=sl::count(points,2);
        c->ws.damage_add_pct[s]+=n*x[0];
        protect(c,s,Id,n*x[1],sl::fire_until,sl::fire_epoch);
    } else if constexpr (Id==2649) {
        g_core->heal_amount(c,s,max_hp_of(c,s));
    } else if constexpr (Id==2650) {
        p.on_stage_storage[sl::no_element]=1;
    } else if constexpr (Id==2651) {
        if (!points) return ok;
        g_core->break_round_effects(c,t);
        g_core->clear_stat_boosts(c,t);
        g_core->dispel_active_anomalies(c,t);
        auto& m=p.on_stage_storage;
        if (sl::get(m,sl::fifth)==1 && sl::get(m,sl::last_red)>0) {
            m[sl::drain_value]=std::min(sl::get(m,sl::last_red),max_hp_of(c,s)*x[1]/100);
            protect(c,s,Id,sl::kinds(points)*x[0],sl::drain_until,sl::drain_epoch);
        }
    } else if constexpr (Id==2652) {
        if (q.hp<=0) {
            const bool rite=sl::active(c,s,1)||sl::active(c,s,2)||sl::active(c,s,3);
            p.on_stage_storage[sl::tickets]=sl::get(p.on_stage_storage,sl::tickets)+1+int(rite);
        }
    }
    return ok;
}
} // namespace

static auto& shenliu_144 = skill<144,1>;
SKILL_EFFECT(144,shenliu_144)
static auto& shenliu_2640 = skill<2640,0>;
SKILL_EFFECT(2640,shenliu_2640)
static auto& shenliu_2641 = skill<2641,2>;
SKILL_EFFECT(2641,shenliu_2641)
static auto& shenliu_2642 = skill<2642,4>;
SKILL_EFFECT(2642,shenliu_2642)
static auto& shenliu_2643 = skill<2643,2>;
SKILL_EFFECT(2643,shenliu_2643)
static auto& shenliu_2644 = skill<2644,5>;
SKILL_EFFECT(2644,shenliu_2644)
static auto& shenliu_2645 = skill<2645,2>;
SKILL_EFFECT(2645,shenliu_2645)
static auto& shenliu_2646 = skill<2646,0>;
SKILL_EFFECT(2646,shenliu_2646)
static auto& shenliu_2647 = skill<2647,3>;
SKILL_EFFECT(2647,shenliu_2647)
static auto& shenliu_2648 = skill<2648,2>;
SKILL_EFFECT(2648,shenliu_2648)
static auto& shenliu_2649 = skill<2649,0>;
SKILL_EFFECT(2649,shenliu_2649)
static auto& shenliu_2650 = skill<2650,0>;
SKILL_EFFECT(2650,shenliu_2650)
static auto& shenliu_2651 = skill<2651,2>;
SKILL_EFFECT(2651,shenliu_2651)
static auto& shenliu_2652 = skill<2652,0>;
SKILL_EFFECT(2652,shenliu_2652)
static auto& shenliu_2674 = skill<2674,3>;
SKILL_EFFECT(2674,shenliu_2674)
static auto& shenliu_2675 = skill<2675,0>;
SKILL_EFFECT(2675,shenliu_2675)
