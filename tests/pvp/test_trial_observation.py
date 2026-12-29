"""Both rows of 2520, including post-payment and lethal packet boundaries."""

import unittest

from pvp import Battle
from pvp.state import Cast
from tests.pvp.test_trial_locks import duel
from tests.pvp import NEUTRAL


class EventObservation(unittest.TestCase):
    def test_rebirth_from_bench_once_excludes_old_rules_and_costs(self):
        for version in (10, 11):
            b = Battle([NEUTRAL, 4915], [NEUTRAL], experimental=True, rules_version=version)
            b.switch(0, 1)
            u, v = b.front(0), b.front(1)
            v.give('测试', 2)
            v.stages['atk'] = 2
            b.damage(v, u, u.maxhp, '真实')
            if version == 10:
                self.assertEqual(u.hp, 0)
                continue
            self.assertEqual((u.hp, v.up, v.value('测试')), (u.maxhp, 0, 0))
            b.damage(v, u, u.maxhp, '固定')
            self.assertFalse(u.hp)
        b = duel(4915)
        u = b.front(0)
        b.sacrifice(u)
        self.assertFalse(u.hp)

    def test_first_status_and_matching_type_only(self):
        b = duel(4915)
        u, v = b.front(0), b.front(1)
        b.inflict(v, u, '中毒', 2)
        b.inflict(v, u, '烧伤', 2)
        b.execute(v, 20017, True)
        b.execute(u, 29379, False)
        self.assertIn('中毒', v.status)
        self.assertNotIn('烧伤', v.status)
        b.trigger('end', u)
        self.assertFalse(u.status)

    def test_observation_does_not_respond_to_resisted_status(self):
        b = duel(4915)
        u, v = b.front(0), b.front(1)
        u.give('免异常', 1)
        self.assertFalse(b.inflict(v, u, '害怕'))
        self.assertFalse(u.temp['观测异常'])
        b.inflict(u, v, '中毒', 3)
        self.assertEqual(u.marks['观测补录异常'], '中毒')
        b.trigger('end', u)
        self.assertIn('中毒', v.status)

    def test_guarded_status_causes_stasis_only_on_matching_hit(self):
        b = duel(4915)
        u, v = b.front(0), b.front(1)
        b.inflict(v, u, '中毒', 3)
        b.execute(v, 20017, True)
        v.give('免异常', 2)
        b.execute(u, 29379, False)
        self.assertIn('凝滞', u.status)
        self.assertNotIn('中毒', v.status)

    def test_next_turn_priority_and_attack_bonus_are_separate(self):
        for mark, fraction, bonus, pct in ((2108, 3, 1, 60), (2100, 4, 0, 40)):
            b = Battle(
                [dict(uid=4915, soul=mark)],
                [dict(uid=NEUTRAL, panel={'hp': 3500})],
                experimental=True,
                rules_version=11,
            )
            u, v = b.front(0), b.front(1)
            u.hp = 1
            p = b.priority(0, 38431)
            b.trigger('battle_end', u)
            self.assertEqual(u.hp, 1 + u.maxhp // fraction)
            self.assertEqual(p, b.priority(0, 38431))
            u.turn = v.turn = b.turn = 2
            self.assertEqual(p + bonus, b.priority(0, 38431))
            v.status['中毒'] = 5
            b.trigger('battle_end', u)
            self.assertEqual((u.stages['spa'], u.stages['spe']), (1, 1))
            u.turn = v.turn = b.turn = 3
            b.trigger('use', u, Cast(u, v, u.skills[29378], True))
            self.assertEqual(v.maxhp - v.hp, u.stat('spa') * pct // 100)
