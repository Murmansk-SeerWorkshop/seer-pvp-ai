// 竞技，effect_icon 2110、2367、2448、1121。编号均为本次登场的私有记忆。
#include "add14_common.h"
#include "../moves_lib/swarm180_flower.cpp"
namespace {
using namespace add14;
enum { JackActive = 1800010, JackDrain, CloudStart, FoeStart, CloudCrit, SteelGuard, QueenLow, QueenCap };

bool attackedThisRound(C *c, int s) {
    return c->skill_use_seq[s] > c->ws.skill_use_seq_round_start[s] &&
           c->ws.skill_type_view[s] != int(SkillType::Attribute);
}

// 婕克拉德。净变化取六项有符号和的绝对值。复制叠加，见 Fight Lab 术语八 §六。
R jackStart(C *c, A a) {
    int s = a.int_args[0], t = 1 - s;
    g_core->stat_drop(c, t, 5, 2, s);
    int net = 0;
    bool up = true, down = true;
    for (int v : c->ability_levels[t]) {
        net += v;
        up &= v > 0;
        down &= v < 0;
    }
    int n = std::abs(net);
    if (n >= 2)
        g_core->apply_anomaly_checked(c, t, int(AbnormalStatusId::Parasite), random_anomaly_duration(), s, 100,
                                      ChanceSource::SoulMark);
    if (n >= 6 && (up || down)) {
        for (int i = 0; i < 6; ++i) {
            if (up)
                g_core->stat_change(c, t, i, 1);
            else
                g_core->stat_drop(c, t, i, 1, s);
        }
        for (int i = 0; i < 6; ++i)
            g_core->stat_change(c, s, i, c->ability_levels[t][i]);
    }
    put(c, s, JackActive, n >= 12);
    put(c, s, JackDrain, 0);
    return ok;
}
R resetFoe(C *c, A a) {
    int s = a.int_args[0], t = 1 - s;
    if (c->on_stage[s] != a.int_args[1] || c->getPet(s).hp <= 0 || !read(c, s, JackActive))
        return ok;
    int total = 0;
    for (int i = 0; i < 6; ++i) {
        int n = c->ability_levels[t][i];
        if (n)
            g_core->stat_change(c, t, i, -n);
        total += std::abs(n - c->ability_levels[t][i]);
    }
    put(c, s, JackDrain, read(c, s, JackDrain) + total);
    return ok;
}
R jackEnter(C *c, A a) {
    int s = a.int_args[0];
    // 两人都可能用招，复用库坦的行动后时点，先让本技能的强化或弱化落地。
    c->event_center_.register_watcher(
        EventType::EVENT_SKILL_USED, s, c->roundCount, 0, false,
        [s](C *b, const BattleEvent &e) {
            if (!read(b, s, JackActive) || e.actor < 0 || e.actor > 1)
                return;
            auto st = b->is_second_mover(e.actor) ? State::BATTLE_SECOND_AFTER_ACTION
                                                  : State::BATTLE_FIRST_AFTER_ACTION;
            Effect fx(1800020 + s, 0, e.actor, 0, EffectArgs(std::vector<int>{s, b->on_stage[s]}), resetFoe);
            auto node = std::make_unique<ContinuousEffect>(fx, st, e.actor, 1, b->roundCount);
            node->source_id_ = 2110;
            node->once_ = true;
            b->register_soulmark_effect(st, e.actor, std::move(node));
        },
        WatcherScope::ON_STAGE, c->watcher_valid_id[s], 2110, BattleCallbackCopy::Audited);
    return ok;
}
R jackEnd(C *c, A a) {
    int s = a.int_args[0], n = read(c, s, JackDrain);
    if (n > 0)
        g_core->drain_hp_amount(c, s, 1 - s, n * 100);
    return ok;
}

// 始祖灵兽。阵容节点只负责中毒改写。显式琼花由技能或战斗阶段结束节点挂给对手。
R poisonAura(C *c, A a) {
    int s = a.int_args[0];
    if (c->find_pet_with_soulmark(s, 2367) >= 0)
        flower180::watch(c, 1 - s, g_core);
    return ok;
}
R cloudStart(C *c, A a) {
    int s = a.int_args[0];
    put(c, s, CloudStart, c->getPet(s).hp);
    put(c, s, FoeStart, c->getPet(1 - s).hp);
    if (read(c, s, CloudCrit) >= c->roundCount)
        c->ws.must_crit[s] = true;
    return ok;
}
R cloudEnd(C *c, A a) {
    int s = a.int_args[0];
    auto &p = c->getPet(s);
    int cap = resolve_pet_max_hp(p);
    if (p.hp <= 0)
        return ok;
    if (p.hp > read(c, s, CloudStart)) {
        all(c, s, 1);
        for (int i : {2, 3})
            g_core->stat_change(c, s, i, 2);
        if (2 * p.hp > cap)
            flower180::apply(c, s, 3, g_core);
    } else {
        bool low = p.hp * 2 < cap;
        int amount = cap * (low ? 2 : 1) / 3;
        g_core->heal_amount(c, s, amount);
        if (low)
            pink(c, s, amount);
    }
    return ok;
}
R cloudAttack(C *c, A a) {
    int s = a.int_args[0], t = 1 - s;
    if (!attackedThisRound(c, s) || c->getPet(t).hp <= 0 || c->getPet(s).hp <= 0)
        return ok;
    if (c->getPet(t).hp < read(c, s, FoeStart))
        put(c, s, CloudCrit, c->roundCount + 2);
    else
        c->rule_center_.grant_switch_lock(s, 1800060, t, 1, c->roundCount + 1);
    return ok;
}

// 派鲁基达。是否处于强化在加攻命后判，无强化分支整回合锁定。
R steelEnter(C *c, A a) {
    c->register_pink_damage_effect(
        PinkDamagePhase::REDUCE_EXTRA, a.int_args[0],
        [](C *b, int s) {
            auto &d = b->resolvedPink;
            if (d.target == s && read(b, s, SteelGuard))
                d.final = d.final * 30 / 100;
        },
        EffectScope::ON_STAGE, BattleCallbackCopy::Audited);
    return ok;
}
R steelStart(C *c, A a) {
    int s = a.int_args[0];
    for (int i : {0, 5})
        g_core->stat_change(c, s, i, 1);
    const bool strong = boosted(c, s);
    put(c, s, SteelGuard, !strong);
    if (strong)
        c->ws.must_crit[s] = true;
    return ok;
}
R steelAfter(C *c, A a) {
    int s = a.int_args[0], t = 1 - s;
    if (!attackedThisRound(c, s) || !c->crit_happened[s] || c->getPet(t).hp <= 0)
        return ok;
    bool failed = c->ws.skill_exec_result[s] == SkillExecResult::SKILL_INVALID;
    if (failed) {
        int n = resolve_pet_max_hp(c->getPet(t)) * 2 / 3;
        g_core->deal_pink_damage(c, t, n, DamageKind::PERCENT_VALUE, s);
        if (c->getPet(s).hp > 0)
            g_core->heal_amount(c, s, n);
        g_core->seal_skill(c, s, t, 2448, false, true, 1, 0, true, -1, EffectScope::ON_STAGE, false, 100,
                           false);
    } else
        g_core->drain_hp(c, s, t, 3);
    return ok;
}
R steelEnd(C *c, A a) {
    int s = a.int_args[0];
    if (read(c, s, SteelGuard) && c->getPet(s).hp > 0)
        g_core->heal_amount(c, s, resolve_pet_max_hp(c->getPet(s)) / 3);
    return ok;
}

// 幻世·海瑟薇：锁存回合初血线。350 是直接扣至，不走伤害、吸取或治疗。
R queenStart(C *c, A a) {
    int s = a.int_args[0];
    auto &p = c->getPet(s);
    int max = resolve_pet_max_hp(p);
    put(c, s, QueenLow, 2 * p.hp < max);
    put(c, s, QueenCap, 0);
    if (2 * p.hp > max) {
        if (c->roundChoice[s][0] == 1 && !attack(c, s))
            ++c->ws.preemptive_level[s];
        for (auto &pct : c->ws.damage_reduce_add[s])
            if (!pct) {
                pct = p.hp == max ? 50 : 35;
                break;
            }
    }
    return ok;
}
R queenAfter(C *c, A a) {
    int s = a.int_args[0];
    if (read(c, s, QueenLow) && attackedThisRound(c, s) && c->getPet(1 - s).hp > 0)
        g_core->drain_hp(c, s, 1 - s, 3);
    return ok;
}
R queenEnd(C *c, A a) {
    int s = a.int_args[0], hp = c->getPet(1 - s).hp;
    if (hp > 350 && c->getPet(s).hp < hp)
        put(c, s, QueenCap, c->on_stage[1 - s] + 1);
    return ok;
}
R cap(C *c, A a) {
    int s = a.int_args[0];
    auto &foe = c->getPet(1 - s);
    if (read(c, s, QueenCap) == c->on_stage[1 - s] + 1 && foe.hp > 350)
        foe.hp = 350;
    return ok;
}
} // namespace
SOUL_PROGRAM(2110, {ADD14_NODE(OPERATION_ENTER_EXIT_STAGE, jackEnter),
                    ADD14_NODE(BATTLE_ROUND_START, jackStart), ADD14_NODE(BATTLE_ROUND_END, jackEnd)})
