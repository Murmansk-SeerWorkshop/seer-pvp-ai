"""Hero's Light audit of fixed status probabilities. Dynamic cases stay open."""

import unittest

from pvp import Battle
from pvp.soul_group_d_middle import _LOW_CHANCE_11, _NO_LOW_CHANCE_11
from tests.pvp import NEUTRAL


class HeroRoster(unittest.TestCase):
    def test_new_fixed_low_chance_counts_once(self):
        for ally in (3434, 3584, 3766, 3797, 3806, 3816, 3840, 4521, 4663, 4972):
            with self.subTest(uid=ally):
                b = Battle([4800, ally, NEUTRAL, 2724, 5000, 4677], [NEUTRAL], experimental=True, rules_version=11)
                u = b.front(0)
                self.assertEqual((u.memory['英雄之耀'], u.hp, u.maxhp), (3, 481, 481))
                self.assertGreater(b.teams[0][1].hp, 0)
        self.assertFalse(_LOW_CHANCE_11 & _NO_LOW_CHANCE_11)

    def test_fixed_but_unrelated_chances_and_no_soul(self):
        for slot in (0, 1):
            roster = [NEUTRAL, 3033, 4677, 4622, 4797]
            roster.insert(slot, 4800)
            b = Battle(roster, [NEUTRAL], experimental=True)
            u = b.teams[0][slot]
            self.assertEqual((u.memory.get('英雄之耀'), u.hp), (5, 508))

    def test_unconfirmed_dynamic_probabilities_and_legacy_stay_open(self):
        for ally, version in ((4946, 11), (3406, 11), (4657, 11), (4716, 11), (3532, 11), (3033, 10)):
            b = Battle([4800, ally, 5000], [NEUTRAL], experimental=True, rules_version=version)
            self.assertNotIn('英雄之耀', b.front(0).memory)
            self.assertTrue(any('特性分类待核' in line for line in b.log))
