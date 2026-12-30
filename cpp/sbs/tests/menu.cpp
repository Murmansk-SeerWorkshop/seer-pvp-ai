// Fault injection is intentionally separate from the worker's wire protocol.
#include "session.hpp"
#include <cstdio>

using namespace astra;

namespace {
void verify_menu(const Roster& roster) {
    auto teams = roster.build_teams({Lineup{3056,3414,4676,4797,4946,4762},
                                     Lineup{4800,2987,3022,4677,5000,3740}});
    Callback callback;
    BattleFsm fsm(false, BattleFsm::LogMode::Quiet);
    auto ctx = std::make_unique<BattleContext>(&callback, teams.data(), true, 991u);
    fsm.run(ctx.get());
    auto& c = *ctx;
    require(callback.error.empty() && c.current_player_id_ == 0 && c.need_input() &&
            c.is_pvp_battle, "invalid initial state");
    auto count = [&](int side) {
        auto choices = menu(c, side);
        return std::count_if(choices.begin(), choices.end(),
                             [](const Json& item) { return item.at("type") == "switch"; });
    };
    for (const int side : {0, 1}) {
        require(count(side) == 5, "expected five bench slots");
        for (const int id : {19, 32}) {
            c.set_abnormal_status_end_round(side, id, c.roundCount + 1);
            require(count(side) == 0 && count(1 - side) == 5, "abnormal switch lock");
            c.set_abnormal_status_end_round(side, id, c.roundCount);
            require(count(side) == 5, "expired switch lock");
        }
        c.forced_expel_pending[side] = 1;
        const Json waiting = menu(c, side);
        require(waiting.size() == 1 && waiting[0].at("type") == "wait", "forced expulsion");
        c.forced_expel_pending[side] = 0;
    }
    c.rule_center_.grant_switch_lock(0, 1, 1, 2, c.roundCount);
    require(count(1) == 0 && count(0) == 5, "turn-based switch lock");

    c.currentState = State::CHOOSE_AFTER_DEATH;
    c.seerRobot[1].elfPets[0].hp = 0;
    c.seerRobot[1].elfPets[1].is_locked = true;
    c.seerRobot[1].elfPets[2].hp = 0;
    c.forced_expel_pending[1] = 1;
    c.apply_abnormal_status_for_rounds(1, 32, 1);
    require(count(0) == 5 && count(1) == 4 && menu(c, 1).size() == 4,
            "forced replacement must bypass locks, but not death");
    c.seerRobot[0].elfPets[0].hp = 0;
    require(count(0) == 5 && count(1) == 4, "joint replacement");
    c.finish_battle();
    require(menu(c, 0).empty() && menu(c, 1).empty(), "terminal menu");

    auto& pet = teams[0].elfPets[0];
    Registries plugins;
    plugins.verify(pet);
    auto rejected = [&] {
        try { plugins.verify(pet); }
        catch (const std::runtime_error&) { return true; }
        return false;
    };
    const int eid = pet.skills[0].rawEffectRecords.at(0).effect_id;
    plugins.effects.erase(eid);
    require(rejected(), "unregistered skill effect");
    plugins.effects.insert(eid);
    pet.soulMark.program_.clear();
    require(rejected(), "empty soul");
}
} // namespace

int main() {
    try {
        init_runtime();
        verify_menu(Roster(fs::path(u8"" ASTRA_CATALOG)));
        std::puts("SBS menu checks passed");
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s\n", e.what());
        return 1;
    }
}
