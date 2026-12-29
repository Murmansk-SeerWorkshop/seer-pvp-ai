"""Rule 11. Skill selection, PP and one-cast stat views."""

import unittest
from unittest.mock import patch

from pvp import Battle, attack_rules
from pvp.catalog import scaled
from pvp.state import Cast
from tests.pvp.test_december_effects import supported
from tests.pvp import NEUTRAL


def duel(uid, *, version=11):
    return Battle(
        [uid, NEUTRAL],
        [dict(uid=NEUTRAL, panel={'hp': 3500}), 2724],
        seed=31,
        experimental=True,
        audit=True,
        rules_version=version,
    )


class DragonGate(unittest.TestCase):
    def test_transform_waits_for_attempts_and_is_persistent(self):
        b = duel(4871)
        u, v = b.front(0), b.front(1)
        self.assertEqual(u.memory['风龙结'], 1)
        self.assertNotIn(38272, b.actions(0))
        u.hp -= 35
        u.pp[29265] = 1
        u.status['烧伤'] = 5
        with patch.object(b.rng, 'random', return_value=0.99):
            self.assertFalse(b.inflict(v, u, '麻痹', 1, 0.1))
            self.assertEqual(u.memory['风龙结'], 510)
            self.assertFalse(u.status)
            self.assertNotIn(38272, b.actions(0))
            self.assertFalse(b.inflict(v, u, '麻痹', 1, 0.1))
        self.assertEqual(
            (u.element, u.memory['风龙结'], u.hp, u.pp[29265]), ('龙', 0, u.maxhp, u.skills[29265].pp)
        )
        self.assertIn(38272, b.actions(0))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual((u.element, u.memory['风龙结']), ('龙', 0))
        self.assertIn(38272, b.actions(0))

    def test_threshold_is_after_application_and_excludes_reflection(self):
        b = duel(4871)
        u, v = b.front(0), b.front(1)
        u.memory['风龙结'] = 450
        b.inflict(v, u, '烧伤', 3)
        self.assertEqual(u.memory['风龙结'], 500)
        self.assertIn('烧伤', u.status)
        b.inflict(v, u, '麻痹', reflected=True)
        self.assertEqual(u.memory['风龙结'], 500)
        b.inflict(v, u, '睡眠')
        self.assertFalse(u.status)
        self.assertEqual(u.memory['风龙结'], 550)

    def test_reverse_on_next_start_and_no_true_damage_discount(self):
        b = duel(4871)
        u, v = b.front(0), b.front(1)
        b.start()
        self.assertEqual(b.damage(v, u, 32, '固定'), 32)
        v.stages['atk'] = 2
        b.turn += 1
        u.turn = v.turn = b.turn
        b.trigger('start', u)
        self.assertEqual(v.stages['atk'], -2)
        self.assertEqual(b.damage(v, u, 32, '固定'), 16)
        self.assertEqual(b.damage(v, u, 32, '百分比'), 16)
        self.assertEqual(b.damage(v, u, 32, '真实'), 32)

    def test_used_fifth_loses_power_only_on_hit(self):
        b = duel(4871)
        u, v = b.front(0), b.front(1)
        before = u.pp[38272]
        self.assertIsNone(b.execute(u, 38272, True))
        self.assertEqual(u.pp[38272], before)
        u.element = '龙'
        c = b.execute(u, 38272, True)
        self.assertEqual(c.power, 1000)
        self.assertEqual(u.skills[38272].power, 1000)
        b.pp(u, 1)
        v.hp = v.maxhp
        c = b.execute(u, 38272, True)
        self.assertEqual(c.power, 0)

    def test_old_replay_and_effect_signatures(self):
        for mid, eid in [(38272, 2417), (38272, 810), (38271, 179), (38271, 2334), (29265, 2029)]:
            self.assertTrue(supported(mid, eid), (mid, eid))
            self.assertFalse(supported(mid, eid, 10))
        self.assertIn(38272, duel(4871, version=10).actions(0))


class Abolish(unittest.TestCase):
    def test_threshold_and_no_pp_bypass(self):
        b = duel(4762)
        u, v = b.front(0), b.front(1)
        v.hp -= 700
        self.assertIn(37914, b.actions(0))
        c = b.execute(u, 37914, True)
        self.assertEqual((u.pp[37914], u.memory['魔王咒怨']), (0, 5))
        self.assertGreater(v.hp, v.maxhp - 700)
        self.assertLess(c.floor, sum(p.maxhp for p in b.members(1)))
        b.pp(u, 99)
        u.status['超频'] = 10
        self.assertNotIn(37914, b.actions(0))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertNotIn(37914, b.actions(0))

    def test_invalidated_skill_is_not_abolished(self):
        b = duel(4762)
        u, v = b.front(0), b.front(1)
        v.give('免攻', 1)
        self.assertTrue(b.execute(u, 37914, True).invalid)
        self.assertIn(37914, b.actions(0))
        self.assertEqual(u.memory['魔王咒怨'], 0)

    def test_six_stacks_and_foe_roster_floor(self):
        b = duel(4762)
        u, v = b.front(0), b.front(1)
        u.memory['魔王咒怨'] = 1
        total = sum(p.maxhp for p in b.members(1))
        c = b.execute(u, 37914, True)
        self.assertGreaterEqual(c.floor, total)
        self.assertEqual(v.hp, 0)


class ProjectedStats(unittest.TestCase):
    def test_each_stat_uses_matching_positive_defense_only(self):
        b = duel(4995)
        u, v = b.front(0), b.front(1)
        u.stages.update(atk=-2, spa=4, **{'def': 3, 'spd': 4})
        u.shield, u.cover = 40, 60
        original = dict(u.stages)
        c = Cast(u, v, u.skills[38549], True)
        self.assertEqual(attack_rules.stats(c, 'atk', 'def')[0], scaled(u.base['atk'], 1) + 40)
        self.assertEqual(attack_rules.stats(c, 'spa', 'spd')[0], scaled(u.base['spa'], 6) + 40)
        self.assertEqual(attack_rules.stats(c, 'spa', 'spd', rules_version=10)[0], u.stat('spa'))
        self.assertEqual(u.stages, original)
        u.stages['def'] = -4
        self.assertEqual(attack_rules.stats(c, 'atk', 'def')[0], u.stat('atk') + 40)
