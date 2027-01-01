// Controlled native probes, not a live game oracle. The catalog and all
// 5+5 actions come through the real loader and FSM. Where a threshold needs
// a synthetic wound, shield, identity or stat, only the test copy is changed.
#include "session.hpp"
#include <effects/spirit_lifecycle.h>
#include <nutao_runtime.h>
#include <diwang_runtime.h>
#include <astra_shenliu.h>
#include <wuji_shengwu_runtime.h>
#include <gaia_wudao_runtime.h>
#include <primitives/battle_primitives.h>
#include <iostream>
#include <functional>

namespace {
using namespace astra;
using Stat = NumericalPropertyIndex;
constexpr int pass = -1;
constexpr int swap_to(int slot) { return -2 - slot; }

// Local, soul-free fixture. No synthetic ID is accepted by the referee.
constexpr int neutral_id = 900001;
ElfPet neutral_fixture() {
    numerical_properties base{};
    base[Stat::PHYSICAL_ATTACK] = 276;
    base[Stat::SPECIAL_ATTACK] = 136;
    base[Stat::DEFENSE] = 176;
    base[Stat::SPECIAL_DEFENSE] = 146;
    base[Stat::SPEED] = 236;
    base[Stat::HP] = 431;
    return ElfPet(neutral_id, "fixture", {4, 0}, 0, Gender::NONE, SoulMark{}, CommonTrait{},
                  base, base[Stat::HP], 0, 0, false,
                  {Skills(10008), Skills(20017), Skills(20016), Skills(10039), Skills(Skills::EmptyPetTag{})});
}

Lineup party(int lead, int second) {
    Lineup result{lead};
    int at = 1;
    for (int id : {second, neutral_id, 3056, 3414, 4676, 3022, 4677, 3983}) {
        if (at == 6) break;
        if (std::ranges::find(result, id) == result.end()) result[at++] = id;
    }
    return result;
}

Json outfits(int suit, int enemy = 0, int title = 0) {
    return Json::array({Json{{"suit", suit}, {"title", title}}, Json{{"suit", enemy}}});
}

struct Trial {
    Teams teams;
    Callback callback;
    BattleFsm fsm{false, BattleFsm::LogMode::Quiet};
    BattleContext c;
    std::vector<BattleEvent> events;
    // Skill bonuses are observable even in single-sided probes. Actual numeric
    // priority is available to effects only if both sides selected a skill.
    int priorities[2]{}, pet_priorities[2]{}, boosts[2]{}, drops[2]{};
    int hits[2]{}, defense[2]{}, sp_defense[2]{}, dodge_pct[2]{};
    int power[2]{};
    bool pierced[2]{}, critical[2]{}, certain[2]{}, first[2]{}, guarded[2]{};

    using Arrange = std::function<void(ElfPet&)>;
    static Teams setup(const Roster& pool, int lead, int enemy, int reserve, Arrange change, Arrange foe, const Json& gear) {
        auto sides = std::array{party(lead, reserve), party(enemy, 3056)};
        std::array<int, 2> fixture_slots{-1, -1};
        for (int side : {0, 1}) {
            auto& ids = sides[side];
            auto slot = std::ranges::find(ids, neutral_id);
            if (slot == ids.end()) continue;
            fixture_slots[side] = int(slot - ids.begin());
            // Fill the slot with an unused catalog member until the real teams are built.
            for (int id : {2987, 2724, 3056, 3414, 4676, 3022}) {
                if (std::ranges::find(ids, id) == ids.end()) {
                    *slot = id;
                    break;
                }
            }
        }
        auto initial = pool.build_teams(sides);
        for (int i : {0, 1}) if (fixture_slots[i] >= 0)
            initial[i].elfPets[fixture_slots[i]] = neutral_fixture();
        if (change) change(initial[0].elfPets[0]);
        if (foe) foe(initial[1].elfPets[0]);
        if (!gear.is_null()) astra_gear::apply(initial, gear);
        return initial;
    }
    Trial(const Roster& pool, int lead, int enemy = neutral_id, int reserve = neutral_id, unsigned seed = 991,
          Arrange change = {}, Arrange foe = {}, const Json& gear = nullptr)
        : teams(setup(pool, lead, enemy, reserve, change, foe, gear)),
          c(&callback, teams.data(), true, seed) {
        c.max_rounds = 50;
        c.effect_arg_fail_fast = true;
        run();
        for (auto type : {EventType::EVENT_SKILL_USED, EventType::EVENT_ATTACK_RESOLVED,
                          EventType::EVENT_ANOMALY_APPLIED, EventType::EVENT_DEATH,
                          EventType::EVENT_HEAL_RESTORED, EventType::EVENT_TAKE_PINK_DAMAGE,
                          EventType::EVENT_SKILL_INVALID, EventType::EVENT_SHIELD_BROKEN}) {
            c.event_center_.register_watcher(type, 0, 0, 0, false,
                [this](BattleContext* ctx, const BattleEvent& e) {
                    events.push_back(e);
                    if (e.type == EventType::EVENT_SKILL_USED) {
                        for (int s : {0, 1}) {
                            dodge_pct[s] = int(ctx->ws.dodge_rate[s] * 100 + 0.5f);
                            guarded[s] = ctx->is_immune(s, ImmunityType::ANOMALY,
                                                        State::BATTLE_FIRST_SKILL_EFFECT, 0);
                            priorities[s] = ctx->ws.selected_skill_priority[s];
                            pet_priorities[s] = ctx->ws.preemptive_level[s];
                            boosts[s] = int(ctx->ws.damage_add_pct[s]);
                            drops[s] = ctx->ws.damage_reduce_add[s][0];
                            critical[s] = ctx->ws.must_crit[s];
                            certain[s] = ctx->ws.must_hit_grant[s];
                            first[s] = ctx->ws.guaranteed_first[s] > 0;
                        }
                    }
                    if (e.type == EventType::EVENT_ATTACK_RESOLVED) {
                        power[e.actor] = ctx->ws.skill_power_view[e.actor].value;
                        hits[e.actor] = int(ctx->ws.combo_view[e.actor]);
                        const auto& foe = ctx->ws.battle_attrs[1 - e.actor];
                        defense[e.actor] = foe[Stat::DEFENSE];
                        sp_defense[e.actor] = foe[Stat::SPECIAL_DEFENSE];
                        pierced[e.actor] = ctx->ws.boost_pierced[1 - e.actor];
                        boosts[e.actor] = int(ctx->ws.damage_add_pct[e.actor]);
                    }
                }, WatcherScope::TEAM);
        }
    }

    ElfPet& pet(int side = 0) { return c.getPet(side); }
    int hp(int side = 0) { return pet(side).hp; }
    int max_hp(int side = 0) { return pet(side).numericalBase[Stat::HP]; }
    void large_target(int side = 1, int hp = 5000) {
        pet(side).numericalBase[Stat::HP] = pet(side).hp = hp;
    }
    int count(EventType type, int victim, int amount = -1) const {
        return int(std::ranges::count_if(events, [&](const BattleEvent& e) {
            return e.type == type && e.target == victim && (amount < 0 || e.amount == amount);
        }));
    }
    void run() {
        fsm.run(&c);
        require(callback.error.empty() && !c.effect_arg_faulted && c.effect_arg_faults.empty(),
                "FSM failure: " + callback.error);
        require(c.need_input() && !c.finish_flag, "unexpected terminal state");
    }
    void submit(int side, int value) {
        require(c.current_player_id_ == side, "unexpected side");
        const Action action = value >= 0 ? Action::SELECT_SKILL :
            (value == pass ? Action::NONE : Action::CHOOSE_PET);
        const int slot = value < pass ? -2 - value : value;
        const int packet[]{side, static_cast<int>(action), slot, 0};
        const auto* data = reinterpret_cast<const char*>(packet);
        c.m_buffer.assign(data, data + sizeof packet);
        c.is_empty = false;
        run();
    }
    void turn(int left = pass, int right = pass) {
        require(c.currentState != State::CHOOSE_AFTER_DEATH, "missing replacement");
        events.clear();
        pierced[0] = pierced[1] = false;
        const int side = c.current_player_id_;
        submit(side, side == 0 ? left : right);
        submit(1 - side, side == 0 ? right : left);
    }
    void replace() {
        require(c.currentState == State::CHOOSE_AFTER_DEATH && hp() == 0, "missing KO");
        require(count(EventType::EVENT_DEATH, 0) == 1, "incorrect death events");
        const int successor = c.seerRobot[0].elfPets[1].id;
        submit(0, swap_to(1));
        require(c.on_stage[0] == 1 && pet().id == successor, "wrong successor");
    }
};

// Bilibili 137, 139, 140 in docs/MECHANICS_REFERENCES.md.
// Vary only the panel, skill and sampled coefficient. Probe the actual FSM's roll bounds.
void combo_rounding(const Roster& pool) {
    auto verify = [&](int power, int attack, int defense, int hits, double factor, bool crit,
                      int low, int high) {
        Trial b(pool, neutral_id);
        b.large_target();
        auto& move = b.pet().skills[0];
        move.power = power;
        move.critical_strike_rate = crit ? 100.f : 0.f;
        move.combo_min = move.combo_max = hits;
        for (auto key : {Stat::PHYSICAL_ATTACK, Stat::SPECIAL_ATTACK})
            b.pet().numericalBase[key] = b.pet().numericalProperties[key] = attack;
        for (auto key : {Stat::DEFENSE, Stat::SPECIAL_DEFENSE})
            b.pet(1).numericalBase[key] = b.pet(1).numericalProperties[key] = defense;
        b.pet(1).damage_resist.crit_pct = 35;
        int hits_seen = 0, minimum = -1, maximum = -1, sampled = -1;
        b.c.event_center_.register_watcher(EventType::EVENT_SKILL_USED, 0, 0, 0, false,
            [factor](BattleContext* ctx, const BattleEvent&) {
                ctx->ws.force_involve[0] = true;
                ctx->ws.restraint_view[0] = factor;
            }, WatcherScope::TEAM);
        b.c.event_center_.register_watcher(EventType::EVENT_ATTACK_RESOLVED, 0, 0, 0, false,
            [&](BattleContext* ctx, const BattleEvent& e) {
                if (e.actor != 0) return;
                ++hits_seen;
                sampled = ctx->resolvedDamage.base;
                minimum = ctx->ws.red_damage_roll_min[0];
                maximum = ctx->ws.red_damage_roll_max[0];
            }, WatcherScope::TEAM);
        b.turn(0);
        require(hits_seen == 1 && b.hits[0] == hits, "expected one combined hit");
        require(minimum == low && maximum == high, "expected " + std::to_string(low) + ".." +
            std::to_string(high) + " got " + std::to_string(minimum) + ".." + std::to_string(maximum));
        const int loss = sampled;
        require(loss >= low && loss <= high && loss % (hits * (crit ? 2 : 1)) == 0,
                "live combo base " + std::to_string(loss) + " out of range or step " + std::to_string(hits));
    };
    verify(1, 933, 501, 90, .75, false, 270, 360);
    verify(1, 933, 505, 90, .75, false, 180, 270);
    verify(25, 321, 464, 6, 1.5, false, 186, 222);
    verify(25, 321, 464, 6, 1.5, true, 240, 288);
}

// 062. Keep actor and damage identical. Only the action window changes.
void sp_declared(const Roster& pool, int id) {
    Trial b(pool, id, 13311);
    b.large_target(0, 1000);
    b.c.ws.preemptive_right = PreemptiveRight::SEER_ROBOT_2;
    b.c.currentState = State::BATTLE_FIRST_SKILL_EFFECT;
    deal_damage(&b.c, 0, 37, DamageKind::FIXED, 1);
    b.c.event_center_.drain(&b.c, b.c.roundCount);
    require(b.hp() == (id == 4648 ? 1000 : 963) && b.count(EventType::EVENT_DEATH, 0) == 0,
            "declared lethal changed the debit or caused a KO, HP " + std::to_string(b.hp()));
    if (id == 5000 || id == 3467) {
        b.c.currentState = State::BATTLE_SECOND_SKILL_EFFECT;
        deal_damage(&b.c, 0, 2000, DamageKind::TRUE_DMG, 1);
        b.c.event_center_.drain(&b.c, b.c.roundCount);
        require(b.hp() == 1, "declaration did not activate this turn's floor");
    } else if (id == 4648) {
        require(b.pet().shield_bank_.total() == 1000 && b.pet().hood_bank_.total() == 1000,
                "first declared lethal did not grant both shields");
        b.pet().hood_bank_.clear();
        deal_damage(&b.c, 0, 37, DamageKind::FIXED, 1);
        b.c.event_center_.drain(&b.c, b.c.roundCount);
        require(b.hp() == 963, "second declared lethal granted another heal");
    } else if (id == 3577) {
        require(b.pet().soulmark_storage.contains(990116402), "missing blessing");
    } else if (id == 4586) {
        require(apply_anomaly(&b.c, 0, 7, 1, 1) == ApplyAnomalyResult::TARGET_IMMUNE,
                "declaration did not activate control immunity");
    }
}

void sp_absorbed(const Roster& pool) {
    Trial b(pool, 3577, 13311);
    b.large_target(0, 1000);
    b.c.ws.preemptive_right = PreemptiveRight::SEER_ROBOT_2;
    b.c.currentState = State::BATTLE_FIRST_SKILL_EFFECT;
    b.pet().hood_bank_.add(0, 50, 777, 0);
    deal_damage(&b.c, 0, 37, DamageKind::FIXED, 1);
    b.c.event_center_.drain(&b.c, b.c.roundCount);
    require(b.hp() == 1000 && b.pet().hood_bank_.total() == 13 &&
            !b.pet().soulmark_storage.contains(990116402), "a fully absorbed hit declared lethal");
}

void lethal_window(const Roster& pool, int id) {
    for (bool first : {true, false}) {
        for (auto when : {State::BATTLE_FIRST_SKILL_EFFECT, State::BATTLE_SECOND_SKILL_EFFECT,
                          State::BATTLE_ROUND_END}) {
            Trial b(pool, id);
            b.c.ws.preemptive_right = first ? PreemptiveRight::SEER_ROBOT_1
                                            : PreemptiveRight::SEER_ROBOT_2;
            b.c.currentState = when;
            const bool opposing_action = when == (first ? State::BATTLE_SECOND_SKILL_EFFECT
                                                        : State::BATTLE_FIRST_SKILL_EFFECT);
            auto hit = [&]() {
                deal_damage(&b.c, 0, 2000, DamageKind::TRUE_DMG, 1);
                b.c.event_center_.drain(&b.c, b.c.roundCount);
            };
            hit();
            require(b.hp() == int(opposing_action),
                    "lethal floor outside opponent action or missed in action " +
                    std::to_string(int(when)) + " HP " + std::to_string(b.hp()));
            if (opposing_action) {
                b.c.currentState = State::BATTLE_ROUND_END;
                hit();
                require(b.hp() == 1, "subsequent hit bypassed the active floor");
            }
        }
    }
}

// 574, reference 72. Reapplying a full moon cannot bank nine turns.
void moon_cap(const Roster& pool) {
    Trial one(pool, 3432);
    one.large_target();
    one.turn(0);
    require(std::any_cast<int>(one.c.plugin_storage.at(2555741)) == 1,
            "moon expired before the first affected round");
    one.turn();
    require(std::any_cast<int>(one.c.plugin_storage.at(2555741)) == 0,
            "one turn of moon lasted into a second round");

    Trial b(pool, 3432);
    b.large_target();
    b.pet().soulmark_storage[2555] = 4;
    b.c.plugin_storage[2555741] = 4;
    b.turn(0);
    int left = std::any_cast<int>(b.c.plugin_storage.at(2555741));
    require(left == 5, "expected five turns of moon, found " + std::to_string(left));
}

// References 5, 62. An attach ban is checked before recording or immunity.
void attach_ban(const Roster& pool, int defender) {
    Trial b(pool, neutral_id, defender);
    if (defender == 3432) b.c.plugin_storage[2555740] = 2;  // Moon on side 0
    b.c.grant_immunity(1, ImmunityType::ANOMALY, coverage_all(), 0, 0, 0,
                       false, EffectScope::ON_STAGE, 1, 96701);
    b.c.ws.anomaly_applied_by_opponent[1] = false;
    int attempts = 0;
    b.c.event_center_.register_watcher(EventType::EVENT_ANOMALY_ATTEMPT, 1, 0, 0, false,
        [&](BattleContext*, const BattleEvent&) { ++attempts; }, WatcherScope::TEAM);
    auto denied = apply_anomaly(&b.c, 1, int(AbnormalStatusId::Paralysis), 1, 0, 50);
    b.c.event_center_.drain(&b.c, b.c.roundCount);
    require(denied == ApplyAnomalyResult::BLOCKED_BY_EFFECT && !attempts &&
                !b.c.ws.anomaly_applied_by_opponent[1],
            "a forbidden attachment counted as an attempt");
    auto restriction = apply_anomaly(&b.c, 1, int(AbnormalStatusId::Crippled), 1, 0, 100);
    b.c.event_center_.drain(&b.c, b.c.roundCount);
    require(restriction == ApplyAnomalyResult::TARGET_IMMUNE,
            "expected the untouched ticket to block a restriction, got " + std::to_string(int(restriction)));
    require(attempts == 1, "expected a single valid attempt, got " + std::to_string(attempts));
    if (defender == 3432) {
        b.c.plugin_storage.erase(2555740);
        require(apply_anomaly(&b.c, 1, int(AbnormalStatusId::Paralysis), 1, 0, 100)
                    == ApplyAnomalyResult::SUCCESS, "moon protection persisted after transfer");
    }
}

void pooled_attach_ban(const Roster& pool, int defender) {
    Trial b(pool, neutral_id, defender);
    if (defender == 3432) b.c.plugin_storage[2555740] = 1;
    int notices = 0;
    for (auto type : {EventType::EVENT_ANOMALY_ATTEMPT, EventType::EVENT_ANOMALY_ATTACH_LOW_CHANCE})
        b.c.event_center_.register_watcher(type, 1, 0, 0, false,
            [&](BattleContext*, const BattleEvent&) { ++notices; }, WatcherScope::TEAM);
    auto out = attach_random_anomalies(&b.c, 1, {0, 1, 2}, 2, 50, 0);
    b.c.event_center_.drain(&b.c, b.c.roundCount);
    require(!out.rolled && !out.landed && !notices,
            "a wholly forbidden pool still rolled or notified observers");
}

// Reply 49. Effect 1141 may retry a failed chance roll, never a blocked proc.
void combo_control(const Roster& pool) {
    bool retried = false, stopped_early = false;
    for (unsigned seed = 1; seed <= 32; ++seed) {
        Trial b(pool, neutral_id, neutral_id, neutral_id, seed, [](ElfPet& p) {
            p.skills[0] = Skills(34484);
            p.skills[0].combo_min = p.skills[0].combo_max = 6;
        });
        b.large_target();
        b.c.grant_immunity(1, ImmunityType::ANOMALY, coverage_all());
        b.turn(0);
        if (b.hits[0] < 2) continue;
        auto audit = [&](int field) {
            const auto& log = b.c.plugin_storage;
            auto it = log.find(1011410000 + field);
            return it == log.end() ? 0 : std::any_cast<int>(it->second);
        };
        const int attempts = audit(7), blocked = audit(12);
        require(blocked <= 1, "1141 consumed immunity " + std::to_string(blocked) + " times");
        if (blocked) {
            retried |= attempts > 1;
            stopped_early |= attempts < b.hits[0];
        } else {
            require(attempts == b.hits[0], "1141 stopped after a failed roll");
        }
    }
    require(retried && stopped_early, "1141 missing retry or early stop on actual proc");
}

void priority_without_duel(const Roster& pool) {
    for (int s : {0, 1}) {
        Trial b(pool, s ? neutral_id : 3886, s ? 3886 : neutral_id);
        b.large_target(1-s);
        b.turn(s ? pass : 0, s ? 0 : pass);
        require(b.hits[s] > 0 && b.priorities[s] == 3 &&
                b.pet_priorities[0] == 0 && b.pet_priorities[1] == 0,
                "a pass cannot confer numeric priority");
        b.turn(s ? 1 : 0, s ? 0 : 1);
        require(b.priorities[s] == 3 && b.pet_priorities[s] == 3,
                "normal skill priority must return on the next turn");
    }
}

void light_last_positive(const Roster& pool) {
    Trial b(pool, 3311);
    b.large_target();
    b.large_target(1);
    b.turn(pass, 0);
    const int hit = b.max_hp() - b.hp();
    require(hit > 1, "opening red damage for light memory");
    b.turn(pass, 1);
    require(b.max_hp() - b.hp() == hit, "second action must not deal red damage");
    b.turn(0);
    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, hit/2) == 1,
            "922 must remember the last positive attack across a status skill");
}

void shenliu_departure(const Roster& pool) {
    namespace sl = shenliu;
    Trial b(pool,4982);
    const int hp=b.max_hp(), atk=b.pet().numericalBase[Stat::PHYSICAL_ATTACK];
    sl::assign(b.pet(),13);
    sl::complete(&b.c,0,2);
    b.turn(swap_to(1));
    const auto& old=b.c.seerRobot[0].elfPets[0];
    require(sl::code(old)==0 && old.numericalBase[Stat::PHYSICAL_ATTACK]==atk &&
            old.hp==hp && old.numericalBase[Stat::HP]==hp, "element bonus survived switch");
    b.turn(swap_to(0));
    require(sl::code(b.pet())==0 && sl::miracle(&b.c,0,2), "team miracle lost across switch");
    sl::assign(b.pet(),22);
    b.pet().hp=0;
    // A defeated or already absent owner cannot complete a rite.
    sl::assign(b.pet(),222);
    sl::round_end(&b.c,0);
    require(!sl::miracle(&b.c,0,1), "KO completed an elemental rite");
}

