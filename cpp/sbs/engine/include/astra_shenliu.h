// AstraSeer offline PvP. See cpp/sbs/NOTICE.txt.
#pragma once
#include <fsm/battleContext.h>

// SeerAPI 609-620. Integer keys stay copyable across the core and plugin DLLs.
// Per-entry elements. Rites and miracles belong to the side.
namespace shenliu {
using I = NumericalPropertyIndex;
enum Key {
    fifo = -498200, rescued, arrival, fifth, used, no_element, tickets, last_red,
    water_until, fire_until, grass_until, water_epoch, fire_epoch, grass_epoch,
    drain_until, drain_epoch, drain_value, dodge_until, dodge_epoch, tide_processed,
    tide_until, tide_epoch, granted
};
constexpr int group(int side, int kind, bool miracle=false) {
    return -498300 - 10*side - kind - (miracle ? 4 : 0);
}
inline int get(const std::map<int,std::any>& table, int key) {
    auto it = table.find(key);
    if (it != table.end()) if (auto p = std::any_cast<int>(&it->second)) return *p;
    return 0;
}
inline bool owner(const ElfPet& p) { return p.id == 4982 && p.soulMark.id == 2584; }
inline int code(const ElfPet& p) { return get(p.soulmark_storage, fifo); }
inline int count(int n, int kind) {
    int result = 0;
    for (; n; n /= 10) result += n%10 == kind;
    return result;
}
inline int kinds(int n) {
    return int(count(n,1)>0) + int(count(n,2)>0) + int(count(n,3)>0);
}
inline void assign(ElfPet& p, int n) {
    const int old = code(p);
    n %= 1000;
    int water = 40 * (count(n,1)-count(old,1));
    int fire = 40 * (count(n,2)-count(old,2));
    for (auto* stats : {&p.numericalBase, &p.numericalProperties}) {
        (*stats)[I::PHYSICAL_ATTACK] += water;
        (*stats)[I::DEFENSE] += water;
        (*stats)[I::SPECIAL_ATTACK] += fire;
        (*stats)[I::SPECIAL_DEFENSE] += fire;
    }
    int grass = 60 * (count(n,3)-count(old,3));
    int& cap = p.numericalBase[I::HP];
    cap = std::max(1, cap + grass);
    if (p.hp > 0) p.hp = std::min(cap, p.hp + std::max(0,grass));
    p.soulmark_storage[fifo] = n;
}
inline bool miracle(const BattleContext* c, int s, int kind) {
    return c->plugin_storage.contains(group(s,kind,true));
}
inline bool any(const BattleContext* c, int s) {
    return miracle(c,s,1) || miracle(c,s,2) || miracle(c,s,3);
}
inline bool blocked(const BattleContext* c) {
    return miracle(c,0,1) || miracle(c,1,1);
}
inline bool active(const BattleContext* c, int s, int kind) {
    return get(c->plugin_storage,group(s,kind)) > c->roundCount;
}
inline void open(BattleContext* c, int s, int first, bool refresh) {
    for (int k=1; k<=3; ++k)
        if (!miracle(c,s,k) && (refresh || !active(c,s,k)))
            c->plugin_storage[group(s,k)] = first+4;
}
inline void complete(BattleContext* c, int s, int k) {
    c->plugin_storage.erase(group(s,k));
    c->plugin_storage[group(s,k,true)] = 1;
}
inline void round_end(BattleContext* c, int s) {
    if (c->on_stage[s] >= 0 && c->on_stage[s] < 6) {
        auto& p = c->getPet(s);
        if (owner(p) && p.hp > 0 && code(p) >= 100) {
            const int k = kinds(code(p));
            if (active(c,s,k)) {
                assign(p,0);
                complete(c,s,k);
            }
        }
    }
    for (int k=1; k<=3; ++k) {
        const int key = group(s,k);
        if (get(c->plugin_storage,key) == c->roundCount+1) c->plugin_storage.erase(key);
    }
}
inline bool window(const BattleContext* c, int s, int until, int epoch) {
    if (s<0 || s>1 || c->on_stage[s]<0 || c->on_stage[s]>=6) return false;
    const auto& m = c->seerRobot[s].elfPets[c->on_stage[s]].on_stage_storage;
    return get(m,until)>c->roundCount && get(m,epoch)==c->round_effect_valid_id[s];
}
inline void extend(BattleContext* c, int s, int until, int epoch, int turns) {
    auto& m = c->getPet(s).on_stage_storage;
    int end = c->roundCount + turns;
    if (window(c,s,until,epoch)) end = std::max(end,get(m,until));
    m[epoch] = c->round_effect_valid_id[s];
    m[until] = end;
}
inline bool free_pp(const BattleContext* c, int s) {
    if (c->on_stage[s]<0 || c->on_stage[s]>=6) return false;
    return owner(c->seerRobot[s].elfPets[c->on_stage[s]]) &&
        (miracle(c,s,1) || window(c,s,grass_until,grass_epoch));
}
inline int harmony(BattleContext* c, int s) {
    if (!miracle(c,s,3)) return 0;
    const auto& e = c->ws.skill_element_view[1-s];
    for (int i=0; i<2; ++i)
        if (e[i]==1 || e[i]==2 || e[i]==3) return 0;
    return owner(c->getPet(s)) ? 30 : 10;
}
inline void on_use(BattleContext* c, int s, int move) {
    auto& p = c->getPet(s);
    if (!owner(p)) return;
    auto& m = p.on_stage_storage;
    m[used] = c->roundCount+1;
    m[last_red] = 0;
    m.erase(no_element);
    if (move==38697) m[fifth] = get(m,fifth)+1;
    const int factor = any(c,s) ? 2 : 1;
    if (c->is_second_mover(s)) c->ws.damage_add_pct[s] += 75*factor;
    else c->rule_center_.grant_seal(s,c->on_stage[s],2584,1-s,SealKind::SEAL_ATTRIBUTE,
                0,factor,false,EffectScope::ON_STAGE,nullptr,0,false,c->roundCount);
}
inline void after_action(BattleContext* c, int s) {
    auto& p = c->getPet(s);
    auto& m = p.on_stage_storage;
    if (!owner(p) || p.hp<=0 || get(m,used)!=c->roundCount+1 || m.contains(no_element)
            || get(m,granted)==c->roundCount+1 || c->ws.hit_invalid_detected[s]
            || c->ws.skill_exec_result[s]!=SkillExecResult::HIT) return;
    const auto type = static_cast<SkillType>(c->ws.skill_type_view[s]);
    const int point = type==SkillType::Attribute ? 3 : type==SkillType::Special ? 2 : 1;
    assign(p, code(p)*10+point);
    m[granted] = c->roundCount+1;
}
} // namespace shenliu
