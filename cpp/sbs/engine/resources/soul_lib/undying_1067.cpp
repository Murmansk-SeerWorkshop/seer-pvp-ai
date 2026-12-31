// Modified by AstraSeer for offline PvP. See cpp/sbs/NOTICE.txt.
// Modified by twangrbag for DeepSee R Training (2026).
// 免死 · 锁血族（不灭·艾恩斯 1067；真 2 命复活后续同族）
//
// 火王专条见《时点一览》157～161，技效之后、扣红之前。
#include "common.h"
#include "life119.hpp"
#include "../moves_lib/add09_carrier.h"

namespace {

constexpr int kUndyingMarkId = 1067;
struct UndyingRuntime {
    int watcher_epoch = 0;         // 每次登场单独监听，切走不保护替补
    int protected_round = -1;     // 782 只首次触发双消，留血到本轮战斗阶段结束
    bool consumed = false;         // ①免死是否已消耗（全场仅一次）
    bool high_hp_pending = false;  // ②本回合"高体待焚烬"是否仍待触发
};

// 取/建 1067 运行时槽。
UndyingRuntime& undying_runtime(BattleContext* ctx, int owner) {
    auto& storage = ctx->getPet(owner).soulmark_storage;
    if (!storage.count(kUndyingMarkId)) {
        storage[kUndyingMarkId] = UndyingRuntime{};
    }
    auto& state = std::any_cast<UndyingRuntime&>(storage[kUndyingMarkId]);
    if (auto flag = life119::take_spent(storage)) {
        state.consumed = *flag;
        state.protected_round = -1;
    }
    return state;
}

// 只有命中的攻击进入这两个伤害结算节点。行动方已经完成本招技效，尚未扣红。
// 不能等 EVENT_TAKE_DAMAGE，首次致死会先走锁血，普通受击也会晚于扣红。
EffectResult fire_before_damage(BattleContext* ctx, const EffectArgs& args) {
    const int owner = args.int_args[0], attacker = 1 - owner;
    if (ctx->watcher_valid_id[owner] != args.int_args[1] ||
        ctx->getPet(owner).hp <= 0 || ctx->getPet(attacker).hp <= 0 ||
        ctx->ws.skill_type_view[attacker] == static_cast<int>(SkillType::Attribute)) {
        return EffectResult::kOk;
    }
    auto& pending = undying_runtime(ctx, owner).high_hp_pending;
    if (!pending) return EffectResult::kOk;
    pending = false;
    const auto result = g_core->apply_anomaly(ctx, attacker,
        static_cast<int>(AbnormalStatusId::Incinerate), 2, owner);
    if (!anomaly_triggered(result)) g_core->break_round_effects(ctx, attacker);
    return EffectResult::kOk;
}

// ② 回合开始：体力>对手 → 置"本回合受击焚烬"待触发。
EffectResult soulmark_1067_round_start(BattleContext* ctx, const EffectArgs& args) {
    if (!ctx) {
        return EffectResult::kOk;
    }
    const int owner = resolve_owner_from_args(ctx, args);
    if (owner < 0 || owner > 1) {
        return EffectResult::kOk;
    }
    ElfPet& self = ctx->getPet(owner);
    ElfPet& opp = ctx->getPet(ctx->opponent(owner));
    UndyingRuntime& rt = undying_runtime(ctx, owner);
    rt.high_hp_pending = self.hp > 0 && opp.hp > 0 && self.hp > opp.hp;
    if (rt.high_hp_pending) {
        // 出手流程只执行行动方的桶。时点各挂一轮，不算可断回合，宿主离场即失效。
        const int attacker = 1 - owner;
        for (auto st : {State::BATTLE_FIRST_ATTACK_DAMAGE, State::BATTLE_SECOND_ATTACK_DAMAGE}) {
            Effect fx(kUndyingMarkId, 0, attacker, 0,
                      EffectArgs(std::vector<int>{owner, ctx->watcher_valid_id[owner]}), fire_before_damage);
            auto node = std::make_unique<ContinuousEffect>(fx, st, attacker, 1, ctx->roundCount);
            node->source_id_ = kUndyingMarkId;
            node->scope_ = EffectScope::TEAM;
            node->once_ = true;
            ctx->register_soulmark_effect(st, attacker, std::move(node));
        }
    }
    return EffectResult::kOk;
}

// ① 扣血后只处理锁血、双消及对方烧伤。
EffectResult soulmark_1067_arm_undying(BattleContext* ctx, const EffectArgs& args) {
    if (!ctx) {
        return EffectResult::kOk;
    }
    const int owner = resolve_owner_from_args(ctx, args);
    if (owner < 0 || owner > 1) {
        return EffectResult::kOk;
    }
    UndyingRuntime& rt = undying_runtime(ctx, owner);
    if (rt.watcher_epoch == ctx->watcher_valid_id[owner]) {
        return EffectResult::kOk;
    }
    rt.watcher_epoch = ctx->watcher_valid_id[owner];
    for (auto type : {EventType::EVENT_TAKE_DAMAGE, EventType::EVENT_LETHAL_DAMAGE_TAKEN}) {
        ctx->event_center_.register_watcher(
            type, owner, ctx->roundCount, /*duration_rounds=*/0,
            /*once=*/false,
            [owner](BattleContext* wctx, const BattleEvent& ev) {
                if (ev.target != owner || wctx->currentState > State::BATTLE_ROUND_END) {
                    return;  // 术语一：回合结束后的伤害不在保命范围内。
                }
                ElfPet& self = wctx->getPet(owner);
                UndyingRuntime& und = undying_runtime(wctx, owner);
                if (self.hp == 0 && und.protected_round == wctx->roundCount) {
                    self.hp = 1;
                    return;
                }
                if (ev.actor != 1 - owner ||
                    !life119::in_opponent_action_half(wctx, owner, ev.state)) return;
                // 视为致死也消耗首次机会，仍有体力时不改写实际扣血。
                if ((self.hp == 0 || ev.type == EventType::EVENT_LETHAL_DAMAGE_TAKEN) && !und.consumed) {
                    und.protected_round = wctx->roundCount;
                    und.consumed = true;   // 先耗, 幂等
                    if (self.hp == 0) self.hp = 1;
                    const int opp = wctx->opponent(owner);
                    g_core->clear_stat_boosts_as(wctx, owner, owner);
                    g_core->clear_stat_boosts(wctx, opp);
                    g_core->break_round_effects(wctx, owner);
                    g_core->break_round_effects(wctx, opp);
                    g_core->apply_anomaly(wctx, opp, static_cast<int>(AbnormalStatusId::Burn),
                                          /*rounds=*/2, owner);
                }
            },
            WatcherScope::ON_STAGE, ctx->watcher_valid_id[owner], kUndyingMarkId);
    }
    return EffectResult::kOk;
}

// 回合结束：
//   ② 本轮未进入命中攻击结算时，保留原有回合末补断；已尝试焚烬的不会重复断。;
//   ③ 若自身体力<对手 → 恢复自身已损失体力的1/2。
EffectResult soulmark_1067_round_end(BattleContext* ctx, const EffectArgs& args) {
    if (!ctx) {
        return EffectResult::kOk;
    }
    const int owner = resolve_owner_from_args(ctx, args);
    if (owner < 0 || owner > 1) {
        return EffectResult::kOk;
    }
    ElfPet& self = ctx->getPet(owner);
    ElfPet& opp = ctx->getPet(ctx->opponent(owner));
    UndyingRuntime& rt = undying_runtime(ctx, owner);
    if (rt.high_hp_pending) {
        rt.high_hp_pending = false;
        g_core->break_round_effects(ctx, ctx->opponent(owner));
    }
    if (self.hp > 0 && opp.hp > 0 && self.hp < opp.hp) {  // ③ 低体 → 回已损1/2
        const int max_hp = self.numericalBase[NumericalPropertyIndex::HP];
        const int lost = max_hp > 0 ? max_hp - self.hp : 0;
        if (lost > 0) {
            g_core->heal_amount(ctx, owner, lost / 2);
        }
    }
    return EffectResult::kOk;
}

// ── 效果注册（静态自注册：dlopen 时进本 dylib 的表）──
    // 不灭·艾恩斯 1067：三子句——①不死锁血(受致命伤留1血+清双方+烧伤,每场1次)
    //   ②回合开始高体→受击焚烬/未焚断回合 ③回合结束低体→回已损1/2。
    SOUL_PROGRAM(kUndyingMarkId, {SoulMarkNodeRef(State::OPERATION_ENTER_EXIT_STAGE, &soulmark_1067_arm_undying,
                         /*once=*/false, /*early=*/false, SoulScope::STAGE, true),
         SoulMarkNodeRef(State::BATTLE_ROUND_START, &soulmark_1067_round_start,
                         /*once=*/false, /*early=*/false, SoulScope::STAGE, true),
         SoulMarkNodeRef(State::BATTLE_ROUND_END, &soulmark_1067_round_end,
                         /*once=*/false, /*early=*/false, SoulScope::STAGE, true)});

}  // namespace
