// AstraSeer team equipment, SeerAPI 4c7b35c4. See cpp/sbs/NOTICE.txt.
#pragma once

#include <entities/numerical-properties.h>
#include <nlohmann/json.hpp>

#include <array>
#include <stdexcept>
#include <utility>

namespace astra_gear {
using Json = nlohmann::json;
using Stats = std::array<int, 6>;

// Indexed by SeerAPI title ID. SQLite's internal title IDs are different.
inline Stats title_stats(int id) {
    switch (id) {
        case 0:   return {};
        case 494: return {30, 30, 30, 30, 25, 40};
        case 572: return {0, 0, 20, 20, 20, 90};
        case 300: return {0, 0, 25, 25, 0, 100};
        case 591: return {40, 40, 0, 0, 10, 80};
        case 236: return {0, 0, 0, 0, 0, 100};
        case 272: return {50, 50, 0, 0, 0, 0};
        case 493: return {40, 40, 0, 0, 0, 80};
        case 564: return {30, 30, 30, 30, 0, 50};
        default: throw std::invalid_argument("unsupported title");
    }
}

inline std::pair<int, int> pieces(int id) {
    switch (id) {
        case 0:   return {0, 0};
        case 365: return {1300670, 4};
        case 387: return {1300768, 5};
        case 429: return {1300955, 4};
        case 446: return {1301031, 4};
        case 447: return {1301035, 4};
        case 462: return {1301099, 4};
        case 476: return {1301154, 4};
        default: throw std::invalid_argument("unsupported PvP suit");
    }
}

inline int code(const Json& value) {
    if (!value.is_number_integer() || value < 0 || value > 9999)
        throw std::invalid_argument("invalid equipment ID");
    return value.get<int>();
}

// Work on fresh copies before BattleContext applies the suit rows. The
// character's current HP aliases numericalProperties[HP].
template <class Teams>
void apply(Teams& teams, const Json& loadout) {
    if (!loadout.is_array() || loadout.size() != 2)
        throw std::invalid_argument("expected two equipment records");
    for (int s : {0, 1}) {
        const auto& row = loadout.at(s);
        if (!row.is_object()) throw std::invalid_argument("invalid side equipment");
        int suit = 0, title = 0;
        for (const auto& [key, value] : row.items()) {
            if (key == "suit") suit = code(value);
            else if (key == "title") title = code(value);
            else throw std::invalid_argument("unknown equipment field");
        }
        const auto [first, count] = pieces(suit);
        auto delta = title_stats(title);
        // The pinned custom_equip_stats contains no row for 446.
        if (suit == 446)
            for (auto& value : delta) value += 65;
        auto& team = teams[s];
        if (!team.equip_item_ids.empty()) throw std::invalid_argument("equipment already assigned");
        for (int i = 0; i < count; ++i) team.equip_item_ids.push_back(first + i);
        for (auto& pet : team.elfPets) {
            if (pet.id < 0) continue; // Neither titles nor flat stats may revive an empty slot.
            for (int i = 0; i < 6; ++i) {
                const auto stat = static_cast<NumericalPropertyIndex>(i);
                pet.numericalBase[stat] += delta[i];
                pet.numericalProperties[stat] += delta[i];
            }
        }
    }
}
} // namespace astra_gear
