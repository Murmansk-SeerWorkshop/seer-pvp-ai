#pragma once
#include <any>
#include <optional>

namespace life119 {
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
