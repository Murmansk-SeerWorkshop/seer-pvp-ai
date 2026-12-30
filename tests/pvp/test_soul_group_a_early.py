"""Exercise the group callbacks without depending on central registration."""
import unittest
from tests.pvp import finish_replacement
from unittest.mock import patch

from pvp import registry, soul_group_a as group, soul_group_a_early as souls
from pvp.engine import Battle
from pvp.soul_terms import _verified
from pvp.state import Cast


def duel(mark):
    owner = souls.MARKS[mark][0]
    # Keep the real opening hooks out of the fixture after group registration.
    b = Battle([dict(uid=owner, soul=mark, panel={'hp': 902}), 3389],
               [dict(uid=2987, panel={'hp': 1201}), 3389],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, mid, **kwargs):
    return Cast(u, v, u.skills[mid], True, power=u.skills[mid].power, **kwargs)


def advance(b):
    b.turn += 1
    for side in b.order:
        u = b.front(side)
        u.turn = b.turn
        u.reset_turn()


class EntryAndHp(unittest.TestCase):
    def test_earlier_rules_do_not_dispatch_any_new_phase(self):
        for version in range(1, 5):
            with self.subTest(version=version):
                b = Battle([2724, dict(uid=3022, soul=396), 3237, 3378], [2987],
                           experimental=True, rules_version=version)
                butterfly, dragon, monk, artic = b.teams[0]
                v = b.front(1)
                hp = dragon.maxhp
                group.initialize(b, dragon, v)
                self.assertEqual(dragon.maxhp, hp)
                butterfly.give('幻影留命', 2)
                self.assertIsNone(group.lethal_damage(b, butterfly, v, '真实', 10000, None))
                self.assertIsNone(group.lethal_damage(b, butterfly, v, '属性', 10000, None))
                b.switch(0, 1)
                self.assertIsNone(group.incoming_damage(b, dragon, v, '攻击', 100, None))
                b.switch(0, 2)
                monk.hp, monk.out = 0, True
                group.defeated(b, monk, v)
                self.assertEqual(v.hp, v.maxhp)
                b.switch(0, 3)
                artic.give('阿尔蒂克首回合', 1)
                group.opponent_use(b, artic, v, cast(v, artic, 24640))
                self.assertEqual(v.hp, v.maxhp)

    def test_source_owner_eid_and_actual_args(self):
        self.assertEqual(set(souls.MARKS), {128, 372, 574, 395, 396, 560, 694})
        for sid, (uid, eid, expected, active, missing) in souls.MARKS.items():
            with self.subTest(mark=sid):
                _, u, _ = duel(sid)
                self.assertEqual((u.uid, u.soul_eid), (uid, eid))
                self.assertEqual(_verified(sid, eid, expected), expected)
                self.assertTrue(active and missing)
        self.assertEqual(souls.MARKS[395][2], (75, 10, 15, 3))
        self.assertEqual(souls.MARKS[396][2], (75, 10, 15, 3, 20, 20))

    def test_128_immune_first_two_turns_only(self):
        b, u, v = duel(128)
        souls.enter(b, u, v)
        self.assertFalse(b.purge(u))
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertTrue(b.change(u, -1))
        advance(b)
        self.assertFalse(b.inflict(v, u, '麻痹'))
        advance(b)
        self.assertTrue(b.inflict(v, u, '麻痹'))
        b.switch(0, 1)
        b.switch(0, 0)
        souls.enter(b, u, v)
        self.assertTrue(b.inflict(v, u, '烧伤'))

    def test_128_limits_each_lethal_segment_after_absorption(self):
        b, u, v = duel(128)
        souls.enter(b, u, v)
        attack = cast(v, u, 19100)
        u.hp = 50
        self.assertIsNone(souls.lethal_damage(b, u, v, '攻击', 49, attack))
        self.assertEqual(souls.lethal_damage(b, u, v, '攻击', 50, attack), 49)
        u.hp = 1
        self.assertEqual(souls.lethal_damage(b, u, v, '攻击', 100, attack), 0)
        attack.bonus = True
        self.assertIsNone(souls.lethal_damage(b, u, v, '攻击', 100, attack))
        advance(b)
        for kind in ('属性', '固定', '百分比', '真实'):
            self.assertEqual(souls.lethal_damage(b, u, v, kind, 1, None), 0)
        advance(b)
        self.assertIsNone(souls.lethal_damage(b, u, v, '固定', 1, None))

    def test_128_switch_out_loses_first_entry_protection(self):
        b, u, v = duel(128)
        souls.enter(b, u, v)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertIsNone(souls.lethal_damage(b, u, v, '固定', u.hp, None))

    def test_128_pending_damage_is_retained_each_time_even_after_healing(self):
        b = Battle([2724], [2987], experimental=True, rules_version=5, audit=True)
        u, v = b.front(0), b.front(1)
        b.set_hp(u, 45, '测试')
        for kind in ('属性', '真实', '攻击', '固定', '百分比'):
            with self.subTest(kind=kind):
                self.assertIsNone(group.lethal_damage(b, u, v, kind, u.hp - 1, None))
                retained = group.lethal_damage(b, u, v, kind, u.hp, None)
                self.assertEqual(retained, u.hp - 1)
                b.set_hp(u, u.hp - retained, '测试')
                self.assertEqual(group.lethal_damage(b, u, v, kind, 999, None), 0)
                self.assertEqual(b.heal(u, 50), 50)
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_128_does_not_intercept_direct_assignment_ko_or_silent_damage(self):
        for mode in ('体力降低', '归零', '额外行动'):
            with self.subTest(mode=mode):
                b = Battle([2724], [2987], experimental=True, rules_version=5)
                u, v = b.front(0), b.front(1)
                self.assertTrue(u.value('幻影留命'))
                self.assertIsNone(souls.lethal_damage(b, u, v, mode, u.hp, None))
                if mode == '体力降低':
                    b.set_hp(u, 0, mode, src=v)
                elif mode == '归零':
                    b.ko(v, u)
                else:
                    silent = cast(v, u, 19100, bonus=True)
                    self.assertIsNone(souls.lethal_damage(b, u, v, '真实', u.hp, silent))
                    b.damage(v, u, u.hp, '真实', cast=silent)
                    self.assertTrue(u.temp['不触发遗愿'])
                self.assertEqual(u.hp, 0)
                b.resolve_ko()
                self.assertTrue(u.out and b.done)

    def test_128_replacement_clock_covers_two_turns_and_both_immunities_expire(self):
        b = Battle([2987, 2724], [2987], experimental=True, rules_version=5)
        v = b.front(1)
        b.ko(v, b.front(0))
        b.resolve_ko()
        u = b.front(0)
        self.assertEqual((u.uid, u.entries, u.turn), (2724, 1, b.turn + 1))
        u.charges['免异常'] = 1
        for turn in (2, 3, 4):
            advance(b)
            self.assertEqual(u.turn, turn)
            self.assertEqual(b.immune(u, '异常'), turn < 4)
            self.assertFalse(b.inflict(v, u, '烧伤'))
            self.assertEqual(u.charges['免异常'], int(turn < 4))
            self.assertEqual(group.lethal_damage(b, u, v, '真实', u.hp, None),
                             u.hp - 1 if turn < 4 else None)
        self.assertTrue(b.inflict(v, u, '烧伤'))

    def test_396_cap_applies_once_before_first_entry_including_bench(self):
        for sid, expected in ((395, 1004), (396, 1204)):
            with self.subTest(mark=sid):
                b = Battle([3389, dict(uid=3022, soul=sid, panel={'hp': 1004})], [2987],
                           experimental=True, rules_version=4, audit=True)
                u, v = b.teams[0][1], b.front(1)
                self.assertEqual(u.maxhp, 1004)
                b.rules_version = 5
                souls.initialize(b, u, v)
                souls.initialize(b, u, v)
                self.assertEqual((u.maxhp, u.hp), (expected, expected))
                b.set_hp(u, 99, '扣减')
                b.switch(0, 1)
                self.assertEqual((u.maxhp, u.hp), (expected, 99))
                self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_395_396_step_boundaries_and_independent_extra_reductions(self):
        for sid in (395, 396):
            b, u, v = duel(sid)
            b.limit_hp(u, 1000)
            c = cast(v, u, 19100)
            for hp, loss in ((1000, 25), (901, 25), (900, 40), (501, 85), (500, 100), (1, 100)):
                with self.subTest(mark=sid, hp=hp):
                    u.hp = hp
                    remaining = souls.incoming_damage(b, u, v, '攻击', 100, c)
                    self.assertEqual(remaining, loss if sid == 395 else loss * 80 // 100)
            u.hp = 1000
            for kind in ('属性', '固定', '百分比', '真实'):
                self.assertIsNone(souls.incoming_damage(b, u, v, kind, 100, None))
            c.ignore_reduction = 1
            self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 100, c), 100)
            c.ignore_reduction = 0
            v.temp['减伤上限'] = 1
            self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 100, c), 70 if sid == 395 else 56)

    def test_395_resamples_hp_per_segment_and_ignores_invalid_casts(self):
        b, u, v = duel(395)
        b.limit_hp(u, 1000)
        u.hp = 1000
        c = cast(v, u, 19100)
        for expected in (100, 160, 220):
            loss = souls.incoming_damage(b, u, v, '攻击', 400, c)
            self.assertEqual(loss, expected)
            u.hp -= loss
        for kw in ('missed', 'invalid', 'bonus'):
            self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 400, cast(v, u, 19100, **{kw: True})))

    def test_396_fractional_hp_boundary_muted_hit_and_stale_cast(self):
        b, u, v = duel(396)
        b.limit_hp(u, 1201)
        c = cast(v, u, 19100, hit_muted=True)
        for hp, expected in ((1081, 200), (1080, 320), (601, 680), (600, 800)):
            u.hp = hp
            self.assertEqual(group.incoming_damage(b, u, v, '攻击', 1000, c), expected)
        u.hp = u.maxhp
        c.ignore_reduction = .5
        self.assertEqual(group.incoming_damage(b, u, v, '攻击', 1000, c), 562)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 1000, c))

    def test_395_396_low_hp_is_sampled_at_start(self):
        for sid in (395, 396):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                u.hp = 300
                souls.start(b, u, v)
                self.assertFalse(b.immune(u, '异常'))
                v.hp = 1
                u.give('禁疗', 1)
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 600)
                advance(b)
                u.hp = v.hp = 100
                souls.start(b, u, v)
                v.hp += 1
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 100)
                self.assertFalse(b.immune(u, '异常'))

    def test_395_396_high_hp_immune_only_for_current_turn(self):
        for sid in (395, 396):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                v.hp = u.hp - 1
                souls.start(b, u, v)
                self.assertFalse(b.inflict(v, u, '害怕'))
                u.hp = 1
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 1)
                advance(b)
                self.assertTrue(b.inflict(v, u, '害怕'))
                souls.start(b, u, v)
                b.switch(0, 1)
                b.switch(0, 0)
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 1)

    def test_560_final_defeat_assigns_hp_then_purges_then_reverses(self):
        b, u, v = duel(560)
        v.shield, v.cover = 120, 90
        v.stages.update(atk=3, spa=-1)
        v.give('免弱化', 2)
        b.set_hp(u, 0, '测试')
        b.resolve_ko()
        self.assertTrue(u.out)
        self.assertIsNot(u, b.front(0))
        self.assertEqual((v.hp, v.shield, v.cover), (1, 120, 90))
        self.assertFalse(v.value('免弱化'))
        self.assertEqual((v.stages['atk'], v.stages['spa']), (-3, -1))
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_560_only_final_death_and_never_retargets_a_dead_foe(self):
        for key in ('不触发遗愿', '消逝', '同时阵亡', '活着换下', '主动退场'):
            with self.subTest(key=key):
                b, u, v = duel(560)
                v.stages['atk'] = 1
                if key == '活着换下':
                    b.switch(0, 1)
                else:
                    u.hp = 0
                    if key == '同时阵亡':
                        v.hp = 0
                    else:
                        (u.memory if key == '消逝' else u.temp)[key] = 1
                    b.resolve_ko()
                self.assertEqual(v.hp, 0 if key == '同时阵亡' else v.maxhp)
                self.assertEqual(b.front(1).hp, b.front(1).maxhp)

    def test_560_threshold_is_strict_and_reduction_only_next_turn(self):
        b, u, v = duel(560)
        for kw in (dict(damage=300), dict(damage=301, invalid=True),
                   dict(damage=301, missed=True), dict(damage=301, bonus=True)):
            souls.opponent_used(b, u, cast(v, u, 19100, **kw))
        souls.opponent_used(b, u, cast(v, u, 24640, damage=301))
        self.assertNotIn('减伤', u.effects)
        souls.opponent_used(b, u, cast(v, u, 19100, damage=301))
        self.assertEqual(b.damage(v, u, 200, '攻击'), 200)
        advance(b)
        self.assertEqual(b.damage(v, u, 200, '攻击'), 100)
        self.assertEqual(b.damage(v, u, 200, '固定'), 200)
        advance(b)
        self.assertEqual(b.damage(v, u, 200, '攻击'), 200)

    def test_560_switch_does_not_retarget_a_completed_attack(self):
        b, u, v = duel(560)
        old = cast(v, u, 19100, damage=301)
        b.switch(0, 1)
        b.switch(0, 0)
        souls.opponent_used(b, u, old)
        self.assertNotIn('减伤', u.effects)


