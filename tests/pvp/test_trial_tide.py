"""Shared thresholds of the wind, tide and cover soulmarks."""

import unittest
from pvp import Battle, trial_effects as effects
from pvp.state import Cast
from tests.pvp.test_trial_locks import duel
from tests.pvp import NEUTRAL


class TideAndGuard(unittest.TestCase):
    def test_speed_investment_and_low_hp_guard_are_not_flat_immunity(self):
        p = dict(uid=3697, effort={'spe': 252}, extra={'spe': 53})
        old = Battle([p], [NEUTRAL], experimental=True, rules_version=10)
        b = Battle([p, NEUTRAL], [dict(uid=NEUTRAL, panel={'hp': 1000})], experimental=True, rules_version=11)
        u, v = b.front(0), b.front(1)
        self.assertEqual(u.maxhp - old.front(0).maxhp, 116)
        self.assertEqual(Battle([dict(p, panel={'hp': 950})], [NEUTRAL], experimental=True).front(0).maxhp, 950)
        b.start()
        self.assertEqual(v.down, 6)
        for kind, expected in (('攻击', 50), ('固定', 50), ('百分比', 100)):
            self.assertEqual(b.damage(v, u, 100, kind), expected)
        mid = next(iter(u.pp))
        before = b.priority(0, mid)
        b.teams[0][1].hp = 0
        self.assertEqual(b.priority(0, mid), before + 1)

    def test_ten_rounds_count_each_foe_even_with_bench_source(self):
        b = Battle([NEUTRAL, 4386], [NEUTRAL, 2724], experimental=True, rules_version=11)
        a, z = b.teams[1]
        for i in range(10):
            b.step(20017, 'switch:1' if i == 7 else 17226 if i >= 8 else 20017)
        self.assertEqual((a.memory['缔结印记'], z.memory['缔结印记']), (7, 3))

    def test_tiers_and_equal_hp_pay_both_rewards(self):
        b = duel(4386)
        u, v = b.front(0), b.front(1)
        v.memory['缔结印记'] = 7
        u.hp -= 180
        b.start()
        self.assertTrue(u.value('无视强化'))
        self.assertEqual(b.damage(v, u, 100, '固定'), 70)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 70)
        self.assertEqual(b.damage(v, u, 100, '真实'), 100)
        hp = u.hp
        b.trigger('battle_end', u)
        self.assertEqual(u.hp, hp + u.maxhp // 3)
        self.assertEqual(u.effects['先制'].start, 2)
        v.hp = 1000
        b.heal(v, 90)
        self.assertEqual(v.hp, 970)
        b.execute(v, 20017, True)
        self.assertEqual(v.pp[20017], 18)

    def test_original_cover_only_and_ko_refresh(self):
        b = duel(4541)
        u, v = b.front(0), b.front(1)
        self.assertEqual(u.cover, 300)
        b.start()
        self.assertTrue(b.immune(u, '异常'))
        b.execute(v, 10008, True)
        self.assertEqual(v.stages['spe'], -2)
        b.clear_cover(u)
        u.cover = 200
        u.turn = v.turn = b.turn = 2
        b.trigger('start', u)
        self.assertFalse(b.immune(u, '异常'))
        b.trigger('post_ko', u)
        self.assertEqual((u.cover, u.charges['免攻']), (500, 1))

    def test_purge_and_reflect_have_real_hit_windows(self):
        b = duel(4386)
        u, v = b.front(0), b.front(1)
        effects.hit(b, Cast(u, v, u.skills[27996], True))
        self.assertEqual(b.damage(v, u, 90, '固定'), 0)
        self.assertEqual(v.maxhp - v.hp, 90)
        v.give('可清除', 2)
        effects.hit(b, Cast(u, v, u.skills[35940], True))
        self.assertIn('必先', u.effects)
        self.assertFalse(u.value('必先'))