void shenliu_elements(const Roster& pool) {
    namespace sl = shenliu;
    Trial b(pool,4982);
    require(sl::active(&b.c,0,1) && sl::active(&b.c,0,3), "missing opening rites");
    b.large_target();
    b.turn(0);
    require(sl::code(b.pet())==1, "first physical must give one water");
    const int hp=b.max_hp();
    b.turn(2);
    require(sl::code(b.pet())==13 && b.hp()==hp+60 && b.max_hp()==hp+60, "grass panel");
    b.turn(3);
    require(sl::miracle(&b.c,0,3) && !sl::code(b.pet()) && b.max_hp()==hp, "harmony conversion");
    Trial mix(pool,4982);
    sl::assign(mix.pet(),112);
    sl::round_end(&mix.c,0);
    require(sl::miracle(&mix.c,0,2), "polarization");
    sl::assign(mix.pet(),333);
    sl::round_end(&mix.c,0);
    require(sl::blocked(&mix.c) && sl::free_pp(&mix.c,0),"origin");
    mix.pet().skills[0].pp=0;
    require(mix.pet().skills[0].skill_usable(&mix.c,0),"origin zero PP");
    sl::assign(mix.pet(),123);
    sl::assign(mix.pet(),1232);
    require(sl::code(mix.pet())==232,"FIFO");
}
void shenliu_rites(const Roster& pool) {
    namespace sl = shenliu;
    Trial b(pool,4982);
    b.large_target(1,3000);
    b.pet().hp=150;
    b.turn(1);
    require(b.hp(1)==1000,"2644 double drain");
    require(b.hp()==b.max_hp(),"2644 recovery");
    Trial fifth(pool,4982);
    fifth.large_target();
    sl::assign(fifth.pet(),1);
    fifth.pet().hp=100;
    fifth.turn(4);
    require(sl::code(fifth.pet())==1 && fifth.hp()>100 && fifth.hp()<=250, "2650 / 2651");
    Trial ko(pool,4982);
    ko.pet(1).hp=1;
    ko.turn(4);
    require(sl::get(ko.pet().on_stage_storage,sl::tickets)==2,"2652 two rescues");
    for (int n=1;n>=0;--n) {
        deal_damage(&ko.c,0,2000,DamageKind::TRUE_DMG,1);
        require(ko.hp()==1 && sl::get(ko.pet().on_stage_storage,sl::tickets)==n,"2652 debit");
    }
    sl::complete(&ko.c,0,3);
    deal_damage(&ko.c,0,2000,DamageKind::TRUE_DMG,1);
    require(ko.hp()==1 && !sl::any(&ko.c,0),"2584 spend one miracle");
}
void shenliu_boundaries(const Roster& pool) {
    namespace sl = shenliu;
    // Arrange the shield values just after the red hit. The attack itself
    // would otherwise change the amounts before the 2640 comparison.
    for (int cover : {100, 110}) {
        Trial b(pool,4982);
        b.large_target();
        b.pet().hp=50;
        b.c.event_center_.register_watcher(EventType::EVENT_ATTACK_RESOLVED,0,0,0,false,
            [cover](BattleContext* c, const BattleEvent& e) {
                if (e.actor!=0) return;
                c->getPet(1).shield_bank_.add(0,100,777,0);
                c->getPet(1).hood_bank_.add(0,cover,777,0);
            }, WatcherScope::TEAM);
        b.turn(0);
        require(b.hp()==150+cover, "2640 sum");
        const bool equal=cover==100;
        require(b.pet(1).shield_bank_.total()==(equal ? 0 : 100)
             && b.pet(1).hood_bank_.total()==(equal ? 0 : cover)
             && b.count(EventType::EVENT_TAKE_PINK_DAMAGE,1,100)==int(equal), "2640 equality");
    }
    Trial guard(pool,4982);
    guard.c.grant_immunity(1,ImmunityType::PERCENT_DAMAGE,coverage_all());
    guard.turn(1);
    require(guard.hp(1)==guard.max_hp(1) &&
            sl::window(&guard.c,0,sl::dodge_until,sl::dodge_epoch), "2644 explicit immunity");
    Trial zero(pool,4982);
    zero.pet(1).hood_bank_.add(0,1000,777,0);
    zero.turn(1);
    require(zero.hp(1)==zero.max_hp(1) &&
            !sl::window(&zero.c,0,sl::dodge_until,sl::dodge_epoch), "2644 absorbed");
    Trial rescue(pool,neutral_id,neutral_id,4982);
    rescue.c.ability_levels[1][0]=2;
    deal_damage(&rescue.c,0,2000,DamageKind::TRUE_DMG,1);
    rescue.turn();
    require(rescue.pet().id==4982 && !rescue.c.ability_levels[1][0] &&
            sl::miracle(&rescue.c,0,1) && sl::miracle(&rescue.c,0,2) && sl::miracle(&rescue.c,0,3),
            "2584 clear on the forced entry itself");
}
void shenliu_targeting(const Roster& pool, int enemy) {
    namespace sl = shenliu;
    Trial b(pool, neutral_id, enemy, 4982);
    deal_damage(&b.c, 0, 2000, DamageKind::TRUE_DMG, 1);
    auto& m = b.c.seerRobot[0].elfPets[1].soulmark_storage;
    require(b.hp() == 0 && b.c.forced_expel_pending[0] == 0 && !m.contains(sl::rescued),
            "invalid off-field rescue through " + std::to_string(enemy));
}

void shenliu_interrupted_rescue(const Roster& pool) {
    namespace sl = shenliu;
    Trial b(pool, neutral_id, neutral_id, 4982);
    bool saved = false;
    b.c.event_center_.register_watcher(EventType::EVENT_ATTACK_RESOLVED, 1, 0, 0, false,
        [&](BattleContext* c, const BattleEvent& e) {
            if (e.actor != 1) return;
            deal_damage(c, 0, 2000, DamageKind::TRUE_DMG, 1);
            saved = c->getPet(0).hp == 1 && c->forced_expel_pending[0] == 3;
            deal_damage(c, 0, 2000, DamageKind::TRUE_DMG, 1);
        }, WatcherScope::TEAM);
    b.turn(pass, 0);
    require(saved && b.hp() == 0 && b.c.currentState == State::CHOOSE_AFTER_DEATH,
            "expected rescue then KO before forced entry");
    b.submit(0, swap_to(2));
    require(b.pet().id == 3056 && !b.c.forced_expel_pending[0],
            "the replacement inherited the rescued ally's forced switch");
    // A newly activated suppression field cannot cancel the on-stage followup.
    b.c.block_offstage_to_onstage = true;
    b.c.ability_levels[1][0] = 2;
    b.turn(swap_to(1));
    require(b.pet().id == 4982 && !b.c.ability_levels[1][0] && sl::any(&b.c, 0),
            "the rescuer lost its entry effect on the ally's KO");
}

void shenliu_bench(const Roster& pool) {
    namespace sl = shenliu;
    Trial b(pool,neutral_id,neutral_id,4982);
    deal_damage(&b.c,0,2000,DamageKind::TRUE_DMG,1);
    require(b.hp()==1 && b.c.forced_expel_pending[0]==3,"save ally");
    b.turn();
    require(b.pet().id==4982, "named rescuer");
    require(sl::get(b.pet().soulmark_storage, sl::arrival) == 1,
            "an empty purge must not consume the rescue followup");
    b.turn(swap_to(2));
    b.c.ability_levels[1][0] = 2;
    b.turn(swap_to(1));
    require(sl::get(b.pet().soulmark_storage, sl::arrival) == 2 && !b.c.ability_levels[1][0],
            "rescue followup did not retry on re-entry");
    b.turn(swap_to(2));
    b.c.ability_levels[1][0] = 2;
    b.turn(swap_to(1));
    require(b.c.ability_levels[1][0] == 2, "successful followup repeated");
    Trial a(pool,4982,neutral_id,neutral_id,991,[](ElfPet& p){ p.skills[0]=Skills(29559); });
    a.turn(0);
    a.replace();
    require(a.c.is_immune(0,ImmunityType::ANOMALY,State::BATTLE_FIRST_SKILL_EFFECT,0),"144 immunity");
}

void butterfly_first_two(const Roster& pool) {
    Trial b(pool, 3716, 2724, neutral_id, 1);
    b.turn(0, 3);
    const int pp = b.pet(1).skills[3].pp;
    b.turn(2, 3);
    require(!b.c.has_active_abnormal_status(1, 7) && b.pet(1).skills[3].pp == pp-1,
            "349 first two turns must block 2160 fatigue");
    require(apply_anomaly(&b.c, 1, 7, 2, 0) == ApplyAnomalyResult::SUCCESS,
            "349 must expire before third action");
}

void true_bench_deduction(const Roster& pool) {
    Trial b(pool, 3550, 2724);
    b.large_target(1, 10000);
    b.c.ability_levels[1][0] = 2;
    auto& team = b.c.seerRobot[1].elfPets;
    for (int i = 2; i < 6; ++i) team[i].hp = 0;
    team[1].hp = 72;
    b.turn(0, pass);
    require(team[1].hp == 1, "1298 off-field damage did not leave 1 HP");
}

void gu_recovery(const Roster& pool, bool full) {
    Trial b(pool, 3516);
    b.large_target(1, 1000);
    diwang_plant_gu(&b.c, 1, 2);
    auto recover = [&] {
        heal_amount(&b.c, 1, 10);
        b.c.event_center_.drain(&b.c, b.c.roundCount);
    };
    if (full) {
        recover();
        require(b.hp(1) == 1000, "470 triggered on recovery at full HP");
        return;
    }
    b.pet().hp = 100;
    b.pet(1).hp = 300;
    b.c.currentState = State::BATTLE_ROUND_END;
    for (int expected : {270, 240, 250}) {
        recover();
        require(b.hp(1) == expected, "470 should trigger once per actual recovery");
    }
    b.c.currentState = State::BATTLE_ROUND_REDUCTION_NEW_ROUND_END;
    recover();
    require(b.hp(1) == 220, "470 did not start the next allowance after round debit");
    ++b.c.roundCount;
    b.c.currentState = State::BATTLE_ROUND_START;
    recover();
    recover();
    require(b.hp(1) == 200 && b.hp() == 260, "470 forgot the post-round recovery");
}

void gu_retention(const Roster& pool) {
    Trial b(pool, 3516, 2724);
    diwang_plant_gu(&b.c, 1, 1);
    b.pet().hp = 100;
    b.pet(1).hp = 1;
    heal_amount(&b.c, 1, 10);
    b.c.event_center_.drain(&b.c, b.c.roundCount);
    require(b.hp() == 110 && b.hp(1) == 1,
            "470 returned HP not taken, HP " + std::to_string(b.hp()) + "/" + std::to_string(b.hp(1)));
}

// Reference 127 and replies 38-40. Compare the skill actually being used
// with the fifth slot, including an absent or transformed fifth.
void sand_fifth_cap(const Roster& pool, bool direct) {
    for (int s : {0, 1}) for (int id : {2724, 4677, 4706}) {
        int t = 1 - s;
        Trial b(pool, s ? 4354 : id, s ? id : 4354);
        auto& c = b.c;
        b.large_target(t, 1000);
        c.currentState = State::BATTLE_ROUND_START;
        c.execute_registered_actions(t, State::BATTLE_ROUND_START);
        c.ws.restraint_view[s] = 1.0;
        c.roundChoice[s][0] = 1;
        c.roundChoice[s][1] = 0;
        if (direct) {
            if (id != 2724) continue;
            const int element[2] = {8, 0};
            // At full HP an early heal would be wasted, giving 750 instead.
            deal_attribute_damage(&c, t, 10000, element, s);
            require(b.hp(t) == 1000, "2079 direct damage recovery order, HP " + std::to_string(b.hp(t)));
            b.pet(t).hp = 250;
            deal_attribute_damage(&c, t, 10000, element, s);
            require(!b.hp(t), "2079 revived a defeated defender");
            continue;
        }
        for (int slot : {0, 4}) {
            if (id == 2724 && slot == 4) continue;
            c.roundChoice[s][1] = slot;
            auto& d = c.resolvedDamage;
            d = DamageSnapshot{};
            d.attackerId = s;
            d.defenderId = t;
            d.isRed = true;
            d.final = 2000;
            c.damage_pipeline_.run(&c, s, t, DamagePipeline::phase_bit(DamagePhase::CAP));
            require(d.final == (slot == 4 ? 500 : 250),
                    "2079 cap, id " + std::to_string(id) + " slot " + std::to_string(slot)
                    + " got " + std::to_string(d.final));
        }
    }
}

void true_siphon(const Roster& pool) {
    Trial sand(pool, 4354, 2724);
    sand.pet(1).hp = 1;
    sand.pet().hp = 50;
    sand.turn(3, pass);
    require(sand.hp(1) == 1 && sand.hp() == 50, "2354 took retained HP or healed from nothing");

    Trial b(pool, 4942, 2724);
    auto& ally = b.c.seerRobot[0].elfPets[1];
    b.pet().soulmark_storage[253320] = 520;
    ally.hp = 1;
    b.pet(1).hp = 43;
    b.turn(1, pass);
    require(b.hp(1) == 1 && ally.hp == 43, "2532 recovered the requested amount rather than HP lost: " +
            std::to_string(b.hp(1)) + "/" + std::to_string(ally.hp));
}

// Official 004 and the 101 HP Viers example in 059. Only the adjacent
// ally changes. Xuan must test the HP remaining after the target recovers.
void dragon_after_heal(const Roster& pool) {
    for (int side : {0, 1}) for (bool adjacent : {true, false}) {
        Trial b(pool, side ? 4000 : 4186, side ? 4186 : 4000);
        const int victim = 1-side;
        b.large_target(0, 1200);
        b.large_target(1, 1200);
        b.pet(victim).hp = 101;
        if (!adjacent) b.c.seerRobot[victim].elfPets[1].hp = 0;
        auto& move = b.pet(side).skills[0];
        move = Skills(10008);
        move.must_hit = true;
        move.power = 18;
        b.turn(side ? pass : 0, side ? 0 : pass);
        int red = b.c.resolvedDamage.final;
        require(1 < red && red < 101, "428 expected nonlethal red " + std::to_string(red));
        require(b.max_hp(side) == (adjacent ? 1200 : 1440)
                && b.hp(victim) == (adjacent ? 501 - red : 0),
                "428 priority " + std::to_string(side) + " adjacent " + std::to_string(adjacent)
                + " red " + std::to_string(red) + " hp " + std::to_string(b.hp(victim))
                + " cap " + std::to_string(b.max_hp(side)));
    }
}

void dragon_vs_retention(const Roster& pool) {
    for (int cover : {0, 1, 405}) {
        Trial b(pool, 4186, 2724);
        b.large_target(1, 405);
        const int before = b.max_hp();
        if (cover) b.pet(1).hood_bank_.add(0, cover, 777, 0);
        deal_damage(&b.c, 1, 405, DamageKind::FIXED, 0);
        b.c.event_center_.drain(&b.c, b.c.roundCount);
        require(b.max_hp() == (cover == 1 ? before * 6 / 5 : before),
                "428 confused retained HP and non-lethal HP, cover " + std::to_string(cover));
        if (cover != 1) require(b.hp(1) == (cover ? 405 : 1), "428 bypassed HP retention");
    }
}

void butterfly_lethal(const Roster& pool) {
    Trial b(pool, 2724);
    for (int round = 0; round < 2; ++round) {
        for (int hit = 0; hit < 2; ++hit) {
            deal_true_damage(&b.c, 0, b.hp()+50, 1);
            require(b.hp()==1, "349 must retain 1 HP on each lethal damage event");
        }
        require(b.count(EventType::EVENT_HEAL_RESTORED, 0)==0, "349 is not healing");
        b.turn();
    }
    deal_true_damage(&b.c, 0, 50, 1);
    require(b.hp()==0, "349 cannot keep preventing death after expiry");
}

void butterfly_bench(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 2724);
    b.pet().hp -= 110;
    int before = b.hp();
    b.c.event_center_.emit({EventType::EVENT_OPPONENT_DEFEATED,0,1});
    b.c.event_center_.drain(&b.c, b.c.roundCount);
    require(b.hp()==before, "349 cannot grant unrelated support healing from the bench");
    b.turn(swap_to(1));
    require(b.pet().id==2724, "349 first switch");
    deal_true_damage(&b.c, 0, b.hp(), 1);
    require(b.hp()==1, "349 reserve first visit needs damage protection");
    b.turn(swap_to(0));
    b.turn(swap_to(1));
    require(apply_anomaly(&b.c,0,7,1,1)==ApplyAnomalyResult::SUCCESS,
            "349 second visit cannot refresh immunity");
    deal_true_damage(&b.c, 0, b.hp(), 1);
    require(b.hp()==0, "349 second visit cannot refresh the lethal floor");
}

void butterfly_replacement(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 2724, 17);
    b.pet().hp = 1;
    b.turn(pass, 0);
    b.replace();
    require(b.pet().id==2724, "349 wrong replacement");
    for (int i = 0; i < 2; ++i) {
        require(apply_anomaly(&b.c,0,7,2,1)==ApplyAnomalyResult::TARGET_IMMUNE,
                "349 immunity needs two action rounds on replacement");
        b.turn(pass, 0);
        require(b.hp() > 0, "349 replacement should survive");
    }
    require(apply_anomaly(&b.c,0,7,2,1)==ApplyAnomalyResult::SUCCESS,
            "349 replacement immunity must expire");
}

void butterfly(const Roster& pool) {
    Trial b(pool, 2724);
    for (int side : {0, 1}) {
        const auto& blank = b.pet(side).skills[4];
        b.c.ignore_pp[side] = true;
        require(blank.id < 0 && !blank.skill_usable(&b.c, side)
                && blank.query_selectable(&b.c, side) == SkillSelectionResult::LOCKED,
                "ignore-PP activated empty slot");
        b.c.ignore_pp[side] = false;
    }
    b.large_target();
    b.turn(2);
    b.replace();
    for (int use = 0; use < 3; ++use) {
        b.turn(0);
        require(b.critical[0] == (use < 2) && b.certain[0] == (use < 2) && b.first[0] == (use < 2),
                "754 successor window #" + std::to_string(use) + " critical/certain/first " +
                std::to_string(b.critical[0]) + "/" + std::to_string(b.certain[0]) + "/" +
                std::to_string(b.first[0]) + " rolled " + std::to_string(b.c.crit_happened[0]));
    }
}

void torres(const Roster& pool) {
    Trial b(pool, 4887);
    b.large_target();
    b.turn(2);
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1) == 1, "1059 needs one control");
    b.replace();
    for (int use = 0; use < 3; ++use) {
        b.turn(0);
        require(b.priorities[0] == (use < 2 ? 2 : 1) && b.boosts[0] == (use < 2 ? 50 : 0),
                "1059 relay duration");
    }
}

void king_alliance(const Roster& pool) {
    // No King Alliance species is in the active pool. Only override the opponent's
    // numeric ID in the fixture. 王·萨格罗斯 is an explicit negative control.
    int baseline = -1;
    for (int uid : {3054, 3142, 3170, 3190, 3205, 3242}) {
        Trial b(pool, 3592);
        b.large_target();
        b.pet(1).id = uid;
        b.pet().skills[3].must_hit = true;
        b.turn(3);
        if (uid == 3054) baseline = b.boosts[0];  // same soul, same base bonus
        require(b.count(EventType::EVENT_ATTACK_RESOLVED, 1) == 1 &&
                b.boosts[0] == baseline + (uid == 3054 ? 0 : 50), "1063 target " + std::to_string(uid) +
                " resolved/bonus " + std::to_string(b.count(EventType::EVENT_ATTACK_RESOLVED, 1)) +
                "/" + std::to_string(b.boosts[0]));
    }
}

void arctic(const Roster& pool) {
    Trial b(pool, 3378);
    const int loss = b.max_hp(1) / 3;
    b.pet().hp -= loss + 1;
    const int before = b.hp();
    b.turn(pass, 1);
    require(b.hp() == before + loss && b.hp(1) == b.max_hp(1) - loss &&
            b.c.ws.skill_exec_result[1] == SkillExecResult::SKILL_INVALID, "975 attribute plus drain");
    b.turn(pass, 0);
    require(b.c.ws.skill_exec_result[1] == SkillExecResult::SKILL_INVALID, "975 next attack");
    b.turn(pass, 0);
    require(b.c.ws.skill_exec_result[1] == SkillExecResult::HIT && b.boosts[0] == 60, "975 expiry");
    for (int visit : {2, 3}) {
        b.turn(swap_to(1));
        b.turn(swap_to(0), 1);
        const auto result = b.c.ws.skill_exec_result[1];
        require((visit == 2) == (result == SkillExecResult::SKILL_INVALID), "975 charges");
    }
    b.turn(pass, 1);
    require(b.boosts[0] == 150, "975 permanent cap");
    Trial attack(pool, 3378);
    attack.turn(pass, 0);
    const auto& grants = attack.c.attack_boost_grants[0];
    require(grants.size() == 1 && grants.front().pct == 100, "975 attacker response");
    attack.turn(0);
    require(grants.empty(), "975 consumes once");
}