class Rebirth(unittest.TestCase):
    def setUp(self):
        # This fixture tests the soul fallback without the skill implementation.
        # The integrated case below checks that a registered skill pays only once.
        from pvp.terms import references
        def unavailable(sid, **kwargs):
            return (False,) * len(references()['skills'][str(sid)])
        self.enterContext(patch('pvp.trial_effects.covered', side_effect=unavailable))

    def test_372_574_hit_energy_and_layer_caps(self):
        for sid, cap in ((372, 5), (574, 6)):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                for kw in (dict(missed=True), dict(invalid=True), dict(hit_muted=True)):
                    souls.used(b, cast(u, v, 19100, **kw))
                self.assertEqual(u.memory['神耀能量'], 0)
                souls.used(b, cast(u, v, 19100))
                self.assertEqual(u.memory['神耀能量'], 1)
                self.assertTrue(b.change(u, -1))
                souls.used(b, cast(u, v, 19100, crit=True))
                self.assertEqual(u.memory['神耀能量'], 3)
                self.assertFalse(b.change(u, -1))
                self.assertFalse(b.inflict(v, u, '睡眠'))
                self.assertEqual(souls.priority_bonus(b, u, 19100), 0)
                for _ in range(2):
                    souls.used(b, cast(u, v, 24640))
                self.assertEqual(u.memory['神耀能量'], cap)
                before = b.snapshot()
                self.assertEqual(souls.priority_bonus(b, u, 19100), 1)
                self.assertEqual(souls.priority_bonus(b, u, 24640), 0)
                self.assertEqual(before, b.snapshot())

    def test_wings_extra_reduction_and_only_fixed_immunity_at_four(self):
        for sid, cap in ((372, 5), (574, 6)):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                c = cast(v, u, 19100)
                for layers in range(cap + 1):
                    souls._set_energy(b, u, layers)
                    self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 100, c), 100 - 8 * layers)
                    self.assertEqual(b.damage(v, u, 10, '固定'), 0 if layers >= 4 else 10)
                    self.assertIsNone(souls.incoming_damage(b, u, v, '百分比', 100, None))
                self.assertEqual(b.damage(v, u, 10, '百分比'), 10)
                self.assertEqual(b.damage(v, u, 10, '真实'), 10)
                self.assertFalse(b.purge(u))
                souls._set_energy(b, u, 0)
                self.assertEqual(b.damage(v, u, 10, '固定'), 10)

    def test_legacy_wings_revive_before_victory_check_and_allow_next_defeat(self):
        for sid, roll, revived in ((372, .5, False), (372, .499, True), (574, .999, True)):
            with self.subTest(mark=sid, roll=roll):
                b = Battle([2724, dict(uid=2987, soul=sid)], [2987], experimental=True,
                           audit=True, rules_version=8)
                ally, owner = b.teams[0]
                mid = next(iter(ally.skills))
                ally.pp[mid] = 1
                b.set_hp(ally, 0, '测试')
                b.resolve_ko(during_start=True)
                self.assertTrue(ally.out)
                b.set_hp(owner, 0, '测试')
                with patch.object(b.rng, 'random', return_value=roll) as rng:
                    b.resolve_ko(during_start=True)
                self.assertEqual(rng.call_count, int(sid == 372))
                self.assertEqual(b.done, not revived)
                if revived:
                    self.assertIs(b.front(0), ally)
                    self.assertEqual((ally.hp, ally.pp[mid], ally.entries), (ally.maxhp, 1, 2))
                    self.assertFalse(ally.out or ally.temp['已判被击败'])
                    self.assertFalse(b.immune(ally, '异常'))
                    b.set_hp(ally, 0, '测试')
                    b.resolve_ko()
                    self.assertTrue(ally.out and b.done)
                self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_wings_skip_vanished_living_and_unconfirmed_death(self):
        b = Battle([2987, 2724, 3378, 3389], [2987], experimental=True)
        u, vanished, pending, living = b.teams[0]
        vanished.out = True
        vanished.memory['消逝'] = 1
        vanished.hp = pending.hp = u.hp = 0
        before = b.rng.getstate()
        b.resolve_ko()
        finish_replacement(b)
        self.assertIs(b.front(0), living)
        self.assertEqual((vanished.hp, pending.hp, u.hp), (0, 0, 0))
        self.assertEqual(before, b.rng.getstate())

    def test_wings_random_one_of_two_fallen_then_manual_choice(self):
        b = Battle([2987, 2724, 3378, 3389], [2987], experimental=True)
        u, first, second, living = b.teams[0]
        first.out = second.out = True
        first.hp = second.hp = u.hp = 0
        with patch.object(b.rng, 'choice', return_value=second) as choose:
            b.resolve_ko()
            b.resolve_ko()
        choose.assert_called_once_with([first, second])
        self.assertEqual(b.pending, (0,))
        self.assertEqual((first.hp, second.hp, living.hp), (0, second.maxhp, living.maxhp))
        b.step('switch:2', b.actions(1)[0])
        self.assertIs(b.front(0), second)

    def test_wings_protection_follows_stored_layers_on_return(self):
        b, u, v = duel(574)
        for _ in range(2):
            souls.used(b, cast(u, v, 24640))
        b.switch(0, 1)
        self.assertFalse(b.immune(u, '固定'))
        b.switch(0, 0)
        self.assertTrue(b.immune(u, '固定'))
        souls.used(b, cast(u, v, 19103))
        self.assertFalse(b.immune(u, '固定'))

    def test_372_574_recovery_from_first_use_until_leaving(self):
        for sid in (372, 574):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                u.hp = 1
                souls.used(b, cast(u, v, 24640))
                souls.after_turn(b, u, v)
                self.assertEqual(u.hp, 1)
                souls.used(b, cast(u, v, 19100))
                souls.after_turn(b, u, v)
                self.assertEqual(u.hp, 301)
                advance(b)
                souls.after_turn(b, u, v)
                self.assertEqual(u.hp, 601)
                b.switch(0, 1)
                b.switch(0, 0)
                souls.enter(b, u, v)
                self.assertTrue(b.immune(u, '异常'))
                souls.after_turn(b, u, v)
                self.assertEqual(u.hp, 601)

    def test_372_574_verdict_and_fifth_cost(self):
        for sid in (372, 574):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                attack = cast(u, v, 19102)
                souls.verdict(b, attack, False)
                self.assertEqual(u.memory['神耀能量'], 0)
                v.hp = 0
                souls.verdict(b, attack, True)
                self.assertEqual(u.memory['神耀能量'], 2)
                self.assertTrue(b.immune(u, '异常'))
                v.hp = 1000
                souls.used(b, cast(u, v, 19103, hit_muted=True))
                self.assertEqual(u.memory['神耀能量'], 2)
                souls.used(b, cast(u, v, 19103))
                self.assertEqual(u.memory['神耀能量'], 0)
                self.assertFalse(b.immune(u, '异常'))
                self.assertFalse(b.immune(u, '弱化'))

    def test_fifth_neither_powers_up_nor_spends_when_blocked(self):
        b, u, v = duel(372)
        souls._set_energy(b, u, 3)
        for field in ('invalid', 'missed', 'hit_muted', 'bonus'):
            with self.subTest(field=field):
                fifth = cast(u, v, 19103, **{field: True})
                souls.prepare(b, fifth)
                souls.used(b, fifth)
                self.assertEqual((fifth.power, u.memory['神耀能量']), (170, 3))
        fifth = cast(u, v, 19103, hit_muted=True, bypass=True)
        souls.prepare(b, fifth)
        souls.used(b, fifth)
        self.assertEqual((fifth.power, u.memory['神耀能量']), (320, 0))

    def test_fifth_yields_to_covered_term_and_checks_single_parameter(self):
        b, u, v = duel(574)
        souls._set_energy(b, u, 4)
        for guard in (patch('pvp.trial_effects.covered', return_value=(True, True, False)),
                      patch.object(souls, 'skill_args', return_value=(51,)),
                      patch.object(souls, 'trigger_tag', return_value='iconInherent')):
            with guard:
                fifth = cast(u, v, 19103)
                souls.prepare(b, fifth)
                souls.used(b, fifth)
                self.assertEqual((fifth.power, u.memory['神耀能量']), (170, 4))

    def test_574_six_layers_additive_bonus_and_ko(self):
        b, u, v = duel(574)
        u.temp['增伤'] = .2
        for _ in range(2):
            souls.used(b, cast(u, v, 24640))
        souls.prepare(b, cast(u, v, 19103))
        self.assertEqual(u.temp['增伤'], .2)
        souls.used(b, cast(u, v, 24640))
        fifth = cast(u, v, 19103)
        souls.prepare(b, fifth)
        self.assertAlmostEqual(u.temp['增伤'], .8)
        self.assertEqual(fifth.multiplier, 1)
        souls.used(b, fifth)
        self.assertEqual(u.memory['神耀能量'], 6)
        self.assertEqual(u.temp['增伤'], .2)
        souls.verdict(b, fifth, False)
        self.assertEqual(u.memory['神耀能量'], 6)
        v.hp = 0
        souls.verdict(b, fifth, True)
        v.out = True
        souls.post_ko(b, u, v)
        self.assertEqual(u.memory['神耀能量'], 0)
        self.assertFalse(b.immune(u, '异常'))
        self.assertEqual(souls.priority_bonus(b, u, 19103), 0)
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, 24640), 3)
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, 24640), 0)

    def test_energy_not_duplicated_if_trial_skill_is_registered(self):
        b, u, v = duel(574)
        with patch('pvp.trial_effects.covered', return_value=(True, True, True)):
            souls.used(b, cast(u, v, 19100, crit=True))
        self.assertEqual(u.memory['神耀能量'], 0)

    def test_energy_requires_reviewed_argument_order_and_trigger(self):
        b, u, v = duel(372)
        with patch.object(souls, 'skill_args', return_value=(1, 2)):
            souls.used(b, cast(u, v, 19100, crit=True))
        with patch.object(souls, 'trigger_tag', return_value='iconInherent'):
            souls.used(b, cast(u, v, 19100))
        self.assertEqual(u.memory['神耀能量'], 0)
        self.assertFalse(b.ledger.report(b)['rules'])
        souls.used(b, cast(u, v, 19100, crit=True, hit_muted=True, bypass=True))
        self.assertEqual(u.memory['神耀能量'], 2)
        event = b.ledger.report(b)['rules'][-1]
        self.assertEqual((event['soul'], event['eid'], event['layers']), (372, 685, 2))


