"""530. Corpses cannot take ordinary bench actions or fill a defeated slot."""

import unittest
from pvp import Battle, trial_effects
from pvp.state import Cast
from tests.pvp.test_trial_locks import duel
from tests.pvp.test_december_effects import supported
from tests.pvp import NEUTRAL


class Remains(unittest.TestCase):
    def test_one_initial_summon_even_for_reserves_and_no_playable_slot(self):
        b = Battle([NEUTRAL, 3847], [NEUTRAL], experimental=True)
        u = b.teams[0][1]
        self.assertTrue(supported(38455, 2526))
        self.assertFalse(supported(38455, 2526, 10))
        self.assertEqual(u.memory['咽咎尸骸'], 1)
        self.assertEqual(b.fallen(0), 1)
        self.assertEqual(list(b.choices(0)), [1])
        b.switch(0, 1)
        self.assertEqual(u.memory['咽咎尸骸'], 1)
        self.assertEqual(len(b.teams[0]), 2)
        for p in b.teams[0]:
            p.hp = 0
        b.resolve_ko()
        self.assertEqual(b.winner, 1)

    def test_arrival_converts_only_one_legal_dead_bench(self):
        b = Battle([NEUTRAL, 3847, 3711], [NEUTRAL, 3711], experimental=True)
        u = b.teams[0][1]
        for p in (b.teams[0][2], b.teams[1][1]):
            p.hp, p.out = 0, True
        b.switch(0, 1)
        self.assertEqual(u.memory['咽咎尸骸'], 2)
        self.assertEqual(sum(p.memory['消逝'] for t in b.teams for p in t), 1)
        self.assertEqual(b.fallen(0) + b.fallen(1), 3)

    def test_immune_dual_element_schedules_four_actions_and_switch_clears(self):
        b = Battle([3847, NEUTRAL], [dict(uid=4604, panel={'hp': 9999})], experimental=True)
        u, v = b.front(0), b.front(1)
        v.give('免异常', 6)
        self.assertTrue(supported(29011, 2284))
        self.assertNotEqual(v.element, '普通')
        trial_effects.hit(b, Cast(u, v, u.skills[29011], True))
        self.assertEqual(v.element, '普通')
        self.assertEqual(u.memory['咒骸增伤'], 100)
        old = v.hp
        b.action_end(u)
        self.assertLess(v.hp, old)
        self.assertEqual(u.charges['魂契余次'], 3)
        b.switch(0, 1)
        self.assertFalse(u.charges['魂契余次'])
        self.assertEqual(u.memory['咒骸增伤'], 100)

    def test_lethal_before_retention_and_only_once(self):
        b = Battle([3847], [2724], experimental=True)
        u, v = b.front(0), b.front(1)
        old = u.stat('atk'), u.maxhp, u.hp
        b.damage(u, v, v.hp, '真实')
        self.assertEqual(v.hp, 1)
        b.damage(u, v, v.hp, '真实')
        self.assertEqual((u.stat('atk'), u.maxhp, u.hp), tuple(n + 50 for n in old))

    def test_six_conditions_spend_one_and_only_one(self):
        b = duel(3847)
        u, v = b.front(0), b.front(1)
        v.status.update(dict.fromkeys(('麻痹', '中毒', '烧伤', '失明', '冻伤', '易燃'), 2))
        b.action_end(u)
        self.assertFalse(v.hp)
        self.assertEqual(u.memory['咽咎尸骸'], 0)
        self.assertEqual(b.fallen(0), 0)