void thunder(const Roster& pool) {
    Trial alive(pool, 3406);
    alive.large_target();
    alive.pet(1).shield_bank_.add(0, 3000, 777, 0);
    alive.c.ability_levels[1][0] = 4;
    alive.c.ability_levels[1][3] = 2;
    alive.turn(0);
    require(alive.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 130) == 1, "1003 affected kinds");
    Trial b(pool, 3406);
    b.large_target();
    b.pet().hp = 100;
    b.c.ability_levels[0][2] = -2;
    b.pet(1).shield_bank_.add(0, 999, 777, 0);
    b.turn();
    require(b.hp() == b.max_hp() && b.c.ability_levels[0][2] == 0 &&
            b.pet(1).shield_bank_.total() == 0 && b.count(EventType::EVENT_HEAL_RESTORED, 0) == 1,
            "1003 first rescue");
    b.turn(1);
    require(b.priorities[0] == b.pet().skills[1].priority + 3, "1003 status consumes boost");
    b.turn(swap_to(1));
    b.turn(swap_to(0));
    for (int i = 0; i < 3; ++i) {
        b.turn(0);
        require(b.priorities[0] == b.pet().skills[0].priority + 1 + (i < 2 ? 3 : 0),
                "1003 count follows caster only");
    }
    b.pet().hp = 100;
    b.turn();
    require(b.hp() == 100, "1003 repeated rescue");
}

void ghost(const Roster& pool) {
    Trial low(pool, 4344);
    low.pet().hp = 100;
    low.turn();
    require(std::ranges::count(low.c.ability_levels[0], 1) == 3, "1928 low HP stat selection");
    Trial b(pool, 4344);
    require(b.hp() >= b.hp(1), "1928 normal HP setup");
    b.turn();
    require(std::ranges::count(b.c.ability_levels[0], 1) == 2, "1928 normal stat selection");
    b.large_target(1, 6000);
    b.turn(4);
    require(b.hp(1) == 5250, "1780 current HP or premature tick");
    b.replace();
    require(b.pet().shield_bank_.total() == 1000, "1780 shield cap");
    int start = b.hp(1);
    b.turn();
    const int tick = start - b.hp(1);
    require(tick > 0 && b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, tick) == 1, "1928 first tick");
    for (int use = 0; use < 4; ++use) {
        b.turn(0);
        require(b.priorities[0] == (use < 2 ? 3 : 1), "1780 counts skills not passes");
        require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, tick) == 1, "1928 tick duration");
    }
    start = b.hp(1);
    b.turn();
    require(b.hp(1) == start, "1928 expiry");
}

void trace(const Roster& pool) {
    Trial b(pool, 4502);
    b.large_target();
    // The loader caches base priority in a selection node. Raising the
    // display number alone would not change the priority actually consumed.
    b.pet().skills[0].must_hit = true;
    auto& foe = b.pet(1).skills[0];
    foe.must_hit = true;
    auto node = std::ranges::find_if(foe.selection_effects_,
        [](const auto& n) { return Skills::is_base_priority_effect(n.effect); });
    require(node != foe.selection_effects_.end(), "missing base priority node");
    foe.priority = node->effect.args.owned_int_args.at(2) = 6;
    node->effect.args.refresh_views();
    b.c.ability_levels[1][2] = 4;
    b.turn(0, 0);
    require(b.priorities[1] == 3 && b.pierced[0], "2106 first turn " + std::to_string(b.priorities[1]) + "/" + std::to_string(b.pierced[0]));
    b.turn(0, 0);
    require(b.priorities[1] == 6 && !b.pierced[0] &&
            b.count(EventType::EVENT_ATTACK_RESOLVED, 1) == 1,
            "2106 expiry priority/pierce/attacks " + std::to_string(b.priorities[1]) + "/" +
            std::to_string(b.pierced[0]) + "/" + std::to_string(b.count(EventType::EVENT_ATTACK_RESOLVED, 1)));
    b.turn(swap_to(1));
    b.turn(swap_to(0), 0);
    require(b.priorities[1] == 3, "2106 cap reopens after re-entry");
    b.pet().hp = 1;
    b.c.ability_levels[1][2] = 4;
    b.turn(pass, 0);
    require(b.hp() == 0 && b.c.ability_levels[1][2] == -4, "2106 death reversal");
}

void western(const Roster& pool) {
    Trial b(pool, 4636);
    b.large_target();
    b.pet().hp = 150;
    b.c.ability_levels[0][0] = -2;
    b.turn(pass, 1);
    require(b.hp() == 150 + b.max_hp() * 30 / 100 && b.c.ability_levels[0][0] == 2 &&
            b.boosts[0] == 0 && b.drops[0] == 0, "2242 reversal only");
    b.turn(pass, 1);
    require(b.boosts[0] == 50 && b.drops[0] == 25, "2242 neutral branch");
    b.pet().hp = 1;
    b.c.ability_levels[1][0] = 3;
    b.turn(pass, 0);
    require(b.c.ability_levels[1][0] == 0, "2242 death cleanse");
    b.replace();
    for (int i = 0; i < 4; ++i) {
        b.turn(0);
        require(b.critical[0] == (i < 3), "2242 team critical window");
    }
}

void borrow(const Roster& pool) {
    require(!Registries::bindings(Skills(10008)).contains(1538), "unrelated attack claims 1538");
    for (int id : {33903, 37964, 37118, 37524})
        require(Registries::bindings(Skills(id)).contains(1538), "missing borrow binding");
    auto actual = [&](int id, int slot, int physical, int special) {
        Trial b(pool, id);
        b.large_target();
        auto& stats = b.pet(1).numericalBase;
        stats[Stat::PHYSICAL_ATTACK] = physical;
        stats[Stat::SPECIAL_ATTACK] = special;
        b.pet(1).numericalProperties[Stat::PHYSICAL_ATTACK] = physical;
        b.pet(1).numericalProperties[Stat::SPECIAL_ATTACK] = special;
        b.pet().skills[slot].must_hit = true;
        b.turn(slot);
        require(b.count(EventType::EVENT_ATTACK_RESOLVED, 1) == 1 &&
                stats[Stat::PHYSICAL_ATTACK] == physical && stats[Stat::SPECIAL_ATTACK] == special,
                "1538 must not rewrite foe");
        return b.c.ws.raw_attack_damage[0];
    };
    for (const int id : {3983, 4680}) {
        const int slot = id == 3983 ? 4 : 3;
        const int low = actual(id, slot, 150, 150);
        const int a = actual(id, slot, 480, 150);
        const int b = actual(id, slot, 150, 480);
        require(a > low && a == b, "1538 attack choice " + std::to_string(id) + " " +
                std::to_string(low) + "/" + std::to_string(a) + "/" + std::to_string(b));
    }
}

void dragon_panel(const Roster& pool) {
    for (int side : {1, 0}) {
        Trial b(pool, side ? 4745 : 4921, side ? 4921 : 4745, 3056);
        constexpr int initial = 521 - 521 / 5;
        constexpr int marked = initial - initial * 60 / 100;
        require(b.max_hp(side) == marked && b.hp(side) == marked,
                "dragon must pay original HP cost before hunting mark");
        require(std::any_cast<int>(b.pet(side).soulmark_storage.at(252701)) == initial,
                "dragon records own reduced max HP before entries");
        Trial f(pool, side ? 4972 : 4921, side ? 4921 : 4972, 3056);
        require(f.max_hp(side) == initial && f.max_hp(1-side) == 381 + 381/5,
                "dragon compares opponent maximum against the same initial panel");
    }
    Trial bench(pool, neutral_id, neutral_id, 4921);
    auto& p = bench.c.seerRobot[0].elfPets[1];
    require(p.hp == 417 && std::any_cast<int>(p.soulmark_storage.at(252701)) == 417,
            "dragon in reserve pays the same amount once");
    bench.turn(swap_to(1));
    require(std::any_cast<int>(bench.pet().soulmark_storage.at(252701)) == 417,
            "dragon entering from reserve must not repay HP");
}

void xuan_panel(const Roster& pool) {
    for (int side : {1, 0}) {
        Trial b(pool, side ? 4921 : 4995, side ? 4995 : 4921, 3056);
        const int expected = 391 + (276+276) * 15 / 100;
        require(b.max_hp(side) == expected && b.hp(side) == expected,
                "dragon must see boosted turtle before comparing HP");
        require(b.pet(side).numericalProperties[Stat::SPEED] == 216,
                "turtle speed is excluded");
        Trial f(pool, side ? 4972 : 4995, side ? 4995 : 4972, 3056);
        require(f.hp(side) == 381 && f.max_hp(side) == expected,
                "health exchange must see boosted turtle");
    }
}

void outfit_panels(const Roster& pool) {
    Trial base(pool, neutral_id);
    const auto panel = base.pet().numericalBase;
    struct Choice { int suit; std::array<int, 6> add; };
    for (const auto& [id, delta] : std::array<Choice, 7>{{
            {365, {}}, {387, {}}, {429, {0, 0, 55, 55, 55, 105}},
            {446, {65, 65, 65, 65, 65, 65}}, {447, {0, 0, 0, 0, 60, 60}},
            {462, {60, 60, 0, 0, 80, 0}}, {476, {80, 80, 80, 80, 80, 100}}
        }}) {
        Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, {}, outfits(id, 0, 494));
        const std::array<int, 6> title{30, 30, 30, 30, 25, 40};
        require(b.c.active_suits[0] == std::vector<int>{id} && b.c.active_suits[1].empty(),
                "full set activation " + std::to_string(id));
        for (int i = 0; i < 6; ++i) {
            const auto k = static_cast<Stat>(i);
            int value = panel[k] + delta[i] + title[i];
            if (id == 387 && i < 2) value = value*110/100;
            require(b.pet().numericalBase[k] == value && b.pet().numericalProperties[k] == value
                    && b.pet(1).numericalBase[k] == panel[k],
                    "stat order or side leak " + std::to_string(id) + " #" + std::to_string(i));
        }
    }
}

void group_timing(const Roster& pool) {
    for (State phase : {State::BATTLE_FIRST_MOVER_DEATH, State::BATTLE_SECOND_MOVER_DEATH,
                         State::BATTLE_DEATH_TIMING}) {
        Trial b(pool, 4950);
        b.turn();
        b.c.currentState = phase;
        b.pet().hp = 0;
        const bool late = phase == State::BATTLE_DEATH_TIMING;
        const auto result = defeat_pet(&b.c, 0, 0, 1, late ? DefeatCause::EFFECT : DefeatCause::DAMAGE);
        require((result == DefeatResult::INTERCEPTED) == !late && (b.hp() > 0) == !late,
                "only action deaths can hand off the group lead");
    }
}

void group_attribute(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 4950);
    b.turn(swap_to(1));
    const int before = b.hp(1);
    deal_damage(&b.c, 0, 50, DamageKind::ATTRIBUTE, 1);
    b.c.event_center_.drain(&b.c, b.c.roundCount);
    require(b.hp(1) == before - 50, "Yu reflects attribute damage");
    deal_true_damage(&b.c, 0, 10, 1);
    b.c.event_center_.drain(&b.c, b.c.roundCount);
    require(b.hp(1) == before - 50, "Yu cannot reflect true damage");
}

void missed_dawn(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, {}, outfits(447, 447));
    b.large_target(1, 5000);
    b.pet(1).hp = 2000;
    b.pet().skills[0].must_hit = false;
    b.pet().skills[0].accuracy = 1;
    b.turn(0);
    require(b.count(EventType::EVENT_SKILL_INVALID, 1) == 1, "fixture must miss");
    require(b.count(EventType::EVENT_HEAL_RESTORED, 1, 200) == 1 &&
            b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 200) == 1 && b.hp(1) == 2000,
            "a missed attack still triggers both dawn effects exactly once");
}

void light_resistance(const Roster& pool) {
    const auto build = [](ElfPet& pet) {
        auto& r = pet.resistance;
        r.setControlSlot(0, 0, 55);
        r.setControlSlot(1, 8, 5);
        r.setUncontrolSlot(0, 2, 18);
        r.setCompleteImmunity(5);
    };
    Trial b(pool, neutral_id, neutral_id, 3056, 991, build, {}, outfits(476));
    b.large_target(0, 1000);
    b.pet().hp = 100;
    b.turn();
    require(b.pet().resistance.getControlSlot(0).second == 55, "476 must preserve configured slots");
    for (int hp : {400, 650}) {
        require(apply_anomaly(&b.c, 0, 0, 3, 1) == ApplyAnomalyResult::RESISTED_BY_RESISTANCE,
                "unique primary control becomes 100");
        require(b.hp() == hp, "476 must heal immediately, then decay by five percentage points");
        b.c.event_center_.drain(&b.c, b.c.roundCount);
        require(b.hp() == hp, "draining status events must not heal twice");
    }
    apply_anomaly(&b.c, 0, 8, 4, 1);
    require(b.c.abnormal_status_end_round[0][8] == b.c.roundCount + 2,
            "ordinary status cap for a non-winning slot");
    Trial tie(pool, neutral_id, neutral_id, 3056, 991, [build](ElfPet& p) {
        build(p);
        p.resistance.setControlSlot(0, 0, 100);
        p.resistance.setUncontrolSlot(0, 2, 100);
        p.resistance.setCompleteImmunity(100);
    }, {}, outfits(476));
    tie.turn();
    require(apply_anomaly(&tie.c, 0, 0, 3, 1) == ApplyAnomalyResult::SUCCESS,
            "two maxima across control and weakening slots mean no winning slot");
    require(tie.c.abnormal_status_end_round[0][0] == tie.c.roundCount + 2, "476 tied duration");
}

void royal_turns(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, {}, outfits(429));
    b.large_target(0, 1000);
    b.large_target(1);
    b.turn(0);
    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1) == 0, "no opening royal follow-up");
    b.turn(0);
    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 150) == 1, "royal quiet round follow-up");
}

void corrosion_turns(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, [](ElfPet& p) {
        p.resistance.setControlSlot(0, 0, 100);
    }, outfits(387));
    b.large_target(0);
    b.large_target(1, 1200);
    b.turn(pass, 0);
    b.turn();
    require(b.max_hp(1) == 1000, "387 failed paralysis on the next round takes one sixth");
}

void armor_rounding(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, {}, outfits(462));
    b.pet().hood_bank_.add(0, 300, 123, 0);
    b.large_target(1);
    b.turn(0);
    b.turn(0);
    require(b.boosts[0] == 80, "462 must count pre-existing cover on an unwounded entry");
}

void cloud_recovery(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, {}, outfits(446));
    b.large_target(0);
    b.large_target(1);
    b.pet(1).hp = 2000;
    b.pet().numericalBase[Stat::SPEED] = 999;
    b.pet().numericalProperties[Stat::SPEED] = 999;
    b.c.event_center_.register_watcher(EventType::EVENT_SKILL_USED, 0, 0, 0, false,
        [](BattleContext* c, const BattleEvent& e) {
            if (e.actor == 1) heal_amount(c, 1, 400);
        }, WatcherScope::TEAM);
    b.turn(0, 0);
    require(b.count(EventType::EVENT_HEAL_RESTORED, 1, 100) == 1 &&
            b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1) == 0,
            "446 suppresses later healing after a damaging critical");
    b.turn(0, 0);
    require(b.count(EventType::EVENT_HEAL_RESTORED, 1, 400) == 1 &&
            b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1) == 1,
            "446 non-critical adds one packet, healing restored next turn");
}

void royal_opening(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, {}, outfits(429));
    b.large_target(0, 1000);
    b.pet().hp = 500;
    b.large_target(1);
    b.turn(pass, 0);
    require(b.count(EventType::EVENT_HEAL_RESTORED, 0, 250) == 1 &&
            b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 300) == 1, "429 retaliation and entry recovery");
    b.turn(pass, 0);
    require(b.count(EventType::EVENT_HEAL_RESTORED, 0) == 0, "429 entry recovery only once");
}

void pink_rounding(const Roster& pool) {
    Trial b(pool, neutral_id);
    b.large_target(1);
    b.c.ws.eff_fixed_resist_pct[1] = 35;
    b.c.ws.eff_percent_resist_pct[1] = 35;
    for (auto kind : {DamageKind::FIXED, DamageKind::PERCENT_VALUE}) {
        const int before = b.hp(1);
        deal_pink_damage(&b.c, 1, 101, kind, 0);
        require(b.hp(1) == before - 66, "round only the prevented part of pink damage");
    }
}

void silver_moves(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, {}, outfits(365, 365));
    b.large_target(0);
    b.large_target(1);
    b.turn(0, 0);
    require(std::min(b.boosts[0], b.boosts[1]) == 30 && std::max(b.boosts[0], b.boosts[1]) == 60,
            "silver adds 30 plus another 30 for the actual first mover");
}

void cloud_moves(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, {}, outfits(446));
    b.large_target(1);
    b.turn(0);
    require(b.critical[0] && !b.critical[1], "cloud opening critical only for wearer");
    b.turn(0);
    require(!b.critical[0], "cloud critical must expire");
    b.turn(0, swap_to(1));
    require(b.critical[0], "opponent entering triggers cloud critical");
}

void zero_critical(const Roster& pool) {
    // Exact zeros in the SeerAPI skill rows differ from null on attributes.
    for (int move : {36696,37460,38319,38515,38624,38625,38626,38633,38634,38635,38676,38677}) {
        const Skills m(move);
        require(m.type!=SkillType::Attribute && m.critical_strike_rate==0.f,
                "explicit zero critical rate raised on " + std::to_string(move));
    }
    require(Skills(10008).critical_strike_rate == 6.25f &&
            Skills(38707).critical_strike_rate == 6.25f &&
            Skills(20017).critical_strike_rate == 0.f, "ordinary/attribute crit units changed");
    for (bool force : {false,true}) {
        Trial b(pool,neutral_id);
        b.large_target(1,10000);
        // 35784 has just 1395 (guaranteed crit when moving first). The
        // skill-use event would be too late to inject a pre-roll guarantee.
        auto& skill = b.pet().skills[0];
        skill = Skills(35784);
        skill.must_hit = true;
        skill.critical_strike_rate = 0;
        b.pet().numericalBase[Stat::SPEED] = b.pet().numericalProperties[Stat::SPEED] = force ? 999 : 1;
        b.turn(0,1);
        require(b.c.crit_happened[0]==force, "1395 guaranteed crit is independent of base chance");
    }
}

void wrath_blind(const Roster& pool) {
    // 1097 / 406. Only the second strike's blindness bypasses resistance.
    int applied = 0;
    for (unsigned seed = 1; seed <= 20; ++seed) {
        bool baseline = false;
        for (int defense : {0, 1, 2}) {
            Trial b(pool, 3291, neutral_id, neutral_id, seed);
            b.large_target(1, 30000);
            b.pet().on_stage_storage[90302] = 1;  // guarantee the extra strike, not its 50% proc
            b.pet().skills[3].must_hit = true;
            if (defense) b.pet(1).resistance.setUncontrolSlot(0, 20, 100);
            if (defense == 2) b.c.grant_immunity(1, ImmunityType::ANOMALY, coverage_all());
            b.turn(3);
            bool hit = b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 20) > 0;
            if (defense == 0) {
                baseline = hit;
                applied += int(hit);
            } else if (defense == 1) {
                require(hit == baseline, "1097 blindness changed under resistance");
            } else {
                require(!hit, "1097 unexpectedly pierced immunity");
            }
        }
    }
    require(applied > 0 && applied < 20, "1097 must still roll its chance");
    Trial normal(pool, neutral_id);
    normal.pet(1).resistance.setUncontrolSlot(0, 20, 100);
    apply_anomaly(&normal.c, 1, 20, 2, 0, 100);
    require(normal.count(EventType::EVENT_ANOMALY_APPLIED, 1, 20) == 0,
            "ordinary blindness bypassed resistance");
}

void star_moves(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, {}, outfits(447, 447));
    b.large_target(1);
    b.pet(1).hp = 2000;
    b.turn(0);
    require(b.boosts[0] == 20, "dawn above half");
    require(b.count(EventType::EVENT_HEAL_RESTORED, 1, 200) == 1 &&
            b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 200) == 1,
            "dawn heals and deals fixed damage once each");
}

void wing_moves(const Roster& pool) {
    Trial b(pool, neutral_id, neutral_id, 3056, 991, {}, {}, outfits(462));
    b.large_target(0, 1000);
    b.large_target(1);
    b.pet().hp = 400;
    b.turn(0);
    require(b.boosts[0] == 40 && b.pet().hood_bank_.total() == 300, "wing survival");
    b.turn(0);
    require(b.boosts[0] == 80 && b.pet().hood_bank_.total() == 300, "wing bonus on later turn");
}

void reserve_drones(const Roster& pool) {
    using I = NumericalPropertyIndex;
    Trial bench(pool, neutral_id, neutral_id, 4258);
    auto& p = bench.c.seerRobot[0].elfPets[1];
    auto& initial = bench.teams[0].elfPets[1];
    const int hp = initial.numericalBase[I::HP] + 40;
    require(p.hp == hp && p.numericalBase[I::HP] == hp,
            "4258 starts with five executors in reserve");
    for (int i = 0; i < 5; ++i) {
        auto key = static_cast<I>(i);
        require(p.numericalBase[key] == initial.numericalBase[key] + 40 &&
                p.numericalProperties[key] == initial.numericalProperties[key] + 40,
                "4258 adds eight points per executor exactly once");
    }
    bench.turn(swap_to(1));
    require(bench.max_hp() == hp, "4258 cannot add a second set on entry");
    Trial lead(pool, 4258);
    require(lead.max_hp() == hp, "4258 field and reserve use the same opening stats");
}

