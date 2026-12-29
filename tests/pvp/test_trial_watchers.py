"""Entry, use and end-of-battle hooks introduced with the expanded roster."""

import unittest

from pvp import Battle, registry, trial_souls
from pvp.state import Cast
from tests.pvp.test_trial_spans import advance
from tests.pvp import NEUTRAL


def battle(uid, foe=NEUTRAL, bench=2724, **kwargs):
    b = Battle(
        [uid, bench],
        [dict(uid=foe, panel={'hp': 5000}), 2724],
        seed=117,
        experimental=True,
        audit=True,
        **kwargs,
    )
    return b, b.front(0), b.front(1)


def cast(u, v, attack=True, first=True):
    m = next(m for m in u.skills.values() if m.attack == attack)
    return Cast(u, v, m, first, power=m.power)


class Timing(unittest.TestCase):
    def test_1685_high_and_low(self):
        b, u, v = battle(3506)
        v.hp = 40
        b.trigger('start', u)
        c = cast(u, v)
        registry.prepare(b, c)
        self.assertTrue(c.ignore_positive_defense)
        self.assertGreaterEqual(registry.damage_bonus(b, c), 1)
        v.hp = v.maxhp
        advance(b)
        b.trigger('start', u)
        strike = cast(v, u)
        self.assertEqual(b.damage(v, u, 90, '攻击', cast=strike), 45)
        u.hp = 1
        trial_souls.get_hook(b, u, 'used')(b, cast(u, v))
        self.assertEqual(u.hp, u.maxhp)

    def test_1229_enter_and_cap(self):
        b, u, v = battle(3964)
        b.trigger('start', u)
        start = v.maxhp
        b.trigger('use', u, cast(u, v))
        self.assertEqual(start - v.maxhp, 125)
        advance(b)
        b.trigger('use', u, cast(u, v))
        self.assertEqual(start - v.maxhp, 125)
        b.enter(u)
        b.trigger('use', u, cast(u, v))
        self.assertEqual(start - v.maxhp, 205)

    def test_1081_spare(self):
        b, u, v = battle(3806)
        loss = b.damage(v, u, 9999, '固定')
        self.assertEqual((u.hp, loss), (1, u.maxhp - 1))
        self.assertGreater(loss, 0)

    def test_393_relay(self):
        b, u, v = battle(3033)
        v.stages['atk'] = 3
        v.give('必暴', 2)
        u.hp = 0
        b.trigger('defeated', u)
        self.assertFalse(any(v.pp.values()))
        self.assertFalse(v.up or v.value('必暴'))
        from pvp.trial_passives import enter

        ally = b.teams[0][1]
        enter(b, ally)
        self.assertEqual(ally.stage('atk'), 3)

    def test_1833_ignition(self):
        b, u, v = battle(4627)
        registry.opponent_use(b, cast(v, u))
        self.assertIn('烧伤', v.status)
        self.assertIn('烧伤', u.status)
        registry.opponent_use(b, cast(v, u))
        self.assertEqual(u.status['烧伤'] - u.turn, 5)
        b.trigger('start', u)
        self.assertEqual((u.stage('spa'), u.stage('spe')), (5, 5))

    def test_1258_accumulation(self):
        b, u, v = battle(NEUTRAL, bench=4002)
        from pvp.trial_passives import team_after_turn

        p = b.teams[0][1]
        for _ in range(12):
            team_after_turn(b, 0)
            advance(b)
        self.assertEqual(p.memory['蓄力层'], 9)

    def test_912_switch(self):
        b, u, v = battle(3564)
        v.stages['atk'] = 2
        b.trigger('start', u)
        self.assertFalse(v.up)
        advance(b)
        b.trigger('start', u)
        self.assertEqual(u.temp['先制'], 1)

    def test_1939_recovery_once(self):
        b, u, v = battle(4525)
        u.hp = 1
        k = next(iter(u.pp))
        u.pp[k] = 0
        b.trigger('post_ko', u)
        self.assertEqual((u.hp, u.pp[k]), (u.maxhp, u.skills[k].pp))
        u.hp = 1
        b.trigger('post_ko', u)
        self.assertEqual(u.hp, 1)

    def test_signed(self):
        for s in (393, 912, 1081, 1229, 1257, 1258, 1340, 1664, 1685, 1710, 1816, 1819, 1833, 1863, 1936, 1939):
            self.assertTrue(s in trial_souls.partial_for(11), s)
            self.assertNotIn(s, trial_souls.partial_for(10))
