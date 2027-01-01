// AstraSeer offline text sessions. Only pinned species, abilities and legal
// learnset rows can be assembled. The core owns all in-battle mutations.
#pragma once
#include "roster.hpp"
#include "revision.hpp"
#include <fsm/battleContext.h>
#include <astra_shenliu.h>
#include <soul_lib/common.h>
#include <add20_rong.h>

namespace astra::text {
struct Options {
    int host = 0;
    bool host_tie = false;
    bool end_by_order = false;
    bool has_standby = false;
    std::array<Lineup, 2> unused{};
    std::array<std::array<bool, 6>, 2> kings{}, consumers{};
};

inline Options options(const Json &request) {
    const auto &tie = request.at("tie_break");
    const auto &end = request.at("turn_end_order");
    require(tie == "host" || tie == "random", "invalid tie break");
    require(end == "host" || end == "initiative", "invalid end order");
    return {int(number(request.at("host"), 0, 1)), tie == "host", end == "initiative"};
}

// Only identity and immutable flags for the unselected half of a backpack.
// Never pass these members to SeerRobot, legal_actions or settlement counts.
inline void standby(Options &dst, const Roster &roster, const Teams &teams, const Json &rows) {
    require(rows.is_array() && rows.size() == 2, "expected two standby lists");
    dst.has_standby = true;
    for (int s : {0, 1}) {
        std::set<int> used;
        for (const auto &p : teams[s].elfPets)
            if (p.id > 0)
                used.insert(p.id);
        const auto &list = rows[s];
        require(list.is_array() && list.size() <= 6, "at most six standby members");
        for (std::size_t i = 0; i < list.size(); ++i) {
            const auto &p = roster.at(int(number(list[i], 1, 99999)));
            require(used.insert(p.id).second, "duplicate standby member");
            dst.unused[s][i] = p.id;
            dst.kings[s][i] = p.is_spirit_king;
            dst.consumers[s][i] = p.has_hp_consume_kit;
        }
    }
}

inline const Json &choices() {
    static const auto rows = [] {
        std::ifstream input(fs::path(u8"" ASTRA_ROOT) / "choices.json", std::ios::binary);
        return Json::parse(pinned_input(
            input, 33630, "36f6e73d127829ecf1bb3e2ba05ed84af1fdd0e8cdaece36eb5b65aecd20bbef"));
    }();
    return rows;
}

// Probabilities here are the actual displayed resistances including any
// universal bonus. No global probability is added a second time.
inline void resist(ElfPet &pet, const Json &config) {
    fields(config, {"damage", "control", "weak"});
    const auto &damage = config.at("damage");
    require(damage.is_array() && damage.size() == 3, "expected three resistances");
    pet.damage_resist = {int(number(damage[0], 0, 100)), int(number(damage[1], 0, 100)),
                         int(number(damage[2], 0, 100))};
    std::set<int> seen;
    for (bool control : {true, false}) {
        const auto &list = config.at(control ? "control" : "weak");
        require(list.is_array() && list.size() <= 3, "at most three resistance slots per class");
        int slot = 0;
        for (const auto &item : list) {
            require(item.is_array() && item.size() == 2, "expected status and chance");
            const int id = int(number(item[0], 0, kOfficialAbnormalStatusSlotCount - 1));
            const int chance = int(number(item[1], 0, 100));
            require((chance == 0 ||
                     (seen.insert(id).second &&
                      is_control_abnormal_status(static_cast<AbnormalStatusId>(id)) == control)) &&
                        (control ? pet.resistance.setControlSlot(slot, id, chance)
                                 : pet.resistance.setUncontrolSlot(slot, id, chance)),
                    "bad resistance slot");
            ++slot;
        }
    }
}

inline ElfPet member(const Roster &roster, const Json &spec) {
    if (spec.is_number_integer())
        return roster.at(int(number(spec, 1, 99999)));
    fields(spec, {"id"}, {"moves", "soul", "stats", "resist", "trait"});
    const int uid = int(number(spec.at("id"), 1, 99999));
    auto pet = roster.at(uid);
    const auto &table = choices().at(std::to_string(uid));
    auto &repo = official_data::OfficialDataStore::instance().repository();
    if (spec.contains("stats")) {
        const auto &panel = spec.at("stats");
        require(panel.is_array() && panel.size() == 6, "expected six stats");
        for (int i = 0; i < 6; ++i) {
            const auto stat = static_cast<NumericalPropertyIndex>(i);
            pet.numericalProperties[stat] = pet.numericalBase[stat] = int(number(panel[i], 1, 99999));
        }
    }
    if (spec.contains("moves")) {
        const auto &bar = spec.at("moves");
        require(bar.is_array() && bar.size() == (four_moves(uid) ? 4 : 5), "wrong skill count");
        std::set<int> seen;
        for (std::size_t i = 0; i < bar.size(); ++i) {
            int move = int(number(bar[i], 1, 99999));
            const auto &list = table.at(i == 4 ? 2 : 1);
            require(std::find(list.begin(), list.end(), move) != list.end() && seen.insert(move).second,
                    "skill not in this slot or repeated: " + std::to_string(move));
            if (uid == 3488 && i == 4) {
                const bool armor = seen.contains(25415), flower = seen.contains(25803);
                int resolved = 31391;
                if (seen.contains(29402) && armor != flower)
                    resolved = armor ? 38463 : 38462;
                require(move == 31391 || move == resolved, "incompatible fifth form for 3488");
                move = resolved;
            }
            if (pet.skills[i].id != move)
                pet.skills[i] = Skills(move);
            require(pet.skills[i].id == move, "cannot resolve requested skill");
        }
    }
    if (spec.contains("soul")) {
        const int icon = int(number(spec.at("soul"), 1, 99999));
        const auto &list = table.at(0);
        require(std::find(list.begin(), list.end(), icon) != list.end(),
                "invalid soul for this species");
        const auto records = repo.load_soul_mark_displays_by_monster(uid);
        const auto mark =
            std::ranges::find_if(records, [=](const auto &r) { return r.icon_id == icon; });
        require(mark != records.end(), "missing soul row");
        if (pet.soulMark.id != mark->effect_id || pet.soulMark.args.owned_int_args != mark->args) {
            pet.soulMark = SoulMark(mark->effect_id, "icon", "", EffectArgs(mark->args));
            pet.soulMark.kind_tags = mark->kind_tags;
            pet.soulMark.monster_id = uid;
        }
    }
    if (spec.contains("trait")) {
        const int id = int(number(spec.at("trait"), 1, 9999));
        require((id >= 1026 && id <= 1028) || (id >= 1410 && id <= 1418) || (id >= 2119 && id <= 2124),
                "unsupported common trait");
        const auto row = repo.load_common_trait(id);
        require(row && row->id == id, "unknown trait");
        pet.commonTrait = {row->id,         row->effect_id, row->description,
                           row->star_level, row->intro,     row->args};
    }
    if (spec.contains("resist"))
        resist(pet, spec.at("resist"));
    static const Registries loaded;
    loaded.verify(pet, true);
    return pet;
}

inline Teams build(const Roster &roster, const Json &sides) {
    require(sides.is_array() && sides.size() == 2, "expected two lineups");
    const auto side = [&](const Json &team) {
        require(team.is_array() && !team.empty() && team.size() <= 6, "expected one to six members");
        std::set<int> used;
        const auto get = [&](std::size_t slot) {
            if (slot >= team.size())
                return PetFactory::create_empty_pet();
            auto p = member(roster, team.at(slot));
            require(used.insert(p.id).second, "duplicate pet");
            return p;
        };
        return SeerRobot({get(0), get(1), get(2), get(3), get(4), get(5)});
    };
    return {side(sides[0]), side(sides[1])};
}

inline const char *name(EventType event) {
    using enum EventType;
    switch (event) {
    case EVENT_SKILL_USED:
        return "cast";
    case EVENT_SKILL_INVALID:
        return "invalid";
    case EVENT_TAKE_DAMAGE:
        return "damage";
    case EVENT_TAKE_PINK_DAMAGE:
        return "extra";
    case EVENT_HEAL_RESTORED:
        return "heal";
    case EVENT_HEAL_BLOCKED:
        return "heal_block";
    case EVENT_STAT_CHANGED:
        return "stat";
    case EVENT_ANOMALY_APPLIED:
        return "status";
    case EVENT_ANOMALY_EXPIRED:
        return "expired";
    case EVENT_ANOMALY_RESISTED:
        return "resist";
    case EVENT_ANOMALY_IMMUNED:
        return "immune";
    case EVENT_ANOMALY_CONVERTED:
        return "convert";
    case EVENT_PP_REDUCED:
        return "pp";
    case EVENT_ENTER_STAGE:
        return "enter";
    case EVENT_BREAK:
        return "purge";
    case EVENT_SHIELD_BROKEN:
        return "broken";
    case EVENT_ATTACK_BLOCKED:
        return "block";
    case EVENT_DAMAGE_IMMUNED:
        return "immunity";
    case EVENT_DEATH:
        return "death";
    case EVENT_VANISH:
        return "vanish";
    default:
        return nullptr;
    }
}

// Keep events in delivery order. Include silent changes (soul triggers,
// item effects and replacements can write HP without a damage event).
inline Json timeline(const StateTape &tape) {
    require(!tape.overflowed(), "incomplete battle tape");
    Json result = Json::array();
    const StateSample *last = nullptr;
    for (const auto &x : tape.samples()) {
        Json events = Json::array();
        for (const auto &e : x.events)
            if (const auto *key = name(e.type)) {
                Json row{{"kind", key},
                         {"actor", e.actor},
                         {"target", e.target},
                         {"amount", e.amount},
                         {"skill", e.skill_id}};
                if (e.type == EventType::EVENT_STAT_CHANGED) {
                    row["index"] = e.stat_index;
                    row["level"] = e.level_after;
                    row["delta"] = e.level_delta;
                }
                if (e.type == EventType::EVENT_PP_REDUCED)
                    row["slot"] = e.slot;
                if (e.type == EventType::EVENT_ANOMALY_CONVERTED)
                    row["into"] = e.converted_to;
                if (e.damage_kind >= 0)
                    row["damage_kind"] = e.damage_kind;
                if (!e.skill_name.empty())
                    row["name"] = e.skill_name;
                events.push_back(std::move(row));
            }
        bool changed = !last;
        if (last)
            for (int s : {0, 1})
                changed |= x.pet_slot[s] != last->pet_slot[s] || x.pet_id[s] != last->pet_id[s] ||
                           x.hp[s] != last->hp[s] || x.max_hp[s] != last->max_hp[s] ||
                           !std::ranges::equal(x.levels[s], last->levels[s]);
        if (!changed && events.empty())
            continue;
        result.push_back({{"phase", state_name_cn(static_cast<State>(x.state))},
                          {"seq", x.seq},
                          {"turn", x.round + 1},
                          {"active", x.pet_slot},
                          {"ids", x.pet_id},
                          {"hp", x.hp},
                          {"max_hp", x.max_hp},
                          {"levels", x.levels},
                          {"events", std::move(events)}});
        last = &x;
    }
    return result;
}

inline Json snapshot(const BattleContext &c, bool capped) {
    Json out{{"revision", ASTRA_REVISION},
             {"host", c.host_side},
             {"capped", capped},
             {"tape", timeline(c.tape_)}};
    for (int s : {0, 1}) {
        Json team = Json::array(), status = Json::array(), rites = Json::array();
        for (const auto &p : c.seerRobot[s].elfPets) {
            if (p.id <= 0)
                continue;
            Json u{{"uid", p.id},
                   {"eid", p.soulMark.id},
                   {"stats", p.numericalBase.arr},
                   {"shield", p.shield_bank_.total()},
                   {"hood", p.hood_bank_.total()}};
            for (const auto &m : p.skills)
                if (m.id > 0) {
                    u["skills"].push_back(m.id);
                    u["pp"].push_back(m.pp);
                    u["caps"].push_back(m.maxPP);
                }
            if (shenliu::owner(p))
                u["elements"] = shenliu::code(p);
            if (p.soulMark.id == 2552) {
                const auto value = [&](int key) { return shenliu::get(p.soulmark_storage, key); };
                u["lead"] = value(rong20::role);
                u["reserve"] = value(rong20::vacant) ? 0
                               : p.soulmark_storage.contains(rong20::reserveHp)
                                   ? value(rong20::reserveHp)
                                   : p.numericalBase[NumericalPropertyIndex::HP];
            }
            team.push_back(std::move(u));
        }
        for (int id = 0; id < kOfficialAbnormalStatusSlotCount; ++id)
            if (c.has_active_abnormal_status(s, id))
                status.push_back({id, c.abnormal_status_end_round[s][id] - c.roundCount});
        for (int k = 1; k <= 3; ++k)
            rites.push_back(
                shenliu::miracle(&c, s, k)
                    ? -1
                    : std::max(0, shenliu::get(c.plugin_storage, shenliu::group(s, k)) - c.roundCount));
        out["members"].push_back(std::move(team));
        out["levels"].push_back(c.ability_levels[s]);
        out["status"].push_back(std::move(status));
        out["rites"].push_back(std::move(rites));
    }
    return out;
}
} // namespace astra::text