void protected_bench(const Roster& pool) {
    for (int side : {0, 1, 2}) {
        Trial b(pool, side==0 ? 3550 : (side==1 ? 4500 : neutral_id), side==0 ? 4500 : 3550,
                side==2 ? 4500 : 3056);
        for (int s : {0, 1}) for (int i=1; i<6; ++i) {
            auto& p = b.c.seerRobot[s].elfPets[i];
            require(p.hp == p.numericalBase[Stat::HP],
                    "off-field protection before first emperor punishment");
        }
    }
    Trial unguarded(pool, 3550, neutral_id);
    auto& ally = unguarded.c.seerRobot[1].elfPets[1];
    const int hp = ally.numericalBase[Stat::HP];
    require(ally.hp == hp - hp/3, "unguarded emperor punishment still resolves");
}

void glory(const Roster& pool) {
    // 299 changes the starting panel. Both leads must see it before a
    // temporary 4745 entry mark, regardless of position or the RNG seed.
    for (int hero : {1, 0}) {
        Trial b(pool, hero ? 4745 : 4800, hero ? 4800 : 4745, 3056);
        const int limit = 508 - 508 * 60 / 100;
        require(b.max_hp(hero) == limit && b.hp(hero) == limit,
                "2436 before hunting mark, side " + std::to_string(hero) + " got " +
                std::to_string(b.hp(hero)) + "/" + std::to_string(b.max_hp(hero)));
        b.turn();
        require(b.max_hp(hero) == 508, "2436 restored panel after mark expires");
    }
    // A teammate's soul mark no longer changes the fixed five-layer opening.
    for (int ally : {3434, 3507, 3584, 3766, 3797, 3806, 3816, 3840, 3941, 4521, 4663, 4972,
                     4163, 3406, 3532, 4001, 4657, 4716, 4938, 4946, 4982}) {
        Trial b(pool, 4800, neutral_id, ally);
        const auto& p = b.pet();
        require(std::any_cast<int>(p.soulmark_storage.at(kWujiYaoltKey)) == 5,
                "2436 fixed layers with teammate " + std::to_string(ally));
        require(p.hp == 508 && b.max_hp() == p.hp,
                "2436 current and maximum HP " + std::to_string(ally));
        require(p.numericalProperties[Stat::DEFENSE] == 323 &&
                p.numericalProperties[Stat::SPECIAL_DEFENSE] == 323 &&
                p.numericalProperties[Stat::SPEED] == 353,
                "2436 defense and speed " + std::to_string(ally));
    }
    for (int slot : {0, 1}) {
        Trial b(pool, slot ? neutral_id : 4800, neutral_id, slot ? 4800 : neutral_id);
        const auto& pet = b.c.seerRobot[0].elfPets[slot];
        require(pet.id == 4800 && std::any_cast<int>(pet.soulmark_storage.at(kWujiYaoltKey)) == 5,
                "2436 initial clean team");
    }
}

// Probe only: install one full official alternate on an otherwise plain
// subject after entry, without expanding the diagnostic protocol. Narrow
// unrelated sibling effects only when a specific term is under test.
void equip(Trial& b, int move, int slot = 0, int side = 0, int isolate = 0) {
    auto& skill = b.pet(side).skills[slot];
    skill = Skills(move);
    skill.must_hit = true;
    if (!isolate) return;
    bool found = false;
    for (auto& [branch, nodes] : skill.effectBranches) {
        std::erase_if(nodes, [isolate](const auto& node) { return node.effect.id != isolate; });
        found |= !nodes.empty();
    }
    require(found, "isolated term absent: " + std::to_string(isolate));
}

// SeerAPI effect_param 9: 0 = opponent, 1 = caster. The two attacks
// with 602 have different subjects. Do not infer a use from a locked choice.
void flame_response(const Roster& pool, bool status, bool purge = false) {
    Trial b(pool,neutral_id);
    b.large_target();
    equip(b,38707,0,0,status ? 607 : 602);
    b.turn(0);
    if (purge) require(break_round_effects(&b.c,0)==BreakResult::SUCCESS,"window not purgeable");
    b.turn(pass,status ? 1 : 0);
    const int amount = purge ? 0 : 1;
    require(b.c.ability_levels[0][1] == (status ? amount : 0) &&
            b.c.ability_levels[0][4] == (status ? amount : 0), "607 boost on opponent attribute");
    require(b.c.ability_levels[1][3] == (status ? 0 : -amount) &&
            b.c.ability_levels[1][4] == (status ? 2 : -amount), "602 drop on opponent attack");
    b.turn();
    b.turn(pass,status ? 1 : 0);
    require(b.c.ability_levels[0][1] == (status ? amount : 0) &&
            b.c.ability_levels[1][3] == (status ? 0 : -amount), "expired watcher fired");
}

void flame_departure(const Roster& pool) {
    Trial b(pool,neutral_id,neutral_id,3056);
    b.large_target();
    equip(b,38707,0,0,607);
    b.turn(0);
    b.turn(swap_to(1),1);
    require(b.c.ability_levels[0][1]==0 && b.c.ability_levels[0][4]==0,
            "newcomer inherited 607");
}

void own_attack_window(const Roster& pool) {
    Trial b(pool,neutral_id);
    b.large_target();
    equip(b,28407,1,0,602);
    b.turn(1);
    b.turn(pass,0);
    require(b.c.ability_levels[1][3]==0,"28407 watched enemy");
    b.turn(0);
    require(b.c.ability_levels[1][3]==-1 && b.c.ability_levels[1][4]==-1,
            "28407 failed to react to own attack");
}

// 005/061. Explicit immunity, reduction to zero and full absorption can
// give identical HP after a hit. Only "did not receive" includes all three.
void pink_predicate(const Roster& pool, int move, int term, int fallback, bool explicit_only) {
    for (int guard : {1, 2, 3}) {
        Trial b(pool, neutral_id);
        b.large_target(1,1200);
        equip(b,move,0,0,term);
        if (term == 1668) b.pet(1).skills[0].pp -= 2;
        if (term == 1737) b.pet().skills[1].pp -= 2;
        if (term == 2174) b.pet(1).skills[0].pp = 0;
        if (guard == 1) b.pet(1).hood_bank_.add(0, 2000, 777, 0);
        if (guard == 2) b.c.register_pink_damage_effect(PinkDamagePhase::REDUCE_EXTRA, 1,
            [](BattleContext* c,int side) {
                if (c->resolvedPink.target == side) c->resolvedPink.final = 0;
            });
        if (guard == 3) b.c.grant_immunity(1,ImmunityType::PINK_DAMAGE,coverage_all());
        b.turn(0);
        const int red = b.pet().skills[0].power > 0 ? b.c.resolvedDamage.final : 0;
        const int extra = explicit_only && guard != 3 ? 0 : fallback;
        require(b.hp(1) == 1200 - red - extra,
                std::to_string(move) + " guard " + std::to_string(guard) + " hp " + std::to_string(b.hp(1))
                + " red " + std::to_string(red) + " expected extra " + std::to_string(extra));
    }
}

// Official fixes 002, 003, 006. Interrupt a real skill with a lethal reaction,
// after its attack packet but before the confirmed-defeat gate.
void active_recovery_window(const Roster& pool, int term, int down) {
    Trial b(pool, neutral_id);
    b.large_target(0, 1200);
    b.large_target(1, 1200);
    if (term == 2630) {
        equip(b, 38663, 0, 0, term);
    } else {
        equip(b, term == 927 ? 29412 : 37513, 1, 0, term);
        b.turn(1);
        b.pet(1).hp = b.max_hp(1);
    }
    b.pet().hp = 100;
    b.pet().skills[0].must_hit = true;
    int red = -1;
    b.c.event_center_.register_watcher(EventType::EVENT_ATTACK_RESOLVED, 0, 0, 0, false,
        [&](BattleContext* ctx, const BattleEvent& e) {
            if (e.actor != 0) return;
            red = ctx->resolvedDamage.final;
            if (down & 1) ctx->getPet(0).hp = 0;
            if (down & 2) ctx->getPet(1).hp = 0;
        }, WatcherScope::TEAM);
    b.turn(0);
    const int credit = term == 927 ? 600 : term == 1674 ? 400 : red;
    require(red > 0 && red < 1200, "active recovery attack " + std::to_string(red));
    require(b.hp() == credit + ((down & 1) ? 0 : 100),
            "active heal " + std::to_string(credit) + " hp " + std::to_string(b.hp()));
    const int pink = term == 2630 ? 0 : credit;
    require(b.hp(1) == ((down & 2) ? 0 : 1200 - red - pink),
            "active heal damage " + std::to_string(b.hp(1)));
}

// SeerAPI 27437, glossary 313. A slower caster also gets the first tick
// immediately. The following four casts do not recast the guard.
void petrified_guard_window(const Roster& pool) {
    for (int foe : {3022, 3406}) {
        Trial b(pool, 4163, foe);
        b.large_target(1, 10000);
        b.turn(2, foe == 3022 ? 1 : 2);
        require(b.hp(1) == 9700, "guard did not deal 300 on cast");
        for (int n = 1; n <= 4; ++n) {
            b.turn(1);
            require(b.hp(1) == 10000 - 300 * std::min(n + 1, 4),
                    "guard tick " + std::to_string(n + 1) + " against " + std::to_string(foe));
        }
    }
    Trial idle(pool, 4163);
    idle.large_target();
    idle.turn(2);
    idle.turn();
    require(idle.hp(1) == 4700, "guard dealt damage without a cast");
}

void petrified_guard_damage(const Roster& pool) {
    for (int cover : {0, 100, 300, 400}) {
        Trial b(pool, 4163);
        b.large_target();
        b.pet(1).hood_bank_.add(0, cover, 777, 0);
        b.turn(2);
        const int damage = cover == 100 ? 200 : 300;
        require(b.hp(1) == 5000 - damage && b.pet(1).hood_bank_.total() == std::max(0, cover - 300),
                "guard fallback with cover " + std::to_string(cover));
    }
    Trial other(pool, 3986);
    other.large_target();
    equip(other, 27020, 0, 0, 1531);
    other.pet(1).hood_bank_.add(0, 300, 777, 0);
    other.turn(0);
    // 27020's short description says immunity. Its actual 1531 [..,300,0]
    // uses the same 未受到 condition as 27437, including a full cover.
    require(other.hp(1) == 4700 && other.pet(1).hood_bank_.total() == 0,
            "27020 failed to use the detailed 1531 full-cover condition");
}

void petrified_guard_immunity(const Roster& pool) {
    for (int move : {27020, 27437}) {
        Trial b(pool, 4163);
        b.large_target();
        equip(b, move, 0, 0, 1531);
        b.c.grant_immunity(1, ImmunityType::FIXED_DAMAGE, coverage_all(), 0, 3, 0, false,
                           EffectScope::ON_STAGE, 0, 777);
        b.turn(0);
        require(b.hp(1) == 4700, "fixed immunity without true damage " + std::to_string(move));
    }
}

// Glossaries 466 and 319. No hit, successful stone and blocked stone
// exercise three distinct paths, even when a shield takes all the red damage.
void petrified_guard_response(const Roster& pool) {
    for (int action : {pass, 20866, 10401}) {
        Trial b(pool, 4163);
        b.large_target();
        if (action != pass) equip(b, action, 0, 1);
        b.turn(2, action == pass ? pass : 0);
        require(b.c.has_active_abnormal_status(1, 9) == (action == 10401), "unexpected stone result");
        require(b.c.ability_levels[0][0] == 0, "guard boosted without a failed stone attempt");
    }
    for (int shield : {0, 500}) {
        Trial b(pool, 4163);
        b.large_target();
        equip(b, 10401, 0, 1);
        if (shield) b.pet().shield_bank_.add(0, shield, 777, 0);
        b.c.grant_immunity(1, ImmunityType::ANOMALY, coverage_all(), 0, 3, 0, false,
                           EffectScope::ON_STAGE, 0, 777);
        b.turn(2, 0);
        require(!b.c.has_active_abnormal_status(1, 9) && b.c.ability_levels[0][0] == 1 &&
                b.c.ability_levels[0][2] == 2, "blocked stone must boost once per hit");
    }
}

void chaos_eye_window(const Roster& pool) {
    for (bool skip : {false, true}) {
        Trial b(pool, 4163);
        b.large_target();
        equip(b, 34775);
        equip(b, 10401, 0, 1);
        b.turn(0, 0);
        require(b.hp() < b.max_hp(), "chaos eye reduced the incoming hit on its cast turn");
        const int hp = b.hp();
        b.turn(pass, skip ? pass : 0);
        require(b.hp() == hp, "chaos eye missing next-round reduction");
        b.turn(pass, 0);
        require(b.hp() < hp, "chaos eye persisted past the next round");
    }
    Trial swap(pool, 4163);
    swap.large_target();
    equip(swap, 34775);
    equip(swap, 10401, 0, 1);
    swap.turn(0);
    swap.turn(swap_to(1), 0);
    require(swap.hp() < swap.max_hp(), "chaos eye reduction transferred to a teammate");
}

// Glossaries 284 and 371–373. The shield is still stored while disabled.
void grip_shield_effects(const Roster& pool) {
    for (int tears : {2, 3}) {
        for (int move : {0, 1}) {
            Trial b(pool, 4163);
            b.large_target();
            b.pet().shield_bank_.add(0, 400, 777, 0);
            nutao_add_tears(&b.c, 1, tears);
            b.turn(move);
            require(b.pet().shield_bank_.total() == 400, "tears erased shield points");
            if (move == 0) {
                require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 280) == (tears < 3),
                        "unexpected soul drain under tears");
                if (tears == 3)
                    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 60) == 1 &&
                            !b.c.has_active_abnormal_status(1, 9), "unshielded soul branch");
            } else {
                require(b.c.ability_levels[0][0] == (tears < 3 ? 2 : 1), "shield boost under tears");
            }
        }
        Trial fifth(pool, 4163);
        fifth.large_target();
        fifth.turn(4);
        const int before = fifth.hp(1);
        nutao_add_tears(&fifth.c, 1, tears);
        require(consume_shield(&fifth.c, 0, 400) == 400, "missing fifth shield");
        fifth.c.event_center_.drain(&fifth.c, fifth.c.roundCount);
        require(before - fifth.hp(1) == (tears < 3 ? 200 : 0), "unexpected fifth shield break");
    }
}

// Isolate each recovery clause on a neutral, unmarked carrier. A real skill
// may also damage on hit, so that case checks the independent pink event.
void equal_recovery(const Roster& pool) {
    constexpr std::array wounds{0, 37, 600, 601, 1150};
    struct Expected {
        int move, term;
        std::array<int, 5> heal, debit;
    };
    constexpr std::array full{0,37,600,601,1150};
    constexpr std::array half{0,37,600,600,600};
    constexpr std::array third{0,37,400,400,400};
    constexpr std::array low_only{0,0,0,601,1150};
    constexpr std::array enhanced{0,37,400,601,800};
    const Expected checks[] = {
        {25605,1005,full,full}, {25534,1005,half,half},
        {25650,532,third,third}, {25171,1065,enhanced,enhanced},
        {28339,1875,full,full}, {29211,1695,half,{400,37,600,600,600}},
        {29456,927,full,low_only}, {29142,1239,full,low_only},
        {29012,2282,third,third},
        {29177,1927,{0,37,400,601,800},{400,400,400,800,800}},
        {32044,799,{0,37,300,600,600},{0,37,300,600,600}},
    };
    for (const auto& row : checks) {
        for (std::size_t i = 0; i < wounds.size(); ++i) {
            Trial b(pool,neutral_id);
            b.large_target(0,1200);
            b.large_target();
            equip(b,row.move,0,0,row.term);
            b.pet().hp -= wounds[i];
            b.turn(0);
            const auto tag = std::to_string(row.move) + " missing " + std::to_string(wounds[i]);
            require(b.hp() == 1200-wounds[i]+row.heal[i], "recovery credit " + tag);
            if (row.term == 799) {
                require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE,1) == int(row.debit[i]>0) &&
                        (!row.debit[i] || b.count(EventType::EVENT_TAKE_PINK_DAMAGE,1,row.debit[i]) == 1),
                        "distinct attack and pink packets " + tag);
            } else {
                require(5000-b.hp(1) == row.debit[i], "opponent debit " + tag);
            }
        }
    }
}

void recovery_clock(const Roster& pool) {
    for (auto [move,term,ticks] : {std::tuple{28339,1875,3}, {29177,1927,4},
                                  {29012,2282,4}, {25650,532,4}, {25171,1065,4}}) {
        Trial b(pool,neutral_id);
        b.large_target(0,1200);
        b.large_target();
        equip(b,move,0,0,term);
        for (int i=0; i<=ticks; ++i) {
            b.pet().hp = 1163;
            const int before = b.hp(1);
            b.turn(i ? 1 : 0);
            const int debit = term == 1927 ? 400 : 37;
            const auto tag = std::to_string(term) + " use " + std::to_string(i+1);
            require(b.hp() == (i==ticks ? 1163 : 1200), "time of recovery " + tag);
            require(before-b.hp(1) == (i==ticks ? 0 : debit), "time of damage " + tag);
        }
    }
}

void blade_fifth_gap(const Roster& pool) {
    // Missing fifth and a real fifth with zero PP must be distinguishable.
    for (int other : {neutral_id,2724}) {
        Trial b(pool,4903,other);
        b.large_target();
        const int base = b.pet().skills[1].priority;
        require(b.pet(1).skills[4].id <= 0, "expected absent fifth");
        b.turn(1);
        require(b.priorities[0]==base && !b.count(EventType::EVENT_ANOMALY_APPLIED,1) &&
                b.hp(1)==5000, "2476 cannot count sentinel PP as spent");
    }
    for (int gap : {0,1,2,3,4,5}) {
        Trial b(pool,4903);
        b.large_target();
        b.pet(1).skills[4] = Skills(38393);
        const int base = b.pet().skills[1].priority;
        b.pet(1).skills[4].pp = b.pet().skills[4].pp-gap;
        b.turn(1);
        const int marks = b.count(EventType::EVENT_ANOMALY_APPLIED,1);
        require(b.priorities[0]-base == gap && marks <= gap && (bool(marks)==bool(gap)),
                "2476 fifth PP difference controls priority and rolls");
        for (int end : b.c.abnormal_status_end_round[1]) {
            require(end <= 1, "2476 multiplying both count and duration");
        }
        require(5000-b.hp(1) <= gap*60*(base+gap>3 ? 2 : 1), "2477 excessive drain");
    }
}

void penetration(const Roster& pool) {
    for (const auto [move, pct] : {std::pair{26255, 20}, {29048, 24}, {38173, 25}}) {
        Trial b(pool, neutral_id);
        b.large_target();
        equip(b, move, 1, 0, 1304);
        b.turn(1);
        const int def = b.pet(1).numericalBase[Stat::DEFENSE];
        const int spd = b.pet(1).numericalBase[Stat::SPECIAL_DEFENSE];
        for (int i = 0; i < 3; ++i) {
            b.turn(0);
            int scale = i < 2 ? 100 - pct : 100;
            require(b.defense[0] == def * scale / 100 && b.sp_defense[0] == spd * scale / 100,
                    "1304 " + std::to_string(move) + " on turn +" + std::to_string(i + 1) +
                    " got " + std::to_string(b.defense[0]) + "/" + std::to_string(b.sp_defense[0]));
        }
    }
}


void views(const Roster& pool) {
    for (int term : {1767, 1874}) {
        auto value = [&](int level) {
            Trial b(pool, neutral_id);
            b.large_target();
            equip(b, 38451, 0, 0, term);
            const int s = term == 1767 ? 1 : 0, stat = term == 1767 ? 2 : 0;
            b.c.ability_levels[s][stat] = level;
            b.turn(0);
            require(b.c.ability_levels[s][stat] == level &&
                    b.c.ws.view_levels[s][stat] == level, "level leaked " + std::to_string(term));
            return b.c.ws.raw_attack_damage[0];
        };
        const int positive = value(3), neutral = value(0), negative = value(-3);
        require(positive == negative && neutral < positive, "as-if levels " + std::to_string(term) +
            " values " + std::to_string(positive) + "/" + std::to_string(neutral) + "/" +
            std::to_string(negative));
    }
}

void dispel(const Roster& pool) {
    for (int delay : {0, 4}) {
        Trial b(pool, neutral_id);
        b.large_target(0);
        equip(b, 28700);
        equip(b, 17226, 0, 1, 180);
        b.turn(0);
        for (int n = 0; n < delay; ++n) b.turn();
        b.turn(pass, 0);
        require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1) == int(!delay), "1400 purge once");
        for (const auto& e : b.events)
            if (e.type == EventType::EVENT_ANOMALY_APPLIED && e.target == 1)
                require(e.amount == 27, "wrong 1400 status " + std::to_string(e.amount));
    }
}

void stat_terms(const Roster& pool) {
    Trial b(pool, neutral_id);
    equip(b, 22663);
    b.pet().hp = 224;
    b.turn(0);
    require(b.hp() == 112 && b.c.ability_levels[0][0] == 2 && b.c.ability_levels[0][4] == 2,
            "137 current HP and attack/speed");
    Trial d(pool, neutral_id);
    d.large_target();
    equip(d, 16321);
    d.turn(0);
    require(d.c.ability_levels[1][5] == 0, "621 requires a dispel");
    d.c.ability_levels[1][1] = 3;
    d.turn(0);
    require(d.c.ability_levels[1][1] == 0 && d.c.ability_levels[1][5] == -2,
            "621 should drop accuracy");
}

