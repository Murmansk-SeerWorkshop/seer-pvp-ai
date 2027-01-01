#pragma once

#include <astra_gear.h>
#include "text.hpp"
#include <algorithm>
#include <cstdint>
#include <limits>
#include <optional>
#include <string_view>
#include <utility>
#include <vector>

#include <fsm/battleFsm.h>
#include <fsm/battleContext.h>
#include <fsm/iControlBlock.h>
#include <server/legal_actions.h>
#include <nlohmann/json.hpp>

namespace astra {

using Json = nlohmann::json;
using Action = BattleFsm::ActionType;

inline std::array<Lineup, 2> parse_teams(const Json& groups) {
    std::array<Lineup, 2> ids{};
    require(groups.is_array() && groups.size() == ids.size(), "expected two teams");
    for (int side : {0, 1}) {
        const auto& team = groups[side];
        require(team.is_array() && team.size() == ids[side].size(), "expected six slots");
        for (std::size_t i = 0; i < team.size(); ++i)
            ids[side][i] = static_cast<int>(number(team[i], 1, std::numeric_limits<int>::max()));
    }
    return ids;
}

inline void apply_inventory(Teams& teams, const Json& bags) {
    require(bags.is_array() && bags.size() == teams.size(), "expected two inventories");
    // SeerAPI 4c7b35c4, same order and carrying limits as pvp/items.py.
    // The FSM uses the index in the sorted map. Keep zeroes so omitted and
    // exhausted medicines never renumber another item in the next decision.
    constexpr std::pair<int, unsigned> limits[] = {{300701, 99}, {300749, 5}, {300750, 5}, {300751, 5}};
    for (int side : {0, 1}) {
        const auto& bag = bags[side];
        require(bag.is_object(), "expected an inventory object");
        std::size_t found = 0;
        for (const auto& [id, maximum] : limits) {
            const auto it = bag.find(std::to_string(id));
            const bool present = it != bag.end();
            teams[side].medicines[id] = present ? static_cast<int>(number(*it, 0, maximum)) : 0;
            found += present;
        }
        require(found == bag.size(), "unknown medicine");
    }
}

struct Decision {
    Action type;
    int slot;
};
using Joint = std::array<std::optional<Decision>, 2>;

inline std::optional<Decision> parse_action(const Json& input, const Json& choices) {
    if (choices.empty()) {
        require(input.is_null(), "seat is not choosing");
        return std::nullopt;
    }
    fields(input, {"type", "slot"});
    auto slot = static_cast<int>(number(input.at("slot"), 0, 5));
    require(std::find(choices.begin(), choices.end(), input) != choices.end(), "illegal action");
    const auto& type = input.at("type");
    if (type == "skill") return Decision{Action::SELECT_SKILL, slot};
    if (type == "switch") return Decision{Action::CHOOSE_PET, slot};
    if (type == "item") return Decision{Action::USE_MEDICINE, slot};
    return Decision{Action::NONE, slot};
}

inline Json menu(const BattleContext& c, int side) {
    Json actions = Json::array();
    if (c.finish_flag) return actions;
    const auto& team = c.seerRobot[side].elfPets;
    const int active = c.on_stage[side];
    const bool replacement = c.currentState == State::CHOOSE_AFTER_DEATH && team[active].hp <= 0;
    if (!replacement && c.forced_expel_pending[side] != 0) {
        actions.push_back({{"type", "wait"}, {"slot", 0}});
        return actions;
    }

    // The upstream menu for seat 1 is prospective before seat 0 submits.
    // Its can_act flag indicates whose input the FSM reads first, not eligibility.
    const auto options = server::compute_legal_actions(c, side);
    if (!replacement) {
        for (const auto& choice : options.skills)
            if (choice.usable)
                actions.push_back({{"type", "skill"}, {"slot", choice.index}});
    }
    const bool blocked = !replacement &&
        (c.has_active_abnormal_status(side, 19) || c.has_active_abnormal_status(side, 32) ||
         c.rule_center_.is_switch_locked(side, c.roundCount));
    if (!blocked) {
        for (const auto& choice : options.pets)
            if (!choice.on_stage && (replacement ? choice.hp > 0 : choice.usable))
                actions.push_back({{"type", "switch"}, {"slot", choice.slot}});
    }
    if (!replacement) {
        for (const auto& choice : options.medicines)
            if (choice.usable)
                actions.push_back({{"type", "item"}, {"slot", choice.index}});
    }
    if (!replacement && options.can_skip)
        actions.push_back({{"type", "wait"}, {"slot", 0}});
    require(!actions.empty(), "SBS returned no legal decision");
    return actions;
}

struct Callback final : IControlBlock {
    std::string error;
    void wait_for_input(BattleContext*) override {}
    void async_write(int, const std::string& text, BattleContext*, BattleFsm*) override {
        if (error.empty()) error = text;
    }
    void on_fsm_paused(BattleContext*) override {}
};

// No data from a partially collected turn is returned to the caller.
class Match {
    Callback callback_;
    BattleFsm fsm_{false, BattleFsm::LogMode::Quiet};
    BattleContext ctx_;
    int limit_;
    bool capped_ = false;
    bool text_ = false;
    server::BlindChoice<Decision> locked_;