class RebirthIntegration(unittest.TestCase):
    def test_registered_reward_and_spend_share_one_source(self):
        for mark in (372, 574):
            b = Battle([dict(uid=2987, soul=mark)], [dict(uid=4422, panel={'hp': 12000})],
                       rules_version=5, experimental=True, audit=True, seed=11)
            u, v = b.front(0), b.front(1)
            b.execute(u, 24640, True)
            self.assertEqual(u.memory['神耀能量'], 2)
            self.assertTrue(b.immune(u, '异常'))
            u.give('必中', 1)
            c = b.execute(u, 19103, True)
            self.assertEqual(c.power, c.move.power + 100)
            self.assertEqual(u.memory['神耀能量'], 0)
            self.assertFalse(b.immune(u, '异常'))


class Artic(unittest.TestCase):
    def test_694_seals_first_two_entries_only(self):
        b, u, v = duel(694)
        for entry in range(1, 4):
            u.entries = entry
            souls.enter(b, u, v)
            self.assertEqual(bool(v.value('封属')), entry <= 2)
            self.assertFalse(v.value('封攻'))
            advance(b)
            self.assertFalse(v.value('封属'))
            self.assertEqual(bool(v.value('封攻')), entry <= 2)
            advance(b)

    def test_694_ignores_bonus_action_and_old_entry(self):
        b, u, v = duel(694)
        souls.enter(b, u, v)
        souls.opponent_use(b, u, v, cast(v, u, 24640, bonus=True))
        attack = cast(v, u, 19100)
        b.switch(0, 1)
        b.switch(0, 0)
        souls.opponent_use(b, u, v, attack)
        self.assertEqual(v.hp, v.maxhp)
        self.assertFalse(u.charges['阿尔蒂克下次增伤'])

    def test_694_first_turn_status_including_sealed_attempt(self):
        b, u, v = duel(694)
        u.hp = 1
        souls.enter(b, u, v)
        souls.opponent_use(b, u, v, cast(v, u, 24640, invalid=True))
        souls.opponent_used(b, u, cast(v, u, 24640, invalid=True))
        self.assertEqual((u.hp, v.hp), (401, 801))
        advance(b)
        souls.opponent_use(b, u, v, cast(v, u, 24640))
        self.assertEqual((u.hp, v.hp), (401, 801))

    def test_694_next_damage_plus_persistent_capped_bonus(self):
        b, u, v = duel(694)
        souls.enter(b, u, v)
        souls.opponent_use(b, u, v, cast(v, u, 19100))
        souls.finish(b, u, v)
        advance(b)
        souls.prepare(b, cast(u, v, 30790, missed=True))
        self.assertFalse(u.temp['增伤'])
        for damage, expected in ((0, 1.3), (45, 1.3), (45, .3)):
            attack = cast(u, v, 30790, damage=damage)
            souls.prepare(b, attack)
            self.assertAlmostEqual(u.temp['增伤'], expected)
            souls.used(b, attack)
            self.assertFalse(u.temp['增伤'])
        for _ in range(6):
            advance(b)
            souls.finish(b, u, v)
        b.switch(0, 1)
        b.switch(0, 0)
        souls.enter(b, u, v)
        souls.prepare(b, cast(u, v, 30790))
        self.assertAlmostEqual(u.temp['增伤'], 1.5)


