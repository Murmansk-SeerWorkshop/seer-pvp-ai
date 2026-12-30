"""Carrier events, sure-hit and damage queries in the rule-5 C group."""
import unittest
from tests.pvp import finish_replacement

from pvp import soul_group_c as group, soul_group_c_early as early
from pvp.engine import Battle
from pvp.state import Cast


def _cast(u, v, **flags):
    return Cast(u, v, next(iter(u.skills.values())), True, **flags)


def _handoff(mark=2080, *, stacks=1, record=500):
    b = Battle([3389, 4422, dict(uid=4364, soul=mark, panel={'hp': 2500})], [4502, 4377],
               experimental=True, audit=True)
    if stacks == 2:
        b.switch(0, 1)
    b.switch(0, 2)
    owner, v = b.front(0), b.front(1)
    b.damage(v, owner, record, '攻击')
    b.trigger('opponent_used', owner, _cast(v, owner, damage=record))
    b.damage(v, owner, owner.hp, '真实')
    b.resolve_ko()
    return b, owner, v


class FlowerCarriers(unittest.TestCase):
    def test_real_knockout_manual_replacement_then_first_skill_through_group(self):
        for mark in (1588, 2080):
            b = Battle([3389, dict(uid=4364, soul=mark), 4444], [4422],
                       experimental=True, audit=True)
            b.switch(0, 1)
            b.front(0).hp = 2
            b.step(27949, 36147)
            amount = b.party[0]['群辉伤害'] // 5
            self.assertGreater(amount, 0)
            b.step('switch:0', b.actions(1)[0])
            u, v = b.front(0), b.front(1)
            group.carrier_enter(b, u, v)
            c = b.execute(u, 25534, True)
            group.carrier_used(b, u, v, c)
            group.carrier_used(b, u, v, c)
            packets = [e for e in b.ledger.report(b)['events'] if e['reason'] == '群芳加护']
            self.assertEqual([(e['kind'], e['raw']) for e in packets], [('百分比', amount)])

    def test_absorbed_attack_with_fatal_followup_and_immediate_revival(self):
        for revive in (False, True):
            b = Battle([4364], [4422], experimental=True)
            u, v = b.front(0), b.front(1)
            u.hp = 1
            u.give('免攻击', 1, removable=False)
            if revive:
                u.give('堕世', 1, removable=False)
            c = b.execute(v, 36147, True)
            self.assertEqual((c.damage, u.hp), (0, u.maxhp if revive else 0))
            b.action_end(v)
            b.action_end(v)
            self.assertEqual(b.party[0].get('群辉伤害'), 0)
            self.assertFalse(u.charges['群辉加护'])
            self.assertEqual(sum('消耗群辉加护' in line for line in b.log), 1)

    def test_typed_skill_damage_is_recorded_only_after_an_attack_lands(self):
        for mark in (1588, 2080):
            b = Battle([dict(uid=4364, soul=mark, panel={'hp': 3500})], [4502], experimental=True)
            u, v = b.front(0), b.front(1)
            typed = b.element_damage(v, u, 50, '次元龙')
            self.assertGreater(typed, 0)
            self.assertNotIn('群辉伤害', b.party[0])
            b.damage(v, u, 50, '固定')
            c = b.execute(v, 36572, True)
            self.assertGreater(c.damage, 0)
            self.assertEqual(b.party[0]['群辉伤害'], c.damage + typed)

    def test_dodge_from_another_guaranteed_skill_and_overlap_only_count_once(self):
        b = Battle([4364], [dict(uid=4502, panel={'hp': 3000})], experimental=True)
        u, v = b.front(0), b.front(1)
        u.give('避特攻', 1)
        c = b.execute(v, 36572, True)
        self.assertTrue(c.evaded and c.invalid and not c.missed)
        self.assertEqual(v.hp, 2880)
        u.give('闪避攻击', 1)
        v.give('增伤', 1, .2)
        c = b.execute(v, 36571, True)
        self.assertTrue(c.evaded and c.invalid and not c.missed)
        self.assertEqual(v.hp, 2640)
        v.give('必中', 1)
        c = b.execute(v, 36572, True)
        self.assertFalse(c.invalid or c.evaded or c.missed)
        self.assertEqual(u.charges['群辉闪避'], 2)

    def test_first_use_only_for_trial_or_standard_replacement(self):
        for mark in (1588, 2080):
            for slot in (0, 1):
                with self.subTest(mark=mark, slot=slot):
                    b, owner, v = _handoff(mark, stacks=2)
                    self.assertTrue(owner.out)
                    self.assertEqual(b.pending, (0,))
                    b.step('switch:'+str(slot), b.actions(1)[0])
                    u = b.front(0)
                    early.carrier_enter(b, u, v)
                    early.carrier_enter(b, u, v)
                    before = v.hp
                    early.carrier_used(b, u, v, _cast(u, v, bonus=True))
                    self.assertEqual(v.hp, before)
                    c = _cast(u, v)
                    early.carrier_used(b, u, v, c)
                    early.carrier_used(b, u, v, c)
                    early.carrier_used(b, u, v, _cast(u, v))
                    self.assertEqual(v.hp, before-200)
                    self.assertTrue(all(r['residual'] == 0 for r in b.ledger.report(b)['net']))

    def test_status_skill_spends_once_on_attempt_with_cover(self):
        for flags in ({'invalid': True}, {'missed': True}, {}):
            b, _, v = _handoff(1588)
            b.step('switch:0', b.actions(1)[0])
            u = b.front(0)
            early.carrier_enter(b, u, v)
            v.cover = 45
            before = v.hp
            early.carrier_used(b, u, v, Cast(u, v, u.skills[25534], True, **flags))
            self.assertEqual((v.hp, v.cover), (before-55, 0))
            early.carrier_used(b, u, v, _cast(u, v))
            self.assertEqual(v.hp, before-55)

    def test_expulsion_loses_pending_bonus_and_stale_cast_cannot_harm_a_replacement(self):
        b, _, v = _handoff()
        b.step('switch:1', b.actions(1)[0])
        u = b.front(0)
        early.carrier_enter(b, u, v)
        stale = _cast(u, v)
        b.switch(0, 0, entering=True)
        early.carrier_enter(b, b.front(0), v)
        b.switch(0, 1, entering=True)
        early.carrier_enter(b, u, v)
        before = v.hp
        early.carrier_used(b, u, v, stale)
        early.carrier_used(b, u, v, _cast(u, v))
        self.assertEqual(v.hp, before)

    def test_source_validation_version_and_no_damage_record(self):
        for changed in ('standard', 'legacy', 'eid', 'wrong_previous', 'zero'):
            b, owner, v = _handoff(record=0 if changed == 'zero' else 500)
            b.step('switch:1', b.actions(1)[0])
            u = b.front(0)
            if changed == 'standard':
                b.experimental = False
            elif changed == 'legacy':
                b.rules_version = 4
            elif changed == 'eid':
                owner.soul_eid += 1
            elif changed == 'wrong_previous':
                b.previous[0] = 0
            before = v.hp
            early.carrier_enter(b, u, v)
            early.carrier_used(b, u, v, _cast(u, v))
            self.assertEqual(v.hp, before)

    def test_double_fall_grant_survives_erasure_in_either_entry_order(self):
        for mark in (1588, 2080):
            for host in (0, 1):
                b = Battle([3389, dict(uid=4364, soul=mark, panel={'hp': 2500})],
                           [3507, 4586], experimental=True, audit=True, host=host)
                b.switch(0, 1)
                old, foe = b.front(0), b.front(1)
                b.damage(foe, old, 500, '攻击')
                b.trigger('opponent_used', old, _cast(foe, old, damage=500))
                b.damage(foe, old, old.hp, '真实')
                b.damage(old, foe, foe.hp, '真实')
                b.resolve_ko()
                for side in b.order:
                    group.carrier_enter(b, b.front(side), b.front(1-side))
                u, v = b.front(0), b.front(1)
                self.assertEqual((old.memory['消逝'], v.memory['空妄诗章']), (1, 2))
                before = v.hp
                for _ in range(2):
                    group.carrier_used(b, u, v, _cast(u, v))
                self.assertEqual((before-v.hp, u.charges['群芳后继层数']), (100, 0))
                self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))

    def test_erased_owner_cannot_issue_a_new_grant(self):
        b = Battle([3389, 4364], [3507], experimental=True)
        b.switch(0, 1)
        u = b.front(0)
        b.party[0]['群辉伤害'] = 500
        u.memory['消逝'] = 1
        u.hp, u.out = 0, True
        group.defeated(b, u, b.front(1))
        self.assertNotIn('群芳后继层数', b.party[0])

    def test_reflected_first_layer_stops_after_successor_falls(self):
        b, _, v = _handoff(1588, stacks=2)
        b.step('switch:0', b.actions(1)[0])
        u = b.front(0)
        early.carrier_enter(b, u, v)
        v.give('弹粉', 1)
        u.hp = 20
        before = v.hp
        early.carrier_used(b, u, v, _cast(u, v))
        self.assertEqual((u.hp, v.hp), (0, before))
        events = b.ledger.report(b)['events']
        self.assertEqual(sum(e['reason'] == '弹粉反伤' for e in events), 1)


