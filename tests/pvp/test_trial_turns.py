"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from unittest.mock import patch
from pvp import registry, trial_effects, trial_souls
from tests.pvp.test_trial_watchers import battle, cast
from tests.pvp.test_trial_spans import advance
from tests.pvp.test_trial_classic import paired


class AlternateClocks(unittest.TestCase):
    def test_dragon_alternates_choice_and_counts_immune(self):
        b, u, v = battle(4373)
        b.trigger('start', u)
        self.assertFalse(b.inflict(v, u, '害怕'))
        u.hp = 10
        b.trigger('battle_end', u)
        self.assertEqual(u.hp, 10 + u.maxhp // 3)
        c = cast(u, v)
        for expected in (-1, 1, -1):
            b.trigger('selected', u, c.id, 0)
            self.assertEqual(trial_souls.get_hook(b, u, 'priority_bonus')(b, u, c.id), expected)
            advance(b)

    def test_1873_compares_two_starts_and_steals_pp(self):
        b, u, v = battle(4671)
        b.trigger('start', u)
        cb = trial_souls.get_hook(b, u, 'priority_bonus')
        c = cast(u, v, False)
        self.assertEqual(cb(b, u, c.id), 1)
        old = sum(v.pp.values())
        registry.move_hook(b, 'used', c)
        self.assertEqual(sum(v.pp.values()), old - 2 * len(v.pp))
        advance(b)
        u.hp -= 100
        b.trigger('start', u)
        self.assertEqual(cb(b, u, c.id), 0)
        registry.move_hook(b, 'used', c)
        self.assertEqual(u.hp, u.maxhp)

    def test_1747_seals_are_permanent_but_cannot_kill_by_switch(self):
        b, u, v = battle(4535)
        v.temp['已切换'] = 1
        for i in range(6):
            b.trigger('battle_end', u)
        self.assertEqual(v.memory['诡符'], 4)
        v.hp = 100
        b.switch(1, 1)
        self.assertEqual(v.hp, 1)
        self.assertEqual(v.memory['诡符'], 4)

    def test_229_switch_uses_true_damage_with_a_one_hp_floor(self):
        b, _, v = battle(4535)
        b.set_hp(v, 37, '消耗')
        v.memory['诡符'] = 1
        b.switch(1, 1)
        self.assertEqual(v.hp, 1)
        packets = [e for e in b.ledger.report(b)['events'] if e['kind'] == '真实']
        self.assertEqual([e['loss'] for e in packets], [36])

    def test_pandora_success_locks_negative_stages_until_departure(self):
        b, u, v = battle(3396)
        self.assertTrue(v.down)
        self.assertFalse(b.change(u, -1))
        self.assertFalse(b.reverse_down(v))
        b.switch(0, 1)
        self.assertTrue(b.reverse_down(v))

    def test_1067_drains_incrementally_with_a_cap(self):
        b, u, v = battle(3791)
        for rate in (20, 25, 30, 30):
            v.hp = v.maxhp
            b.trigger('use', u, cast(u, v))
            self.assertEqual(v.maxhp - v.hp, v.maxhp * rate // 100)

    def test_burn_and_shield_on_arrival(self):
        b, u, v = battle(4215)
        self.assertEqual((u.shield, u.cover), (300, 300))
        u.cover = 0
        b.trigger('battle_end', u)
        self.assertIn('焚烬', v.status)
        v.status.clear()
        b.trigger('battle_end', u)
        self.assertNotIn('焚烬', v.status)

    def test_1427_strict_400_threshold(self):
        for n, name in [(399, '封属'), (400, None), (401, '封攻')]:
            b, u, v = battle(4208)
            c = cast(v, u)
            c.damage = n
            registry.on_attack(b, c)
            v.turn += 1
            self.assertEqual([k for k in ('封属', '封攻') if v.value(k)], [name] if name else [])

    def test_836_delays_direct_debit_to_after_turn(self):
        b, u, v = battle(3529)
        b.trigger('battle_end', u)
        self.assertEqual(v.hp, 5000)
        b.trigger('after_turn', u)
        self.assertEqual(v.hp, 350)

    def test_1626_swaps_without_counting_healing(self):
        b, u, v = battle(4408)
        u.hp, v.hp = 100, 200
        u.give('禁疗', 1)
        u.status['害怕'] = 3
        b.trigger('battle_end', u)
        self.assertEqual((u.hp, v.hp), (200, 100))
        self.assertIn('沉默', v.status)
        self.assertNotIn('害怕', u.status)

    def test_1719_resets_only_after_threshold_is_met(self):
        b, u, v = battle(4505)
        b.change(v, 3)
        b.trigger('start', u)
        self.assertTrue(v.up)
        registry.move_hook(b, 'used', cast(u, v))
        self.assertFalse(v.up)
        self.assertGreater(u.temp['重置等级'], 0)

    def test_1733_double_failure_channels_are_independent(self):
        b, u, v = battle(4521)
        v.give('免异常', 1)
        c = cast(u, v)
        b.trigger('before_impact', u, c)
        self.assertTrue(u.charges['涡锋害怕'])
        self.assertFalse(u.charges['涡锋冰封'])


class GlossaryTests(unittest.TestCase):
    def test_2048_and_2049_separate_300(self):
        for damage, guards, cost in [(299, 2, 0), (300, 0, 0), (301, 0, 300)]:
            b, c = paired(4535, 36762)
            v = c.target
            v.memory['诡符'] = 4
            v.give('免固定', 1)
            c.damage = damage
            trial_effects.hit(b, c)
            self.assertEqual(b.party[0].get('免异常次数', 0), guards)
            self.assertEqual(v.maxhp - v.hp, cost)
            self.assertEqual(v.memory['诡符'], 4 if damage == 300 else 0)

    def test_1739_unlocks_multiple_blessings_only_once(self):
        b, c = paired(4288, 35442)
        u, v = c.user, c.target
        u.memory.update({'威之庇护': 1, '霸之庇护': 1})
        trial_effects.hit(b, c)
        self.assertTrue(v.value('攻击命中失效'))
        self.assertEqual(sum(n == 0 for n in v.pp.values()), 2)
        self.assertFalse(u.memory['霸之庇护'])

    def test_harvest_uses_mature_seed_once_and_caps_at_five(self):
        b, c = paired(3941, 37239)
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        self.assertEqual(v.memory['晦暗之因'], 1)
        v.memory['晦暗之因'] = 5
        u.memory['秽黯之根'] = 5
        trial_effects.hit(b, c)
        self.assertEqual((v.memory['晦暗之因'], u.memory['秽黯之根']), (0, 5))

    def test_2463_for_idle_priest_and_tied_resistance(self):
        b, c = paired(3791, 38370)
        u, v = c.user, c.target
        self.assertEqual(u.element, '暗影')
        v.resist.update({'害怕': 35, '睡眠': 40, '固定': 35})
        self.assertFalse(b.inflict(u, v, '害怕', chance=0))
        self.assertEqual(v.resist['害怕'], 35)
        with patch.object(b, 'chance', side_effect=lambda n, **kw: n > 0):
            b.inflict(u, v, '害怕')
        self.assertTrue('诅咒' in v.status)
        self.assertEqual(v.resist['睡眠'], 40)
        self.assertEqual(v.resist['固定'], 35)
        registry.trial_event(b, u, 'finish')
        self.assertGreater(u.memory['祭司吸取'], 0)
        self.assertGreater(u.memory['祭司增伤'], 0)

    def test_dual_pp_cost_is_real_not_max(self):
        b, c = paired(4671, 37528)
        b.pp(c.user, -2, [37528])
        b.pp(c.target, -1, [next(iter(c.target.skills))])
        trial_effects.prepare(b, c)
        self.assertAlmostEqual(c.multiplier, 1.15)

    def test_2566_executor_breaks_conditional_gates(self):
        b, c = paired(4258, 38515)
        c.user.temp['执行者免伤'] = c.user.entries
        trial_effects.prepare(b, c)
        self.assertTrue(c.ignore_positive_defense)
        self.assertGreaterEqual(c.multiplier, 2.5)
        c.user.hp -= 100
        trial_effects.hit(b, c)
        self.assertTrue(c.user.value('弹控'))
        self.assertLess(c.target.hp, c.target.maxhp)