void hp_terms(const Roster& pool) {
    Trial b(pool, neutral_id);
    b.large_target();
    equip(b, 30016);
    b.turn(0);
    require(b.hp(1) == 350 && b.max_hp(1) == 5000, "1051 current HP");
    b.pet(1).hp = 335;
    b.turn(0);
    require(b.hp(1) == 335, "1051 below threshold");
    Trial d(pool, neutral_id);
    d.large_target();
    equip(d, 26976);
    d.turn(0);
    require(d.hp(1) == 4920 && d.max_hp(1) == 4920 && d.hp() == 0 &&
            d.count(EventType::EVENT_DEATH, 0) == 1, "1518 max HP and KO");
}

void charge_combo(const Roster& pool) {
    for (auto [id, lo, normal, raised] : {std::array{33982, 1, 30, 60}, {36709, 10, 20, 30}}) {
        bool ever_raised = false;
        for (unsigned seed = 991; seed < 1039 && !ever_raised; ++seed) {
            for (int test : {0, 1}) {
                Trial b(pool, neutral_id, neutral_id, neutral_id, seed);
                b.large_target(1, 30000);
                equip(b, id);
                if (id == 33982) b.pet().soulmark_storage[1770001] = test * 3;
                else b.pet().skills[0].pp = 10 - test;
                b.turn(0);
                require(b.hits[0] >= lo && b.hits[0] <= (test ? raised : normal), "invalid combo");
                if (test && b.hits[0] > normal) ever_raised = true;
            }
        }
        require(ever_raised, "extra combo cap unreachable " + std::to_string(id));
    }
}

void high_hit(const Roster& pool) {
    for (int high : {0, 1}) {
        Trial b(pool, neutral_id);
        b.large_target();
        equip(b, 19815, 0, 0, 1006);
        b.pet().numericalBase[Stat::PHYSICAL_ATTACK] =
            b.pet().numericalProperties[Stat::PHYSICAL_ATTACK] = high ? 950 : 20;
        b.turn(0);
        require((b.c.ws.raw_attack_damage[0] > 300) == high, "1006 threshold control");
        // Round-start effects run after the following joint choice.
        // 936 uses the modern channel. Ancient 10 is a different path.
        equip(b, 28278, 0, 1, 936);
        b.turn(pass, 0);
        require(b.guarded[0] == high && b.count(EventType::EVENT_ANOMALY_APPLIED, 0) == 1 - high,
            "1006 shield high=" + std::to_string(high) + " immunity=" + std::to_string(b.guarded[0]) +
            " status=" + std::to_string(b.count(EventType::EVENT_ANOMALY_APPLIED, 0)) +
            " opponent attacks=" + std::to_string(b.count(EventType::EVENT_SKILL_USED, 0)));
        if (high) {
            b.turn(pass, 0);
            require(b.count(EventType::EVENT_ANOMALY_APPLIED, 0) == 1, "1006 expiry");
        }
    }
}

void control_sacrifice(const Roster& pool) {
    for (int guard : {0, 1}) {
        Trial b(pool, neutral_id);
        b.large_target();
        equip(b, 37317);
        if (guard) b.c.grant_immunity(1, ImmunityType::ANOMALY, coverage_all());
        b.turn(0);
        require(b.count(EventType::EVENT_DEATH, 0) == 1 && b.hp() == 0 &&
                b.count(EventType::EVENT_ATTACK_RESOLVED, 1) == 1 &&
                b.count(EventType::EVENT_ANOMALY_APPLIED, 1) == 1 - guard &&
                b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 2500) == guard,
                "1345 hit, sacrifice, control or fallback " + std::to_string(guard));
    }
}

int snow(Trial& b) {
    const auto it = b.c.plugin_storage.find(1730020);  // 2424, left team
    return it == b.c.plugin_storage.end() ? 0 : std::any_cast<int>(it->second);
}

void winter(const Roster& pool) {
    Trial b(pool, 4657);
    require(b.max_hp() == 477 && snow(b) == 0, "2424 must wait for the first round");
    for (int accrued : {4, 8, 12}) {
        b.turn();
        require(b.max_hp() == 477 - accrued && b.hp() == b.max_hp() && snow(b) == accrued &&
                b.pet().shield_bank_.quantity_of(2424) == accrued &&
                b.pet().hood_bank_.quantity_of(2424) == accrued,
                "2424 buildup " + std::to_string(accrued) + " hp/snow " +
                std::to_string(b.max_hp()) + "/" + std::to_string(snow(b)));
    }
    b.turn(swap_to(1));
    require(b.pet().id == neutral_id && snow(b) == 12, "484 off-stage stacks");
    equip(b, 36744, 0, 1, 1605);
    b.turn(pass, 0);
    // 36744 has two 1605 records. Warm snow must stop burn, never fear.
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 0, 2) == 0 &&
            b.count(EventType::EVENT_ANOMALY_APPLIED, 0, 6) == 1 && snow(b) == 0,
            "484 first burn events/snow=" + std::to_string(b.count(EventType::EVENT_ANOMALY_APPLIED, 0)) + "/" +
            std::to_string(snow(b)));
    b.turn(pass, 0);
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 0, 2) == 1, "484 empty pool");
    Trial d(pool, 4657);
    d.large_target(0, 12000);
    d.turn();
    equip(d, 36744, 0, 1, 1605);
    d.turn(pass, 0);
    // 12000 -> 11880 -> 11762. Each successful block consumes 50.
    require(snow(d) == 120 + 118 - 50, "484 cost");
}

void single_blade(const Roster& pool) {
    // Isolate each passive on a plain bar, without 2424 adding +50 to both.
    for (int move : {37429, 28764}) {
        const auto change = [move](ElfPet& p) {
            const std::array<int, 5> plain{10008, move, 20016, 10039, 20085};
            for (int i=0; i<5; ++i) p.skills[i]=Skills(plain[i]);
            p.skills[0].must_hit=true;
        };
        Trial fire(pool, 4657, neutral_id, neutral_id, 991, change);
        fire.large_target();
        fire.pet().shield_bank_.add(0, 300, 777, 0);
        require(fire.pet().skills[1].pp==0, "carried blade cannot be cast");
        fire.turn(0);
        require(fire.boosts[0] == (move == 37429 ? 50 : 0), "single fire blade " + std::to_string(move));
        Trial ice(pool, 4657, neutral_id, neutral_id, 991, change);
        ice.pet().hood_bank_.add(0, 300, 777, 0);
        ice.pet(1).skills[0].must_hit=true;
        ice.turn(pass, 0);
        require(ice.drops[0] == (move == 28764 ? 50 : 0), "single ice blade " + std::to_string(move));
    }
}

void blades(const Roster& pool) {
    for (int both : {0, 1}) {
        auto change = [both](ElfPet& p) {
            if (both) {
                p.skills[1] = Skills(37429);  // 2190 [1]
                p.skills[2] = Skills(28764);  // 2190 [2]
            }
        };
        Trial b(pool, 4657, neutral_id, neutral_id, 991, change);
        b.large_target();
        require(!b.pet().skills[0].must_hit, "2197 control must rely on a conditional grant");
        b.turn(0);
        require(b.certain[0] && b.boosts[0] == 50, "2254 / 2197 with both=" + std::to_string(both) +
                " must hit / bonus " + std::to_string(b.certain[0]) + "/" + std::to_string(b.boosts[0]));
        Trial d(pool, 4657, neutral_id, neutral_id, 991, change);
        d.pet(1).skills[0].must_hit = true;
        d.turn(pass, 0);
        require(d.drops[0] == 50, "2254 response with both=" + std::to_string(both));
    }
}

void wuwei(const Roster& pool) {
    Trial b(pool, 4661);
    b.turn();
    require(b.pet().skills[1].pp == 0 && b.pet(1).skills[0].pp == 28, "2190[4] first pass");
    b.turn();
    require(b.pet(1).skills[0].pp == 28, "2190[4] cannot spend PP twice");
    Trial d(pool, 4661);
    d.pet().hp -= 1;
    d.turn();
    require(d.pet().skills[3].pp == 0, "2190[6] missing HP");
    d.turn(pass, 0);
    require(d.priorities[1] == -1, "2190[6] priority");
    d.turn(pass, 0);
    require(d.priorities[1] == 1, "2190[6] expiry");
    Trial z(pool, 4661);
    z.large_target();
    z.turn(4);
    require(z.pet().skills[4].pp == 0 && z.pet(1).skills[0].pp == 29 &&
            z.pet().skills[1].pp == 2 && z.c.ws.skill_exec_result[0] == SkillExecResult::HIT,
            "2260 PP before triggered 2190=" + std::to_string(z.pet(1).skills[0].pp) + "/" +
            std::to_string(z.pet().skills[1].pp) + "/" + std::to_string(int(z.c.ws.skill_exec_result[0])));
}

// The catalog admits one version per species. In a separate test copy,
// load an earlier effect_icon row belonging to that same species. Strip
// sibling carry effects and use plain test attacks/attributes. This never
// changes the catalog or its selected version.
Trial::Arrange historical(int eid) {
    return [eid](ElfPet& p) {
        auto& db = official_data::OfficialDataStore::instance().repository();
        auto rows = db.load_soul_mark_displays_by_monster(p.id);
        auto pick = std::ranges::find_if(rows, [eid](const auto& x) { return x.effect_id == eid; });
        require(pick != rows.end() && p.soulMark.id != eid, "expected a prior soul");
        p.soulMark = SoulMark(eid, "historical", "", EffectArgs(pick->args));
        p.soulMark.kind_tags = pick->kind_tags;
        p.soulMark.monster_id = p.id;
        require(p.soulMark.has_program_, "historical soul has no program");
        const std::array<int, 5> plain{10008, 20017, 20016, 10039, 20085};
        for (int i = 0; i < 5; ++i) p.skills[i] = Skills(plain[i]);
        p.skills[0].must_hit = true;
    };
}

void jasmine_selection(const Roster& pool) {
    Trial b(pool, 3613, neutral_id, neutral_id, 43, historical(1191));
    b.large_target(0, 4000);
    std::vector<std::array<bool,2>> seen;
    b.c.event_center_.register_watcher(EventType::EVENT_SKILL_USED, 0, 0, 0, false,
        [&seen](BattleContext* c, const BattleEvent& e) {
            if (e.actor == 1) seen.push_back({
                c->is_immune(0, ImmunityType::ANOMALY, State::BATTLE_FIRST_SKILL_EFFECT, 7),
                c->is_immune(0, ImmunityType::STAT_DROP, State::BATTLE_FIRST_SKILL_EFFECT)});
        },WatcherScope::TEAM);
    b.turn(pass, 1);
    b.turn(pass, 0);
    require(seen == std::vector<std::array<bool,2>>{{true,true},{false,false}},
            "1191 needs both immunities only on an attribute selection");
    require(std::ranges::count_if(b.pet(1).skills,[](const auto& s) {return s.id>0 && s.pp==0;})==1,
            "1191 only erases one usable bar on attack selection");
}

void jasmine_handoff(const Roster& pool) {
    Trial b(pool, 3613, neutral_id, neutral_id, 43, historical(1191));
    const int hp = b.c.seerRobot[0].elfPets[1].hp;
    b.pet().hp=1;
    b.turn(pass, 0);
    b.replace();
    require(b.pet().shield_bank_.total()==500 && b.pet().hood_bank_.total()==500,
            "1191 successor needs both shields");
    require(b.max_hp()==hp && b.hp()==hp, "1191 borrowed upgraded maximum HP");
    require(apply_anomaly(&b.c,0,7,2,1)==ApplyAnomalyResult::TARGET_IMMUNE &&
            apply_anomaly(&b.c,0,7,2,1)==ApplyAnomalyResult::SUCCESS,
            "1191 successor needs exactly one immunity charge");
    Trial swapped(pool, 3613, neutral_id, neutral_id, 43, historical(1191));
    swapped.turn(swap_to(1));
    require(swapped.pet().shield_bank_.empty() && swapped.pet().hood_bank_.empty(),
            "1191 must not grant protection on voluntary switch");
}

void old_sand_repeat(const Roster& pool) {
    Trial b(pool, 4354, neutral_id, neutral_id, 37, historical(1938));
    b.turn(1,1);
    require(!b.c.is_immune(0,ImmunityType::ANOMALY,State::BATTLE_FIRST_SKILL_EFFECT,7),
            "1938 first use has no previous type");
    b.turn(1,2);
    require(apply_anomaly(&b.c,0,7,2,1)==ApplyAnomalyResult::TARGET_IMMUNE &&
            apply_anomaly(&b.c,0,7,2,1)==ApplyAnomalyResult::SUCCESS,
            "1938 repeated type must grant one immunity");
}

void old_sand_low(const Roster& pool) {
    Trial b(pool, 4354, neutral_id, neutral_id, 37, historical(1938));
    b.large_target(0,4000);
    b.pet().hp=2000;
    b.turn(1,1);
    b.pet().hp=1999;
    b.turn(1,1);
    require(b.pet_priorities[0]==0, "1938 half is not below half");
    b.pet().hp=4000;
    b.turn(1,1);
    require(b.pet_priorities[0]==2, "1938 low grants priority on the following round");
    b.turn(1,1);
    require(b.pet_priorities[0]==0, "1938 priority expired");
}

void old_sand_purge(const Roster& pool) {
    for (bool low : {false,true}) {
        Trial b(pool, 4354, neutral_id, neutral_id, 37, historical(1938));
        b.large_target(0, 6000);
        b.turn(1,1);
        b.pet().hp=low ? 1000 : 6000;
        equip(b,38707,0,1,602);
        b.turn(1,0);
        require(b.c.has_round_effects(1)!=low, "1938 changed type only purges below half");
    }
    Trial left(pool,4354,neutral_id,neutral_id,37,historical(1938));
    left.turn(1,1);
    left.turn(swap_to(1));
    left.turn(swap_to(0));
    left.turn(1,1);
    require(apply_anomaly(&left.c,0,7,2,1)==ApplyAnomalyResult::SUCCESS,
            "1938 previous visit cannot supply a matching type");
}

void old_sand_dust(const Roster& pool) {
    for (bool attack : {true,false}) {
        Trial b(pool, 4354, neutral_id, neutral_id, 37, historical(1938));
        b.large_target(0,4000);
        b.large_target(1,4000);
        b.turn(1,0);
        b.turn(1,1);
        b.pet().skills[3].pp=1;
        b.turn(attack?0:1,1);
        // 10008 电光火石 already contributes +1. Check the extra point independently.
        require(b.pet_priorities[0]==(attack?2:0) && b.boosts[0]==(attack?80:0) &&
                b.pet().skills[3].pp==(attack?3:1),
                "1938 next attack needs priority, 80% damage and two PP: " +
                std::to_string(attack) + " priority " + std::to_string(b.pet_priorities[0]) +
                " boost " + std::to_string(b.boosts[0]) + " pp " + std::to_string(b.pet().skills[3].pp) +
                " round " + std::to_string(b.c.roundCount));
        b.turn(0,1);
        require(b.pet_priorities[0]==1 && b.boosts[0]==0 && b.pet().skills[3].pp==(attack?3:1),
                "1938 dust must expire even without attacking");
    }
}

void old_oscar(const Roster& pool) {
    Trial b(pool, 3425, neutral_id, neutral_id, 991, historical(1024));
    b.large_target();
    b.turn(0);
    require(b.boosts[0] == 0, "1024 first");
    b.pet().hp = 40;
    b.turn(0);
    require(b.boosts[0] == 50 && b.hp() == 40 + b.c.ws.round_taken_attack_damage[1],
            "1024 doubled drain and historical boost");
}

void old_knight(const Roster& pool) {
    Trial b(pool, 3631, neutral_id, neutral_id, 991, historical(1207));
    b.large_target();
    b.large_target(0);
    b.pet().hp -= 600;
    equip(b, 10008, 0, 1);
    b.pet(1).skills[0].critical_strike_rate = 100.0f;
    b.turn(pass, 0);
    require(b.hp() == 4700 && b.hp(1) < 4700, "1207 reflected attack and drain " + std::to_string(b.hp()) +
            "/" + std::to_string(b.hp(1)) + " raw " + std::to_string(b.c.ws.raw_attack_damage[1]) +
            " critical " + std::to_string(b.c.crit_happened[1]));
    b.turn(0);
    require(b.priorities[0] == b.pet().skills[0].priority + 3, "1207 next priority");
}

void old_steed(const Roster& pool) {
    bool saw_up = false, saw_down = false;
    for (unsigned seed = 1; seed <= 24 && !(saw_up && saw_down); ++seed) {
        Trial b(pool, 3670, neutral_id, neutral_id, seed, historical(1245));
        b.large_target();
        b.turn(0);
        const bool up = std::ranges::count(b.c.ability_levels[0], 1) == 6;
        const bool down = std::ranges::count(b.c.ability_levels[1], -1) == 6;
        require(up != down && b.critical[0] == down, "1245 exclusive roll");
        saw_up |= up;
        saw_down |= down;
    }
    require(saw_up && saw_down, "1245 both branches");
}

void old_shadows(const Roster& pool) {
    Trial b(pool, 3716, neutral_id, neutral_id, 991, historical(1292));
    b.large_target();
    b.pet().hp -= 33;
    b.turn(0);
    require(b.hp() == b.max_hp() && b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 33) == 1,
            "1292 capped recovery");
    require(b.pet().on_stage_storage.contains(1750003), "1292 physical barrier");
    b.turn(1);
    require(b.pet().on_stage_storage.contains(1750004), "1292 special barrier");
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1) == 0, "1292 no extra fatigue");
}

void old_giant(const Roster& pool) {
    Trial b(pool, 4525, neutral_id, neutral_id, 991, historical(2120));
    b.large_target();
    b.pet().hp -= 55;
    b.turn(0);
    require(b.certain[0] && b.hp() == b.max_hp(), "2120 hit + heal");
    b.pet(1).hp = 1;
    b.pet().hp = 20;
    b.turn(0);
    require(b.hp() == b.max_hp() && b.pet().skills[0].pp == b.pet().skills[0].maxPP,
            "2120 reset on KO");
}

void old_flame(const Roster& pool) {
    Trial b(pool, 4589, neutral_id, neutral_id, 991, historical(2190));
    require(b.c.has_any_active_abnormal_status(1), "2190 burn at entry");
    b.large_target();
    b.pet().hp -= 100;
    b.turn(0);
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1, int(AbnormalStatusId::Blind)) &&
            !b.count(EventType::EVENT_HEAL_RESTORED, 0), "2190 blind without upgraded drain");
}

void old_fire(const Roster& pool) {
    Trial b(pool, 3407, neutral_id, neutral_id, 991, historical(1007));
    b.large_target(0, 7000);
    b.large_target();
    b.turn(0);
    require(b.priorities[0] == b.pet().skills[0].priority + 1 && b.boosts[0] == 50, "1007 advantage");
    b.pet().hp = 400;
    b.turn();
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 0) == 1 &&
            b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 2) == 1, "1007 paralysis then burn");
}

void old_wound(const Roster& pool) {
    Trial b(pool, 3432, neutral_id, neutral_id, 991, historical(1031));
    b.large_target();
    b.pet().hp = 10;
    b.turn(0);
    require(b.boosts[0] == 100 && b.priorities[0] == b.pet().skills[0].priority + 1 &&
            b.hp() == 10 + b.c.ws.round_taken_attack_damage[1] / 2, "1031 low health");
    b.pet().hp = b.max_hp();
    b.turn();
    b.turn(0);
    require(b.guarded[0] && !b.boosts[0], "1031 recovery window");
}

void old_earth(const Roster& pool) {
    Trial b(pool, 3516, neutral_id, neutral_id, 991, historical(1113));
    b.large_target(1, 1200);
    b.pet().hp -= 50;
    b.turn();
    require(b.hp() == b.max_hp() && b.hp(1) == 800 && b.pet().shield_bank_.total() == 400,
            "1113 drain and shield");
    b.c.ability_levels[0][1] = 1;
    b.turn();
    require(b.hp(1) == 800 && b.pet().shield_bank_.total() == 400, "1113 shield cap");
}

void old_guard(const Roster& pool) {
    Trial b(pool, 3524, neutral_id, neutral_id, 991, historical(1116));
    b.large_target();
    require(b.pet().shield_bank_.total() == 600, "1116 full roster");
    b.turn(0);
    require(b.critical[0], "1116 first critical");
    b.turn(0);
    require(!b.critical[0] && b.priorities[0] == 1 + b.pet().skills[0].priority, "1116 repeat");
    b.pet().hp -= 23;
    b.turn(1);
    require(b.hp() == b.max_hp() && b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 23) == 1,
            "1116 changed move capped by loss");
}

void old_shura(const Roster& pool) {
    Trial b(pool, 3592, neutral_id, neutral_id, 991, historical(1173));
    b.large_target();
    b.turn(0);
    require(b.priorities[0] == 2 + b.pet().skills[0].priority, "1173 full");
    b.pet().hp -= 50;
    b.turn(0);
    require(b.boosts[0] == 50 && b.critical[0], "1173 next critical");
    b.pet(1).hp = 1;
    b.turn(0);
    require(b.c.currentState == State::CHOOSE_AFTER_DEATH, "1173 target KO");
    b.submit(1, swap_to(1));
    require(b.hp(1) == b.max_hp(1) - b.max_hp(1) / 3 && b.hp() == b.max_hp(), "1173 drain successor");
}

