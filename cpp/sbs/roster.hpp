#pragma once
#include "runtime.hpp"
#include <nlohmann/json.hpp>

namespace astra {
using Json = nlohmann::json;

inline void fields(const Json& object, std::initializer_list<const char*> names,
                   std::initializer_list<const char*> optional = {}) {
    const auto extras = std::count_if(optional.begin(), optional.end(),
                                      [&](auto name) { return object.contains(name); });
    require(object.is_object() && object.size() == names.size() + extras, "unexpected fields");
    for (auto name : names) require(object.contains(name), "missing field");
}

inline unsigned number(const Json& value, unsigned lo, unsigned hi) {
    require(value.is_number_integer() && value >= 0, "expected nonnegative integer");
    auto n = value.get<std::uint64_t>();
    require(n >= lo && n <= hi, "number out of range");
    return static_cast<unsigned>(n);
}

class Roster {
    // Worker processes are single-threaded. Verify the whole manifest at
    // startup, but assemble and validate each template only on first use.
    Registries plugins_;
    std::map<int, Json> rows_;
    mutable std::map<int, ElfPet> pets_;

    static ElfPet assemble(const Json& row, const Registries& plugins) {
        BattlePetMessage msg{};
        msg.pet_id = row.at("id").get<int>();
        msg.oracle_on = row.at("advanced").get<bool>();
        const auto& moves = row.at("moves");
        const int slots = four_moves(msg.pet_id) ? 4 : 5;
        require(moves.size() == slots, "wrong number of native moves");
        for (int i = 0; i < slots; ++i)
            msg.chosen_skills_id[i] = moves[i].at("id").get<int>();
        for (int i = 0; i < 6; ++i)
            msg.numerical_base[i] = row.at("stats")[i].get<int>();
        // The manifest records the *resolved* fifth. 2545 + effect_des 545
        // transforms the base skill when the armor is carried without flower.
        // Pass the base to PetFactory only for that exact loadout. Check the
        // resulting skill, stats and raw effect parameters below as usual.
        if (msg.pet_id == 3488 && msg.chosen_skills_id[4] == 38463) {
            const auto has = [&](int id) {
                return std::ranges::find(msg.chosen_skills_id, id) != msg.chosen_skills_id.end();
            };
            require(has(29402) && has(25415) && !has(25803),
                    "38463 needs 29402 and 25415 without 25803");
            msg.chosen_skills_id[4] = 31391;
        }
        auto pet = PetFactory::create_pet(msg);
        require(pet.id == msg.pet_id && row.at("eid") == pet.soulMark.id,
                "soul EID differs");
        plugins.verify(pet);
        for (int slot = 0; slot < slots; ++slot) {
            const auto& want = moves[slot];
            const auto& have = pet.skills[slot];
            const std::string label = "move " + std::to_string(have.id);
            require(want.at("id") == have.id, label + " slot differs");
            require(want.at("power") == have.power && want.at("priority") == have.priority &&
                    want.at("pp") == have.maxPP, label + " base parameters differ");
            Json effects = Json::array();
            for (const auto& record : have.rawEffectRecords)
                effects.push_back({record.effect_id, record.args});
            require(effects == want.at("effects"), label + " effect arguments differ");
        }
        return pet;
    }

    SeerRobot team(const Lineup& ids) const {
        require(std::set<int>(ids.begin(), ids.end()).size() == ids.size(), "duplicate pet");
        const auto pet = [&](int slot) -> const ElfPet& { return at(ids[slot]); };
        return SeerRobot({pet(0), pet(1), pet(2), pet(3), pet(4), pet(5)});
    }

public:
    explicit Roster(const fs::path& path) {
        std::ifstream input(path, std::ios::binary);
        const auto rows = Json::parse(pinned_input(input, 140688,
            "34333cf32c5a6470a42d0f8d4983a4be5a85805ad1da1654376ceabcd41a1c8f"));
        require(rows.is_array() && rows.size() == 242, "unexpected catalog");
        for (const auto& row : rows)
            require(rows_.emplace(row.at("id").get<int>(), row).second, "duplicate catalog id");
    }

    const ElfPet& at(int uid) const {
        require(rows_.contains(uid), "pet outside verified catalog");
        if (const auto found = pets_.find(uid); found != pets_.end()) return found->second;
        return pets_.emplace(uid, assemble(rows_.at(uid), plugins_)).first->second;
    }

    Json report() const {
        std::vector<int> eligible;
        std::map<std::string,std::string> rejected;
        for (const auto& [uid, row] : rows_) {
            try {
                at(uid);
                eligible.push_back(uid);
            } catch (const std::exception& e) {
                rejected[std::to_string(uid)] = e.what();
            }
        }
        require(eligible.size() >= 6, "incomplete catalog inspection");
        return {{"ok", true}, {"eligible", eligible}, {"reasons", rejected}};
    }

    Teams build_teams(const std::array<Lineup, 2>& sides) const {
        return {team(sides[0]), team(sides[1])};
    }
};
} // namespace astra
