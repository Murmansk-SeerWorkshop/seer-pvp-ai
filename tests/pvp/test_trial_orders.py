"""Future orders use the invalidation result and preserve an erased attack."""

import unittest

from pvp import registry, Battle
from pvp.state import Cast
from tests.pvp.test_trial_locks import duel
from tests.pvp.test_december_effects import supported
from tests.pvp import NEUTRAL


class Orders(unittest.TestCase):
    def test_seerapi_shapes_and_initial_backline(self):
        b = Battle([NEUTRAL, 4604], [NEUTRAL], experimental=True, rules_version=11)
        self.assertEqual(b.teams[0][1].memory['未来指令'], 3)
        for sid, eid in zip((37110, 28598, 28599, 37113, 37114), range(2111, 2116)):
            self.assertTrue(supported(sid, eid))
            self.assertFalse(supported(sid, eid, 10))

    def test_246_suppressed_attack_keeps_zero_damage_and_executes_hit(self):
        b = duel(4604)
        u, v = b.front(0), b.front(1)
        v.give('防护', 2)
        u.give('封攻', 2)
        c = b.execute(u, 37110, True)
        self.assertTrue(c.invalid and c.bypass)
        self.assertFalse(c.damage)
        self.assertFalse(v.value('防护'))
        self.assertEqual(b.party[0].get('免异常次数'), 2)
        self.assertEqual(u.memory['未来指令'], 2)
        self.assertIn(c.id, b.actions(0))
        self.assertFalse(v.charges['崩溃封属'])

    def test_muted_hit_no_pp_and_no_force_on_clean_hit(self):
        b = duel(4604)
        u = b.front(0)
        u.pp[28599] = 0
        self.assertIn(28599, b.actions(0))
        b.execute(u, 28599, True)
        self.assertEqual(u.memory['未来指令'], 3)
        u.give('属性命中失效', 2)
        c = b.execute(u, 28599, True)
        self.assertTrue(c.bypass and c.hit_muted)
        self.assertEqual(u.memory['未来指令'], 2)

    def test_real_collapse_survives_switch_and_link_is_only_a_tier(self):
        b = duel(4604)
        u, v = b.front(0), b.front(1)
        u.memory['未来指令'] = 0
        u.memory['未来链接'] = 1
        u.give('封攻', 1)
        c = b.execute(u, 37110, False)
        self.assertNotIn(c.id, b.actions(0))
        self.assertEqual(u.memory['未来链接'], 1)
        self.assertTrue(b.execute(v, 20017, True).invalid)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertNotIn(c.id, b.actions(0))
        self.assertIsNone(b.execute(u, c.id, True))
        b.switch(1, 1)
        b.switch(1, 0)
        self.assertFalse(v.charges['崩溃封属'])

    def test_fifth_uses_earliest_and_final_order_requires_empty_alternatives(self):
        b = duel(4604)
        u, v = b.front(0), b.front(1)
        u.memory['未来指令'] = 0
        for i, mid in enumerate(list(u.pp)[:4]):
            c = Cast(u, v, u.skills[37114], True, invalid=True, bypass=True)
            registry.move_hook(b, 'used', c)
            self.assertNotIn(mid, b.actions(0))
            self.assertIn(37114, b.actions(0))
            self.assertTrue(u.hp)
        self.assertEqual(u.memory['未来指令'], 2)
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertEqual(u.memory['崩溃先制'], 1)
        u.memory['未来指令'] = 0
        v.give('测试', 2)
        b.change(v, 1)
        registry.move_hook(b, 'used', c)
        b.action_end(u)
        self.assertTrue(u.memory['消逝'])
        self.assertFalse(u.hp or v.up or v.value('测试'))
        self.assertLess(v.hp, v.maxhp)

    def test_carry_is_independent_and_limited_to_two_following_rounds(self):
        b = duel(4604)
        u, v = b.front(0), b.front(1)
        for turn, power, expected in ((1, 90, 90), (2, 150, 240), (3, 120, 360), (4, 90, 360)):
            b.turn = u.turn = v.turn = turn
            old = v.hp
            registry.move_hook(b, 'used', Cast(u, v, u.skills[37110], True, power=power))
            self.assertEqual(old - v.hp, expected)
