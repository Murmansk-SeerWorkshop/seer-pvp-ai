"""38526 / 2561 and glossary 565."""

import unittest

from pvp import Battle
from pvp.state import CONTROL
from tests.pvp.test_december_effects import supported
from tests.pvp import NEUTRAL


def oracle_game(*, lead=False, version=11, fifth=38526, seed=19):
    owner = dict(uid=3683, moves=[32393, 26302, 26301, 32395, fifth])
    team = [owner, NEUTRAL] if lead else [NEUTRAL, owner]
    return Battle(team, [NEUTRAL, 2724], experimental=True, rules_version=version, seed=seed)


class FallenOracle(unittest.TestCase):
    def test_irreversible_opening_with_either_bench_position(self):
        for lead in (True, False):
            for version, equipped, expected in ((10, 38526, False), (11, 32396, False), (11, 38526, True)):
                b = oracle_game(lead=lead, version=version, fifth=equipped)
                owner = b.teams[0][int(not lead)]
                self.assertEqual(bool(b.party[0].get('堕灵神谕')), expected)
                self.assertEqual(owner.element, '暗影' if expected else '混沌暗影')
                self.assertFalse(b.party[1].get('堕灵神谕'))
        self.assertTrue(supported(38526, 2561))
        self.assertFalse(supported(38526, 2561, 10))

    def test_resisted_roll_seals_one_status_move_only(self):
        b = oracle_game()
        v = b.front(1)
        v.give('免异常', 2)
        b.switch(0, 1)
        self.assertFalse(v.status)
        self.assertEqual(v.charges['封属'], 1)
        self.assertFalse(b.execute(v, 10008, True).invalid)
        self.assertTrue(b.execute(v, 20017, True).invalid)
        self.assertFalse(b.execute(v, 20017, True).invalid)

    def test_no_extra_seal_if_already_controlled(self):
        b = oracle_game()
        v = b.front(1)
        v.status['睡眠'] = 5
        b.switch(0, 1)
        self.assertEqual(v.charges['封属'], 0)

    def test_ally_random_pool_changes_but_specific_status_and_other_side_do_not(self):
        from pvp.oracle import draw, CURSES

        b = oracle_game()
        u, v = b.front(0), b.front(1)
        self.assertEqual(len(draw(b, v, CONTROL)), 1)
        self.assertEqual(len(draw(b, u, ('麻痹', '烧伤'))), 1)
        self.assertEqual(draw(b, u, CONTROL, 0), [])
        for count in range(1, 6):
            picks = draw(b, u, CONTROL, count)
            self.assertEqual(len(set(picks)), min(4, count + 1))
            self.assertTrue(set(picks).issubset(CURSES))
        b.inflict(u, v, '诅咒')
        self.assertEqual(list(v.status), ['诅咒'])

    def test_original_random_soul_uses_the_modified_pool(self):
        b = oracle_game(lead=True)
        self.assertEqual(2, len(b.front(1).status))
        self.assertTrue(all('诅咒' in x for x in b.front(1).status))
