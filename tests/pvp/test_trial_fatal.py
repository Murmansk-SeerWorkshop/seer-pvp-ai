"""Arm, spend and retire the marks in glossary entries 391–398."""

import unittest
from pvp import Battle
from pvp.state import Cast
from pvp import trial_effects as effects
from tests.pvp.test_trial_locks import duel
from tests.pvp import NEUTRAL


class FatalMarks(unittest.TestCase):
    def test_first_entry_scatter_uses_both_caps_and_no_refresh(self):
        team = [NEUTRAL, 2724, 4915, 3697]
        b = Battle([4169, NEUTRAL], team, rules_version=11, experimental=True, seed=45)

        def stats():
            return [[p.memory[f'致命印记·{mid}'] for mid in p.skills] for p in b.teams[1]]

        rows = stats()
        self.assertEqual(sum(map(sum, rows)), 15)
        self.assertTrue(all(max(r) <= 3 and sum(r) <= 5 for r in rows))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(stats(), rows)

    def test_per_slot_payment_and_three_distinct_tiers(self):
        for n in (1, 2, 3):
            b = duel(4169)
            v = b.front(1)
            v.memory['致命印记·20017'] = n
            c = b.execute(v, 20017, True)
            self.assertEqual(v.pp[20017], 18 if n == 2 else 19)
            self.assertEqual(v.hp, v.maxhp - v.maxhp // (7 - n))
            self.assertEqual(v.stages['spe'], 0 if n == 3 else 2)
            self.assertEqual(c.hit_muted, n == 3)
            self.assertFalse(v.memory['致命印记·20017'])

    def test_fissures_change_only_three_kinds_and_expire_at_death(self):
        b = duel(4169)
        u, v = b.front(0), b.front(1)
        p = b.priority(1, 10008)
        v.memory['致命裂痕'] = 3
        self.assertEqual(p - 1, b.priority(1, 10008))
        self.assertEqual(b.damage(u, v, 80, '固定'), 100)
        self.assertEqual(b.damage(v, u, 80, '攻击'), 60)
        self.assertEqual(b.damage(v, u, 80, '百分比'), 60)
        self.assertEqual(b.damage(v, u, 80, '真实'), 80)
        b.damage(u, v, 5000, '真实')
        b.resolve_ko()
        self.assertFalse(v.memory['致命裂痕'])
        self.assertFalse(any(v.memory[f'致命印记·{mid}'] for mid in v.skills))

    def test_bench_defeat_gives_rival_fracture_then_entry_resists_critical(self):
        b = Battle([NEUTRAL, 4169], [2724], experimental=True, rules_version=11)
        u, v = b.front(0), b.front(1)
        b.damage(v, u, 5000, '真实')
        b.resolve_ko()
        self.assertEqual(v.memory['致命裂痕'], 1)
        if u is b.front(0):
            b.switch(0, 1, replacement=True)
        self.assertTrue(b.front(0).value('免暴伤'))

    def test_shinra_scatter_and_real_damage_trigger_off_fracture(self):
        b = duel(4169)
        u, v = b.front(0), b.front(1)
        v.memory['致命裂痕'] = 2
        v.cover = 500
        effects.hit(b, Cast(u, v, u.skills[34807], True))
        self.assertEqual(v.maxhp - v.hp, 200)
        effects.hit(b, Cast(u, v, u.skills[27454], True))
        self.assertTrue(all(n == 2 for n in u.stages.values()))
