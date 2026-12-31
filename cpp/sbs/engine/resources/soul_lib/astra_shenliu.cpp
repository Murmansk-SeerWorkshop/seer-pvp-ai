// AstraSeer offline PvP. See cpp/sbs/NOTICE.txt.
#include "common.h"
#include "../entry_window.h"
#include <astra_shenliu.h>

namespace {
namespace sl = shenliu;
using Node = const SoulNodeArgs&;
constexpr auto ok = EffectResult::kOk;
EffectResult arrival(BattleContext* c, Node a) {
    const int s=a.owner, t=1-s, first=entry_window::first(c);
    auto& p=c->getPet(s);
    if (!sl::owner(p) || p.hp<=0) return ok;
    sl::open(c,s,first,true);
    if (sl::get(p.soulmark_storage,sl::arrival)==1) {
        const bool boosts=g_core->clear_stat_boosts(c,t)>0;
        const bool rounds=g_core->break_round_effects(c,t)==BreakResult::SUCCESS;
        if (boosts || rounds) {
            p.soulmark_storage[sl::arrival]=2;
            for (int k=1;k<=3;++k) if (sl::active(c,s,k)) sl::complete(c,s,k);
            c->rule_center_.grant_immune(s,int(ImmunityType::ANOMALY),coverage_all(),0,3,first,
                2584,false,EffectScope::ON_STAGE,c->on_stage[s],0,2584);
        }
    }
    return ok;
}
EffectResult finish(BattleContext* c, Node a) {
    const int s=a.owner;
    auto& p=c->getPet(s);
    if (!sl::owner(p) || p.hp<=0) return ok;
    auto& m=p.on_stage_storage;
    if (sl::window(c,s,sl::drain_until,sl::drain_epoch) && c->getPet(1-s).hp>0)
        g_core->drain_hp_amount(c,s,1-s,std::min(sl::get(m,sl::drain_value),resolve_pet_max_hp(p)*30/100));
    if (sl::get(m,sl::used)==c->roundCount+1 || c->roundChoice[s][0]!=1 || p.hp<=0) return ok;
    const int slot=c->roundChoice[s][1];
    if (slot<0 || slot>=5) return ok;
    int elem=0;
    switch(p.skills[slot].id) {
        case 38695: elem=1; break;
        case 38696: elem=2; break;
        case 29552: case 29553: elem=3; break;
        default: return ok;
    }
    sl::assign(p,sl::code(p)*10+elem);
    g_core->heal_amount(c,s,resolve_pet_max_hp(p)/3);
    if (sl::code(p)>=100) g_core->dispel_active_anomalies(c,s);
    return ok;
}
} // namespace
SOUL_PROGRAM(2584,{
    SOUL_NODE(State::OPERATION_ENTER_EXIT_STAGE,&arrival,false,false,SoulScope::STAGE,true),
    SOUL_NODE(State::BATTLE_ROUND_END,&finish,false,false,SoulScope::STAGE,true)})
