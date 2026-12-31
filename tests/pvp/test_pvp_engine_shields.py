"""Shield removal, consumption and disabled defenses in trial rule five."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_souls
from pvp.state import Cast


def pair(target=2724, *, version=5, trial=True):
    b = Battle([dict(uid=3586, panel={'hp': 12000})],
               [dict(uid=target, panel={'hp': 22000}), 4422],
               experimental=trial, seed=2, audit=True, rules_version=version)
    b.front(0).give('必中', 1)
    return b, b.front(0), b.front(1)


class ShieldBoundary(unittest.TestCase):
    def setUp(self):
        self.events = self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))

    def test_only_2318_explicitly_turns_consumption_into_a_break(self):
        b, u, v = pair()
        events = []

        def record(game, owner, phase, *args):
            if phase == 'shield_broken':
                events.append((args, owner.shield, game.shield_cause(owner), game.shield_cause(u)))

        self.events.side_effect = record
        v.cover = 50
        for broken in (False, True):
            v.shield = 731
            self.assertEqual(b.consume_shield(v, broken=broken), 731)
            self.assertEqual((v.shield, v.cover, b.consume_shield(v)), (0, 50, 0))
        v.shield = 123
        self.assertEqual(b.clear_shield(v), 123)
        v.shield = 200
        self.assertEqual(b.damage(u, v, 50, '攻击'), 0)
        self.assertEqual(b.damage(u, v, 162, '攻击'), 12)
        self.assertEqual(b.clear_cover(v), 50)
        self.assertEqual(events, [(('盾',), 0, reason, '') for reason in ('消耗', '击破', '消除', '击破')]
                         + [(('罩',), 0, '', '')])
        self.assertEqual(b.shield_cause(v), '')
        self.assertFalse(any(entry['residual'] for entry in b.ledger.report(b)['net']))

    def test_nested_disappearance_restores_the_outer_event_even_on_error(self):
        b, u, v = pair()
        v.shield = v.cover = 200
        seen = []

        def record(game, owner, phase, kind):
            seen.append((kind, game.shield_cause(owner)))
            if kind == '盾':
                game.clear_cover(owner)
                seen.append((kind, game.shield_cause(owner)))
                raise RuntimeError('callback')

        self.events.side_effect = record
        with self.assertRaisesRegex(RuntimeError, 'callback'):
            b.consume_shield(v)
        self.assertEqual(seen, [('盾', '消耗'), ('罩', ''), ('盾', '消耗')])
        self.assertEqual(b.shield_cause(v), '')

    def test_three_tears_suspend_absorption_not_the_shield_balance_or_cover(self):
        b, u, v = pair()
        v.shield = v.cover = 300
        v.memory['蚀砚之泪'] = 2
        self.assertEqual(b.damage(u, v, 50, '攻击'), 0)
        v.memory['蚀砚之泪'] = 3
        self.assertTrue(b.shield_disabled(v))
        self.assertEqual(b.effective_shield(v), 0)
        self.assertEqual(b.damage(u, v, 50, '攻击'), 50)
        self.assertEqual(b.damage(u, v, 30, '百分比'), 0)
        self.assertEqual((v.shield, v.cover), (250, 270))
        v.memory['蚀砚之泪'] = 0
        self.assertEqual(b.effective_shield(v), 250)
        self.assertEqual(b.damage(u, v, 30, '攻击'), 0)
        v.memory['蚀砚之泪'] = 4
        self.assertEqual(b.consume_shield(v), 220)
        self.assertEqual((v.shield, v.cover), (0, 270))
        b.switch(1, 1)
        self.assertFalse(b.shield_disabled(b.front(1)))
        b.switch(1, 0)
        self.assertTrue(b.shield_disabled(v))

    def test_disabled_26057_is_disarmed_at_disappearance_without_damage_or_status(self):
        for tears in (2, 3, 4):
            b, u, v = pair()
            u.shield = 400
            u.charges['血色护盾'] = 1
            u.memory['蚀砚之泪'] = tears
            self.assertEqual(b.clear_shield(u), 400)
            self.assertFalse(u.charges['血色护盾'])
            self.assertEqual(v.maxhp-v.hp, 400 if tears < 3 else 0)
            self.assertEqual('流血' in v.status, tears < 3)
            u.memory['蚀砚之泪'] = 0
            u.shield = 1
            b.clear_shield(u)
            self.assertEqual(v.maxhp-v.hp, 400 if tears < 3 else 0)

    def test_old_rules_and_standard_play_ignore_both_thresholds(self):
        for version, trial in ((1, True), (2, True), (3, True), (4, True), (5, False)):
            b, u, v = pair(3056 if not trial else 2724, version=version, trial=trial)
            v.shield = 80
            v.memory['蚀砚之泪'] = 4
            self.assertFalse(b.shield_disabled(v) or b.attack_immunity_disabled(v))
            self.assertEqual(b.consume_shield(v), 0)
            self.assertEqual(b.damage(u, v, 100, '攻击'), 20)
            v.give('免攻', 1)
            self.assertTrue(b.execute(u, 31894, True).blocked)


class AttackImmunity(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))

    def test_four_tears_disable_skill_immunity_but_leave_invalidation_and_reduction(self):
        for tears in (3, 4):
            b, u, v = pair()
            v.memory['蚀砚之泪'] = tears
            v.charges['免攻'] = 1
            with patch.object(b, 'resolve_hit'):
                c = b.execute(u, 31894, True)
                self.assertEqual(c.invalid, tears < 4)
                self.assertEqual(c.damage > 0, tears == 4)
                self.assertEqual(v.charges['免攻'], int(tears == 4))
                u.give('封攻', 1)
                self.assertTrue(b.execute(u, 31894, True).invalid)
            v.give('减伤', 1, 1)
            self.assertEqual(b.damage(u, v, 120, '攻击'), 0)

    def test_four_tears_leave_timed_and_charged_guards_available_for_later(self):
        for key in ('免攻击', '免伤反真', '攻击转化', '转化'):
            b, u, v = pair()
            b.set_hp(v, 1000, '消耗')
            v.memory['蚀砚之泪'] = 4
            v.charges[key] = 1
            cast = Cast(u, v, u.skills[31894], True)
            self.assertEqual(b.damage(u, v, 121, '攻击', cast=cast), 121)
            self.assertEqual((v.hp, u.hp, v.charges[key]), (879, u.maxhp, 1))
            v.memory['蚀砚之泪'] = 3
            self.assertEqual(b.damage(u, v, 121, '攻击', cast=cast), 0)
            self.assertEqual(v.charges[key], 0)
        for key in ('免攻击', '攻击转化', '转化', '免小伤', '免大伤'):
            b, u, v = pair()
            v.give(key, 2, 300 if key == '免小伤' else 1)
            v.memory['蚀砚之泪'] = 4
            self.assertFalse(b.immune(v, '攻击'))
            self.assertEqual(b.damage(u, v, 121, '攻击'), 121)
            v.memory['蚀砚之泪'] = 3
            self.assertEqual(b.damage(u, v, 121, '攻击'), 0)

    def test_four_tears_only_exclude_attacks_from_conversion_and_scales(self):
        b, u, v = pair(4500)
        v.memory['蚀砚之泪'] = 4
        self.assertEqual(b.damage(u, v, 200, '攻击'), 200)
        self.assertTrue(v.memory['红色龙鳞'])
        self.assertEqual(b.damage(u, v, 200, '固定'), 0)
        self.assertFalse(v.memory['红色龙鳞'])
        v.give('转化', 1)
        self.assertEqual(b.damage(u, v, 100, '百分比'), 0)
        self.assertEqual(v.maxhp-v.hp, 100)

    def test_crit_immunity_and_blocking_differ_from_100_percent_physical_reduction(self):
        for key in ('免暴', '免暴伤', '反暴', '抵暴', '魔君抵挡', '免物攻伤害', '双人魂印'):
            for tears in (3, 4):
                b, u, v = pair({'魔君抵挡': 3414, '双人魂印': 4950}.get(key, 2724))
                u.give('必暴', 1)
                v.memory['蚀砚之泪'] = tears
                if key == '抵暴':
                    v.charges[key] = 1
                elif key == '魔君抵挡':
                    v.temp[key] = 1
                elif key != '双人魂印':
                    v.give(key, 1)
                with patch.object(b, 'resolve_hit'):
                    c = b.execute(u, 31894, True)
                self.assertTrue(c.crit)
                self.assertEqual(c.damage > 0, tears == 4 and key != '免物攻伤害', (tears, key))
                if key == '抵暴':
                    self.assertEqual(v.charges[key], int(tears == 4))
                if key == '反暴':
                    self.assertEqual(u.maxhp-u.hp, c.raw if tears == 3 else 0)

    def test_2316_immunity_is_distinct_from_1664_invalidation(self):
        for key in ('五圣', '弱攻无效'):
            b, u, v = pair()
            v.memory['蚀砚之泪'] = 4
            v.give(key, 1)
            u.stages['atk'] = -1
            with patch.object(b, 'resolve_hit'):
                c = b.execute(u, 31894, True)
            self.assertEqual(c.invalid, key == '弱攻无效')

    def test_exposed_opponent_does_not_roll_487_or_advance_a_blocked_martial_path(self):
        for tears in (3, 4):
            b, u, v = pair(4766)
            v.memory['蚀砚之泪'] = tears
            with patch.object(b, 'resolve_hit'):
                c = b.execute(u, 31894, True)
            self.assertEqual(c.invalid, tears == 3)
            self.assertEqual(v.memory['抵挡'] > 0, tears == 3)
            b, u, v = pair(3711)
            v.memory['蚀砚之泪'] = tears
            with patch('pvp.monica.blocked', return_value=True) as blocked, patch.object(b, 'resolve_hit'):
                c = b.execute(u, 31894, True)
            self.assertEqual(c.invalid, tears == 3)
            self.assertEqual(blocked.call_count, int(tears == 3))


class ChargedReduction(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))

    def test_1265_and_1645_add_to_ordinary_reduction_while_897_and_1794_multiply(self):
        b, u, v = pair()
        v.give('减伤', 1, .25)
        v.charges['下次攻击减伤'] = v.charges['减半'] = 2
        self.assertEqual(b.damage(u, v, 400, '固定'), 400)
        self.assertEqual(b.damage(u, v, 400, '百分比'), 400)
        self.assertEqual(b.damage(u, v, 400, '攻击'), 50)
        self.assertEqual((v.charges['下次攻击减伤'], v.charges['减半']), (1, 1))
        c = Cast(u, v, u.skills[31894], True, ignore_reduction=.5)
        self.assertEqual(b.damage(u, v, 400, '攻击', cast=c), 187)
        self.assertFalse(v.charges['下次攻击减伤'] or v.charges['减半'])
        self.assertEqual(b.damage(u, v, 400, '攻击'), 300)

    def test_36147_uses_one_ordinary_and_one_extra_charge_for_all_fourteen_segments(self):
        b = Battle([4422], [dict(uid=3541, panel={'hp': 40000})], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        v.charges['下次攻击减伤'] = 2
        v.charges['减半'] = 1
        u.give('必中', 1)
        for divisor in (4, 2, 1):
            start = len(b.ledger.report(b)['events'])
            c = b.execute(u, 36147, True)
            hits = [e for e in b.ledger.report(b)['events'][start:] if e['kind'] == '攻击']
            self.assertEqual((c.hits, len(hits), hits[0]['formula']['hits']), (14, 1, 14))
            self.assertEqual([e['adjusted'] for e in hits], [e['raw']//divisor for e in hits])
            self.assertEqual(v.charges['下次攻击减伤'], int(divisor == 4))
            self.assertFalse(v.charges['减半'])
        self.assertFalse(any(entry['residual'] for entry in b.ledger.report(b)['net']))

    def test_zero_invalid_missed_and_bonus_packets_do_not_consume_the_next_direct_hit(self):
        b, u, v = pair()
        v.charges['下次攻击减伤'] = v.charges['减半'] = 1
        for key in ('invalid', 'missed', 'bonus'):
            c = Cast(u, v, u.skills[31894], True, **{key: True})
            self.assertEqual(b.damage(u, v, 400, '攻击', cast=c), 400)
        v.charges['抵减'] = 400
        self.assertEqual(b.damage(u, v, 400, '攻击'), 0)
        self.assertEqual((v.charges['下次攻击减伤'], v.charges['减半']), (1, 1))
        v.shield = 120
        self.assertEqual(b.damage(u, v, 400, '攻击'), 0)
        self.assertEqual(v.shield, 20)
        self.assertFalse(v.charges['下次攻击减伤'] or v.charges['减半'])

    def test_a_reentry_cannot_reuse_the_cast_or_the_departed_owners_reduction(self):
        b, u, v = pair()
        c = Cast(u, v, u.skills[31894], True)
        v.charges['下次攻击减伤'] = v.charges['减半'] = 2
        self.assertEqual(b.damage(u, v, 400, '攻击', cast=c), 100)
        b.switch(1, 1)
        b.switch(1, 0)
        self.assertFalse(v.charges['下次攻击减伤'] or v.charges['减半'])
        v.charges['下次攻击减伤'] = 1
        self.assertEqual(b.damage(u, v, 400, '攻击', cast=c), 400)
        self.assertEqual(v.charges['下次攻击减伤'], 1)

    def test_old_versions_and_standard_owners_keep_the_existing_charge_scope(self):
        for target, version, trial in ((2724, 4, True), (3056, 5, False), (3056, 5, True)):
            b, u, v = pair(target, version=version, trial=trial)
            v.charges['下次攻击减伤'] = v.charges['减半'] = 1
            c = Cast(u, v, u.skills[31894], True)
            self.assertEqual(b.damage(u, v, 400, '攻击', cast=c), 200)
            self.assertEqual(b.damage(u, v, 400, '攻击', cast=c), 400)
            self.assertEqual(v.charges['下次攻击减伤'], 1)


class SuccessorDefense(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))

    def test_821_applies_to_the_chosen_replacement_for_two_turns_and_exactly_two_kinds(self):
        for uid in (3056, 3541):
            b = Battle([3512, 4422, dict(uid=uid, panel={'hp': 20000})], [4586],
                       experimental=True, audit=True)
            b.party[0]['后继攻击固定减伤'] = 2
            b.ko(b.front(1), b.front(0))
            b.resolve_ko()
            self.assertEqual(b.pending, (0,))
            self.assertEqual(b.party[0]['后继攻击固定减伤'], 2)
            b.step('switch:2', b.actions(1)[0])
            v, u = b.front(0), b.front(1)
            self.assertNotIn('后继攻击固定减伤', b.party[0])
            self.assertFalse(b.teams[0][1].value('后继攻击固定减伤'))
            self.assertFalse(b.purge(v))
            for half in (True, True, False):
                for kind in ('攻击', '固定', '百分比', '真实'):
                    expected = 100 if half and kind in ('攻击', '固定') else 201
                    self.assertEqual(b.damage(u, v, 201, kind), expected, (uid, v.turn, kind))
                v.turn += 1
            self.assertFalse(any(entry['residual'] for entry in b.ledger.report(b)['net']))

    def test_first_opposing_entry_cannot_beat_a_simultaneous_successor_to_the_protection(self):
        for host in (0, 1):
            b = Battle([3512, 3541], [2724, 3022], experimental=True, host=host)
            for side in (0, 1):
                b.front(side).hp = 0
                b.party[side]['后继攻击固定减伤'] = 2
            losses = []
            with patch.object(trial_souls, 'enter', create=True,
                              side_effect=lambda b, u, v: losses.append(b.damage(u, v, 100, '固定'))):
                b.resolve_ko()
            self.assertEqual(losses, [50, 50])

    def test_821_does_not_follow_a_switched_owner_and_obeys_ordinary_defense_caps(self):
        b, u, old = pair(3541)
        b.party[1]['后继攻击固定减伤'] = 2
        b.switch(1, 1)
        v = b.front(1)
        v.give('减伤', 1, .25)
        self.assertEqual(b.damage(u, v, 400, '攻击'), 100)
        u.temp['减伤上限'] = 1
        self.assertEqual(b.damage(u, v, 400, '攻击'), 280)
        b.switch(1, 0)
        self.assertFalse(old.value('后继攻击固定减伤') or v.value('后继攻击固定减伤'))
        b.switch(1, 1)
        self.assertEqual(b.damage(u, v, 100, '固定'), 100)


class ShieldPiercing(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'has', side_effect=lambda sid, eid, **kw: eid == 2382))
        self.prepare = self.enterContext(patch.object(trial_effects, 'prepare'))
        self.enterContext(patch.object(trial_effects, 'hit'))

    @staticmethod
    def battle(version=5):
        b = Battle([4853], [dict(uid=3056, panel={'hp': 30000})], experimental=True,
                   rules_version=version, audit=True, seed=4)
        return b, b.front(0), b.front(1)

    def test_2382_is_inherent_but_needs_the_correct_source_and_exposed_target(self):
        for version, exposed in ((4, 1), (5, 0), (5, 1)):
            b, u, v = self.battle(version)
            v.memory['曝'] = exposed
            v.give('闪避攻击', 1)
            u.charges['命中失效'] = 1
            c = b.execute(u, 38171, True)
            self.assertTrue(c.hit_muted)
            self.assertEqual(not c.missed, version == 5 and exposed > 0)
        b, v, u = pair(3541)
        v.memory['曝'] = 1
        v.give('闪避攻击', 1)
        self.assertTrue(b.execute(u, 31661, True).missed)

    def test_2383_counts_only_the_portion_an_effective_shield_would_have_absorbed(self):
        for shield, tears, amount, expected in ((350, 2, 500, 250), (100, 0, 500, 100),
                                               (0, 0, 500, 0), (400, 3, 500, 0)):
            b, u, v = self.battle()
            v.shield = shield
            v.memory['蚀砚之泪'] = tears
            v.give('减伤', 1, .5)
            c = Cast(u, v, u.skills[38173], True, ignore_shield=True)
            self.assertEqual(b.damage(u, v, amount, '攻击', cast=c), 250)
            self.assertEqual((v.shield, c.ignored_shield), (shield, expected))
            event = b.ledger.report(b)['events'][-1]
            self.assertEqual((event['shield'], event.get('ignored_shield', 0)), (0, expected))
            self.assertFalse(any(entry['residual'] for entry in b.ledger.report(b)['net']))

    def test_2383_never_credits_disabled_damage_and_never_counts_the_same_shield_twice(self):
        b, u, v = self.battle()
        c = Cast(u, v, u.skills[38173], True, ignore_shield=True)
        v.shield = 420
        v.give('攻击转化', 1)
        self.assertEqual(b.damage(u, v, 400, '攻击', cast=c), 0)
        self.assertFalse(c.ignored_shield)
        del v.effects['攻击转化']
        self.assertEqual(b.damage(u, v, 120, '攻击', cast=c), 120)
        self.assertEqual(c.ignored_shield, 120)
        self.assertEqual(b.damage(u, v, 350, '攻击', cast=c), 350)
        self.assertEqual((c.ignored_shield, v.shield), (420, 420))

    def test_2383_is_retained_on_miss_invalidation_and_attributes_then_adds_to_every_segment(self):
        b, u, v = self.battle()
        u.charges['下次攻击增伤'] = 75
        u.give('增伤', 2, .25)
        v.give('闪避攻击', 1)
        self.assertTrue(b.execute(u, 38171, True).missed)
        self.assertFalse(b.execute(u, 29215, False).invalid)
        u.give('必暴', 1)
        v.charges['抵暴'] = 1
        self.assertTrue(b.execute(u, 38173, True).invalid)
        self.assertEqual(u.charges['下次攻击增伤'], 75)
        v.shield = 200

        def prepare(game, c):
            c.hits, c.ignore_shield = 3, True

        self.prepare.side_effect = prepare
        start = len(b.ledger.report(b)['events'])
        c = b.execute(u, 38173, True)
        events = [e for e in b.ledger.report(b)['events'][start:] if e['kind'] == '攻击']
        self.assertEqual([e['formula']['multiplier'] for e in events], [2, 2, 2])
        self.assertEqual((c.ignored_shield, v.shield), (200, 200))
        self.assertEqual(sum(e.get('ignored_shield', 0) for e in events), 200)
        self.assertFalse(u.charges['下次攻击增伤'])
        self.assertEqual(b.execute(u, 38173, True).multiplier, 1.25)

    def test_bonus_and_old_attacks_do_not_collect_or_consume_a_new_charge(self):
        for version, bonus in ((4, False), (5, True)):
            b, u, v = self.battle(version)
            v.shield = 420
            u.charges['下次攻击增伤'] = 75
            c = Cast(u, v, u.skills[38173], True, ignore_shield=True, power=160, bonus=bonus)
            b.strike(c)
            self.assertEqual((u.charges['下次攻击增伤'], c.multiplier, c.ignored_shield), (75, 1, 0))


class SuccessorResistance(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))

    def test_2379_affects_critical_fixed_and_percentage_only_without_modifying_base_resistance(self):
        for uid, base in ((3586, 15), (3541, 0)):
            b = Battle([4853, 3056, dict(uid=uid, panel={'hp': 30000}, resist={'暴击': 10, '固定': 5})],
                       [4586], experimental=True, audit=True, seed=7)
            old, u = b.front(0), b.front(1)
            old.charges['阵亡后继增伤抗'] = 15
            b.ko(u, old)
            b.resolve_ko()
            b.step('switch:2', b.actions(1)[0])
            v = b.front(0)
            self.assertEqual(v.charges['后继伤害抗性'], 15)
            self.assertFalse(b.teams[0][1].charges['后继伤害抗性'])
            self.assertFalse(old.charges['阵亡后继增伤抗'])
            self.assertEqual(b.damage(u, v, 100, '固定'), 80-base)
            self.assertEqual(b.damage(u, v, 100, '百分比'), 85-base)
            self.assertEqual(b.damage(u, v, 100, '真实'), 100)
            self.assertEqual(b.damage(u, v, 100, '攻击'), 100)
            regular = Cast(u, v, u.skills[36998], True, checked_crit=True, power=85)
            critical = Cast(u, v, u.skills[36998], True, crit=True, checked_crit=True, power=85)
            b.strike(regular)
            b.strike(critical)
            self.assertAlmostEqual(critical._formula['coefficient'],
                                   regular._formula['coefficient']*2*(75-base)/100)
            self.assertEqual(dict(v.resist), {'暴击': 10, '固定': 5})
            b.switch(0, 1)
            b.switch(0, 2)
            self.assertEqual(b.damage(u, v, 100, '固定'), 95-base)

    def test_2379_is_not_a_switch_inheritance_or_a_sacrifice(self):
        for why in ('主动', '献祭', '消逝', '不触发遗愿', '旧版'):
            b = Battle([4853, 3056], [3586], experimental=True, rules_version=4 if why == '旧版' else 5)
            u = b.front(0)
            u.charges['阵亡后继增伤抗'] = 15
            if why == '主动':
                b.switch(0, 1)
            else:
                u.temp['主动退场'] = int(why == '献祭')
                u.temp['不触发遗愿'] = int(why == '不触发遗愿')
                u.memory['消逝'] = int(why == '消逝')
                b.ko(b.front(1), u)
                b.resolve_ko()
            self.assertFalse(b.front(0).charges['后继伤害抗性'])
