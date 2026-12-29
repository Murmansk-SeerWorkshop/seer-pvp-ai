"""Glossary 342–351 and skill 28886. Exercise support through real callers."""

import unittest

from pvp import Battle
from pvp import soul_group_c_late as stars
from tests.pvp.test_december_effects import supported
from tests.pvp import NEUTRAL


def match(soul=1940, *, version=11):
    return Battle(
        [dict(uid=NEUTRAL, panel={'hp': 1500}), dict(uid=4706, soul=soul)],
        [dict(uid=NEUTRAL, panel={'hp': 3000}), 2724],
        experimental=True,
        rules_version=version,
        audit=True,
        seed=42,
    )


class Ophelia(unittest.TestCase):
    def test_status_shield_once_per_turn_and_charge_earned_through_skill(self):
        b = match()
        u, o = b.teams[0]
        v = b.front(1)
        b.switch(0, 1)
        self.assertFalse(o.skills[28886].attack)
        b.execute(o, 28886, True)
        self.assertEqual(o.memory['赫星黎明翻倍'], 3)
        b.switch(0, 0)
        b.inflict(v, u, '烧伤', 2)
        b.inflict(v, u, '冻伤', 2)
        self.assertEqual((u.shield, u.cover), (280, 280))
        self.assertEqual((o.memory['命运晨星'], o.memory['赫星黎明翻倍']), (1, 2))
        self.assertTrue(supported(28886, 2236))
        self.assertFalse(supported(28886, 2236, 10))

    def test_invalid_attack_floor_does_not_restore_on_hit_clause(self):
        for soul, base in [(1901, 300), (1940, 350)]:
            b = match(soul)
            u, o = b.teams[0]
            v = b.front(1)
            o.memory['赫星黎明翻倍'] = 2
            u.give('封攻', 1)
            c = b.execute(u, 10008, True)
            self.assertTrue(c.invalid)
            self.assertEqual((c.damage, v.maxhp - v.hp), (2 * base, 2 * base))
            self.assertEqual((o.memory['命运晨星'], o.memory['赫星黎明翻倍']), (1, 1))
            u.give('封属', 1)
            self.assertTrue(b.execute(u, 20017, True).invalid)
            self.assertEqual(o.memory['赫星黎明翻倍'], 1)

    def test_denied_cap_and_old_version(self):
        for reason in ('cap', 'isolation', 'old', 'dead'):
            b = match(version=10 if reason == 'old' else 11)
            u, o = b.teams[0]
            o.memory['赫星黎明翻倍'] = 3
            if reason == 'cap':
                o.memory['命运晨星'] = 5
            if reason == 'isolation':
                b.party[0]['隔绝'] = 2
            if reason == 'dead':
                o.hp = 0
            u.give('封攻', 1)
            c = b.execute(u, 10008, True)
            self.assertEqual(c.damage, 0)
            self.assertEqual(o.memory['赫星黎明翻倍'], 3)

    def test_support_for_crit_and_victory(self):
        for soul, expected in ((1901, 1), (1940, 1.7)):
            b = match(soul)
            u, o = b.teams[0]
            o.memory['赫星黎明翻倍'] = 2
            u.give('必暴', 1)
            c = b.execute(u, 10008, True)
            self.assertAlmostEqual(c.multiplier, expected)
            self.assertEqual(o.memory['命运晨星'], int(soul == 1940))
            u.hp = 150
            v = b.enemy(u)
            v.hp = 0
            v.out = True
            stars.carrier_victory(b, u, v)
            self.assertEqual(u.hp, 150 + u.maxhp * (70 if soul == 1940 else 60) // 100)
            self.assertEqual(o.memory['赫星黎明翻倍'], int(soul == 1901))

    def test_one_instant_ko_and_two_attempts_only(self):
        b = match()
        u, o = b.teams[0]
        v = b.front(1)
        b.ko(v, u, instant=True)
        self.assertEqual(u.hp, u.maxhp)
        self.assertFalse(b.inflict(v, u, '失明'))
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertTrue(b.inflict(v, u, '冻伤'))
        b.ko(v, u, instant=True)
        self.assertEqual(u.hp, 0)
        b = match()
        b.ko(b.front(1), b.front(0))
        self.assertFalse(b.front(0).hp)

    def test_wish_does_not_use_double_and_full_stars_cannot_bypass(self):
        b = match()
        u, o = b.teams[0]
        o.memory['赫星黎明翻倍'] = 2
        v = b.enemy(u)
        u.hp = 0
        u.out = True
        stars.carrier_defeated(b, u, v)
        self.assertEqual((o.memory['命运晨星'], o.memory['赫星黎明翻倍']), (1, 2))
        self.assertEqual(sum(n == 0 for n in v.pp.values()), 1)
