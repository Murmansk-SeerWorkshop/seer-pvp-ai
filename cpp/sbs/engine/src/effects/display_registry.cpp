// Modified by AstraSeer to serialize displays without the server. See cpp/sbs/NOTICE.txt.
// 显示面注册表实现（include/effects/display_registry.h）：
// display 段 JSON 组装 + 内核种子（kernel 自写入方与 Mark 0 的显示身份）。

#include <effects/display_registry.h>

#include <string>

#include <nlohmann/json.hpp>

namespace display_reg {

std::string DisplayRegistry::display_section_json() const {
    using Json = nlohmann::ordered_json;
    auto storage = Json::array();
    for (const auto& [key, spec] : storage_) {
        storage.push_back({{"key", key}, {"name", spec.name_zh}, {"kind", spec.kind}});
    }
    auto types = Json::array();
    for (const auto& [id, spec] : mark_types_) {
        types.push_back({{"id", id}, {"name", spec.name_zh}, {"des", spec.des}});
    }
    return Json{{"storageKeys", storage}, {"markTypes", types},
                {"duplicateKeys", duplicate_keys_}}.dump();
}

}  // namespace display_reg

// ── 内核种子（2026-11-23）────────────────────────────────────────────────
// 内核自己是写入方的 key 无法经插件登记（STATE_DISPLAY 是插件侧宏）——静态初始化补：
//   · 暴击充能 990238000+owner（src/entities/skills.cpp:992 写、暴击落地消费）
//   · Mark 0 异常免疫（include/entities/mark.h 文档语义——免控/魂免标记；
//     蚩庸之锁同用 id=0 但走 name 键控，markTypes 只收内核固定语义）
namespace {
const bool kKernelDisplaySeed = [] {
    auto& reg = display_reg::DisplayRegistry::instance();
    reg.register_storage({990238000, "暴击充能(方0)", "int", nullptr,
                          "内核种子 display_registry.cpp（写入方 skills.cpp:992）"});
    reg.register_storage({990238001, "暴击充能(方1)", "int", nullptr,
                          "内核种子 display_registry.cpp（写入方 skills.cpp:992）"});
    reg.register_mark_type({0, "异常免疫", "免控/魂免标记（Mark 0，条件魂免按 count 倒计时）",
                            "内核种子 display_registry.cpp（include/entities/mark.h）"});
    return true;
}();
}  // namespace