    void run() {
        fsm_.run(&ctx_);
        require(callback_.error.empty(), "SBS rejected a verified action");
        require(!ctx_.effect_arg_faulted && ctx_.effect_arg_faults.empty(),
                "SBS effect argument failure");
        require(ctx_.finish_flag || ctx_.need_input(), "unexpected FSM pause");
        // A full final round finishes in the FSM before any replacement menu.
        capped_ = ctx_.finish_flag && ctx_.roundCount >= limit_;
    }

public:
    Match(const Teams& teams, unsigned seed, int limit,
          std::optional<text::Options> options = std::nullopt)
        : ctx_(&callback_, teams.data(), true, seed), limit_(limit), text_(options.has_value()) {
        if (options) {
            ctx_.host_side = options->host;
            ctx_.astra_host_tie = options->host_tie;
            ctx_.astra_end_initiative = options->end_by_order;
            ctx_.standby_initialized = options->has_standby;
            for (int s:{0,1}) {
                ctx_.standby_pet_ids[s] = options->unused[s];
                ctx_.standby_is_spirit_king[s] = options->kings[s];
                ctx_.standby_hp_consume_kit[s] = options->consumers[s];
            }
            ctx_.enable_tape(true);
        }
        ctx_.effect_arg_fail_fast = true;
        ctx_.max_rounds = limit_;
        run();
    }

    bool single_replacement() const {
        const auto& c = ctx_;
        return c.currentState == State::CHOOSE_AFTER_DEATH &&
               ((c.seerRobot[0].elfPets[c.on_stage[0]].hp > 0) !=
                (c.seerRobot[1].elfPets[c.on_stage[1]].hp > 0));
    }

    void submit(Joint pair, int first = -1) {
        if (text_) ctx_.tape_.clear_delivered();
        locked_.prepare(pair, ctx_.currentState == State::CHOOSE_AFTER_DEATH, ctx_.on_stage,
            ctx_.getPet(0).hp > 0, ctx_.getPet(1).hp > 0,
            [&](int side, Decision d) {
                const char* kind = d.type == Action::SELECT_SKILL ? "skill" :
                    d.type == Action::CHOOSE_PET ? "switch" :
                    d.type == Action::USE_MEDICINE ? "item" : "wait";
                const auto legal = menu(ctx_, side);
                return std::find(legal.begin(), legal.end(),
                                 Json{{"type", kind}, {"slot", d.slot}}) != legal.end();
            }, Decision{Action::NONE, 0});
        int needed = int(pair[0].has_value()) + int(pair[1].has_value());
        require(needed > 0 && !ctx_.finish_flag, "battle finished");
        const bool replacing = ctx_.currentState == State::CHOOSE_AFTER_DEATH;
        ctx_.astra_entry_targets.clear();
        if (pair[0] && pair[1] && pair[0]->type == Action::CHOOSE_PET &&
            pair[1]->type == Action::CHOOSE_PET) {
            // The caller can provide submission order. Without that evidence
            // use the reference defaults, never infer it from speed.
            ctx_.set_current_player(first >= 0 ? first :
                (replacing ? ctx_.host_side : ctx_.challenger_side()));
        }
        std::array<bool, 2> sent{};
        for (int i = 0; i < needed; ++i) {
            // A replacement can remove the other seat's need to replace.
            if (i && replacing &&
                (ctx_.finish_flag || ctx_.currentState != State::CHOOSE_AFTER_DEATH)) break;
            const int side = ctx_.current_player_id_;
            require(side >= 0 && side < 2 && !sent[side] && pair[side].has_value(),
                    "unexpected input seat");
            sent[side] = true;
            const auto choice = *pair[side];
            const int packet[]{side, static_cast<int>(choice.type), choice.slot, 0};
            const auto bytes = reinterpret_cast<const char*>(packet);
            ctx_.m_buffer.assign(bytes, bytes + sizeof packet);
            ctx_.is_empty = false;
            run();
        }
    }

