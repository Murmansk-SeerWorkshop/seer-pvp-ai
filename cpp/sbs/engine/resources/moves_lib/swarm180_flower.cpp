// effect_des 288。技能与魂印共用同一层琼花。此文件只含内联函数，两个插件都可用。
// 明给的三回合与中毒转换取并集。花随受术者离场消失，不把内部截止轮公开。
#include <fsm/battleContext.h>
#include <plugin/core_api.h>
namespace flower180 {
constexpr int until = 1800001, firstHeal = 1800002, listening = 1800003;
inline int value(ElfPet &pet, int k) {
    auto &m = pet.on_stage_storage;
    auto it = m.find(k);
    const int *v = it == m.end() ? nullptr : std::any_cast<int>(&it->second);
    return v ? *v : -1;
}
inline bool converted(BattleContext *c, int t) {
    return c->roundCount < c->abnormal_status_end_round[t][int(AbnormalStatusId::Poison)] &&
           !c->is_boss_challenge && c->find_pet_with_soulmark(1 - t, 2367) >= 0;
}
inline bool active(BattleContext *c, int t) {
    return value(c->getPet(t), until) >= c->roundCount || converted(c, t);
}
inline void watch(BattleContext *c, int t, const CoreApi *api) {
    if (!c->getPet(t).on_stage_storage.emplace(listening, 1).second)
        return;
    c->event_center_.register_watcher(
        EventType::EVENT_HEAL_RESTORED, t, c->roundCount, 0, false,
        [api, t](BattleContext *b, const BattleEvent &ev) {
            if (ev.target != t || ev.amount <= 0)
                return;
            auto &pet = b->getPet(t);
            if (value(pet, firstHeal) == b->roundCount)
                return;
            if (!active(b, t))
                return;
            pet.on_stage_storage[firstHeal] = b->roundCount;
            api->apply_anomaly_checked(b, t, int(AbnormalStatusId::Poison), 2, 1 - t, 100,
                                       ChanceSource::SoulMark);
        },
        WatcherScope::ON_STAGE, c->watcher_valid_id[t], 288, BattleCallbackCopy::Audited);
}
// 两种来源都在施放方行动之后附加，首个可扣血时点是下一轮。
inline void apply(BattleContext *c, int s, int rounds, const CoreApi *api) {
    int t = 1 - s;
    if (c->getPet(t).hp <= 0)
        return;
    watch(c, t, api);
    c->getPet(t).on_stage_storage[until] = c->roundCount + rounds;
}
} // namespace flower180
