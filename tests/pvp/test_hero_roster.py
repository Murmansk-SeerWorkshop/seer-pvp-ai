"""Fixed opening bonus and compatibility with historical soul classifications."""

import unittest

from pvp import Battle
from pvp.catalog import data
from pvp.soul_group_d_middle import _LOW_CHANCE_11, _NO_LOW_CHANCE_11
from tests.pvp import NEUTRAL


class HeroRoster(unittest.TestCase):
    def test_five_layers_do_not_depend_on_allies_or_soul_classification(self):
        # Old rules skipped unknown marks or deducted layers for a low chance.
        for ally in data(experimental=True):
            if ally == 4800:
                continue
            with self.subTest(ally=ally):
                support = [uid for uid in (4372, 4648, 4706, 4995, 4677) if uid != ally][:4]
                team = [ally, *support[:2], 4800, *support[2:]]
                b = Battle(team, [NEUTRAL], experimental=True)
                u = b.teams[0][3]
                self.assertEqual(u.memory.get('英雄之耀'), 5)
                self.assertEqual((u.hp, u.maxhp), (508, 508))
                self.assertEqual([u.base[k] for k in ('def', 'spd', 'spe')], [323, 323, 353])
                self.assertFalse(any('特性分类待核' in line for line in b.log))

    def test_five_layers_even_with_no_teammate_or_no_stat_gain(self):
        for spa, boost in ((551, 338), (100, 0)):
            with self.subTest(spa=spa):
                panel = dict(hp=1000, atk=100, spa=spa)
                b = Battle([dict(uid=4800, panel=panel)], [NEUTRAL], experimental=True)
                u, v = b.front(0), b.front(1)
                self.assertEqual(u.memory.get('英雄之耀'), 5)
                self.assertEqual((u.hp, u.maxhp), (1000 + boost, 1000 + boost))
                self.assertEqual(v.effects['武诛'].stop, v.turn + 5)
                for mid in (38086, 29149, 29150, 38088):
                    u.pp[mid] = 0
                self.assertTrue({38086, 29149, 29150}.issubset(b.actions(0)))
                self.assertNotIn(38088, b.actions(0))
                self.assertEqual(b.priority(0, 38086), 4)

    def test_rule_15_retains_its_unknown_and_low_chance_decisions(self):
        for ally, layers, hp in ((4657, None, 441), (4521, 3, 481)):
            with self.subTest(ally=ally):
                b = Battle([4800, ally, NEUTRAL, 2724, 5000, 4677], [NEUTRAL],
                           experimental=True, rules_version=15)
                u = b.front(0)
                self.assertEqual((u.memory.get('英雄之耀'), u.hp, u.maxhp), (layers, hp, hp))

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
