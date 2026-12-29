// Exercise the offline display registry independently of the game database.
#include <effects/display_registry.h>
#include <nlohmann/json.hpp>
#include <stdexcept>
#include <string>

int main() {
    auto& reg = display_reg::DisplayRegistry::instance();
    const char* name = "演示 \"技能\"\\\n\t";
    const char* hint = "a\x01" "b";
    reg.register_storage({17, name, "计数", nullptr, ""});
    reg.register_storage({17, "ignored", "counter", nullptr, ""});
    reg.register_mark_type({23, name, hint, ""});
    using nlohmann::json;
    const json out = json::parse(reg.display_section_json());
    const auto& storage = out.at("storageKeys").at(0);
    const auto& mark = out.at("markTypes").back();
    if (storage.at("key") != 17 || storage.at("name") != name || storage.at("kind") != "计数" ||
        mark.at("id") != 23 || mark.at("name") != name || mark.at("des") != hint ||
        out.at("duplicateKeys") != json::array({17}))
        throw std::runtime_error("display registry serialization changed");
}
