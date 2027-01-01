#pragma once

#include <algorithm>
#include <array>
#include <filesystem>
#include <fstream>
#include <istream>
#include <map>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>

#include <sqlite3.h>
#include <entities/pet_factory.h>
#include <numerical-calculation/calculation.h>
#include <entities/soul_mark_manager.h>
#include <entities/suit_manager.h>

#ifdef _WIN32
#include <windows.h>
#include <bcrypt.h>
#else
#include <openssl/evp.h>
#endif

namespace astra {

namespace fs = std::filesystem;
using Lineup = std::array<int, 6>;
using Teams = std::array<SeerRobot, 2>;

inline void require(bool valid, const std::string& message) {
    if (!valid) throw std::runtime_error(message);
}

inline std::string pinned_input(std::istream& input, std::size_t size, const char* expected) {
    std::string bytes(size + 1, '\0'); // expected size plus one byte to detect suffixes
    input.read(bytes.data(), bytes.size());
    require(input.eof() && input.gcount() == std::streamsize(size), "wrong pinned input size");
    bytes.resize(input.gcount());
    std::array<unsigned char, 32> digest{};
#ifdef _WIN32
    require(BCryptHash(BCRYPT_SHA256_ALG_HANDLE, nullptr, 0,
                       reinterpret_cast<PUCHAR>(bytes.data()), ULONG(bytes.size()),
                       digest.data(), ULONG(digest.size())) == 0, "cannot verify pinned input");
#else
    require(EVP_Digest(bytes.data(), bytes.size(), digest.data(), nullptr,
                       EVP_sha256(), nullptr) == 1, "cannot verify pinned input");
#endif
    constexpr char hex[] = "0123456789abcdef";
    std::string actual;
    for (auto b : digest) {
        actual += hex[b >> 4];
        actual += hex[b & 15];
    }
    require(actual == expected, "unexpected pinned input revision");
    return bytes;
}

inline void init_runtime() {
    const fs::path path(u8"" ASTRA_DB);
    // Always load this build's plugins, regardless of the caller's directory.
    fs::current_path(fs::path(u8"" ASTRA_ROOT));
    std::ifstream input(path, std::ios::binary);
    require(bool(input), "missing battle database, configure with SBS_DATABASE or SBS_ARCHIVE");
    pinned_input(input, 8585216,
        "cc3d2cf48661290d38ca42eab1b36bbd53db10141f757cb29612c6560e2ff9b5");
    const auto bytes = path.u8string();
    const std::string name(bytes.begin(), bytes.end());
    // Check read-only before any upstream initialization (including plugin constructors).
    sqlite3* db = nullptr;
    const int rc = sqlite3_open_v2(name.c_str(), &db, SQLITE_OPEN_READONLY, nullptr);
    std::unique_ptr<sqlite3, decltype(&sqlite3_close)> connection(db, sqlite3_close);
    require(rc == SQLITE_OK, "cannot open database");
    sqlite3_stmt* stmt = nullptr;
    const int prepared = sqlite3_prepare_v2(db, "PRAGMA quick_check", -1, &stmt, nullptr);
    std::unique_ptr<sqlite3_stmt, decltype(&sqlite3_finalize)> check(stmt, sqlite3_finalize);
    require(prepared == SQLITE_OK && sqlite3_step(stmt) == SQLITE_ROW &&
            sqlite3_column_type(stmt, 0) == SQLITE_TEXT &&
            std::string(reinterpret_cast<const char*>(sqlite3_column_text(stmt, 0))) == "ok" &&
            sqlite3_step(stmt) == SQLITE_DONE, "database quick_check failed");
    require(PetFactory::initialize_runtime_data(name), "runtime data unavailable");
    require(!SuitManager::getInstance().registered_suit_ids().empty(), "missing suit plugin");
}

// Only the four-slot member may omit a move. Every member needs a live soul.
inline bool four_moves(int uid) { return uid == 2724; }

struct Registries {
    std::set<int> effects, souls;

    Registries() {
        const auto moves = EffectFactory::getInstance().registered_effect_ids();
        const auto marks = SoulMarkManager::getInstance().registered_soulmark_ids();
        require(!moves.empty() && !marks.empty(), "missing skill or soul plugin");
        effects.insert(moves.begin(), moves.end());
        const auto& kernel = kernel_penetration_effect_ids();
        effects.insert(kernel.begin(), kernel.end());
        souls.insert(marks.begin(), marks.end());
    }

    // Also check the non-default learnset in tests. Empty effect lists
    // are valid on basic moves. 1538 is consumed directly by calculateDamage.
    static std::set<int> bindings(const Skills& skill) {
        std::set<int> bound;
        for (const auto& [branch, nodes] : skill.effectBranches)
            for (const auto& node : nodes)
                if (node.effect.logic) bound.insert(node.effect.id);
        for (const auto& node : skill.selection_effects_)
            if (node.effect.logic) bound.insert(node.effect.id);
        for (const auto& [id, handler] : skill.carryEffects)
            if (handler) bound.insert(id);
        if (skill.type != SkillType::Attribute && Calculation::borrows_attack(skill))
            bound.insert(1538);
        if (skill.penetration_flags.ignore_damage_limit) bound.insert(697);
        if (skill.penetration_flags.ignore_attack_immunity) bound.insert(699);
        return bound;
    }

    void verify(const ElfPet& pet, bool allow_basic = false) const {
        const auto& mark = pet.soulMark;
        const std::string at = " for pet " + std::to_string(pet.id);
        {
            bool registered = souls.contains(mark.id);
            // 2367 also names a skill. Upstream isolates the soul under a
            // dedicated program key. Require identity of both resolved handles.
            if (mark.id == 2367 && pet.id == 4750) {
                const auto& registry = SoulMarkManager::getInstance();
                const auto* program = registry.getSoulMarkProgram(mark.id);
                registered = program && souls.contains(1800060) &&
                             program == registry.getSoulMarkProgram(1800060);
            }
            require(registered && mark.has_program_ && !mark.program_.empty(),
                    "missing soul program" + at);
        }
        for (const auto& skill : pet.skills) {
            if (four_moves(pet.id) && &skill == &pet.skills[4]) {
                require(skill.id == -1 && skill.maxPP == 0 && skill.pp == 0 &&
                        skill.rawEffectRecords.empty() && !skill.skill_usable(nullptr, 0),
                        "unmasked fifth" + at);
                continue;
            }
            // A registry entry by itself does not verify attachment to this move.
            require(allow_basic || !skill.rawEffectRecords.empty(), "empty effect list" + at);
            const auto bound = bindings(skill);
            for (const auto& raw : skill.rawEffectRecords)
                require(effects.contains(raw.effect_id) && bound.contains(raw.effect_id),
                        "missing effect " + std::to_string(raw.effect_id) + at);
        }
    }
};

} // namespace astra