void old_speed(const Roster& pool) {
    Trial b(pool, 3705, neutral_id, neutral_id, 991, historical(1284));
    b.large_target();
    int speed = b.pet().numericalBase[Stat::SPEED];
    b.turn(0);
    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, speed / 2) == 1, "1284 first speed");
    equip(b, 10008, 0, 1);
    b.turn(1, 0);
    b.turn(0);
    require(b.priorities[0] == b.pet().skills[0].priority + 2, "1284 delayed priority");
}

void old_tide(const Roster& pool) {
    Trial b(pool, 3740, neutral_id, neutral_id, 991, historical(1316));
    b.large_target();
    b.pet().hp -= 37;
    require(b.pet().shield_bank_.total() == 400, "1316 entry shield");
    for (int i = 1; i <= 5; ++i) {
        b.turn(0);
        require(b.priorities[0] == 1 + b.pet().skills[0].priority &&
                b.boosts[0] == std::min(100, i * 25), "1316 stack");
        if (i == 1) require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 37) == 1 &&
                             b.hp() == b.max_hp(), "1316 fixed chip");
    }
}

void old_rider(const Roster& pool) {
    Trial b(pool, 3766, neutral_id, neutral_id, 991, historical(1344));
    b.large_target(1, 1200);
    b.c.grant_immunity(1, ImmunityType::ANOMALY, coverage_all());
    b.pet().hp -= 20;
    b.turn(0);
    require(b.hp() == b.max_hp() && b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 300) == 1,
            "1344 failed fear drains quarter");
    b.turn(1);
    require(!b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1), "1344 attribute excluded");
}

void old_frost(const Roster& pool) {
    Trial b(pool, 3886, neutral_id, neutral_id, 991, historical(1473));
    b.large_target(0);
    b.large_target();
    equip(b, 10008, 0, 1);
    b.turn(pass, 0);
    const int received = b.max_hp() - b.hp();
    require(received > 0 && b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, received) == 1,
            "1473 modest hit reflection");
    b.c.ability_levels[1][1] = 2;
    b.turn(0);
    require(b.pierced[0] && b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 15) == 1,
            "1473 ignore levels and freeze " + std::to_string(b.pierced[0]) + "/" +
            std::to_string(b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 15)) + "/" +
            std::to_string(b.c.ability_levels[1][1]));
}

void old_seed(const Roster& pool) {
    Trial b(pool, 3941, neutral_id, neutral_id, 991, historical(1539));
    b.large_target(1,1200);
    b.pet().hp = 70;
    b.c.grant_immunity(1, ImmunityType::ANOMALY, coverage_all());
    b.turn();
    require(b.hp(1) == 800 && b.hp() == std::min(470, b.max_hp()), "1539 failed fear");
    add_mark(b.pet(1).marks,116,"seed",1);
    b.pet(1).hp = 1;
    b.turn(0);
    require(b.c.currentState == State::CHOOSE_AFTER_DEATH, "1539 KO");
    b.submit(1, swap_to(1));
    require(std::ranges::count_if(b.pet(1).skills, [](const auto& k) {
                return k.id > 0 && k.pp == 0;
            }) == 2, "1539 two separate slots");
}

void old_fury(const Roster& pool) {
    Trial b(pool, 3994, neutral_id, neutral_id, 991, historical(1590));
    b.large_target();
    b.turn(0);
    const int hit = b.c.ws.round_taken_attack_damage[1];
    require(b.critical[0] && b.boosts[0] == 100 && hit > 0 &&
            b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, hit/2) == 1, "1590 first summon");
    b.pet().hp = b.max_hp() - (b.max_hp()/2 + 30);
    const int lost = b.max_hp()-b.hp();
    b.turn(0);
    require(!b.critical[0] && !b.boosts[0] &&
            b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, lost) == 1, "1590 low and first");
}

void old_bolt(const Roster& pool) {
    Trial b(pool, 4004, neutral_id, neutral_id, 991, historical(1596));
    b.large_target();
    b.turn(1);
    require(!b.count(EventType::EVENT_ANOMALY_APPLIED, 1), "1596 no consumption by attribute");
    b.turn(0);
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 0) == 1 && b.boosts[0] >= 50 &&
            b.boosts[0] <= 100, "1596 paralysis and random bonus");
}

void old_lion(const Roster& pool) {
    Trial b(pool, 4125, neutral_id, neutral_id, 991, historical(1715));
    b.large_target();
    b.c.grant_immunity(1, ImmunityType::ANOMALY, coverage_all());
    b.turn(0);
    b.turn(0);
    require(b.boosts[0] >= 50 && b.boosts[0] <= 100 &&
            b.priorities[0] == 1 + b.pet().skills[0].priority, "1715 same type");
    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, b.max_hp(1)/3) == 1,
            "1715 resisted random status");
    b.pet().hp -= 30;
    b.turn(1);
    require(!b.boosts[0] && b.hp() == b.max_hp(), "1715 changed type");
    Trial control(pool,4125,neutral_id,neutral_id,991,historical(1715));
    equip(control,20085,0,1);
    control.turn(pass,0);
    require(control.c.has_any_active_abnormal_status(0),"1715 paralysis precondition");
    control.turn();
    require(control.pet().shield_bank_.quantity_of(1715)==control.max_hp()/3 &&
            std::ranges::count_if(control.pet(1).skills,[](const auto& m){return m.id>0 && !m.pp;})==1,
            "1715 round shield or PP");
    control.turn(swap_to(1));
    require(control.c.seerRobot[0].elfPets[0].shield_bank_.quantity_of(1715)==0,
            "1715 leaked shield after exit");
}

void old_fortress(const Roster& pool) {
    Trial b(pool, 4186, neutral_id, neutral_id, 991, historical(1778));
    require(b.pet().shield_bank_.total() == 750, "1778 five live teammates");
    equip(b, 10008, 0, 1);
    b.large_target();
    b.turn(pass, 0);
    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1) == 1 ||
            b.pet(1).skills[1].pp < b.pet(1).skills[1].maxPP, "1778 reaction");
    equip(b, 20085, 0, 1);
    b.turn(pass, 0);
    require(b.c.has_any_active_abnormal_status(0), "1778 paralysis precondition");
    b.pet().hp -= 80;
    b.turn();
    require(b.hp() == b.max_hp(), "1778 end heal");
}

void old_ember(const Roster& pool) {
    Trial b(pool, 4246, neutral_id, neutral_id, 991, historical(1833));
    b.large_target(1, 1500);
    b.pet().hp -= 60;
    const int before = b.hp();
    b.turn(0);
    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 500) == 1 &&
            b.hp() == before, "1833 extra damage without upgraded healing");
}

void penalty(const Roster& pool) {
    for (int id : {10032, 10179, 10930, 10997, 13100, 36384}) {
        Trial b(pool, neutral_id);
        b.large_target(1, 10000);
        equip(b, id);
        const auto& skill = b.pet().skills[0];
        const bool physical = skill.type == SkillType::Physical;
        const int base = skill.power;
        for (int i = 0; i < 6; ++i) b.c.ability_levels[1][i] = i + 1;
        b.turn(0);
        require(b.power[0] == base + (physical ? 80 : 120), "35 type " + std::to_string(id)
            + " base " + std::to_string(base) + " actual " + std::to_string(b.power[0]));
        for (auto& value : b.c.ability_levels[1]) value = -1;
        b.turn(0);
        require(b.power[0] == base && skill.power == base, "35 did not reset");
    }
}

void self_destruct(const Roster& pool) {
    for (int hp : {900, 190, 1}) {
        Trial b(pool, neutral_id);
        b.large_target(1, hp);
        equip(b, 12009);
        b.turn(0);
        const int left = b.hp(1);
        require(hp <= 250 ? left == 1 : left >= hp-300 && left <= hp-250,
                "112 nonlethal " + std::to_string(left));
        b.replace();
    }
}

void coin_loss(const Roster& pool) {
    bool self = false, target = false;
    for (unsigned seed=1;seed<25 && !(self && target);++seed) {
        Trial b(pool, neutral_id, neutral_id, neutral_id, seed);
        b.large_target(0, 1200);
        b.large_target(1, 1000);
        equip(b, 28438);
        b.turn(0);
        const bool a = b.hp()==900 && b.hp(1)==1000;
        const bool z = b.hp()==1200 && b.hp(1)==750;
        require(a != z, "120 one target per use");
        self |= a;
        target |= z;
    }
    require(self && target, "120 both targets");
}

void temporary_wild(const Roster& pool) {
    Trial b(pool, neutral_id);
    b.large_target(1, 9000);
    equip(b, 33806, 0, 0, 1516);
    equip(b, 10008, 1);
    b.turn(0);
    require(b.boosts[0] == 0 && b.max_hp(1) == 9000, "1516 not on current attack");
    for (int i=1;i<=4;++i) {
        b.turn(1);
        require(b.priorities[0] == b.pet().skills[1].priority + (i<=3) &&
                b.boosts[0] == (i<=3 ? 50 : 0) && b.max_hp(1)==9000-20*std::min(i,3),
                "1516 next three attacks " + std::to_string(i) + " " +
                std::to_string(b.priorities[0]) + "/" + std::to_string(b.boosts[0]) +
                "/" + std::to_string(b.max_hp(1)));
    }
}

void no_stone(const Roster& pool) {
    for (int item : {0,1100001,1100105,1100106}) {
        Trial b(pool, neutral_id);
        b.large_target();
        equip(b,37291);
        if (item) b.pet(1).skills[3].id=item;  // isolated SeerAPI skill_stone item
        b.turn(0);
        require(b.boosts[0] == ((item==1100001 || item==1100105) ? 0 : 100), "1744 item boundary");
    }
}

void posthumous(const Roster& pool) {
    for (int move : {36820,36826}) {
        Trial b(pool,neutral_id);
        b.large_target(1,5000);
        equip(b,move,0,0,2071);
        equip(b,10008,0,1);
        equip(b,20027,1,1);
        b.turn(0);
        b.pet(1).hp = 1100;
        b.turn(pass,1);
        require(b.hp(1) == 3600, "2071 early suppression");
        b.pet().hp=1;
        b.turn(pass,0);
        b.replace();
        const int count=move==36820 ? 3 : 1;
        for(int i=0;i<=count;++i) {
            b.turn(pass,1);
            require(b.hp(1) == (i<count ? 3600 : 5000), "2071 charges " + std::to_string(i));
        }
    }
}

void tunnel(const Roster& pool) {
    Trial b(pool,neutral_id);
    b.large_target(0,9000);
    b.large_target();
    equip(b,37640);
    b.turn(0);
    for(int i=0;i<6;++i) {
        const bool touched = i==0 || i==1 || i==4;
        require(b.c.ability_levels[1][i] == (touched?-2:0),"646 exact stat " + std::to_string(i));
    }
}

void butterfly_wings(const Roster& pool) {
    Trial d(pool,neutral_id);
    d.large_target(0,100);
    d.large_target(1,220);
    equip(d,17227);
    d.turn(0);
    require(!d.hp() && d.hp(1)==1 && d.count(EventType::EVENT_ANOMALY_APPLIED,1,6)==1,
            "755 lethal floor and fear");
    for(bool high : {true,false}) {
        Trial b(pool,neutral_id);
        b.large_target(0,high?6000:2000);
        b.large_target();
        equip(b,17227);
        b.turn(0);
        const int loss=5000-b.hp(1);
        require(high ? b.hp()==1 && loss>=250 && loss<=350 :
                       b.hp()==0 && loss>=300 && loss<=400,"755 HP branch");
    }
}

void cold_sacrifice(const Roster& pool) {
    for(bool immune : {false,true}) {
        Trial b(pool,neutral_id);
        b.large_target();
        const int half = b.max_hp()/2;
        if (immune) b.c.grant_immunity(1,ImmunityType::ANOMALY,coverage_all());
        equip(b,35181);
        b.turn(0);
        require(!b.hp() && (immune ? b.hp(1)==5000-half :
                b.count(EventType::EVENT_ANOMALY_APPLIED,1,15)==1),"1698 sacrifice and fallback");
    }
}

void fifth_locks(const Roster& pool) {
    for (int id : {4500,4871}) {
        Trial b(pool,id);
        auto legal=[&]() {
            return std::ranges::any_of(menu(b.c,0),[](const Json& a) {
                return a.at("type")=="skill" && a.at("slot")==4;
            });
        };
        require(!legal(), "unexpected initial fifth");
        if (id==4500) {
            for(int move : {10008,20085,20016}) {
                require(!legal(), "1995 premature");
                equip(b,move,0,1);
                b.turn(pass,0);
            }
        } else {
            equip(b,10007,0,1);
            b.turn(pass,0);
            require(!legal(), "2417 premature");
            b.turn(pass,0);
            require(b.pet().elementalAttributes[0]==15, "2479 two 10% attempts");
        }
        require(legal(),"locked after prerequisites " + std::to_string(id));
        const int expected=b.pet().skills[4].id;
        b.turn(4);
        require(std::ranges::any_of(b.events,[=](const BattleEvent& e) {
            return e.type==EventType::EVENT_SKILL_USED && e.actor==0 && e.skill_id==expected;
        }), "unlocked fifth not cast");
    }
}

void knight_duel(const Roster& pool) {
    Trial b(pool,4911);
    b.large_target();
    auto last=[&](int id) {
        return std::ranges::any_of(b.events,[=](const BattleEvent& e) {
            return e.type==EventType::EVENT_SKILL_USED && e.actor==0 && e.skill_id==id;
        });
    };
    const int pp=b.pet().skills[0].pp, fifth=b.pet().skills[4].pp;
    b.turn(0);
    require(last(38419) && b.pet().skills[0].pp==pp && b.pet().skills[4].pp==fifth-1,
            "524 substitution and actual slot cost");
    b.turn(0);
    require(last(38417), "524 consumed once");
}

void power_elements(const Roster& pool) {
    Trial b(pool,4661);
    b.large_target();
    auto& who=b.pet();
    b.pet(1).elementalAttributes[0]=who.elementalAttributes[0];
    b.pet(1).elementalAttributes[1]=who.elementalAttributes[1];
    b.turn(4);
    require(b.power[0]==170, "179 same primary type " + std::to_string(b.power[0]));
}

void threshold(const Roster& pool) {
    for(int hp : {259,260}) {
        Trial b(pool,neutral_id);
        b.large_target(1,hp);
        equip(b,24639,0,0,456);
        b.turn(0);
        require(b.hp(1)==(hp<260?0:260),"456 strict threshold");
    }
}

void first_toll(const Roster& pool) {
    Trial b(pool,neutral_id);
    b.large_target();
    equip(b,32996);
    int before=b.pet(1).skills[1].pp;
    b.turn(0);
    require(b.pet(1).skills[1].pp==before-1, "700 first");
    equip(b,10008,0,1);
    b.turn(0,0);
    require(b.pet(1).skills[1].pp==before-1, "700 later");
}

void second_clear(const Roster& pool) {
    Trial b(pool,neutral_id);
    b.large_target();
    b.large_target(0);
    equip(b,33978,0,0,1083);
    equip(b,28700,1,1);
    equip(b,10008,0,1);
    b.turn(pass,1);
    b.turn(0,0);
    require(b.count(EventType::EVENT_ANOMALY_APPLIED,0,27)==1,"1083 later triggers purge");
}

void chain_status(const Roster& pool) {
    Trial b(pool,neutral_id);
    equip(b,28603,0,0,1248);
    equip(b,20085,1);
    b.turn(0);
    require(b.count(EventType::EVENT_ANOMALY_APPLIED,1)==0,"1248 requires condition");
    b.turn(1);
    b.turn(0);
    require(b.count(EventType::EVENT_ANOMALY_APPLIED,1,1)==1,"1248 extra poison");
}

void no_status(const Roster& pool) {
    Trial b(pool,neutral_id);
    b.large_target(1,9000);
    b.pet().hp -= 26;
    equip(b,31273,0,0,1257);
    b.turn(0);
    require(b.hp()==b.max_hp() && b.count(EventType::EVENT_TAKE_PINK_DAMAGE,1,3000)==1,
            "1257 no status");
    equip(b,20085,1);
    b.turn(1);
    b.turn(0);
    require(!b.count(EventType::EVENT_TAKE_PINK_DAMAGE,1),"1257 guard");
}

#include "learnset.inc"

void instant_ko(const Roster& pool) {
    Trial strong(pool,4942,neutral_id,neutral_id,991,{},learnset::instant_kill_trait);
    require(strong.pet().skills[3].accuracy==0,"ice base accuracy");
    strong.turn(3);
    require(strong.hp(1)==0 && strong.hp()>0 &&
            strong.c.ws.skill_exec_result[0]==SkillExecResult::HIT,"ice kill");
    Trial plain(pool,4942);
    plain.turn(3);
    require(plain.hp()==0 && plain.hp(1)>0,"ice miss");
    require(std::ranges::count_if(plain.pet(1).skills,
                [](const auto& m){return m.id>0 && !m.pp;})==3 &&
            std::ranges::count(plain.c.ability_levels[1],-1)==6,
            "ice miss PP and levels");
    plain.replace();
}

void star_flowers(const Roster& pool) {
    Trial miss(pool,4364);
    miss.pet().hp=10;
    require(miss.pet().skills[4].accuracy==0,"flower base accuracy");
    miss.turn(4);
    require(miss.hp()==10+2*(miss.max_hp()/3) && miss.c.ws.skill_exec_result[0]==SkillExecResult::SKILL_INVALID,
            "flower invalid refund: " + std::to_string(miss.hp()));
    Trial grant(pool,4364);
    grant.large_target();
    grant.pet().skills[4].must_hit=true;  // isolate the conditional hit branch
    grant.turn(4);
    require(grant.c.ws.skill_exec_result[0]==SkillExecResult::HIT &&
            grant.count(EventType::EVENT_ANOMALY_APPLIED,1)>0,"flower forced paralysis");
}

void resonator(const Roster& pool) {
    Trial b(pool,4816);
    b.large_target();
    b.turn(0);
    require(b.c.ws.skill_exec_result[0]==SkillExecResult::SKILL_INVALID,"first move must be sealed");
    b.turn(4);
    require(b.c.ws.skill_exec_result[0]==SkillExecResult::HIT,"fifth clears seal");
    b.turn(0);
    require(b.c.ws.skill_exec_result[0]==SkillExecResult::HIT,"normal attack after shutdown");
}

void critical_guard(const Roster& pool) {
    Trial b(pool, neutral_id);
    b.large_target(0);
    equip(b, 34482);
    equip(b, 10008, 0, 1);
    b.pet(1).skills[0].critical_strike_rate = 100.0f;
    b.turn(0);
    const int original = b.hp();
    b.turn(pass, 0);
    require(b.c.crit_happened[1], "662 control must produce a critical hit");
    require(b.hp() == original, "662 should protect against a critical attack, lost " +
            std::to_string(original - b.hp()));
    for (int i = 0; i < 2; ++i) b.turn(pass, 0);
    require(b.hp() < original, "662 protection outlasted the stated duration");
}

void critical_only(const Roster& pool) {
    Trial b(pool, neutral_id);
    b.large_target(0);
    equip(b, 34482);
    equip(b, 10008, 0, 1);
    b.pet(1).skills[0].critical_strike_rate = 0;
    b.turn(0);
    require(!b.c.is_immune(0, ImmunityType::INSTANT_KILL, State::BATTLE_FIRST_SKILL_EFFECT),
            "662 incorrectly prevents instant KO");
    const int hp = b.hp();
    b.turn(pass, 0);
    require(!b.c.crit_happened[1] && b.hp() < hp, "662 should allow a normal hit");
}

void packed_stats(const Roster& pool) {
    Trial b(pool, neutral_id);
    equip(b, 20269);
    b.turn(0);
    for (int i = 0; i != 6; ++i)
        require(b.c.ability_levels[0][i] == (i == 5 ? 0 : 1),
                "20269 unlisted level at " + std::to_string(i) + " changed to " +
                std::to_string(b.c.ability_levels[0][i]));
    Trial p(pool, neutral_id);
    equip(p, 25763);
    p.turn(0);
    require(p.c.ability_levels[0][1] == 2 && p.c.ability_levels[0][2] == 1 &&
            p.c.ability_levels[0][3] == 0, "25763 independent stage gains");
}

void self_stat_drops(const Roster& pool) {
    Trial b(pool, neutral_id);
    equip(b, 28310, 0, 0, 4);
    b.turn(0);
    require(b.c.ability_levels[0][4] == -2 && b.c.ability_levels[1][4] == 0,
            "28310 lowers the user's speed");
}

void critical_combo(const Roster& pool) {
    Trial b(pool, neutral_id);
    b.large_target(0);
    equip(b, 34482);
    equip(b, 10022, 0, 1);
    b.pet(1).skills[0].critical_strike_rate = 100.0f;
    b.turn(0);
    b.turn(pass, 0);
    require(b.hits[1] >= 2 && b.hp() == 5000, "critical damage in a combo");
}

void critical_purge(const Roster& pool) {
    for (bool switched : {false, true}) {
        Trial b(pool, neutral_id);
        b.large_target(0);
        equip(b, 34482);
        equip(b, 17226, 0, 1, 180);
        equip(b, 10008, 1, 1);
        b.pet(1).skills[1].critical_strike_rate = 100.0f;
        b.turn(0);
        if (switched) b.turn(swap_to(1), 1);
        else {
            b.turn(pass, 0);
            b.turn(pass, 1);
        }
        require(b.c.crit_happened[1] && b.hp() < b.max_hp(),
                switched ? "guard leaked to reserve" : "purged guard remained active");
    }
}