class WingSkillIntegration(unittest.TestCase):
    @unittest.skipUnless('post_ko' in registry.GROUP_SOUL_PHASES, '当前引擎缺少最终击败后时点')
    def test_574_six_layers_last_through_560_before_terminal_or_replacement(self):
        for allies in ([], [2724], [2724, 3389]):
            for reason in ('击败', '主动退场', '不触发遗愿', '消逝'):
                with self.subTest(allies=allies, reason=reason):
                    b = Battle([dict(uid=2987, soul=574)], [3237, *allies], seed=1,
                               experimental=True, rules_version=5, audit=True)
                    u, v = b.front(0), b.front(1)
                    souls._set_energy(b, u, 4)
                    u.stages['atk'] = 3
                    u.give('必中', 1)
                    b.set_hp(v, 1, '测试')
                    b.verdict(b.execute(u, 19102, True))
                    self.assertEqual((v.hp, u.memory['神耀能量']), (0, 6))
                    if reason == '消逝':
                        v.memory['消逝'] = 1
                    elif reason != '击败':
                        v.temp[reason] = 1
                    b.resolve_ko()
                    self.assertTrue(v.out)
                    self.assertEqual((b.done, b.pending), (not allies, (1,) if len(allies) > 1 else ()))
                    self.assertEqual(b.front(1).uid, 2724 if len(allies) == 1 else 3237)
                    # Reversal happens while six layers still protect the winner.
                    self.assertEqual(u.stages['atk'], 3)
                    self.assertEqual(u.hp, 1 if reason == '击败' else u.maxhp)
                    self.assertEqual(u.memory['神耀能量'], 0 if reason == '击败' else 6)
                    self.assertEqual('神耀先制' in u.effects, reason == '击败')
                    self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_2105_removes_only_one_of_two_revival_candidates(self):
        b = Battle([2724, 3237, dict(uid=2987, soul=574, panel={'hp': 9999})], [4995],
                   experimental=True, rules_version=5, audit=True)
        butterfly, monk, wings = b.teams[0]
        enemy = b.front(1)
        b.ko(enemy, butterfly)
        b.resolve_ko(during_start=True)
        b.step('switch:1', 'wait')
        b.ko(enemy, monk)
        b.resolve_ko(during_start=True)
        self.assertEqual(enemy.hp, 1)
        self.assertIs(b.front(0), wings)
        c = b.execute(enemy, 38550, True)
        b.verdict(c)
        self.assertEqual((butterfly.memory['消逝'], butterfly.maxhp), (1, 0))
        before = b.rng.getstate()
        b.ko(enemy, wings)
        b.resolve_ko()
        self.assertIs(b.front(0), monk)
        self.assertEqual((butterfly.hp, monk.hp, monk.entries), (0, monk.maxhp, 2))
        self.assertEqual(b.rng.getstate(), before)
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_post_ko_follows_defeated_and_keeps_immunity_during_reversal(self):
        b = Battle([dict(uid=2987, soul=574)], [3237, 2724], experimental=True,
                   rules_version=5, audit=True)
        u, v = b.front(0), b.front(1)
        souls._set_energy(b, u, 4)
        u.stages['atk'] = 3
        u.give('必中', 1)
        b.set_hp(v, 1, '测试')
        c = b.execute(u, 19102, True)
        with patch.object(registry, 'GROUP_SOUL_PHASES', registry.GROUP_SOUL_PHASES | {'post_ko'}):
            b.verdict(c)
        self.assertEqual((v.hp, u.memory['神耀能量']), (0, 6))
        v.out = True
        group.defeated(b, v, u)
        self.assertEqual((u.hp, u.stages['atk']), (1, 3))
        self.assertTrue(b.immune(u, '弱化'))
        group.post_ko(b, u, v)
        self.assertEqual(u.memory['神耀能量'], 0)
        self.assertFalse(b.immune(u, '弱化') or b.immune(u, '固定'))
        self.assertEqual(souls.priority_bonus(b, u, 24640), 0)
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, 24640), 3)
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_post_ko_needs_a_living_winner_and_final_retirement(self):
        for reason in ('五层', '待判', '替身', '存活', '双亡', '消逝', '主动退场', '不触发遗愿', '已补位'):
            with self.subTest(reason=reason):
                b, u, v = duel(574)
                if reason == '替身':
                    b = Battle([dict(uid=2987, soul=574)], [4950], experimental=True, rules_version=5)
                    u, v = b.front(0), b.front(1)
                    self.assertIsNotNone(v.reserve)
                layers = 5 if reason == '五层' else 6
                souls._set_energy(b, u, layers)
                v.hp, v.out = 0, True
                if reason == '待判':
                    v.out = False
                elif reason == '存活':
                    v.hp = 1
                elif reason == '双亡':
                    u.hp = 0
                elif reason == '消逝':
                    v.memory['消逝'] = 1
                elif reason in ('主动退场', '不触发遗愿'):
                    v.temp[reason] = 1
                elif reason == '已补位':
                    b.switch(1, 1, replacement=True)
                group.post_ko(b, u, v)
                self.assertEqual(u.memory['神耀能量'], layers)
                self.assertNotIn('神耀先制', u.effects)

    def test_real_skill_layer_changes_keep_fixed_immunity_in_sync(self):
        for sid in (372, 574):
            with self.subTest(mark=sid):
                b = Battle([dict(uid=2987, soul=sid)], [dict(uid=4422, panel={'hp': 12000})],
                           rules_version=5, experimental=True, audit=True, seed=11)
                u, v = b.front(0), b.front(1)
                b.execute(u, 24640, True)
                self.assertTrue(b.immune(u, '异常'))
                self.assertFalse(b.immune(u, '固定'))
                b.execute(u, 24640, True)
                self.assertEqual(u.memory['神耀能量'], 4)
                self.assertTrue(b.immune(u, '固定'))
                self.assertEqual(b.damage(v, u, 90, '固定'), 0)
                b.execute(u, 24640, True)
                c = b.execute(u, 19103, True)
                self.assertEqual(c.power, 420 if sid == 372 else 470)
                self.assertEqual(u.memory['神耀能量'], 0 if sid == 372 else 6)
                self.assertEqual(b.immune(u, '异常'), sid == 574)
                self.assertEqual(b.immune(u, '固定'), sid == 574)

    def test_verdict_skill_can_grant_fourth_layer_and_clear_sixth(self):
        b = Battle([dict(uid=2987, soul=574)], [2987, 3389],
                   rules_version=5, experimental=True, audit=True, seed=11)
        u = b.front(0)
        b.execute(u, 24640, True)
        self.assertEqual(u.memory['神耀能量'], 2)
        for move, expected in ((19100, 4), (30852, 0)):
            b.front(1).hp = 1
            u.give('必中', 1)
            u.give('先制', 1, 6)
            b.step(19102, move)
            self.assertEqual(u.memory['神耀能量'], expected)
            self.assertEqual(b.immune(u, '固定'), expected == 4)

    def test_fifth_power_per_layer_precedes_damage_and_consumption(self):
        for sid, layers, power, kept in ((372, 0, 170, 0), (372, 5, 420, 0),
                                         (574, 2, 270, 0), (574, 6, 470, 6)):
            with self.subTest(mark=sid, layers=layers):
                b, u, v = duel(sid)
                souls._set_energy(b, u, layers)
                b.limit_hp(v, 3000)
                b.set_hp(v, 3000, '测试')
                c = b.execute(u, 19103, True)
                self.assertEqual((c.power, c.move.power), (power, 170))
                self.assertAlmostEqual(c.multiplier, 1.6 if layers == 6 else 1)
                self.assertEqual(u.memory['神耀能量'], kept)
                self.assertGreater(c.damage, 0)

    def test_fifth_energy_remains_inert_under_earlier_rules(self):
        for version in range(1, 5):
            with self.subTest(version=version):
                b = Battle([dict(uid=2987, soul=574)], [3389],
                           experimental=True, rules_version=version)
                u = b.front(0)
                u.memory['神耀能量'] = 6
                c = b.execute(u, 19103, True)
                self.assertEqual((c.power, c.multiplier, u.memory['神耀能量']), (170, 1, 6))
