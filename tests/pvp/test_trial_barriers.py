"""Carry vs executed timing, warm snow, and disappearance events in rule 11."""

import unittest
from unittest.mock import patch

from pvp import Battle, registry, trial_effects, trial_souls
from pvp.state import Cast
from tests.pvp.test_december_effects import supported
from tests.pvp import NEUTRAL


def dual(*passives, version=11, fifth=38296, opponent=NEUTRAL):
    ordinary = [*passives, 37431, 28765, 28766, 37430][:4]
    team = [dict(uid=4657, moves=ordinary + [fifth]), 2724]
    return Battle(team, [opponent], experimental=True, seed=44, audit=True, rules_version=version)


class WarmSnow(unittest.TestCase):
    def test_current_cap_stacks_on_front_only_and_does_not_heal(self):
        b = dual()
        b.start()
        u = b.front(0)
        self.assertEqual((u.maxhp, u.hp, u.shield, u.cover, b.party[0]['暖雪']), (473, 473, 4, 4, 4))
        u.hp = 217
        b.step(28765, 20017)
        b.start()
        self.assertEqual((u.maxhp, u.hp, u.shield, u.cover, b.party[0]['暖雪']), (469, 217, 8, 308, 8))
        b.step('switch:1', 20017)
        self.assertEqual((u.maxhp, b.party[0]['暖雪']), (469, 8))
        for v, fifth in [(11, 37432), (10, 38296)]:
            other = dual(version=v, fifth=fifth)
            other.start()
            p = other.front(0)
            self.assertEqual((p.maxhp, p.shield, p.cover), (477, 0, 0))
            self.assertNotIn('暖雪', other.party[0])

    def test_consumes_up_to_50_only_when_the_team_actually_blocks(self):
        b = dual()
        b.start()
        b.switch(0, 1)
        ally, foe = b.front(0), b.front(1)
        b.party[0]['暖雪'] = 71
        ally.give('免异常', 1)
        self.assertFalse(b.inflict(foe, ally, '烧伤'))
        self.assertEqual(b.party[0]['暖雪'], 71)
        ally.effects.clear()
        self.assertTrue(b.inflict(foe, ally, '害怕'))
        self.assertFalse(b.inflict(foe, ally, '冻伤', chance=0))
        self.assertFalse(b.inflict(foe, ally, '冰封'))
        self.assertEqual(b.party[0]['暖雪'], 21)
        self.assertFalse(b.inflict(foe, ally, '焚烬'))
        self.assertFalse(b.party[0].get('暖雪'))
        self.assertTrue(b.inflict(foe, ally, '烧伤'))

    def test_sure_clause_granted_by_cover_and_carry_interaction(self):
        for sun, moon, roll, wanted in (
            (False, False, 0.90, True),
            (False, True, 0.80, False),
            (True, True, 0.99, True),
            (True, False, 0.99, True),
        ):
            b = dual(*([37429] * sun + [28764] * moon))
            b.start()
            u, v = b.front(0), b.front(1)
            m = u.skills[37431]
            self.assertFalse(m.sure)
            self.assertTrue(registry.trial_sure_hit(b, u, m))
            with patch.object(b.rng, 'random', return_value=roll):
                trial_souls.get_hook(b, u, 'use')(b, u, v, Cast(u, v, m, True))
            self.assertEqual(bool(u.temp['灼掠之刃']), wanted)
            u.cover = 0
            self.assertFalse(registry.trial_sure_hit(b, u, m))

    def test_default_has_all_signed_rows_but_legacy_stays_unchanged(self):
        for sid, eid in (
            (38296, 2424),
            (37431, 2197),
            (37431, 2198),
            (37431, 2199),
            (28765, 1272),
            (28765, 1422),
            (28766, 1661),
            (28766, 1910),
            (37430, 1143),
        ):
            with self.subTest(sid=sid, eid=eid):
                self.assertTrue(supported(sid, eid))
                self.assertFalse(supported(sid, eid, 10))

    def test_two_different_break_events_are_armed_by_hits_only(self):
        b = dual()
        u, v = b.front(0), b.front(1)
        u.hp = 40
        b.clear_cover(u)
        b.clear_shield(u)
        self.assertEqual((u.hp, bool(v.status)), (40, False))
        u.shield = 22
        old = v.hp
        trial_effects.hit(b, Cast(u, v, u.skills[28765], True))
        self.assertEqual((old - v.hp, u.cover), (22, 300))
        trial_effects.hit(b, Cast(u, v, u.skills[28766], True))
        self.assertEqual((u.shield, set(u.stages.values())), (322, {2}))
        b.clear_shield(u)
        self.assertIn('烧伤', v.status)
        b.clear_cover(u)
        self.assertEqual(u.hp, 390)
        u.cover = 5
        b.clear_cover(u)
        self.assertEqual(u.hp, 390)

    def test_1143_followup_only_on_next_turn_and_separate_from_direct_damage(self):
        b = dual(fifth=37432)
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[37430], True)
        trial_effects.hit(b, c)
        registry.trial_event(b, u, 'use', c)
        self.assertEqual(v.status, {})
        u.turn += 1
        registry.trial_event(b, u, 'use', c)
        self.assertEqual(len(v.status), 2)
        old = v.hp
        trial_effects.hit(b, c)
        self.assertEqual(old - v.hp, min(300, old))


if __name__ == '__main__':
    unittest.main()
