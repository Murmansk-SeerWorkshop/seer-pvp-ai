"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from pvp import Battle, registry, trial_passives as trial
from tests.pvp.test_trial_watchers import battle, cast
from tests.pvp.test_trial_spans import advance
from tests.pvp import NEUTRAL


class LanternTests(unittest.TestCase):
    def test_candle_steals_pp_for_previous_member_then_loses_light(self):
        b = Battle([2724, 4620], [3554], experimental=True, seed=116)
        old, v = b.front(0), b.front(1)
        x, y = list(v.pp)[:2]
        old.pp[next(iter(old.pp))] = 0
        v.pp[y] = 1
        b.switch(0, 1)
        u = b.front(0)
        self.assertEqual(old.pp[next(iter(old.pp))], 2)
        self.assertFalse(v.pp[y])
        self.assertIn('烧伤', v.status)
        self.assertTrue(trial.invoke(b, u, 'mute_hit', cast(v, u)))
        b.trigger('after_turn', u)
        self.assertNotIn('烧伤', v.status)
        self.assertIn('焚烬', v.status)
        c = cast(u, v)
        power = c.power
        b.trigger('use', u, c)
        self.assertTrue(c.ignore_shield)
        self.assertEqual(c.power, power * 2)

    def test_freedom_status_windows(self):
        b, u, v = battle(3627)
        from pvp.soul_lanterns import damage_bonus

        self.assertEqual(damage_bonus(b, u, v, cast(u, v, first=True)), 0.5)
        self.assertEqual(damage_bonus(b, u, v, cast(u, v, first=False)), 0)
        v.give('清除样例', 1)
        b._before_impact(cast(u, v))
        self.assertFalse(v.value('清除样例'))
        self.assertTrue(b.immune(u, '弱化'))
        advance(b)
        b._before_impact(cast(v, u))
        self.assertTrue(b.immune(u, '异常'))
        self.assertEqual(b.damage(v, u, 100, '攻击'), 50)

    def test_fox_enchants_male_only_after_both_entries(self):
        b, u, v = battle(4372, 3554)
        self.assertTrue(v.charges['失心迷阵'])
        b._before_impact(cast(u, v))
        self.assertIn('睡眠', v.status)
        b.cleanse(v)
        b._before_impact(cast(u, v))
        self.assertFalse(v.status)
        trial.team_after_turn(b, 1)
        advance(b)
        self.assertTrue(v.value('禁换'))
        self.assertEqual(b.damage(u, v, 100, '攻击'), 220)
        b, u, v = battle(4372, NEUTRAL)
        self.assertFalse(v.charges['失心迷阵'])

    def test_qianhua_one_bar_empty(self):
        b, u, v = battle(3880)
        b.trigger('start', u)
        self.assertEqual((u.shield, u.cover), (300, 300))
        b.clear_cover(u)
        u.hp -= 50
        b.trigger('opponent_action_end', u)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(v.maxhp - v.hp, u.maxhp // 3)

    def test_flying_wind(self):
        b, u, v = battle(3554)
        b.trigger('start', u)
        self.assertEqual(v.stages['acc'], -1)
        b.trigger('end', u)
        advance(b)
        self.assertEqual(u.value('先制'), 3)

    def test_hunt_equal_hp_blanket_and_trophy(self):
        b, u, v = battle(4745, bench=3383)
        self.assertEqual(u.charges['狩杀之魂'], 1)
        b.trigger('start', u)
        c = cast(u, v)
        b.trigger('use', u, c)
        self.assertEqual(v.maxhp - v.hp, c.power)
        self.assertEqual(u.charges['狩杀之魂'], 1)
        b.clear_cover(v)
        self.assertEqual(b.damage(u, v, 100, '固定'), 140)
        u.hp -= 30
        u.pp[c.id] = 0
        b.trigger('post_ko', u)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(u.pp[c.id], c.move.pp)

    def test_freedom_restores_all_costs_and_cleanses(self):
        b, u, v = battle(3383)
        v.give('消除', 2)
        b.trigger('start', u)
        self.assertEqual(u.charges['免异常'], 2)
        u.hp = 1
        mid = next(iter(u.pp))
        u.pp[mid] = 0
        b.trigger('post_ko', u)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(u.pp[mid], u.skills[mid].pp)

    def test_shadow_at_300_is_neither_branch(self):
        b, u, v = battle(4974)
        c = cast(v, u)
        registry.opponent_use(b, c)
        self.assertEqual(b.damage(v, u, 400, '攻击', cast=c), 300)
        hp = u.hp
        b.trigger('opponent_used', u, c)
        self.assertEqual(u.hp, hp)
        self.assertNotIn('瘫痪', v.status)
        u.status['瘫痪'] = u.turn + 2
        b.trigger('battle_end', u)
        self.assertEqual(u.remaining(u.status['超频']), 4)

    def test_clock_zero_pp_threshold_persists(self):
        b, u, v = battle(4646)
        c = cast(u, v)
        c.damage = 301
        u.pp[c.id] = 0
        b.after_use(c)
        advance(b)
        self.assertTrue(b.free_pp(u, c.id))
        for _ in range(6):
            b.after_use(c)
        d = cast(u, v)
        b.trigger('use', u, d)
        self.assertEqual(d.floor, 600)

    def test_fairy_threshold(self):
        b, u, v = battle(4430)
        b.trigger('start', u)
        c = cast(u, v)
        base = c.power
        b.trigger('use', u, c)
        self.assertEqual(c.power, base + 200)
        u.hp -= 100
        c.damage = 100
        b.after_use(c)
        self.assertEqual(u.maxhp - u.hp, 50)
        b.verdict(c)
        self.assertEqual(u.stage('spa'), 2)

    def test_kutan_reacts_to_either_party(self):
        b, u, v = battle(4503)
        b.trigger('start', u)
        self.assertEqual(u.stage('def'), 2)
        v.give('免异常', 1)
        x = next(iter(u.pp))
        u.pp[x] = 0
        b.trigger('opponent_used', u, cast(v, u))
        self.assertEqual(u.pp[x], u.skills[x].pp)
        advance(b)
        self.assertTrue(v.value('技能命中失效'))

    def test_genius_swaps_fractions_and_transfers(self):
        b, u, v = battle(4709)
        v.give('免异常', 1)
        u.hp = u.maxhp // 4
        b.trigger('start', u)
        b.trigger('use', u, cast(u, v))
        self.assertEqual(u.hp, u.maxhp)
        self.assertLessEqual(v.hp, v.maxhp // 4)
        v.status.update(麻痹=v.turn + 2, 中毒=v.turn + 3)
        b.trigger('post_ko', u)
        b.switch(1, 1)
        self.assertEqual(set(b.front(1).status), {'麻痹', '中毒'})
