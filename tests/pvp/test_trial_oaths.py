"""Rule 11. Layer clocks, source-specific consumption and settlement events."""

import unittest
from tests.pvp import finish_replacement

from pvp import Battle, trial_effects
from pvp.state import Cast
from pvp.soul_group_c_early import _ghost
from tests.pvp.test_trial_locks import duel
from tests.pvp.test_december_effects import fixture, supported
from tests.pvp import NEUTRAL


class Scope(unittest.TestCase):
    def test_signed_rows(self):
        for sid, eid in (
            (37087, 2079),
            (36878, 2079),
            (28584, 2107),
            (37088, 2108),
            (38249, 2396),
            (38249, 2397),
            (29253, 2398),
            (38248, 2399),
            (38248, 2401),
            (38409, 2481),
            (38384, 2469),
            (38382, 2473),
            (32662, 1296),
            (37119, 1296),
        ):
            with self.subTest(sid=sid, eid=eid):
                self.assertTrue(supported(sid, eid))
                self.assertFalse(supported(sid, eid, 10))


class Nest(unittest.TestCase):
    def test_layers_conserved_foe_only_dead_bench_vanishes(self):
        b = duel(4599)
        u, v = b.front(0), b.front(1)
        fallen = b.teams[1][1]
        fallen.hp, fallen.out = 0, True
        b.execute(u, 28584, True)
        self.assertEqual((u.memory['魂落'], u.memory['命起']), (3, 1))
        self.assertTrue(fallen.memory['消逝'])
        self.assertTrue(b.present(v))
        before = v.hp
        b.execute(u, 28584, False)
        self.assertEqual((u.memory['魂落'], u.memory['命起']), (4, 0))
        self.assertLess(v.hp, before)
        b.execute(u, 28584, False)
        self.assertEqual((u.memory['魂落'], u.memory['命起']), (4, 0))

    def test_next_attack_is_only_spent_on_actual_use(self):
        b = duel(4599)
        u, v = b.front(0), b.front(1)
        u.memory.update(dict(命起=-1, 魂落=1))
        c = Cast(u, v, u.skills[37088], True)
        trial_effects.hit(b, c)
        b.verdict(c)
        self.assertEqual((u.memory['命起'], u.memory['魂落']), (3, 1))
        m = u.skills[37087]
        v.shield = 500
        for _ in range(3):
            self.assertEqual(b.priority(0, 37087), m.priority + 2)
        b.execute(u, 28584, True)
        c = b.execute(u, 37087, False)
        self.assertTrue(c.ignore_shield)
        self.assertEqual(c.power, m.power + 120)
        self.assertEqual(b.priority(0, 37087), m.priority + 1)


class Clock(unittest.TestCase):
    def test_vanishing_reduces_threshold_only_when_move_is_carried(self):
        b = duel(4125)
        u = b.front(0)
        u.memory['旧日之晷'] = 1
        b.pp(u, -2)
        b.pp(u, -1, [29253])
        u.hp -= 44
        b.trigger('start', u)
        self.assertLess(u.hp, u.maxhp)
        b.teams[1][1].memory['消逝'] = 1
        b.trigger('start', u)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(u.charges['旧日之晷额外次数'], 1)

    def test_star_attachment_only_after_true_verdict(self):
        b, c = fixture(4125, 38249)
        u, v = c.user, c.target
        v.charges['宙变之殢'] = 3
        trial_effects.verdict(b, c, False)
        self.assertFalse(u.status)
        v.hp = 0
        trial_effects.verdict(b, c, True)
        self.assertEqual(set(u.status), {'星赐', '星哲', '星赎'})
        self.assertFalse(v.charges['宙变之殢'])

    def test_heal_previous_on_debuff_or_tether(self):
        b = duel(4125)
        u, v = b.front(0), b.front(1)
        previous = b.teams[0][1]
        b.switch(0, 1)
        previous.hp -= 60
        b.switch(0, 0)
        c = Cast(u, v, u.skills[29253], True)
        u.status['中毒'] = 3
        trial_effects.hit(b, c)
        self.assertEqual(previous.hp, previous.maxhp)
        u.status.clear()
        trial_effects.hit(b, c)
        self.assertEqual(v.charges['宙变之殢'], 1)
        self.assertEqual(u.stages['spa'], 2)

    def test_next_ko_sends_pairs_to_replacement(self):
        b = Battle([3407], [2724, NEUTRAL], experimental=True)
        u, v = b.front(0), b.front(1)
        u.charges.update({'九劫之痕': 2, '百炼之炎': 2})
        c = Cast(u, v, u.skills[38409], True)
        trial_effects.hit(b, c)
        v.hp = 0
        b.resolve_ko()
        finish_replacement(b)
        n = b.front(1)
        self.assertTrue({'束缚', '麻痹'} <= set(n.status))
        self.assertNotIn('焚烬', n.status)
        self.assertLess(n.hp, n.maxhp)

    def test_immunity_only_prevents_ailments(self):
        b = duel(3407)
        u, v = b.front(0), b.front(1)
        u.charges.update({'九劫之痕': 2, '百炼之炎': 2})
        trial_effects.hit(b, Cast(u, v, u.skills[38409], True))
        v.hp = 0
        b.resolve_ko()
        n = b.front(1)
        self.assertFalse(n.status)
        self.assertEqual(n.hp, n.maxhp - n.maxhp * 2 // 10)
        self.assertFalse(u.charges['焚罡继承'])


class Ghost(unittest.TestCase):
    def test_four_kinds_close_both_sides_after_recovery_and_expire(self):
        b = duel(4444)
        u, v = b.front(0), b.front(1)
        for name in '魑魅魍魉':
            _ghost(b, u, name)
        b.pp(u, -2)
        u.hp -= 100
        c = Cast(u, v, u.skills[38384], True)
        trial_effects.hit(b, c)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(u.pp[38384], u.skills[38384].pp)
        for x in (u, v):
            x.hp -= 12
            self.assertEqual(b.heal(x, 10, skill=False), 0)
            self.assertNotIn('switch:1', b.actions(x.side))
            self.assertFalse(b.inflict(x, b.enemy(x), '疲惫'))
        self.assertTrue(b.execute(v, 20017, True).hit_muted)
        b.turn += 4
        self.assertIn('switch:1', b.actions(0))
        self.assertEqual(b.heal(v, 10), 10)

    def test_independent_attack_immunity_is_not_a_ghost(self):
        b = duel(4444)
        u, v = b.front(0), b.front(1)
        u.give('免攻击', 3)
        trial_effects.hit(b, Cast(u, v, u.skills[38384], True))
        self.assertTrue(u.value('免攻击'))