void counter_combo(const Roster& pool) {
    for (bool guard : {false, true}) {
        Trial b(pool, neutral_id);
        b.large_target(0);
        b.large_target();
        equip(b, 36609, 0, 0, 642);
        equip(b, 34482, 1);
        equip(b, 10022, 0, 1);
        b.pet(1).skills[0].critical_strike_rate = 100.0f;
        b.pet().numericalProperties[Stat::SPEED] = b.pet().numericalBase[Stat::SPEED] = 999;
        b.turn(0);
        const int before = b.hp(1);
        b.turn(guard ? 1 : pass, 0);
        require(b.hits[1] >= 2 && (b.hp() == 5000) == guard, "642 control");
        require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 300) == 1, std::string("642 ") + (guard ? "blocked" : "normal") +
                " combo return " + std::to_string(before - b.hp(1)));
    }
}

void counter_expiry(const Roster& pool) {
    for (int mode = 0; mode < 4; ++mode) {
        Trial b(pool, neutral_id);
        b.large_target(0);
        b.large_target();
        equip(b, 36609, 0, 0, 642);
        equip(b, 10008, 0, 1);
        equip(b, 17226, 1, 1, 180);
        b.turn(0);
        if (mode == 0) {
            auto& hit = b.pet(1).skills[0];
            hit.must_hit = false;
            hit.accuracy = 1;
        }
        if (mode == 1) b.turn(pass, 1);
        if (mode == 2) for (int i = 0; i < 3; ++i) b.turn();
        if (mode == 3) {
            b.turn(0);
        }
        b.turn(pass, 0);
        if (mode == 0) require(b.c.ws.skill_exec_result[1] != SkillExecResult::HIT, "642 miss control");
        require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 300) == (mode == 3),
                "642 miss, purge, expiry, or refresh " + std::to_string(mode));
    }
}

void future_orders(const Roster& pool) {
    Trial b(pool, 4604);
    b.large_target();
    b.pet().numericalProperties[Stat::SPEED] = b.pet().numericalBase[Stat::SPEED] = 900;
    b.pet().hp = 100;
    const int power = b.pet().skills[0].power;
    require(power > 0, "1809 move should have power");
    b.pet(1).shield_bank_.add(0, 500, 777, 0);
    b.c.ability_levels[1][1] = 4;
    b.c.ability_levels[1][3] = 4;
    b.pet().skills[0].pp = 0;
    for (int i = 1; i <= 4; ++i) {
        b.pet().hp = 100;
        b.turn(0);
        require(b.c.ws.skill_exec_result[0] == SkillExecResult::HIT && b.certain[0] &&
                b.priorities[0] == b.pet().skills[0].priority + 1,
                "1809 speed, PP or accuracy");
        require(b.hp() == 100 + std::min(3, i) * power,
                "1809 rolling amount at " + std::to_string(i) + " observed " +
                std::to_string(b.hp() - 100) + " base " + std::to_string(power));
        if (i == 1) require(b.pierced[0] && b.pet(1).shield_bank_.total() == 500, "1809 defenses");
    }
}

void fire_restore(const Roster& pool) {
    Trial b(pool, 4875);
    b.large_target();
    b.pet().hp -= 77;
    b.turn();
    require(b.hp() == b.max_hp() && b.hp(1) == 4923 && !b.pet().shield_bank_.total(),
            "2062 return actual restored HP");
    b.turn();
    require(b.pet().shield_bank_.total() == b.max_hp() / 3 && b.hp(1) == 4923,
            "2062 empty heal should give shield");
    equip(b, 10008, 0, 1);
    b.turn(pass, 0);
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 2) == 1, "2062 burn attack user");
}

// 2584 creates a passive off-stage source, not a seventh selectable slot.
// Use divisible HP to avoid deciding a pending independent rounding issue.
void extra_star(const Roster& pool, int blocked) {
    Trial b(pool,4950);
    b.large_target(0,800);
    b.pet().hp=300;
    b.c.extra_spirits[0].push_back({88,blocked==4 ? ExtraSpiritState::VANISHED :
                                  ExtraSpiritState::ALIVE,2584,0,0});
    if (blocked==1) b.c.block_offstage_to_onstage=true;
    if (blocked==2) b.c.plugin_storage[kGaiaShield2574Key]=b.c.roundCount+1;
    if (blocked==3) shenliu::complete(&b.c,1,1);
    equip(b,10008);
    b.turn(0);
    require(b.hp()==(blocked ? 300 : 500), "2584 offstage recovery got "+std::to_string(b.hp()));
    require(b.c.settlement_alive_count(0)==6, "2584 counted toward settlement");
}

void extra_skeleton(const Roster& pool) {
    Trial b(pool, 3847);
    auto shells = [&]() {
        return std::ranges::count_if(b.c.extra_spirits[0], [](const auto& x) {
            return x.source_effect_id == 2526 && x.state == ExtraSpiritState::DEAD;
        });
    };
    require(shells() == 1, "2526 opening");
    b.turn(swap_to(1));
    b.turn(swap_to(0));
    require(shells() == 1, "2526 duplicate without a real corpse");
    b.turn(swap_to(1));
    b.c.seerRobot[1].elfPets[2].hp = 0;
    b.turn(swap_to(0));
    require(shells() == 2, "2526 use one fallen reserve");
    b.turn(swap_to(1));
    b.turn(swap_to(0));
    require(shells() == 2, "2526 reuse of a vanished reserve");
}

void relic_counter(const Roster& pool) {
    Trial b(pool, 3847);
    b.large_target(0);
    equip(b, 10008);
    equip(b, 10008, 0, 1);
    b.turn(pass, 0);
    require(4700 < b.hp() && b.hp() < 5000, "1620 low damage control");
    b.turn(0);
    require(b.boosts[0] == 100 && b.priorities[0] == 1 + b.pet().skills[0].priority, "1620 one round bonus dmg/priority " +
                std::to_string(b.boosts[0]) + "/" + std::to_string(b.priorities[0]));
    b.turn(0);
    require(!b.boosts[0] && b.priorities[0] == b.pet().skills[0].priority, "1620 expired bonus");
}

void crit_cancel(const Roster& pool) {
    for (bool sure : {true, false}) for (bool crit : {false, true}) {
        Trial b(pool, neutral_id);
        b.large_target(0);
        equip(b, 36264, 0, 0, 675);
        equip(b, 10008, 0, 1);
        auto& atk = b.pet(1).skills[0];
        atk.must_hit = sure;
        atk.critical_strike_rate = crit ? 100.0f : 0.0f;
        b.turn(0);
        b.turn(pass, 0);
        require(b.c.crit_happened[1] == crit && (b.hp() == 5000) == (crit && !sure),
                "675 ordinary, critical or certain hit");
        if (crit && !sure) require(b.c.ws.skill_exec_result[1] == SkillExecResult::SKILL_INVALID,
                                   "675 should invalidate the attack");
    }
}

void sender_miss(const Roster& pool) {
    for (bool late : {true, false}) {
        Trial b(pool, neutral_id);
        b.large_target(0);
        b.large_target(1);
        equip(b, 37862, 0, 0, 721);
        equip(b, 10022, 0, 1);
        b.pet().numericalBase[Stat::SPEED] = late ? 30 : 990;
        b.pet().numericalProperties[Stat::SPEED] = late ? 30 : 990;
        b.pet(1).skills[0].must_hit = false;
        b.pet(1).skills[0].accuracy = 100;
        b.turn(0, 0);
        auto first = std::ranges::find_if(b.events, [](const auto& e) {
            return e.type == EventType::EVENT_SKILL_USED;
        });
        require(first != b.events.end() && first->actor == int(late), "721 turn order");
        for (int t = 0; t < 3; ++t) {
            int before = b.hp();
            b.turn(pass, 0);
            require((b.hp() == before) == (late && t < 2), "721 late/t/loss/order " + std::to_string(late) +
                    "/" + std::to_string(t) + "/" + std::to_string(before-b.hp()) +
                    "/" + std::to_string(b.priorities[0]) + "/" + std::to_string(static_cast<int>(b.c.ws.skill_exec_result[1])));
        }
    }
}

void damage_stack(const Roster& pool) {
    Trial b(pool, neutral_id);
    b.large_target();
    equip(b, 37551, 0, 0, 829);
    b.turn(0);
    int first = (5000 - b.hp(1)) / 3;
    require(first > 0 && !b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1), "829 initial");
    const int before = b.hp(1);
    b.turn(0);
    const int second = (before - b.hp(1) - first) / 3;
    for (int expected : {first + second, first + second, second, 0}) {
        const int prior = b.hp(1);
        b.turn();
        require(prior - b.hp(1) == expected, "829 independent timers " +
                std::to_string(prior - b.hp(1)) + "/" + std::to_string(expected));
    }
}

void boost_ladder(const Roster& pool) {
    Trial b(pool, neutral_id);
    equip(b, 24559, 0, 0, 730);
    b.turn(0);
    for (int t = 0; t <= 4; ++t) {
        if (t) b.turn();
        for (int i = 0; i < 6; ++i)
            require(b.c.ability_levels[0][i] == ((i == 0 || i == 4) ? std::min(t, 3) : 0),
                    "730 delayed " + std::to_string(t) + "/" + std::to_string(i));
    }
}

void drain_return(const Roster& pool) {
    Trial b(pool, neutral_id);
    b.large_target(0);
    b.large_target();
    b.pet().hp = 500;
    equip(b, 28505, 0, 0, 153);
    equip(b, 10008, 1);
    b.turn(0);
    const int initial = b.hp(), before = b.hp(1);
    b.turn(1);
    require(b.hp() > initial && b.hp() - initial == before - b.hp(1),
            "153 damage to HP " + std::to_string(b.hp() - initial) + "/" +
            std::to_string(before - b.hp(1)));
}

void heal_on_cast(const Roster& pool) {
    Trial b(pool, neutral_id);
    b.large_target(0);
    equip(b, 29190, 0, 0, 615);
    equip(b, 20017, 1);
    b.turn(0);
    b.pet().hp = 2500;
    b.turn(1);
    require(b.hp() == 2900, "615 equality");
    b.pet().hp = 2499;
    b.turn(1);
    require(b.hp() == 5000, "615 low HP");
}

void cleanse_penalty(const Roster& pool) {
    for (int levels : {0, 1}) {
        Trial b(pool, neutral_id);
        b.large_target();
        equip(b, 38509, 0, 0, 759);
        b.c.ability_levels[1][0] = levels;
        b.pet().numericalProperties[Stat::SPEED] = b.pet().numericalBase[Stat::SPEED] = 990;
        b.turn(0);
        require(!b.c.ability_levels[1][0], "759 clear " + std::to_string(levels) +
                " stage/def " + std::to_string(b.c.ability_levels[1][2]) + "/" +
                std::to_string(b.c.ability_levels[1][1]));
        b.turn();
        b.turn();
        require(b.c.ability_levels[1][2] == -6 * levels, "759 gated drop");
    }
}

void cleanse_react(const Roster& pool) {
    for (bool grant : {false, true}) {
        Trial b(pool, neutral_id);
        b.large_target();
        equip(b, 37168, 0, 0, 915);
        equip(b, 10008, 1);
        equip(b, 34482, 0, 1);
        if (grant) b.turn(pass, 0);
        b.turn(0);
        require(!b.count(EventType::EVENT_ANOMALY_APPLIED, 1), "915 applied early");
        b.turn(1);
        require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 6) == int(grant), "915 gated fear");
    }
}

void levels(const Roster& pool) {
    Trial b(pool, 3156, neutral_id, neutral_id, 991, historical(801));
    b.large_target(0);
    b.pet(1).skills[0].must_hit = true;
    b.turn(pass, 0);
    require(std::ranges::count(b.c.ability_levels[1], -1) == 3, "801 random debuff");
    for (int& x : b.c.ability_levels[1]) x = -1;
    b.turn();
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 6) == 1, "801 all stats down");
}

void ancient_king(const Roster& pool) {
    Trial b(pool, 3396, neutral_id, neutral_id, 991, historical(994));
    b.pet(1).hp = 300;
    b.turn(1, 2);
    require(b.priorities[0] == 1 && b.boosts[0] == 50 &&
            std::ranges::count(b.c.ability_levels[1], -1) == 6 &&
            b.c.ability_levels[0][4] == 2, "994 all-stat debuff, immunity or priority");
    b.large_target();
    b.pet().hp = 10;  // synthetic wound relative to the preceding turn end
    const int recovery = b.max_hp() / 3;
    b.turn();
    require(b.hp() == 10 + recovery && b.hp(1) == 5000 - recovery,
            "994 wound threshold");
    b.turn();
    require(b.hp() == 10 + recovery, "994 threshold failed to refresh");
}

void chill(const Roster& pool) {
    Trial b(pool, 3506, neutral_id, neutral_id, 991, historical(1103));
    b.large_target(0, 6000);
    b.large_target(1, 5000);
    b.pet().numericalProperties[Stat::PHYSICAL_ATTACK] =
        b.pet().numericalBase[Stat::PHYSICAL_ATTACK] = 2200;
    b.turn(0);
    require(b.boosts[0] == 100 && b.c.ws.raw_attack_damage[0] > 300, "1103 high HP threshold " +
            std::to_string(b.boosts[0]) + "/" + std::to_string(b.c.ws.raw_attack_damage[0]));
    b.turn();
    b.turn(1);
    require(b.priorities[0] == 2, "1103 next skill includes attribute");
    b.turn(1);
    require(b.priorities[0] == 0, "1103 next skill once");
    Trial d(pool, 3506, neutral_id, neutral_id, 991, historical(1103));
    d.large_target(1, 900);
    d.pet().hp = 1;
    d.turn(1);
    require(d.drops[0] == 50 && d.hp(1) == 600 && d.hp() == 301, "1103 low HP drain");
    Trial q(pool, 3506, neutral_id, neutral_id, 991, historical(1103));
    q.large_target(0);
    q.pet(1).numericalProperties[Stat::PHYSICAL_ATTACK] =
        q.pet(1).numericalBase[Stat::PHYSICAL_ATTACK] = 3600;
    q.pet(1).skills[0].must_hit = true;
    q.turn(pass, 0);
    require(q.count(EventType::EVENT_ANOMALY_APPLIED, 1, 15) == 1, "1103 incoming threshold");
}

void moon(const Roster& pool) {
    bool hit = false;
    for (unsigned seed = 991; seed < 1011 && !hit; ++seed) {
        Trial b(pool, 3507, neutral_id, neutral_id, seed, historical(1104));
        b.large_target(1, 6000);
        b.turn(0);
        require(b.priorities[0] == 2, "1104 priority");
        hit = b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 15) == 1;
        require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 2000) == int(hit), "1104 frozen damage");
    }
    require(hit, "1104 icebound never occurred");
}

void dodge(const Roster& pool) {
    Trial b(pool, 3623, neutral_id, neutral_id, 991, historical(1201));
    b.large_target(0, 6000);
    b.large_target(1, 5000);
    b.turn(1);
    require(b.dodge_pct[0] == 50 && b.drops[0] == 50, "1201 high HP");
    b.pet().hp = 20;
    b.turn(0);
    require(b.dodge_pct[0] == 80 && b.priorities[0] == 3, "1201 lower HP");
    int gain = -2;  // 20017 contributed speed +2
    for (int k : b.c.ability_levels[0]) gain += k;
    require(gain == (b.c.ability_levels[0][1] > 0 ? 6 : 2), "1201 distinct stats");
}

void round_damage(const Roster& pool) {
    Trial b(pool, 3724, neutral_id, neutral_id, 991, historical(1299));
    b.large_target();
    b.pet().hp -= 40;
    b.turn(0);
    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 18) == 1 &&
            b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 40) == 1 &&
            b.hp() == b.max_hp(), "1299 round count/heal " +
            std::to_string(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 18)) + "/" +
            std::to_string(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 40)) + "/" +
            std::to_string(b.hp()) + "/" + std::to_string(b.max_hp()));
    b.turn(0);
    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 36) == 1, "1299 turn two");
    b.pet(1).hp = 100;
    b.turn();
    b.turn(1);
    require(b.priorities[0] == 1, "1299 priority");
}

void soul_lord(const Roster& pool) {
    Trial b(pool, 3847, neutral_id, neutral_id, 991, historical(1436));
    b.large_target(0);
    b.large_target(1, 6000);
    b.pet(1).skills[0].must_hit = true;
    b.turn(pass, 0);
    require(b.c.ws.round_taken_attack_damage[0] > 0 &&
            b.c.ws.round_taken_attack_damage[0] < 300, "1436 low control");
    b.turn(0);
    require(b.priorities[0] == 2 && b.boosts[0] == 80, "1436 low branch");
    b.pet(1).numericalProperties[Stat::PHYSICAL_ATTACK] =
        b.pet(1).numericalBase[Stat::PHYSICAL_ATTACK] = 3200;
    b.turn(pass, 0);
    const auto loss = b.c.ws.round_taken_attack_damage[0];
    require(loss > 300 && b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1,
                                  loss * 80 / 100) == 1, "1436 high branch loss " +
            std::to_string(loss) + " pink " + std::to_string(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1)));
    Trial d(pool, 3847, neutral_id, neutral_id, 991, historical(1436));
    d.large_target(0);
    d.large_target(1, 6000);
    d.pet().hp = 40;
    d.turn(4);  // paralyze the target on the previous round
    d.turn(0);
    require(d.hp() == 2040, "1436 pre-existing status drain");
}

void warlord(const Roster& pool) {
    Trial b(pool, 3940, neutral_id, neutral_id, 991, historical(1538));
    b.large_target(0, 6000);
    b.large_target(1, 12000);
    equip(b, 28278, 0, 1, 936);
    b.turn(0, 0);
    require(b.critical[0] && b.guarded[0] && b.count(EventType::EVENT_ANOMALY_APPLIED, 0) == 0,
            "1538 full HP immunity and critical");
    b.pet().hp = 100;
    b.c.ability_levels[0][2] = -1;
    b.turn();
    require(b.c.ability_levels[0][2] == 0, "1538 initial cleanse");
    const int before = b.hp();
    b.turn(0);
    require(b.hp() == before + b.c.ws.raw_attack_damage[0] / 2 &&
            b.boosts[0] == 100 && b.priorities[0] == 4, "1538 drain or surge");
    b.turn();
    b.turn(0);
    require(b.boosts[0] == 100 && b.priorities[0] == 4, "1538 third round");
    b.turn(0);
    require(b.boosts[0] == 0 && b.priorities[0] == 1, "1538 expires without repeating");
}

void maple(const Roster& pool) {
    Trial b(pool, 3954, neutral_id, neutral_id, 991, historical(1553));
    b.large_target();
    b.turn(0);
    require(b.critical[0], "1553 missing crit");
    b.c.ability_levels[1][4] = 2;
    b.turn(0);
    require(!b.critical[0] && b.c.ability_levels[1][4] == 0 &&
            b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 2) == 1 &&
            b.pet(1).skills[0].pp == 28, "1553 dispel, burn and PP");
}

void ice(const Roster& pool) {
    Trial b(pool, 4147, neutral_id, neutral_id, 991, historical(1737));
    b.large_target(1, 6000);
    b.pet().hp = 2;
    b.c.grant_immunity(1, ImmunityType::ANOMALY, coverage_all());
    b.turn(0);
    require(b.hp() == b.max_hp() && std::ranges::count(b.c.ability_levels[0], 1) == 6 &&
            b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 1800) == 1, "1737 fallback");
    b.pet(1).skills[0].must_hit = true;
    b.turn(pass, 0);
    b.turn(0);
    require(b.priorities[0] == 2, "1737 HP loss and priority");
}

void veil(const Roster& pool) {
    Trial b(pool, 4332, neutral_id, neutral_id, 991, historical(1917));
    b.pet().hp = 1;
    b.turn();
    require(b.hp() == 1 + b.max_hp() / 3, "1917 healthy branch");
    equip(b, 20020, 0, 1);
    b.pet().hp = b.max_hp();
    b.turn(pass, 0);
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 0) == 1, "1917 paralysis");
    b.turn(1);
    require(b.dodge_pct[0] == 70 && b.drops[0] == 50, "1917 status modifiers");
}

// Carry listeners run during BattleContext creation. The test copy keeps
// the move's actual record and removes unrelated carry effects and passives.
Trial::Arrange single_move(int move, bool force_hit = true) {
    return [=](ElfPet& p) {
        p.soulMark = SoulMark{};
        const std::array<int, 5> bar{move, 20017, 10008, 20016, 10039};
        for (int i = 0; i < 5; ++i) p.skills[i] = Skills(bar[i]);
        p.skills[0].must_hit = force_hit;
        if (!force_hit) p.skills[0].accuracy = 1;
    };
}

void water(const Roster& pool) {
    for (int move : {20003, 20360}) {
        Trial b(pool, neutral_id);
        b.large_target(0);
        equip(b, move);
        equip(b, 10251, 1, 1);
        b.turn(0);
        for (int round = 1; round <= 6; ++round) {
            b.turn(pass, round == 2 ? 0 : 1);
            const auto& reduction = b.c.ws.damage_reduce_mul[0];
            require(std::ranges::count(reduction, 50) == int(round <= 4 && round != 2),
                    "41 wrong type or duration at +" + std::to_string(round));
        }
    }
}

