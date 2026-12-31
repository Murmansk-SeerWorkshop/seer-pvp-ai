// Modified by AstraSeer for offline PvP. See cpp/sbs/NOTICE.txt.
#pragma once
#include <any>
#include <fsm/battleContext.h>
#include <optional>

namespace life119 {
// 伤害发生时点是否落在"对手出手回合"（对手行动半场：ACTION_START..EXTRA_ACTION）。
// 对手先手 = 先手半场；自己先手 = 对手在后手半场。回合结束/环境/回合外伤害都不算。
inline bool in_opponent_action_half(const BattleContext* ctx, int owner, int state_val) {
    if (!ctx || owner < 0 || owner > 1) {
        return false;
    }
    const int first_start = static_cast<int>(State::BATTLE_FIRST_ACTION_START);
    const int first_end = static_cast<int>(State::BATTLE_FIRST_EXTRA_ACTION);
    const int second_start = static_cast<int>(State::BATTLE_SECOND_ACTION_START);
    const int second_end = static_cast<int>(State::BATTLE_SECOND_EXTRA_ACTION);
    if (ctx->is_second_mover(owner)) {
        return state_val >= first_start && state_val <= first_end;
    }
    return state_val >= second_start && state_val <= second_end;
}

// 与 advisor/engine/life119.h 的私有校正命令对应，不是公开的效果来源。
// 结算后只发一次。读完即删，不能在下一次致死时重放旧校正。
template<class Storage>
std::optional<bool> take_spent(Storage& storage) {
    constexpr int command = 119000001;
    auto it = storage.find(command);
    if (it == storage.end()) return std::nullopt;
    auto flag = std::any_cast<bool>(&it->second);
    std::optional<bool> result;
    if (flag) result = *flag;
    storage.erase(it);
    return result;
}
}
