"""Glossaries 437 and 459–462. A bench listener cannot act after vanishing."""

import unittest
from pvp import Battle, trial_effects as effects
from pvp.state import Cast
from tests.pvp.test_trial_locks import duel
from tests.pvp import NEUTRAL


def party(soul=2055):
    b = Battle(
        [dict(uid=NEUTRAL, panel={'hp': 4000}), dict(uid=4361, soul=soul)],
        [dict(uid=NEUTRAL, panel={'hp': 4000})],
        experimental=True,
        rules_version=11,
        seed=4,
    )
    return b, b.front(0), b.front(1), b.teams[0][1]


class Loki(unittest.TestCase):
    def test_poem_collects_nonlethal_and_drains_post_cost_slots(self):
        b, u, v, p = party()
        u.pp[20016] = u.pp[10039] = 0
        before = v.hp
        b.step(20017, 10008)
        self.assertEqual((v.hp, p.memory['堕恶神祇'], v.memory['虚饰弧光']), (before, 1, p.stat('spa') // 5))
        self.assertEqual((v.pp[10008], u.pp[20016], u.pp[10039]), (0, 14, 14))
        b.step(20017, 20017)
        self.assertEqual(p.memory['堕恶神祇'], 1)
        p.memory['消逝'] = 1
        b.step(20017, 10039)
        self.assertEqual(p.memory['堕恶神祇'], 1)

    def test_old_soul_deals_real_damage_and_low_hp_instead_zeros_pp(self):
        b, u, v, p = party(1586)
        b.step(20017, 10008)
        self.assertEqual(v.maxhp - v.hp, p.stat('spa') // 5)
        v.hp = v.maxhp // 5 - 1
        b.step(20017, 10008)
        self.assertEqual((v.pp[10008], v.hp), (0, v.maxhp // 5 - 1))

    def test_arc_strict_threshold_only_on_actual_skill_damage(self):
        b, u, v, _ = party()
        v.memory['虚饰弧光'] = 100
        v.hp = 110
        c = Cast(u, v, u.skills[10008], True)
        b.damage(u, v, 10, '攻击', cast=c)
        self.assertEqual(v.hp, 100)
        b.damage(u, v, 1, '固定')
        self.assertEqual(v.hp, 99)
        b.damage(u, v, 1, '攻击', cast=c)
        self.assertEqual((v.hp, v.memory['虚饰弧光']), (0, 0))

    def test_entry_and_onstage_immunity_clears_only_arc(self):
        b, u, v, p = party()
        p.memory['堕恶神祇'] = 3
        b.switch(0, 1)
        self.assertEqual((p.shield, p.cover), (300, 300))
        b.trigger('start', p)
        b.inflict(v, p, '烧伤')
        self.assertIn('流血', p.status)
        p.shield = 0
        b.trigger('battle_end', p)
        v.memory['虚饰弧光'] = 50
        p.turn = v.turn = b.turn = 2
        c = b.execute(v, 10008, True)
        self.assertTrue(c.invalid)
        self.assertEqual((v.memory['虚饰弧光'], p.memory['堕恶神祇']), (0, 3))

    def test_bonus_segments_and_conversion_at_three(self):
        for layers in (0, 2, 3):
            b = duel(4361)
            u, v = b.front(0), b.front(1)
            u.memory['堕恶神祇'] = layers
            c = Cast(u, v, u.skills[35826], True)
            effects.prepare(b, c)
            self.assertEqual(c.hits, 5 + layers)
            u.stages['atk'] = -1
            effects.hit(b, c)
            self.assertIn('沉默', v.status)
            v.cover = v.maxhp
            effects.hit(b, Cast(u, v, u.skills[35830], True))
            self.assertEqual(v.maxhp - v.hp, v.maxhp * 3 // 10 if layers == 3 else 0)
