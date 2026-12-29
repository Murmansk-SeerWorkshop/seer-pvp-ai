"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from pvp import Battle, registry, trial_souls
from tests.pvp.test_trial_watchers import battle, cast
from tests.pvp import NEUTRAL


class WingTiming(unittest.TestCase):
    def test_three_separate_merlin_conditions(self):
        b, u, v = battle(4509)
        u.hp -= 100
        v.stages['atk'] = 2
        v.temp['造成攻击伤害'] = 1
        b.trigger('battle_end', u)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(u.stage('spe'), 1)
        self.assertEqual(v.stage('atk'), 1)
        self.assertEqual(len(v.status), 2)

    def test_first_2_wings_forced_by_2_bench_deaths(self):
        b = Battle([3705, NEUTRAL, 2724], [3434], experimental=True)
        u, v = b.front(0), b.front(1)
        for p in b.teams[0][1:]:
            p.hp = 0
            p.out = True
        u.hp, v.hp = 100, 10
        b.trigger('start', u)
        self.assertTrue(u.value('必暴'))
        b.trigger('use', u, cast(u, v, first=False))
        self.assertEqual(u.shield, 300)

    def test_god_of_war_unleashes_and_absorbs_next_damage(self):
        b, u, v = battle(4327)
        u.status['中毒'] = u.turn + 2
        b.trigger('battle_end', u)
        c = cast(v, u)
        c.pp_before_use = c.move.pp
        registry.opponent_use(b, c)
        self.assertEqual(b.damage(v, u, 200, '攻击', cast=c), 0)
        self.assertEqual(b.damage(v, u, 200, '固定'), 0)
        self.assertEqual(b.damage(v, u, 50, '固定'), 50)

    def test_stallion_hit_and_chain(self):
        b, u, v = battle(3766)
        b.change(v, 1)
        b.trigger('opponent_used', u, cast(v, u))
        self.assertFalse(v.up)
        self.assertTrue(u.charges['免攻击'])
        b.trigger('post_ko', u)
        b.switch(1, 1)
        self.assertTrue('害怕' in b.front(1).status or u.up)

    def test_beast_two_independent_failed_attempts(self):
        b, u, v = battle(3584)
        v.give('免异常', 1)
        b.trigger('use', u, cast(u, v))
        registry.opponent_use(b, cast(v, u))
        b.trigger('battle_end', u)
        self.assertEqual(v.maxhp - v.hp, 2 * (u.maxhp // 3))

    def test_lantis_fires_before_opponent(self):
        b, u, v = battle(3686)
        registry.opponent_use(b, cast(v, u))
        self.assertTrue(u.up)
        self.assertEqual(v.maxhp - v.hp, v.maxhp // 3)

    def test_nune_once_lost(self):
        b, u, v = battle(4239)
        b.trigger('start', u)
        self.assertEqual(u.shield, u.maxhp // 3)
        b.clear_shield(u)
        b.trigger('battle_end', u)
        self.assertEqual(u.charges['免异常'], 1)
        self.assertIn('奔涌之潮', u.effects)

    def test_ink_first_drain(self):
        b, u, v = battle(4246)
        u.hp -= 100
        b.trigger('use', u, cast(u, v))
        b.trigger('end', u)
        self.assertEqual(u.hp, u.maxhp)

    def test_thorns_retention_only_once(self):
        b, u, v = battle(4629)
        slot = next(iter(u.pp))
        self.assertEqual(trial_souls.priority_bonus(b, u, slot), 1)
        u.hp = 1
        b.damage(v, u, 500, '攻击', cast=cast(v, u))
        self.assertEqual(u.hp, 1)
        self.assertEqual(trial_souls.priority_bonus(b, u, slot), 0)
        b.damage(v, u, 500, '攻击', cast=cast(v, u))
        self.assertEqual(u.hp, 0)

    def test_pope_redirects_only_first_critical_from_outsider(self):
        from pvp.state import follows

        b, u, v = battle(4898)
        c = cast(v, u)
        c.crit = True
        self.assertFalse(b.damage(v, u, 100, '攻击', cast=c))
        self.assertTrue(follows(v, u))
        b.trigger('battle_end', u)
        self.assertEqual(v.maxhp - v.hp, 100)
        self.assertGreater(b.damage(v, u, 100, '攻击', cast=cast(v, u)), 0)

    def test_xinghun_lethal_true_packet_consumes_rebirth(self):
        b, u, v = battle(3983)
        self.assertGreater(u.shield, 0)
        old = u.maxhp
        b.damage(v, u, old + 1, '真实')
        self.assertTrue(u.hp)
        self.assertLess(u.maxhp, old)
        b.damage(v, u, old + 1, '真实')
        self.assertFalse(u.hp)

    def test_hunter_fallen_successor(self):
        b, u, v = battle(3840)
        b.trigger('post_ko', u)
        b.switch(1, 1)
        self.assertTrue(u.up)