void sacrifices(const Roster& pool) {
    Trial b(pool, 3389, neutral_id, neutral_id, 991, single_move(21924));
    b.large_target();
    b.turn(0);
    b.replace();
    b.turn();
    b.turn(1);
    require(!b.first[0] && !b.certain[0], "435 consumed on attribute");
    b.turn(0);
    require(b.first[0] && b.certain[0] && !b.critical[0], "435 first attack");
    b.turn(0);
    require(!b.first[0] && !b.certain[0], "435 repeated");
    Trial d(pool, 3383, neutral_id, neutral_id, 991, single_move(30819));
    d.turn(0);
    require(d.hp(1) == 1, "1182 should leave one HP");
    d.replace();
    d.large_target();
    d.turn(1);
    for (int i = 0; i < 4; ++i) {
        d.turn(0);
        require(d.priorities[0] == (i < 3 ? 2 : 1) &&
                d.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, d.max_hp() / 3) == int(i < 3),
                "1182 charge " + std::to_string(i));
    }
}

void miss_or_seal(const Roster& pool) {
    for (int mode : {0, 1, 2}) {
        Trial b(pool, 3541, neutral_id, neutral_id, 991, single_move(31537, mode != 1));
        b.large_target();
        if (mode == 2)
            b.c.rule_center_.grant_seal(1, 0, 70000, 0, SealKind::SEAL_ATTACK, 1, 0, false);
        b.turn(0);
        require((b.hp() == 0) == (mode == 1) &&
                b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, 500) == int(mode == 0),
                "1282 route " + std::to_string(mode) + " result " +
                std::to_string(int(b.c.ws.skill_exec_result[0])));
    }
}

void river(const Roster& pool) {
    Trial b(pool, 3564, neutral_id, neutral_id, 991, single_move(31775));
    b.large_target();
    equip(b, 24717, 0, 1, 43);
    b.pet(1).hp = 3000;
    const int remain = b.hp(1) - b.max_hp();
    b.turn(0);
    require(b.count(EventType::EVENT_TAKE_PINK_DAMAGE, 1, b.max_hp()) == 1 &&
            b.hp(1) == remain, "1324 amount");
    b.replace();
    for (int i = 0; i < 3; ++i) {
        b.turn(pass, 0);
        require((b.hp(1) == remain) == (i < 2),
                "1324 post-KO window " + std::to_string(i) + " hp " +
                std::to_string(b.hp(1)) + " baseline " + std::to_string(remain));
    }
}

void dragon_bite(const Roster& pool) {
    Trial b(pool, 3575, 3056);
    equip(b, 31835, 0, 0, 1331);
    b.pet(1).hp = 1;
    b.turn(0);
    require(b.c.currentState == State::CHOOSE_AFTER_DEATH && b.hp(1) == 0, "1331 KO setup");
    b.submit(1, swap_to(1));
    require(b.count(EventType::EVENT_ANOMALY_APPLIED, 1, 6) == 1,
            "1331 successor fear");
    b.large_target();
    equip(b, 10008);
    for (int i = 0; i < 3; ++i) {
        b.turn(0);
        require(b.priorities[0] == (i < 2 ? 2 : 1), "1331 attack charge " + std::to_string(i));
    }
}

void tide(const Roster& pool) {
    bool critical = false, ordinary = false;
    for (unsigned seed = 991; seed < 1023 && !(critical && ordinary); ++seed) {
        Trial b(pool, 4521, neutral_id, neutral_id, seed, single_move(36687));
        b.large_target();
        b.turn(0);
        const bool crit = b.c.crit_happened[0];
        critical |= crit;
        ordinary |= !crit;
        require(b.c.ws.crit_rate_add[0] + b.pet().skills[0].critical_strike_rate == 50.f,
                "1413 must replace base rate");
        b.turn(1);
        require(b.priorities[0] == (crit ? 0 : 3), "1413 priority on ordinary hit");
        b.turn(1);
        require(b.priorities[0] == 0, "1413 expiry");
    }
    require(critical && ordinary, "1413 missing result branch");
}

// These three empty visible effect arrays have independent SeerAPI
// skill_hide_effect entries. Isolate the branch from random critical rolls.
void hidden_power(const Roster& pool) {
    for (int conditions : {0, 1, 2}) {
        Trial b(pool, 4750, neutral_id, neutral_id, 991, single_move(11955));
        b.large_target();
        b.c.ability_levels[1][0] = -1;
        if (conditions) b.c.apply_abnormal_status_for_rounds(1, 1, 3);
        if (conditions > 1) b.c.apply_abnormal_status_for_rounds(1, 2, 3);
        require(b.c.has_any_active_abnormal_status(1) == (conditions != 0),
                "hidden 9 abnormal precondition");
        b.turn(0);
        require(b.power[0] == (conditions ? 140 : 70),
                "hidden 9 observed power " + std::to_string(b.power[0]));
    }
}

void hidden_critical(const Roster& pool) {
    for (int id : {10367, 10369}) {
        for (bool eligible : {false, true}) {
            Trial b(pool, neutral_id, neutral_id, 3056, 991, single_move(id), single_move(10008));
            b.large_target();
            b.large_target(0);
            b.pet().skills[0].critical_strike_rate = 0;
            b.pet().hp = eligible && id == 10369 ? 2499 : 2500;
            // Use the actual priority attached to Quick Attack, not a post-load stat edit.
            b.turn(0, id == 10367 && !eligible ? 0 : pass);
            auto event = std::ranges::find_if(b.events, [](auto& e) {
                return e.type == EventType::EVENT_SKILL_USED;
            });
            require(event != b.events.end() && event->actor == int(id == 10367 && !eligible),
                    "hidden crit order expected " + std::to_string(eligible) + " observed " +
                    std::to_string(event == b.events.end() ? -1 : event->actor) + " pri " +
                    std::to_string(b.priorities[0]) + "/" + std::to_string(b.priorities[1]));
            require(b.c.crit_happened[0] == eligible,
                    "hidden " + std::to_string(id) + " condition " + std::to_string(eligible));
        }
    }
}

// Six open questions from the signed public snapshot. These checks lock in
// which *hypothesis* the compiled engine uses, not a verified client result.
void review_view(const Roster& pool) {
    for (int id : {36391, 37124}) {
        auto read = [&](int stage) {
            Trial b(pool, neutral_id);
            b.large_target();
            equip(b, id, 0, 0, 1767);
            b.pet().skills[0].critical_strike_rate = 0;
            const int defense = id == 36391 ? 3 : 2;
            b.c.ability_levels[1][defense] = stage;
            b.turn(0);
            require(b.c.ability_levels[1][defense] == stage &&
                    b.c.ws.view_levels[1][defense] == stage, "1767 changed stored level");
            return b.c.ws.raw_attack_damage[0];
        };
        const int plus = read(3), zero = read(0), minus = read(-3);
        require(plus == minus && plus > zero && zero > 0,
                std::to_string(id) + " 1767 different formula " +
                std::to_string(plus) + "/" + std::to_string(zero) + "/" + std::to_string(minus));
    }
}

void review_ceiling(const Roster& pool) {
    for (int times : {1, 2, 5}) {
        Trial b(pool, neutral_id);
        b.large_target(1, 12000);
        equip(b, 37742);
        auto& incoming = b.c.seerRobot[1].elfPets[1];
        incoming.numericalBase[Stat::HP] = incoming.hp = 1000;
        for (int i = 0; i < times; ++i) b.turn(0);
        require(b.max_hp(1) == 12000, "883 must wait for a successor");
        b.turn(pass, swap_to(1));
        const int expected = std::max(1, 1000 - times * 200);
        require(b.max_hp(1) == expected && b.hp(1) == expected,
                "883 observed " + std::to_string(b.hp(1)) + "/" +
                std::to_string(b.max_hp(1)) + " expected " + std::to_string(expected));
        b.turn(pass, swap_to(0));
        require(b.max_hp(1) == 12000, "883 applied twice");
    }
}

void review_dispel(const Roster& pool) {
    for (int id : {38275, 38625}) {
        Trial b(pool, neutral_id);
        b.large_target();
        b.large_target(0);
        equip(b, 28700, 0, 1);
        equip(b, id, 0, 0, 1962);
        b.turn(pass, 0);
        b.turn(0);
        require(b.count(EventType::EVENT_ANOMALY_APPLIED, 0, 27) == 1,
                std::to_string(id) + " expected a single successful timer purge");
        Trial a(pool, neutral_id);
        a.large_target();
        equip(a, id, 0, 0, 1963);
        a.c.ability_levels[1][0] = 3;
        a.c.ability_levels[1][1] = -2;
        a.turn(0);
        require(!a.c.ability_levels[1][0] && a.c.ability_levels[1][1] == -2,
                std::to_string(id) + " 1963 expected positive levels removed");
    }
}

void review_ice(const Roster& pool) {
    // Change only the built-in penetration flag. The target is always the
    // same and has a very low, isolated red-damage cap.
    auto amount = [&](bool receives_attack, bool ignore_cap) {
        Trial b(pool, 4000, neutral_id, neutral_id, 991, single_move(29371), single_move(10001));
        b.large_target();
        b.large_target(0);
        auto& credential = b.pet().skills[0].penetration_flags;
        require(credential.ignore_damage_limit, "697 flag not installed");
        credential.ignore_damage_limit = ignore_cap;
        b.c.register_damage_effect(DamagePhase::CAP, 1, DamageEffectCategory::MITIGATE,
            [](BattleContext* c, int who) {
                auto& d = c->resolvedDamage;
                if (d.defenderId == who && d.isRed) d.final = std::min(d.final, 5);
            });
        b.turn(pass, receives_attack ? 0 : pass);
        int before = b.hp(1);
        b.turn(0);
        return before - b.hp(1);
    };
    int full = amount(true, true), capped = amount(true, false), idle = amount(false, true);
    require(full > 5 && capped == 5 && idle == 0, "697 white ice damage " +
            std::to_string(full) + "/" + std::to_string(capped) + "/" + std::to_string(idle));
}

void pp_tax(const Roster& pool) {
    Trial h(pool, 4635, neutral_id, neutral_id, 991, single_move(37345));
    h.large_target();
    h.turn(0);
    require(std::ranges::count(h.c.ability_levels[1], -1) == 6 &&
            std::ranges::count_if(h.pet(1).skills, [](const auto& skill) {
                return skill.id > 0 && skill.pp == 0;
            }) == 1, "1509 regular hit");
    Trial b(pool, 4635, neutral_id, neutral_id, 991, single_move(37345));
    b.c.rule_center_.grant_seal(1, 0, 70000, 0, SealKind::SEAL_ATTACK, 1, 0, false);
    b.turn(0);
    require(std::ranges::count(b.c.ability_levels[1], -1) == 6, "1509 sealed debuff");
    b.replace();
    b.turn();
    for (int expect : {17, 14, 11, 10}) {
        b.turn(pass, 1);
        require(b.pet(1).skills[1].pp == expect, "1509 cost expected " + std::to_string(expect) +
                " got " + std::to_string(b.pet(1).skills[1].pp));
    }
}
}  // namespace

int main(int argc, char** argv) {
    try {
        init_runtime();
        const Roster pool(fs::path(u8"" ASTRA_CATALOG));
        if (argc == 2 && std::string_view(argv[1]) == "--learnset") {
            return learnset::sweep(pool, fs::path(u8"" ASTRA_TERMS));
        }
        require(argc == 1, "usage: astra_mechanics [--learnset]");
        int failed = 0;
        auto test = [&](const char* label, auto scenario) {
            try {
                scenario(pool);
                std::cout << label << " passed\n";
            } catch (const std::exception& e) {
                std::cerr << label << " failed: " << e.what() << '\n';
                ++failed;
            }
        };
        test("349 control", butterfly_first_two);
        test("27437 window", petrified_guard_window);
        test("27437 damage", petrified_guard_damage);
        test("27437 immunity", petrified_guard_immunity);
        test("27437 response", petrified_guard_response);
        test("34775", chaos_eye_window);
        test("4163 shield", grip_shield_effects);
        test("349 survival", butterfly_lethal);
        test("349 reserve", butterfly_bench);
        test("349 replacement", butterfly_replacement);
        test("754", butterfly);
        test("1059", torres);
        test("1063", king_alliance);
        test("975", arctic);
        test("1003", thunder);
        test("1928 + 1780", ghost);
        test("2106", trace);
        test("2242", western);
        test("1538", borrow);
        test("2436", glory);
        test("2527 opening", dragon_panel);
        test("2553 opening", xuan_panel);
        test("team equipment", outfit_panels);
        test("2552 handoff", group_timing);
        for(int mode=0;mode<=4;++mode)
            test(("2584 extra star "+std::to_string(mode)).c_str(), [=](const Roster& p){extra_star(p,mode);});
        test("2552 attribute", group_attribute);
        test("447 miss", missed_dawn);
        test("476 slots", light_resistance);
        test("429 quiet", royal_turns);
        test("387 trigger", corrosion_turns);
        test("462 carried cover", armor_rounding);
        test("446 recovery", cloud_recovery);
        test("429 entry", royal_opening);
        test("pink rounding", pink_rounding);
        test("365 silver", silver_moves);
        test("446 cloud", cloud_moves);
        test("explicit zero critical rate", zero_critical);
        test("1097 star blindness", wrath_blind);
        test("447 dawn", star_moves);
        test("462 wings", wing_moves);
        test("4258 opening", reserve_drones);
        test("2115 opening", protected_bench);
        test("1304", penetration);
        test("1767 + 1874", views);
        test("1400", dispel);
        test("2424 + 484", winter);
        test("2254 + 2190", blades);
        test("2190 single blades", single_blade);
        test("2260 + 2190", wuwei);
        test("137 + 621", stat_terms);
        test("1051 + 1518", hp_terms);
        test("1006", high_hit);
        test("1345", control_sacrifice);
        test("1546 + 1577", charge_combo);
        test("historical 1191 selection", jasmine_selection);
        test("historical 1191 successor", jasmine_handoff);
        test("historical 1938 repeat", old_sand_repeat);
        test("historical 1938 low", old_sand_low);
        test("historical 1938 dust", old_sand_dust);
        test("historical 1938 purge", old_sand_purge);
        test("historical 1024", old_oscar);
        test("historical 1207", old_knight);
        test("historical 1245", old_steed);
        test("historical 1292", old_shadows);
        test("historical 2120", old_giant);
        test("historical 2190", old_flame);
        test("historical 1007", old_fire);
        test("historical 1031", old_wound);
        test("historical 1113", old_earth);
        test("historical 1116", old_guard);
        test("historical 1173", old_shura);
        test("historical 1284", old_speed);
        test("historical 1316", old_tide);
        test("historical 1344", old_rider);
        test("historical 1473", old_frost);
        test("historical 1539", old_seed);
        test("historical 1590", old_fury);
        test("historical 1596", old_bolt);
        test("historical 1715", old_lion);
        test("historical 1778", old_fortress);
        test("historical 1833", old_ember);
        test("35", penalty);
        test("112", self_destruct);
        test("120", coin_loss);
        test("1516", temporary_wild);
        test("1744", no_stone);
        test("2071", posthumous);
        test("bound 646", tunnel);
        test("bound 755", butterfly_wings);
        test("bound 1698", cold_sacrifice);
        test("1995 + 2417", fifth_locks);
        test("2516 + 524", knight_duel);
        test("SQL 179", power_elements);
        test("SQL 456", threshold);
        test("SQL 700", first_toll);
        test("SQL 1083", second_clear);
        test("SQL 1248", chain_status);
        test("SQL 1257", no_status);
        test("2569 with/without common trait", instant_ko);
        test("1803 miss and forced hit", star_flowers);
        test("2432 resonator", resonator);
        test("critical 662 positive and expiry", critical_guard);
        test("critical 662 negative", critical_only);
        test("flat 4 compatibility", packed_stats);
        test("negative 4 affects user", self_stat_drops);
        test("662 multihit", critical_combo);
        test("662 removal", critical_purge);
        test("642 hit count", counter_combo);
        test("642 expiry", counter_expiry);
        test("1809 carry", future_orders);
        test("2062 healing", fire_restore);
        test("2526 entry", extra_skeleton);
        test("1620 light hit", relic_counter);
        test("675 certainty", crit_cancel);
        test("721 slower", sender_miss);
        test("829 independent", damage_stack);
        test("730 delayed", boost_ladder);
        test("153 return", drain_return);
        test("615 use", heal_on_cast);
        test("2079 fifth cap", [](const Roster& p) { sand_fifth_cap(p, false); });
        test("2079 direct cap", [](const Roster& p) { sand_fifth_cap(p, true); });
        test("pink 27020", [](const Roster& p) { pink_predicate(p,27020,1531,300,false); });
        test("pink 27437", [](const Roster& p) { pink_predicate(p,27437,1531,300,false); });
        test("pink 27549", [](const Roster& p) { pink_predicate(p,27549,1531,300,false); });
        test("pink 28360", [](const Roster& p) { pink_predicate(p,28360,1531,300,false); });
        test("pink 1647", [](const Roster& p) { pink_predicate(p,29048,1647,250,true); });
        test("pink 1674", [](const Roster& p) { pink_predicate(p,37513,1674,300,false); });
        test("pink 1892", [](const Roster& p) { pink_predicate(p,38421,1892,260,false); });
        test("pink 1668", [](const Roster& p) { pink_predicate(p,38389,1668,20,false); });
        test("pink 1737", [](const Roster& p) { pink_predicate(p,36575,1737,60,true); });
        test("pink 2174", [](const Roster& p) { pink_predicate(p,37319,2174,150,false); });
        test("2630 active recovery", [](const Roster& p) { active_recovery_window(p, 2630, 1); });
        test("927 active recovery", [](const Roster& p) { active_recovery_window(p, 927, 1); });
        test("1674 user at zero", [](const Roster& p) { active_recovery_window(p, 1674, 1); });
        test("1674 foe at zero", [](const Roster& p) { active_recovery_window(p, 1674, 2); });
        test("1674 both at zero", [](const Roster& p) { active_recovery_window(p, 1674, 3); });
        test("759 clear", cleanse_penalty);
        test("915 dispel", cleanse_react);
        test("historical 801", levels);
        test("historical 994", ancient_king);
        test("historical 1103", chill);
        test("historical 1104", moon);
        test("historical 1201", dodge);
        test("historical 1299", round_damage);
        test("historical 1436", soul_lord);
        test("historical 1538", warlord);
        test("historical 1553", maple);
        test("historical 1737", ice);
        test("historical 1917", veil);
        test("41", water);
        test("435 + 1182", sacrifices);
        test("1282", miss_or_seal);
        test("1324", river);
        test("1331", dragon_bite);
        test("1413", tide);
        test("1509", pp_tax);
        test("review 1767", review_view);
        test("review 883", review_ceiling);
        test("review 1962 1963", review_dispel);
        test("review 697", review_ice);
        test("recovery packets", equal_recovery);
        test("recovery clock", recovery_clock);
        test("2476 fifth gap", blade_fifth_gap);
        test("hidden 9", hidden_power);
        test("hidden 1 + 3", hidden_critical);
        test("combo rounding", combo_rounding);
        test("combo control", combo_control);
        test("moon duration", moon_cap);
        test("470 full HP", [](const Roster& r) { gu_recovery(r, true); });
        test("470 recovery", [](const Roster& r) { gu_recovery(r, false); });
        test("1298 true bench debit", true_bench_deduction);
        test("470 retention", gu_retention);
        test("true siphon", true_siphon);
        test("428 non-lethal vs retention", dragon_vs_retention);
        test("428 after target recovery", dragon_after_heal);
        test("lethal window SP absorbed", sp_absorbed);
        test("lethal window SP 5000", [](const Roster& r) { sp_declared(r, 5000); });
        test("lethal window SP 3467", [](const Roster& r) { sp_declared(r, 3467); });
        test("lethal window SP 3577", [](const Roster& r) { sp_declared(r, 3577); });
        test("lethal window SP 4586", [](const Roster& r) { sp_declared(r, 4586); });
        test("lethal window SP 4648", [](const Roster& r) { sp_declared(r, 4648); });
        test("lethal window 753", [](const Roster& r) { lethal_window(r, 5000); });
        test("lethal window 782", [](const Roster& r) { lethal_window(r, 3467); });
        test("moon pool prohibition", [](const Roster& r) { pooled_attach_ban(r, 3432); });
        test("wood pool prohibition", [](const Roster& r) { pooled_attach_ban(r, 4930); });
        test("moon prohibition", [](const Roster& r) { attach_ban(r, 3432); });
        test("wood prohibition", [](const Roster& r) { attach_ban(r, 4930); });
        test("priority without duel", priority_without_duel);
        test("922 last positive", light_last_positive);
        test("38707 foe attack", [](const Roster& r) { flame_response(r,false); });
        test("38707 foe attribute", [](const Roster& r) { flame_response(r,true); });
        test("38707 purge", [](const Roster& r) { flame_response(r,true,true); });
        test("38707 on leave", flame_departure);
        test("28407 own attack", own_attack_window);
        test("Shenliu departure", shenliu_departure);
        test("Shenliu elements", shenliu_elements);
        test("Shenliu rites", shenliu_rites);
        test("Shenliu bench", shenliu_bench);
        test("Shenliu interrupted rescue", shenliu_interrupted_rescue);
        test("Shenliu vs Viers", [](const Roster& r) { shenliu_targeting(r, 4000); });
        test("Shenliu vs armor", [](const Roster& r) { shenliu_targeting(r, 4930); });
        test("Shenliu boundaries", shenliu_boundaries);
        return failed ? 1 : 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 2;
    }
}
