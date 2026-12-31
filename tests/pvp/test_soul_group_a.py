"""Scope and callback contract for the optional rule-5 A group."""
import unittest
from unittest.mock import patch

from pvp import Battle, soul_group_a as group, trial_souls
from pvp.catalog import DEFAULT, profile
from pvp.soul_terms import _verified
from pvp.state import Cast


def fixture(mark=968):
    b = Battle([dict(uid=group.MARKS[mark][0], soul=mark), 3389], [3389, 3532],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


class RecoveryWindows(unittest.TestCase):
    def test_470_one_siphon_per_successful_heal_and_after_turn_uses_next_budget(self):
        b = Battle([3516], [2724], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        v.memory['留魂之蛊'] = 2
        self.assertEqual(b.heal(v, 20), 0)
        self.assertEqual(v.hp, v.maxhp)
        b.set_hp(v, 300, '消耗')
        b.set_hp(u, 100, '消耗')
        for hp in (270, 240, 250):
            self.assertEqual(b.heal(v, 10), 10)
            self.assertEqual(v.hp, hp)
        self.assertEqual(u.hp, 180)
        v.close_turn()
        b.heal(v, 10)
        self.assertEqual(v.hp, 220)
        v.turn += 1
        v.reset_turn()
        b.heal(v, 10)
        b.heal(v, 10)
        self.assertEqual((v.hp, u.hp), (200, 260))
        self.assertEqual(v.memory['留魂之蛊'], 2)
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_470_cannot_return_the_carriers_retained_hp(self):
        b = Battle([3516], [2724], experimental=True)
        u, v = b.front(0), b.front(1)
        v.memory['留魂之蛊'] = 1
        u.hp, v.hp = 100, 1
        self.assertEqual(b.heal(v, 10), 10)
        self.assertEqual((u.hp, v.hp), (110, 1))

    def test_470_true_siphon_never_kills_a_reserve_with_a_second_body(self):
        b = Battle([3516], [2724, 4950], experimental=True)
        u, v, p = b.front(0), b.front(1), b.teams[1][1]
        p.memory['留魂之蛊'] = 1
        p.hp, u.hp = 25, 100
        second = p.reserve.hp
        group.after_heal(b, u, v, p, 1)
        self.assertEqual((p.hp, p.reserve.hp, u.hp), (1, second, 124))

    def test_1985_gross_heal_then_once_per_parasite_with_new_layers(self):
        b, u, v = fixture(1985)
        b.set_hp(u, 100, '消耗')
        b.set_hp(v, 100, '消耗')
        v.shield, v.cover = 400, 400
        v.memory['留魂之蛊'] = 2
        query = trial_souls.get_hook(b, u, 'after_heal')
        query(b, u, v, v, 0)
        self.assertEqual((u.hp, v.hp), (100, 100))
        query(b, u, v, v, b.heal(v, 10))
        self.assertEqual((u.hp, v.hp), (180, 30))
        query(b, u, v, v, b.heal(v, 110))
        self.assertEqual((u.hp, v.hp), (180, 140))
        v.memory['留魂之蛊'] = 3
        query(b, u, v, v, b.heal(v, 1))
        self.assertEqual((u.hp, v.hp), (220, 101))
        b.turn += 1
        u.turn = v.turn = b.turn
        query(b, u, v, v, b.heal(v, 2))
        self.assertEqual((u.hp, v.hp), (323, 0))
        self.assertEqual((v.shield, v.cover), (400, 400))
        report = b.ledger.report(b)
        self.assertEqual([e['loss'] for e in report['events'] if e['kind'] == '汲取'],
                         [80, 40, 103])
        self.assertTrue(all(row['residual'] == 0 for row in report['net']))

    def test_1985_no_return_when_on_bench_or_fallen_and_no_vanished_source(self):
        for state in ('后备', '阵亡', '消逝', '旧版', '异侧', '已消逝目标'):
            with self.subTest(state=state):
                b, u, v = fixture(1985)
                p = b.teams[1][1]
                b.index[0] = 1
                p.memory['留魂之蛊'] = 1
                u.hp = 100
                if state == '旧版':
                    b.rules_version = 4
                if state in ('阵亡', '消逝'):
                    u.hp, u.out = 0, True
                    u.memory['消逝'] = int(state == '消逝')
                if state == '已消逝目标':
                    p.memory['消逝'] = 1
                if state == '异侧':
                    p = b.front(0)
                    p.memory['留魂之蛊'] = 1
                before = u.hp, p.hp
                group.after_heal(b, u, v, p, 50)
                self.assertEqual((u.hp, p.hp), (before[0], before[1]-40*int(state in ('后备', '阵亡'))))

    def test_1985_chain_cannot_reuse_a_parasite_during_a_return_heal(self):
        b = Battle([3516], [3516], experimental=True, rules_version=4)
        b.rules_version = 5
        u, v = b.front(0), b.front(1)
        for p in (u, v):
            p.memory['留魂之蛊'] = 1
            p.hp = 100
        heal = b.heal
        def post_heal(p, amount, **kwargs):
            gain = heal(p, amount, **kwargs)
            group.after_heal(b, b.enemy(p), p, p, gain)
            return gain
        with patch.object(b, 'heal', side_effect=post_heal) as mock:
            self.assertEqual(b.heal(v, 50), 50)
            self.assertEqual((u.hp, v.hp), (100, 150))
            self.assertEqual(mock.call_count, 3)

    def test_1985_bench_siphon_handles_revive_and_preserves_waiting_second_body(self):
        for uid, revive in ((3389, False), (3389, True), (4950, False)):
            with self.subTest(uid=uid, revive=revive):
                b = Battle([3516], [3532, uid], experimental=True, rules_version=4, audit=True)
                b.rules_version = 5
                u, v, p = b.front(0), b.front(1), b.teams[1][1]
                for target in (u, p):
                    b.set_hp(target, 25, '消耗')
                p.temp['无圣显'] = int(revive)
                p.memory['留魂之蛊'] = 1
                group.after_heal(b, u, v, p, 1)
                self.assertEqual(u.hp, 25 if uid == 4950 else 50)
                self.assertEqual(p.hp, p.maxhp if revive else 25 if uid == 4950 else 0)
                self.assertEqual(p.out, not p.hp)
                self.assertEqual(1 in b.choices(1), bool(p.hp))
                self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_849_heal_query_only_during_last_opponents_action(self):
        b, u, v = fixture(849)
        reserve = b.teams[1][1]
        query = trial_souls.get_hook(b, u, 'blocks_opponent_heal')
        v.temp['行动开始'] = 1
        self.assertFalse(query(b, u, v))
        reserve.hp, reserve.out = 0, True
        before = b.snapshot(), b.rng.getstate()
        self.assertTrue(query(b, u, v))
        self.assertTrue(query(b, u, v))
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        self.assertFalse(query(b, u, reserve))
        v.acted = True  # End-of-action effects still belong to this action.
        self.assertTrue(query(b, u, v))
        v.temp['行动结束'] = 1
        self.assertFalse(query(b, u, v))
        v.reset_turn()
        self.assertFalse(query(b, u, v))
        reserve.memory['消逝'] = 1
        v.temp['行动开始'] = 1
        self.assertTrue(query(b, u, v))
        b.rules_version = 4
        self.assertFalse(query(b, u, v))


class SoulGroupA(unittest.TestCase):
    @unittest.skipUnless(hasattr(Battle, 'element_damage'), '需要引擎属性伤害入口')
    def test_element_damage_real_packet_is_clamped_only_in_survival_window(self):
        for sid in (128, 782):
            for enabled in (True, False):
                with self.subTest(mark=sid, enabled=enabled):
                    b = Battle([group.MARKS[sid][0]], [3389], experimental=True, rules_version=5,
                               audit=True, seed=1)
                    u, v = b.front(0), b.front(1)
                    if sid == 128 and not enabled:
                        u.turn = b.turn = 3
                        u.reset_turn()
                    v.temp['使用技能'] = int(enabled)
                    v.acted = not enabled
                    u.shield, u.cover = 100, 200
                    full = u.hp
                    for _ in range(2):
                        b.element_damage(v, u, 2000, '普通', reason='试验属性伤害')
                    self.assertEqual((u.hp, u.shield, u.cover), (int(enabled), 100, 200))
                    self.assertEqual(u.temp['技能承伤'], 0)
                    report = b.ledger.report(b)
                    hits = [e for e in report['events'] if e['kind'] == '属性']
                    self.assertEqual(sum(e['loss'] for e in hits), full-int(enabled))
                    if enabled:
                        self.assertEqual(u.temp['属性承伤'], full-1)
                        self.assertEqual([e['prevented'] for e in hits], [2001-full, 2000])
                    self.assertTrue(all(row['residual'] == 0 for row in report['net']))

    @unittest.skipUnless(hasattr(Battle, 'element_damage'), '需要引擎属性伤害入口')
    def test_attribute_packet_ignores_wings_reflection_and_reinhardt_heal(self):
        for sid in (372, 574, 1985, 849):
            with self.subTest(mark=sid):
                b = Battle([dict(uid=group.MARKS[sid][0], soul=sid)], [3389],
                           experimental=True, rules_version=5, audit=True, seed=2)
                u, v = b.front(0), b.front(1)
                u.shield = u.cover = 400
                if sid in (372, 574):
                    u.memory['神耀能量'] = 4
                    u.give('免固定', 1)
                amount = u.maxhp//3+1
                u.give('弹粉', 1)
                self.assertEqual(b.element_damage(v, u, amount, '普通'), amount)
                self.assertEqual((u.hp, v.hp, u.shield, u.cover), (u.maxhp-amount, v.maxhp, 400, 400))
                self.assertEqual([e['kind'] for e in b.ledger.report(b)['events']], ['属性'])

    def test_roster_queries_use_current_members_including_ordinary_fallen(self):
        for sid in (372, 574, 849, 1985, 1756):
            with self.subTest(mark=sid):
                b, u, v = fixture(sid)
                # A one-pass roster can exclude a slot even if its physical
                # history is still available. Do not fall back to raw indices.
                allies = b.teams[u.side]
                ally, foe = allies[1], b.teams[v.side][1]
                ally.hp, ally.out = 0, True
                foe.element = '龙'
                foe.uid = 3809
                foe.memory['留魂之蛊'] = v.memory['留魂之蛊'] = 1
                with patch.object(b, 'members', side_effect=lambda s: iter([b.front(s)]),
                                  create=True) as members:
                    if sid in (372, 574, 1985):
                        u.hp, u.out = 0, True
                        group.defeated(b, u, v)
                        self.assertEqual(ally.hp, 0)
                        self.assertEqual(foe.memory['留魂之蛊'], 1)
                        self.assertEqual(v.memory['留魂之蛊'], int(sid != 1985))
                    elif sid == 849:
                        group.enter(b, u, v)
                        self.assertEqual(foe.hp, foe.maxhp)
                        self.assertEqual(u.temp['魔君减伤'], 0)
                    else:
                        v.element = '龙'
                        group.enter(b, u, v)
                        self.assertEqual(u.memory['黯龙余恨'], 10)
                    members.assert_called()

    def test_elemental_lethal_does_not_imply_fixed_or_percentage_reactions(self):
        for sid in (128, 782):
            with self.subTest(mark=sid):
                b, u, v = fixture(sid)
                group.enter(b, u, v)
                v.temp['使用技能'] = 1
                hp = u.hp
                query = trial_souls.get_hook(b, u, 'lethal_damage')
                for kind, amount in (('属性', hp-1), ('消耗', hp), ('直接扣除', hp)):
                    self.assertIsNone(query(b, u, v, kind, amount, None))
                self.assertEqual(query(b, u, v, '属性', hp, None), hp-1)
                u.hp = 1
                self.assertEqual(query(b, u, v, '属性', 1, None), 0)
                b.rules_version = 4
                self.assertIsNone(query(b, u, v, '属性', 1, None))
        b, u, v = fixture(1985)
        u.shield = 400
        u.hp = 1
        group.after_extra_damage(b, u, v, '属性', u.maxhp)
        self.assertEqual((u.hp, u.shield), (1, 400))

    def test_exact_reviewed_bindings_only(self):
        # 707 and 841 are separately registered in soul_group_a_special.
        self.assertEqual(set(group.MARKS), {
            128, 372, 574, 395, 396, 560, 694, 718, 722, 2093, 752, 1209, 782,
            804, 1736, 817, 1718, 828, 1985, 847, 849, 928, 1474, 968, 999, 1756,
        })
        for sid, (uid, eid, args, active, missing) in group.MARKS.items():
            with self.subTest(soul=sid):
                self.assertNotIn(uid, DEFAULT)
                valid = profile(uid, experimental=True)['souls']
                self.assertIn((sid, eid), [(s['id'], s['effect_id']) for s in valid])
                self.assertEqual(_verified(sid, eid, args), args)
                self.assertTrue(active.strip() and missing.strip())

    def test_old_rules_wrong_identity_and_bench_are_inert(self):
        for field, value in (('soul', 707), ('uid', 3389), ('soul_eid', 989),
                             ('trial_only', False), ('hp', 0), ('bench', 1),
                             *(('rules_version', n) for n in range(1, 5))):
            with self.subTest(field=field, value=value):
                b, u, v = fixture()
                if field == 'rules_version':
                    b.rules_version = value
                elif field == 'bench':
                    b.index[0] = value
                else:
                    setattr(u, field, value)
                u.give('魔尊强攻', 1)
                c = Cast(u, v, u.skills[32393], True, damage=281)
                before = b.snapshot(), b.rng.getstate()
                group.enter(b, u, v)
                group.prepare(b, c)
                group.after_attack(b, c)
                self.assertEqual(group.priority_bonus(b, u, c.id), 0)
                self.assertFalse(c.crit)
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)
                self.assertFalse(b.ledger.report(b)['rules'])

    def test_only_current_pair_including_entry_number_can_receive_a_cast(self):
        b, u, v = fixture()
        c = Cast(u, v, u.skills[32393], True, damage=281)
        rng = b.rng.getstate()
        v.entries += 1
        group.after_attack(b, c)
        v.entries -= 1
        u.entries += 1
        group.after_attack(b, c)
        self.assertEqual(b.rng.getstate(), rng)
        self.assertEqual(group.priority_bonus(b, u, -1), 0)
        group.after_attack(b, Cast(u, v, c.move, True, damage=281))
        self.assertNotEqual(b.rng.getstate(), rng)
        b, u, v = fixture(560)
        attack = next(move for move in v.skills.values() if move.attack)
        group.opponent_used(b, u, Cast(v, b.teams[0][1], attack, True, damage=301))
        self.assertFalse(u.effects)
        group.opponent_used(b, u, Cast(v, u, attack, True, damage=301))
        self.assertIn('减伤', u.effects)

    def test_priority_queries_are_pure_for_every_form(self):
        for sid in group.MARKS:
            with self.subTest(soul=sid):
                b, u, v = fixture(sid)
                group.enter(b, u, v)
                group.start(b, u, v)
                before = b.snapshot(), b.rng.getstate(), b.log[:], b.ledger.report(b)
                for mid in u.skills:
                    self.assertIs(type(group.priority_bonus(b, u, mid)), int)
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.log, b.ledger.report(b)), before)

    def test_bonus_strikes_are_not_new_uses(self):
        b, u, v = fixture()
        u.give('魔尊强攻', 1)
        c = Cast(u, v, u.skills[32393], True, damage=281, bonus=True)
        before = b.snapshot(), b.rng.getstate()
        group.prepare(b, c)
        group.after_attack(b, c)
        group.used(b, c)
        self.assertFalse(c.crit)
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_new_events_use_current_trial_front_and_correct_source(self):
        for mode in ('版本', '标准', '标志', '替补', '形态', 'EID', '过期', '对手', '额外', '死亡', '正常'):
            with self.subTest(mode=mode):
                b, u, v = fixture(999)
                m = next(s for s in u.skills.values() if s.attack)
                c = Cast(u, v, m, True, hits=3, bonus=mode == '额外')
                hook = trial_souls.get_hook(b, u, 'use')
                if mode == '版本':
                    b.rules_version = 4
                elif mode == '标准':
                    b.experimental = False
                elif mode == '标志':
                    u.trial_only = False
                elif mode == '替补':
                    b.index[0] = 1
                elif mode == '形态':
                    u.uid = 3637
                elif mode == 'EID':
                    u.soul_eid = 2141
                elif mode == '过期':
                    v.entries += 1
                elif mode == '死亡':
                    u.hp = 0
                before = v.hp
                hook(b, u, b.teams[1][1] if mode == '对手' else v, c)
                self.assertEqual(before-v.hp, 18 if mode == '正常' else 0)

    def test_specialized_queries_do_not_consume_layers_or_draw_rng(self):
        for sid in (372, 574):
            b, u, v = fixture(sid)
            hook = trial_souls.get_hook(b, u, 'reflect_extra_damage')
            for layers in (3, 4, 5):
                u.memory['神耀能量'] = layers
                before = b.snapshot(), b.rng.getstate()
                for kind in ('攻击', '真实', '固定', '百分比', '属性'):
                    self.assertIs(hook(b, u, v, kind), kind == '固定' and layers >= 4)
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)
            b.rules_version = 4
            self.assertFalse(hook(b, u, v, '固定'))
        b, u, v = fixture(2093)
        u.charges.update(九劫之痕=1, 百炼之炎=1)
        self.assertFalse(group.reflect_extra_damage(b, u, v, '固定'))
        self.assertTrue(group.blocks_status(b, u, v, '焚烬'))
        self.assertTrue(group.blocks_status(b, u, v, '麻痹'))
        self.assertFalse(group.blocks_status(b, u, v, '睡眠'))
        self.assertFalse(group.blocks_status(b, u, b.teams[1][1], '焚烬'))
        b.experimental = False
        self.assertFalse(group.blocks_status(b, u, v, '麻痹'))

    def test_shield_and_counterattack_only_receive_matching_cast_and_entry(self):
        b, u, v = fixture(1985)
        c = Cast(v, u, next(x for x in v.skills.values() if x.attack), True)
        hook = trial_souls.get_hook(b, u, 'shield_broken')
        hook(b, u, b.teams[1][1], '盾')
        self.assertEqual(v.hp, v.maxhp)
        hook(b, u, v, '盾')
        self.assertEqual(v.hp, v.maxhp-v.maxhp//3)
        v.entries += 1
        group.opponent_use(b, u, v, c)
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 100, c))
        c = Cast(v, u, c.move, True)
        group.opponent_use(b, u, v, c)
        self.assertEqual(group.incoming_damage(b, u, v, '攻击', 100, c), 50)
        self.assertIsNone(group.incoming_damage(b, u, v, '真实', 100, c))
        u.entries += 1
        group.on_attack(b, u, v, c)
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 100, c))
