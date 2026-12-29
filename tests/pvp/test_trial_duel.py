"""SeerAPI 2516, 2142, 2503 and glossaries 524–525."""

import unittest

from pvp import Battle
from tests.pvp.test_december_effects import supported
from tests.pvp import NEUTRAL


def game(other=NEUTRAL, *, version=11):
    return Battle(
        [4911, NEUTRAL],
        [dict(uid=other, panel={'hp': 1600}), 2724],
        seed=102,
        experimental=True,
        rules_version=version,
        audit=True,
    )


class KnightDuel(unittest.TestCase):
    def test_conversion_keeps_selected_initiative_and_spends_fifth_once(self):
        b = game()
        u, v = b.front(0), b.front(1)
        before = dict(u.pp)
        self.assertTrue(u.charges['骑士决斗'] and v.charges['骑士决斗'])
        self.assertEqual(b.priority(0, 38417), u.skills[38417].priority)
        c = b.execute(u, 38417, True)
        self.assertEqual(c.id, 38419)
        self.assertEqual(u.pp[38417], before[38417])
        self.assertEqual(u.pp[38419], before[38419] - 1)
        self.assertEqual(b.execute(u, 29369, True).id, 29369)
        self.assertTrue(u.charges['骑士决斗'])
        self.assertFalse(u.charges['决斗待转招'])

    def test_no_fifth_or_locked_fifth_suppresses_use_without_pp_loss(self):
        for who in (NEUTRAL, 4871):
            b = game(who)
            v = b.front(1)
            before = dict(v.pp)
            self.assertIsNone(b.execute(v, next(iter(v.pp)), True))
            self.assertEqual(v.pp, before)
            self.assertTrue(v.charges['决斗待转招'])
            self.assertIn('switch:1', b.actions(1))

    def test_exhausted_fifth_stops_also_after_original_conversion(self):
        b = game(4706)
        v = b.front(1)
        v.pp[28886] = 1
        c = b.execute(v, 28884, True)
        self.assertEqual((c.id, v.pp[28886]), (28886, 0))
        self.assertIsNone(b.execute(v, 28884, True))
        b.pp(v, 1)
        self.assertEqual(b.execute(v, 28884, True).id, 28884)

    def test_exit_defeat_and_expulsion_are_distinct(self):
        for expelled in (False, True):
            b = game()
            u, v = b.front(0), b.front(1)
            b.switch(1, 1, entering=expelled)
            self.assertFalse(u.charges['骑士决斗'] or u.charges['决斗待转招'])
            self.assertEqual(bool(v.memory['骑士落败']), not expelled)
            if not expelled:
                self.assertEqual(b.party[1]['危机感'], 2)
            b.switch(1, 0)
            self.assertEqual(b.execute(v, 10008, True) is None, not expelled)
            b.teams[1][1].hp = 0
            self.assertIsNotNone(b.execute(v, 10008, True))

    def test_double_switch_targets_only_new_opponent(self):
        b = Battle([NEUTRAL, 4911], [NEUTRAL, 2724], experimental=True, audit=True, seed=0)
        old = b.front(1)
        b.step('switch:1', 'switch:1')
        self.assertFalse(old.charges['骑士决斗'] or old.memory['骑士落败'])
        self.assertTrue(b.front(0).charges['骑士决斗'] and b.front(1).charges['骑士决斗'])
        b.step('switch:0', 'switch:0')
        self.assertEqual(b.teams[0][1].memory['骑士落败'], 4)
        self.assertTrue(b.teams[1][1].memory['骑士落败'])

    def test_interrupted_command_cannot_consume_fifth(self):
        b = game()
        u = b.front(0)
        u.status['冰封'] = 3
        self.assertIsNone(b.execute(u, 38417, False))
        self.assertEqual(u.charges['决斗待转招'], 1)
        u.status.clear()
        self.assertEqual(b.execute(u, 38417, False).id, 38419)

    def test_ignore_positive_priority_and_attack_reduction(self):
        b = game()
        u, v = b.front(0), b.front(1)
        self.assertGreater(b.priority(1, 10008), 0)
        self.assertEqual(b._priorities([38418, 10008])[1], 0)
        v.give('降先制', 1, 4)
        self.assertLess(b._priorities([38418, 10008])[1], 0)
        b.execute(u, 38419, True)
        v.hp = v.maxhp
        v.base['def'] = v.base['spd'] = 700
        v.give('减伤', 1, 0.9)
        c = b.execute(u, 38418, True)
        self.assertEqual(c.ignore_reduction, 1)
        self.assertEqual(c.raw, c.damage)
        for eid in (2142, 2503):
            self.assertTrue(supported(38418, eid))
            self.assertFalse(supported(38418, eid, 10))

    def test_original_version_uses_ordinary_move(self):
        b = game(version=10)
        self.assertEqual(b.execute(b.front(0), 38417, True).id, 38417)
