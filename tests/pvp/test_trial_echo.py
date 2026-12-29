"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from unittest.mock import patch
from pvp import Battle
from tests.pvp.test_trial_watchers import battle
from tests.pvp import NEUTRAL


class Reproduction(unittest.TestCase):
    def test_star_repeats_previous_attack_without_debiting_or_equipping_it(self):
        b, u, v = battle(4450)
        b.execute(v, 10008, True)
        self.assertEqual(v.memory['解析技能'], 10008)
        old_v = v.pp.copy()
        old_u = u.pp.copy()
        c = b.execute(u, 36303, False)
        self.assertEqual((c.id, c.pp_slot, c.move.power), (10008, 36303, 40))
        self.assertGreater(c.damage, 0)
        self.assertGreaterEqual(c.multiplier, 1.5)
        old_u[36303] -= 1
        self.assertEqual((u.pp, v.pp), (old_u, old_v))
        self.assertNotIn(c.id, u.skills)
        self.assertEqual(u.last_move, 36303)
        self.assertEqual(u.uses[10008], 0)
        self.assertEqual(u.uses[36303], 1)

    def test_analyzed_support_is_borrowed_from_the_bench_then_discarded(self):
        from pvp.trial_rituals import analyze

        b = Battle([4450, 2724], [NEUTRAL, 3434], seed=8, experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertTrue(analyze(b, u, v, 20017))
        b.switch(1, 1)
        b.pp(u, -2, [m for m in u.skills if m != 36303])
        before = u.pp.copy()
        u.give('必中', 1)
        c = b.execute(u, 36303, True)
        self.assertEqual((c.id, c.pp_slot), (20017, 36303))
        self.assertEqual(u.stage('spe'), 2)
        self.assertEqual(u.pp, {k: n + (-1 if k == 36303 else 1) for k, n in before.items()})
        b.switch(0, 1)
        self.assertNotIn('解析技能', v.memory)
        self.assertNotIn('解析槽', u.charges)

    def test_no_analysis_and_same_skill_are_single_fallbacks(self):
        for same in (False, True):
            b, u, v = battle(4450, 4450)
            if same:
                from pvp.trial_rituals import analyze

                analyze(b, u, v, 36303)
            u.hp -= 350
            u.give('必中', 1)
            h, j = u.hp, v.hp
            c = b.execute(u, 36303, True)
            self.assertEqual(c.id, 36303)
            self.assertEqual(u.hp - h, 300)
            self.assertEqual(j - v.hp, c.damage + 300)

    def test_puppet_requires_actual_release_no_recursion_or_previews(self):
        from pvp.trial_echo import choose

        b, u, v = battle(4956, 4956)
        v.temp['选择编号'] = 38592
        v.last_move = 38592
        before = b.rng.getstate()
        self.assertIsNone(choose(b, u, 29484))
        self.assertEqual(b.rng.getstate(), before)
        v.temp['使用技能'] = 1
        v.last_move = 29484
        self.assertIsNone(choose(b, u, 29484))
        self.assertEqual(b.rng.getstate(), before)
        v.last_move = 38592
        with patch.object(b, 'chance', return_value=True):
            self.assertEqual(choose(b, u, 29484)[1].id, 38592)

    def test_puppet_empty_turn_heals_and_drops_all_stats_no_invented_damage(self):
        b, u, v = battle(4956)
        u.hp = 1
        h = v.hp
        u.give('必中', 1)
        with patch.object(b, 'chance', return_value=False):
            c = b.execute(u, 29484, True)
        self.assertEqual((c.id, u.hp, v.hp), (29484, 1 + u.maxhp // 2, h))
        self.assertTrue(all(n == -1 for n in v.stages.values()))

    def test_one_copy_roll_one_pp_and_no_priority_reopening(self):
        b, u, v = battle(4956)
        v.temp['使用技能'] = 1
        v.last_move = 10008
        old = u.pp[29484]
        u.give('必中', 1)
        u.temp['精灵先制'] = 0
        with patch.object(b, 'chance', side_effect=lambda n, **kw: n == 0.5):
            c = b.execute(u, 29484, False)
        self.assertEqual((c.id, c.pp_slot), (10008, 29484))
        self.assertEqual((u.temp['本招先制'], c.floor), (0, 255))
        self.assertGreaterEqual(c.raw, 255)
        self.assertEqual(u.pp[29484], old - 1)

    def test_instant_ko_only_on_hit(self):
        b, u, v = battle(4956)
        u.give('必中', 1)
        with patch.object(b, 'chance', side_effect=lambda n, **kw: n == 0.1):
            b.execute(u, 29484, True)
        self.assertEqual(v.hp, 0)
        b, u, v = battle(4956)
        u.give('封属', 1)
        with patch.object(b, 'chance', side_effect=lambda n, **kw: n == 0.1):
            c = b.execute(u, 29484, True)
        self.assertTrue(c.invalid)
        self.assertGreater(v.hp, 0)

    def test_foreign_signatures_do_not_inherit_another_soul_or_pp_slot(self):
        from pvp.trial_rituals import analyze
        from pvp.catalog import loadout, skill

        for uid, mid in ((4125, 29253), (4644, 37355), (4912, 29372)):
            bar = [m.id for m in loadout(uid, experimental=True)]
            if mid not in bar:
                bar[4 if skill(uid, mid, experimental=True).fifth else 0] = mid
            b = Battle(
                [4450], [dict(uid=uid, moves=bar, panel={'hp': 5000})], seed=77, experimental=True, audit=True
            )
            u, v = b.front(0), b.front(1)
            analyze(b, u, v, mid)
            u.give('必中', 1)
            c = b.execute(u, 36303, True)
            self.assertEqual(c.id, mid)
            self.assertNotIn(mid, u.pp)
            self.assertEqual(u.soul, 1664)

    def test_version_boundary(self):
        from tests.pvp.test_december_effects import supported

        for sid, eid in ((36303, 1894), (29484, 1619), (28767, 1619), (29484, 1673)):
            self.assertTrue(supported(sid, eid))
            self.assertFalse(supported(sid, eid, 10))