class SealSwitchAndAccuracy(unittest.TestCase):
    def test_mirror_entry_attempts_submission_once_per_owner_via_normal_immunity(self):
        for host in (0, 1):
            b = Battle([4468, 3389], [4468], experimental=True, host=host)
            self.assertEqual(sum('免疫臣服' in line for line in b.log), 2)
            self.assertTrue(all('臣服' not in b.front(side).status for side in (0, 1)))
            b.switch(0, 1)
            b.switch(0, 0)
            self.assertEqual(sum('免疫臣服' in line for line in b.log), 2)

    def test_integrated_four_seals_blocks_submission_and_control_but_not_weak_status(self):
        b = Battle([4468], [dict(uid=4502, panel={'hp': 3000})], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertFalse(b.inflict(v, u, '臣服'))
        u.charges['永昌玺'] = 4
        b.turn += 1
        b.start()
        self.assertFalse(b.inflict(v, u, '诅咒'))
        self.assertTrue(b.inflict(v, u, '烧伤'))
        b.execute(u, 28212, True)
        self.assertEqual(u.charges['永昌玺'], 6)
        self.assertFalse(u.value('君临天下'))
        b.turn += 1
        b.start()
        self.assertTrue(u.value('君临天下'))

    def test_integrated_dragon_pp_and_trace_priority_caps(self):
        b = Battle([4421], [dict(uid=4502, panel={'hp': 6000})], experimental=True)
        u = b.front(0)
        u.give('耗竭', 2, 3)
        for layers, cost in ((7, 0), (6, 3)):
            u.memory['龙胆'] = layers
            before = u.pp[28088]
            b.execute(u, 28088, True)
            self.assertEqual(before-u.pp[28088], cost)
        u.pp[28088] = 0
        u.memory['龙胆'] = 7
        self.assertNotIn(28088, b.actions(0))
        b = Battle([4502], [4468], experimental=True)
        b.front(1).give('先制', 2, 7)
        self.assertEqual(b._priorities((36571, 36386)), (0, 3))
        b.turn += 1
        b.start()
        self.assertEqual(b._priorities((36571, 36386)), (0, 9))
        b.front(1).charges['永昌玺'] = 5
        b.front(0).give('先制', 1, 15)
        b.trigger('start', b.front(1))
        self.assertEqual(b._priorities((36571, 36386)), (12, 12))

    def test_dido_fifth_alternates_the_fields_once_per_turn(self):
        b = Battle([4377], [dict(uid=4502, panel={'hp': 9000})], experimental=True)
        u = b.front(0)
        for multiplier, shield, cover in ((1, 260, 130), (2.3, 390, 390)):
            c = b.execute(u, 35916, True)
            self.assertEqual((c.multiplier, u.shield, u.cover), (multiplier, shield, cover))
            b.turn += 1
            b.start()
            self.assertEqual(bool(u.value('星璨舞台')), multiplier == 1)
            self.assertEqual(bool(u.value('灵籁泳馆')), multiplier == 2.3)
            self.assertEqual(bool(u.value('必中')), multiplier == 2.3)

    def test_only_previous_turn_voluntary_switch_counts(self):
        for reason in ('主动', '驱逐', '阵亡', '献祭'):
            for arrival in (1, 2, 3):
                b = Battle([4422, 4468], [3389, 4502], experimental=True)
                early.carrier_leave(b, b.front(1), b.front(0), reason)
                b.switch(1, 1, entering=reason != '主动')
                b.turn = arrival
                b.start()
                b.switch(0, 1)
                expected = 4 if reason == '主动' and arrival == 2 else 2
                self.assertEqual(b.front(0).charges['永昌玺'], expected)

    def test_standard_switching_opponent_and_non_trial_versions(self):
        for version in range(1, 6):
            b = Battle([3389, 4468], [4422, 4502], experimental=True, rules_version=version)
            group.carrier_leave(b, b.front(1), b.front(0), '主动')
            b.switch(1, 1)
            b.turn += 1
            b.start()
            b.switch(0, 1)
            self.assertEqual(b.front(0).charges['永昌玺'], 4 if version == 5 else 0)

    def test_consecutive_double_switch_and_between_turn_replacement(self):
        b = Battle([3389, 4468], [4422, 4502], experimental=True)
        early.carrier_leave(b, b.front(1), b.front(0), '主动')
        b.switch(1, 1)
        b.turn += 1
        b.start()
        early.carrier_leave(b, b.front(1), b.front(0), '主动')
        b._switch_group([(0, 1), (1, 0)])
        self.assertEqual(b.front(0).charges['永昌玺'], 4)
        b.switch(0, 0)
        b.damage(b.front(1), b.front(0), b.front(0).hp, '真实')
        b.resolve_ko()
        finish_replacement(b)
        self.assertEqual(b.front(0).turn, 3)
        self.assertEqual(b.front(0).charges['永昌玺'], 4)

    def test_custom_status_skill_is_not_sure_hit_and_attack_does_not_bypass_invalid(self):
        b = Battle([dict(uid=4468, moves=(28206, 28211, 28212, 36391))],
                   [4502], experimental=True)
        u, v = b.front(0), b.front(1)
        attack = Cast(u, v, u.skills[36391], True)
        status = Cast(u, v, u.skills[28206], True)
        self.assertFalse(early.sure_hit(b, u, v, attack))
        u.charges['永昌玺'] = 6
        b.trigger('start', u)
        state = b.snapshot(), b.rng.getstate()
        self.assertFalse(early.sure_hit(b, u, v, status))
        self.assertTrue(early.sure_hit(b, u, v, attack))
        self.assertFalse(attack.bypass)
        self.assertEqual((b.snapshot(), b.rng.getstate()), state)
        attack.bonus = True
        self.assertFalse(early.sure_hit(b, u, v, attack))
        attack.bonus = False
        v.entries += 1
        self.assertFalse(early.sure_hit(b, u, v, attack))


class ExtraDamageQueries(unittest.TestCase):
    def test_unverified_source_does_not_gain_a_rate_when_only_kind_is_known(self):
        b = Battle([4444], [4502], experimental=True)
        u, v = b.front(0), b.front(1)
        early.used(b, _cast(u, v, damage=200))
        self.assertFalse(group.extra_damage_bonus(b, u, v, '百分比'))
        self.assertEqual(group.extra_damage_bonus(b, u, v, '百分比', direct=True), .25)
        self.assertFalse(group.extra_damage_bonus(b, u, u, '百分比', direct=True))
        self.assertEqual(b.damage(u, u, 80, '百分比'), 80)
        self.assertEqual(b.damage(u, v, 80, '百分比', reflected=True), 80)

    def test_flowers_extra_damage_uses_own_hp_not_enemy_hp_and_resets_on_leave(self):
        for mark in (1588, 2080):
            b = Battle([3389, 4422, dict(uid=4364, soul=mark)], [4502, 4377], experimental=True)
            b.switch(0, 1)
            b.switch(0, 2)
            u, v = b.front(0), b.front(1)
            u.cover = 3
            for n in (1, 2, 2):
                b.execute(u, 27949, True)
                for kind in ('固定', '百分比'):
                    self.assertAlmostEqual(early.extra_damage_bonus(b, u, v, kind) or 0,
                                           .2*n if mark == 2080 else 0)
                self.assertFalse(u.temp['增伤'])
            self.assertFalse(early.extra_damage_bonus(b, u, v, '攻击'))
            self.assertFalse(early.extra_damage_bonus(b, u, u, '固定'))
            self.assertFalse(early.extra_damage_bonus(b, u, b.teams[1][1], '固定'))
            b.switch(0, 0)
            b.switch(0, 2)
            self.assertFalse(early.extra_damage_bonus(b, u, v, '固定'))

    def test_ghost_percent_only_strict_threshold_and_timing(self):
        for amount in (0, 199, 201, 299, 300):
            b = Battle([4444], [4502], experimental=True)
            u, v = b.front(0), b.front(1)
            early.used(b, Cast(u, v, u.skills[29345], True))
            self.assertFalse(early.extra_damage_bonus(b, u, v, '百分比'))
            early.used(b, _cast(u, v, damage=amount))
            for turn in (1, 2, 3):
                b.turn = turn
                b.start()
                rate = .25 if amount < 300 and turn < 3 else 0
                self.assertEqual(early.extra_damage_bonus(b, u, v, '百分比') or 0, rate)
                self.assertFalse(early.extra_damage_bonus(b, u, v, '固定'))
                self.assertFalse(early.extra_damage_bonus(b, u, v, '真实'))
