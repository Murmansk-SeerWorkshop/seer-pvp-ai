"""Rules 201 to 203. Consumption needs an actual cast on the original slot."""

import unittest

from pvp import Battle, trial_effects as effects
from pvp.state import Cast
from tests.pvp.test_trial_locks import duel
from tests.pvp import NEUTRAL


class Prophecies(unittest.TestCase):
    def test_payment_once_neutral_damage_and_triumph(self):
        b = duel(4498)
        u, v = b.front(0), b.front(1)
        c = b.execute(v, 10008, True)
        self.assertEqual(v.maxhp - v.hp, 150)
        self.assertEqual((c.factor, c._formula['stab']), (1, False))
        self.assertFalse(u.memory['凯旋预言'])
        b.execute(v, 20017, False)
        self.assertEqual(v.pp[20017], 18)
        self.assertEqual(v.status['混乱'] - v.turn, 3)
        b.execute(v, 20017, False)
        self.assertEqual(v.pp[20017], 17)
        b.trigger('battle_end', u)
        self.assertEqual(u.memory['凯旋预言'], 1)
        b.switch(0, 1)
        b.switch(0, 0)
        u.hp = 1
        u.pp[36558] = 1
        b.trigger('post_ko', u)
        self.assertEqual((u.hp, u.pp[36558], u.memory['凯旋预言']), (u.maxhp, 5, 0))

    def test_switch_does_not_count_as_using_both_skills(self):
        b = duel(4498)
        u = b.front(0)
        b.switch(1, 1)
        b.trigger('battle_end', u)
        b.switch(1, 0)
        b.trigger('battle_end', u)
        self.assertFalse(u.memory['凯旋预言'])
        self.assertFalse(b.front(1).charges['挫折预言'])

    def test_next_cleanse_and_strict_half_threshold(self):
        b = duel(4498)
        u = b.front(0)
        p = b.priority(0, 36554)
        b.start()
        u.stages['atk'] = -1
        u.status['中毒'] = 4
        self.assertEqual(p, b.priority(0, 36554))
        u.turn = b.turn = 2
        b.trigger('start', u)
        self.assertFalse(u.status or u.down)
        self.assertEqual(p + 1, b.priority(0, 36554))
        u.limit_hp(400)
        u.hp = 200
        u.pp[36554] = 5
        b.trigger('battle_end', u)
        self.assertEqual((u.hp, u.pp[36554]), (200, 5))
        u.hp = 199
        ally = b.teams[0][1]
        hp = min(ally.hp, 400)
        b.trigger('battle_end', u)
        self.assertEqual((u.hp, ally.hp, u.pp[36554]), (hp, 199, 6))

    def test_fifth_triumph_damage_and_ko_restore_lowest(self):
        b = Battle([4498, NEUTRAL, 2724], [dict(uid=NEUTRAL, panel={'hp': 3000})], experimental=True, rules_version=11)
        u, v = b.front(0), b.front(1)
        first, last = b.teams[0][1:]
        first.hp = last.hp = 33
        first.pp[10008] = 1
        u.memory['凯旋预言'] = 1
        v.cover = 1000
        c = Cast(u, v, u.skills[36559], True)
        effects.hit(b, c)
        self.assertEqual(v.maxhp - v.hp, (first.maxhp + last.maxhp - 66) * 3 // 10)
        v.hp = 0
        effects.verdict(b, c, True)
        self.assertEqual((first.hp, first.pp[10008], last.hp), (first.maxhp, 30, 33))

    def test_armed_damage_and_miss_can_be_purged(self):
        b = duel(4498)
        u, v = b.front(0), b.front(1)
        effects.hit(b, Cast(u, v, u.skills[28288], True))
        c = b.execute(v, 10008, False)
        self.assertTrue(c.missed)
        v.give('必中', 1)
        c = b.execute(v, 10008, False)
        self.assertFalse(c.missed)
        self.assertIn('封属', v.effects)
        v.give('免百分比', 2)
        hp = v.hp
        b.execute(u, 28289, True)
        self.assertEqual(hp - v.hp, 300)
        b.purge(u)
        hp = v.hp
        b.execute(u, 28289, True)
        self.assertEqual(v.hp, hp)
