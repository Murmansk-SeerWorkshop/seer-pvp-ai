"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from pvp import Battle, registry, trial_effects
from tests.pvp.test_trial_watchers import battle, cast
from tests.pvp.test_trial_spans import advance
from tests.pvp.test_trial_classic import paired
from tests.pvp import NEUTRAL


class Covenants(unittest.TestCase):
    def test_monkey_reset_once(self):
        b, u, v = battle(4524)
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertFalse(b.change(u, -1))
        u.hp = 20
        u.status['中毒'] = u.turn + 1
        b.trigger('start', u)
        self.assertEqual(u.hp, u.maxhp)
        self.assertFalse(u.status)
        self.assertTrue(u.value('必暴'))
        u.hp = 20
        u.status['中毒'] = u.turn + 1
        b.trigger('start', u)
        self.assertEqual(u.hp, 20)

    def test_zax_growth_and_both_hp_branches(self):
        b, u, v = battle(3665)
        b.start()
        c = cast(v, u)
        self.assertEqual(b.damage(v, u, 100, '攻击', cast=c), 80)
        registry.on_attack(b, c)
        self.assertIn('先制', u.effects)
        b.trigger('post_ko', u)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 70)
        advance(b)
        b.trigger('start', u)
        registry.on_attack(b, cast(v, u))
        self.assertEqual(u.hp, u.maxhp)

    def test_starlight_is_not_its_alternate_form(self):
        b, u, v = battle(4338)
        b.trigger('start', u)
        self.assertTrue(all(n > 0 for n in u.stages.values()))
        b.trigger('start', u)
        self.assertTrue(u.value('无视强化'))

    def test_milo_resets_after_any_revival(self):
        b, u, v = battle(4925)
        b.change(v, 1)
        b.trigger('enter', u)
        self.assertEqual(u.memory['催眠递减'], 1)
        v.hp = 0
        b.set_hp(v, 80, '复活')
        self.assertFalse(u.memory['催眠递减'])

    def test_pp_matrix_excludes_fifth(self):
        from pvp.soul_covenants import rank

        b, u, v = battle(4748)
        for values, expected in [([0, 0, 0, 0], 0), ([1, 1, 3, 3], 1), ([1, 2, 3, 1], 2)]:
            for mid, n in zip(u.pp, values):
                u.pp[mid] = n
            self.assertEqual(rank(u), expected)
        for mid in list(u.pp)[:4]:
            u.pp[mid] = 0
        self.assertEqual(b.damage(v, u, 100, '攻击'), 0)
        self.assertEqual(v.hp, v.maxhp - 100)
        b.trigger('battle_end', u)
        self.assertTrue(all(u.pp.values()))

    def test_belia_control_converts_and_is_recorded(self):
        b, u, v = battle(4680)
        self.assertTrue({'烈焰诅咒', '虚弱诅咒', '致命诅咒'} <= set(u.status))
        b.inflict(v, u, '麻痹')
        self.assertNotIn('麻痹', u.status)
        self.assertEqual(u.status['诅咒'], u.turn + 2)

    def test_sword_targets_highest_bench_and_revives(self):
        from pvp.soul_covenants import judgment, victory

        b = Battle([4321, NEUTRAL], [2724, dict(uid=NEUTRAL, panel={'hp': 2500}), 3434], experimental=True)
        u = b.front(0)
        victim = b.teams[1][1]
        self.assertIs(judgment(b, 1), victim)
        self.assertEqual(set(u.pp.values()), {1})
        self.assertFalse(b.inflict(b.front(1), u, '疲惫'))
        u.hp = 0
        b.resolve_ko()
        self.assertEqual(b.party[0]['圣剑'], 1)
        victory(b, b.front(0))
        self.assertTrue(u.hp)
        self.assertFalse(u.out)
        u.hp = 0
        b._defeated_at()
        self.assertEqual(b.party[0]['圣剑'], 1)

    def test_kubi_transfers_all_records_even_when_silenced(self):
        b, u, v = battle(4658)
        b.inflict(v, u, '烧伤')
        b.inflict(v, u, '害怕')
        self.assertEqual(tuple(u.status), ('沉默',))
        b.switch(0, 1)
        self.assertTrue({'烧伤', '害怕'} <= set(b.front(0).status))

    def test_tea_converts_poison_tick_and_first_heal(self):
        b, u, v = battle(4750)
        v.status['中毒'] = v.turn + 2
        b.action_start(u, cast(u, v).id)
        self.assertEqual(v.maxhp - v.hp, v.maxhp // 6)
        v.status.clear()
        v.give('琼花仙荼', 3)
        b.heal(v, 5)
        self.assertIn('中毒', v.status)
        b.cleanse(v)
        b.heal(v, 5)
        self.assertNotIn('中毒', v.status)

    def test_shield_and_low_hp_thresholds(self):
        b, u, v = battle(3716)
        v.shield = 1
        self.assertEqual(b.damage(v, u, 36, '百分比'), 18)
        self.assertFalse(b.inflict(v, u, '石化'))
        b, u, v = battle(3932)
        self.assertTrue(v.value('封属'))
        v.hp = 299
        b.trigger('start', u)
        self.assertTrue(u.value('必暴'))
        b, u, v = battle(4332)
        u.status['冻伤'] = u.turn + 2
        b.trigger('start', u)
        self.assertTrue(u.value('闪避攻击'))


class CounterCarry(unittest.TestCase):
    def test_1757_consumes_only_this_skill_and_settles_at_end(self):
        b, c = paired(4321, 27840)
        u, v = c.user, c.target
        u.effects.clear()
        trial_effects.hit(b, c)
        hp = v.hp
        b.inflict(v, u, '烧伤')
        b.inflict(v, u, '麻痹')
        self.assertFalse(u.status)
        self.assertEqual(v.hp, hp)
        registry.turn_end(b, u)
        self.assertEqual(hp - v.hp, 300)
        registry.turn_end(b, u)
        self.assertEqual(hp - v.hp, 300)

    def test_legendary_corpse_at_one(self):
        b, c = paired(4925, 29409)
        ally = b.teams[0][1]
        ally.hp = 0
        ally.out = True
        trial_effects.hit(b, c)
        self.assertFalse(c.user.hp)
        b.resolve_ko()
        self.assertEqual(ally.hp, 1)
        self.assertFalse(ally.out)
        self.assertTrue(c.user.memory['消逝'])
        self.assertTrue(b.done)

    def test_2462_bite_resources_and_color_windows(self):
        b, c = paired(3575, 29338)
        u, v = c.user, c.target
        u.charges['邪龙之噬'] = 2
        trial_effects.hit(b, c)
        self.assertFalse(u.charges['邪龙之噬'])
        self.assertEqual(u.memory['金色龙鳞'], 1)
        self.assertFalse(b.change(u, -1))
        self.assertEqual(b.damage(v, u, u.maxhp + 1, '攻击'), 0)
        b.trigger('battle_end', u)
        self.assertFalse(u.memory['金色龙鳞'])
        self.assertFalse(u.memory['蓝色龙鳞'])

    def test_1387_only_the_last_point_and_once(self):
        b, c = paired(4445, 28146)
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        v.hp = 500
        b.damage(v, u, u.shield - 1, '攻击')
        self.assertEqual(v.hp, 500)
        b.damage(v, u, 1, '攻击')
        self.assertEqual(v.hp, 260)
        u.shield = 1
        b.clear_shield(u)
        self.assertEqual(v.hp, 260)

    def test_preloaded_shield_is_transferred_with_remainder(self):
        b, u, v = battle(4187, bench=NEUTRAL)
        c = cast(u, v, False)
        self.assertEqual(c.id, 29399)
        trial_effects.hit(b, c)
        self.assertGreaterEqual(u.shield, 300)
        u.shield = 132
        b.switch(0, 1)
        ally = b.front(0)
        self.assertEqual(ally.shield, 132)
        b.inflict(v, ally, '中毒')
        self.assertIn('砥砺', ally.status)

    def test_grandma_and_ancestor_thresholds(self):
        b, u, v = battle(4445)
        b.trigger('start', u)
        self.assertIn('中毒', v.status)
        b.trigger('battle_end', u)
        self.assertIn('寄生', v.status)
        b, u, v = battle(4394)
        b.trigger('start', u)
        self.assertFalse(b.inflict(v, u, '中毒'))

    def test_jazz_marks_do_not_reset_on_switch(self):
        b, u, v = battle(4454)
        bench = b.teams[0][1]
        bench.hp -= 150
        registry.move_hook(b, 'used', cast(u, v))
        self.assertEqual(bench.hp, bench.maxhp - 50)
        self.assertEqual(u.memory['爵刻'], 0)
        b.trigger('enter', u)
        self.assertEqual(u.memory['爵刻'], 2)