// 2367 仅程序登记与锁切来源独立编号，见 SoulMarkManager::getSoulMarkProgram。
SOUL_PROGRAM(1800060,
             {SoulMarkNodeRef(State::BATTLE_ROUND_START, poisonAura, false, false, SoulScope::ROSTER, true),
              ADD14_NODE(BATTLE_ROUND_START, cloudStart), ADD14_NODE(BATTLE_ROUND_END, cloudEnd),
              ADD14_NODE(BATTLE_OPPONENT_DEFEAT_STATUS, cloudAttack)})
SOUL_PROGRAM(2448,
             {ADD14_NODE(OPERATION_ENTER_EXIT_STAGE, steelEnter), ADD14_NODE(BATTLE_ROUND_START, steelStart),
              ADD14_NODE(BATTLE_FIRST_AFTER_ACTION, steelAfter),
              ADD14_NODE(BATTLE_SECOND_AFTER_ACTION, steelAfter),
              ADD14_NODE(BATTLE_ROUND_REDUCTION_NEW_ROUND_END, steelEnd)})
SOUL_PROGRAM(1121,
             {ADD14_NODE(BATTLE_ROUND_START, queenStart), ADD14_NODE(BATTLE_FIRST_AFTER_ACTION, queenAfter),
              ADD14_NODE(BATTLE_SECOND_AFTER_ACTION, queenAfter), ADD14_NODE(BATTLE_ROUND_END, queenEnd),
              ADD14_NODE(BATTLE_OLD_ROUND_END_2, cap)})