    Json snapshot() const {
        const auto& c = ctx_;
        const bool done = c.finish_flag;
        const bool replacement = c.currentState == State::CHOOSE_AFTER_DEATH;
        if (!done && !replacement)
            require(!c.operation_collected[0] && !c.operation_collected[1],
                    "partial operation collection");
        const int left = c.settlement_alive_count(0), right = c.settlement_alive_count(1);
        Json winner = nullptr;
        if (done && (!capped_ || limit_ == 50) && left != right) winner = int(right > left);
        Json out{
            {"ok", true}, {"phase", done ? "done" : replacement ? "replace" : "turn"},
            {"turn", std::min(c.roundCount + 1, limit_)},
            {"active", {c.on_stage[0], c.on_stage[1]}},
            {"alive", {left, right}}, {"winner", winner}
        };
        out["entry_targets"] = c.astra_entry_targets;
        if (text_) out["text"] = text::snapshot(c, capped_);
        for (int side : {0, 1}) {
            const auto& team = c.seerRobot[side].elfPets;
            Json hp = Json::array(), max_hp = Json::array(), pp = Json::array();
            for (const auto& pet : team) {
                hp.push_back(pet.hp);
                max_hp.push_back(pet.numericalBase[NumericalPropertyIndex::HP]);
            }
            for (const auto& skill : team.at(c.on_stage[side]).skills) pp.push_back(skill.pp);
            out["hp"].push_back(std::move(hp));
            out["max_hp"].push_back(std::move(max_hp));
            out["pp"].push_back(std::move(pp));
            const bool sealed = !done && locked_.held(side, c.on_stage[side], team[c.on_stage[side]].hp > 0);
            if (text_) out["text"]["sealed"].push_back(sealed);
            out["legal"].push_back(sealed ? Json::array({Json{{"type", "wait"}, {"slot", 0}}})
                                         : menu(c, side));
            if (!c.seerRobot[side].medicines.empty()) {
                Json bag = Json::object();
                for (const auto& [id, count] : c.seerRobot[side].medicines)
                    bag[std::to_string(id)] = count;
                out["inventory"].push_back(std::move(bag));
            }
        }
        return out;
    }
};

class Worker {
    Roster roster_;
    std::unique_ptr<Match> battle_;
    Json legal_;

public:
    explicit Worker(const fs::path& path) : roster_(path) {}

    Json call(const Json& request) {
        if (request.at("op") == "info") {
            fields(request, {"op"});
            return {{"ok", true}, {"protocol", 1}, {"backend", "astra-sbs"}};
        }
        if (request.at("op") == "catalog") {
            fields(request, {"op"});
            return roster_.report();
        }
        const bool rich = request.at("op") == "text";
        if (rich || request.at("op") == "reset") {
            std::optional<text::Options> options;
            if (rich) {
                fields(request, {"op", "teams", "seed", "limit", "host", "tie_break",
                                 "turn_end_order"}, {"equipment", "inventory", "standby"});
                options = text::options(request);
            } else {
                fields(request, {"op", "teams", "seed", "limit"}, {"equipment", "inventory"});
            }
            const auto seed = number(request.at("seed"), 0, UINT32_MAX);
            const auto limit = number(request.at("limit"), 1, rich ? 1000 : 50);
            auto teams = rich ? text::build(roster_, request.at("teams")) :
                                roster_.build_teams(parse_teams(request.at("teams")));
            if (options && request.contains("standby"))
                text::standby(*options, roster_, teams, request.at("standby"));
            if (request.contains("equipment")) astra_gear::apply(teams, request.at("equipment"));
            if (request.contains("inventory")) apply_inventory(teams, request.at("inventory"));
            auto fresh = std::make_unique<Match>(teams, seed, static_cast<int>(limit), options);
            auto view = fresh->snapshot();
            legal_ = view.at("legal");
            battle_ = std::move(fresh);
            return view;
        }

        require(request.at("op") == "step", "unsupported operation");
        int first = -1;
        if (request.contains("switch_first")) {
            fields(request, {"op", "actions", "switch_first"});
            first = int(number(request.at("switch_first"), 0, 1));
        } else
        {
            fields(request, {"op", "actions"});
        }
        require(battle_ != nullptr, "reset required");
        const auto& actions = request.at("actions");
        require(actions.is_array() && actions.size() == 2, "expected a pair of actions");
        require(!legal_[0].empty() || !legal_[1].empty(), "battle finished");
        // Validate BOTH against the same menu before the first packet reaches SBS.
        const Joint pair{parse_action(actions[0], legal_[0]), parse_action(actions[1], legal_[1])};
        require(first < 0 || (!battle_->single_replacement() && pair[0] && pair[1] &&
                              pair[0]->type == Action::CHOOSE_PET &&
                              pair[1]->type == Action::CHOOSE_PET), "expected two switches");
        try {
            battle_->submit(pair, first);
            auto view = battle_->snapshot();
            legal_ = view.at("legal");
            return view;
        } catch (...) {
            // After submission we cannot roll back via SBS's restricted clone().
            // Discard the interrupted match rather than accidentally emitting a partial turn.
            battle_.reset();
            throw std::runtime_error("SBS failed during submission; reset required");
        }
    }
};

} // namespace astra
