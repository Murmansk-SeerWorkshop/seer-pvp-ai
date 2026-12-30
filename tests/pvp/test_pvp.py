"""Hand-computed rules and small, deterministic offline PvP matchups."""
import unittest
from tests.pvp import finish_replacement

from pvp.catalog import effectiveness, same_type, stats, scaled, loadout, base_damage


class Numbers(unittest.TestCase):
    def test_two_types_are_not_just_multiplied(self):
        self.assertEqual(effectiveness('光', '草'), 0)
        self.assertEqual(effectiveness('光', '草超能'), .5)
        self.assertEqual(effectiveness('自然圣灵', '电'), 4)
        self.assertEqual(effectiveness('神秘', '自然圣灵'), 4)
        self.assertEqual(effectiveness('圣灵自然', '电机械'), 2.375)
        self.assertEqual(effectiveness('战斗', '冰暗影'), 1.25)
        self.assertTrue(same_type('次元战斗', '战斗'))
        self.assertFalse(same_type('次元战斗', '战斗龙'))
        with self.assertRaises(ValueError):
            effectiveness('未核对', '光')

    def test_separate_effort_nature_panel_and_battle_stages(self):
        naked = stats(4950)
        self.assertEqual((naked['hp'], naked['atk'], naked['spe']), (501, 176, 316))
        trained = stats(4950, effort={'atk': 252, 'hp': 252}, nature=('atk', 'spa'), extra={'atk': 30})
        self.assertEqual((trained['hp'], trained['atk'], trained['spa']), (564, 292, 158))
        for bad in ({'hp': 256}, {'hp': 252, 'def': 252, 'spe': 7}, {'命中': 21}):
            with self.assertRaises(ValueError):
                stats(4950, effort=bad)
        self.assertEqual([scaled(400, x) for x in (-6, -2, 0, 2, 6)], [100, 200, 400, 800, 1600])

    def test_published_damage_example_and_zero_power(self):
        self.assertEqual(base_damage(85, 366, 208, 3, 255), 382)
        self.assertEqual(base_damage(85, 366, 208, 3, 217), 325)
        self.assertEqual(base_damage(0, 366, 208, 3, 255), 0)
        self.assertEqual(base_damage(160, 366, 208, 0, 255), 0)

    def test_fifth_is_separate_and_restricted_to_its_owner(self):
        core = loadout(4950)
        self.assertEqual([s.name for s in core], ['御·幻羽神涤', '瀚·星火灼夜', '宇·列卿如阳', '钺·破夜黎明', '群辰·万煌戎行'])
        self.assertEqual((core[0].priority, core[0].pp, core[0].special), (3, 20, True))
        self.assertTrue(core[-1].attack)
        self.assertEqual(core[-1].power, 0)
        self.assertEqual(loadout(4950, [38569, 38566, 29466, 29467])[-1].id, 38568)
        for ids in ([38568, 38566, 29466, 29467], [37909, 38566, 29466, 29467],
                    [38569, 38569, 29466, 29467], [38569]):
            with self.assertRaises(ValueError):
                loadout(4950, ids)


class MatchRules(unittest.TestCase):
    def setUp(self):
        from pvp import Battle
        self.b = Battle([4950, 4766], [{'uid': 3432, 'soul': 748}, 4950], seed=2)
        self.r = self.b.front(0)
        self.c = self.b.front(1)

    def test_lineup_determines_role_not_who_happens_to_enter(self):
        r = self.r
        self.assertEqual((r.lead, r.reserve.hp, r.hp), ('钺', 501, 501))
        self.assertEqual((r.stat('atk'), r.stat('spe')), (276, 316))
        self.assertEqual(self.b.priority(0, 38566), 6)
        self.assertEqual(self.b.priority(0, 29466), 2)
        back = self.b.teams[1][1]
        self.assertEqual((back.lead, back.stat('spe'), back.stat('atk')), ('御', 416, 176))
        self.b.step('switch:1', 'switch:1')
        self.assertIs(self.b.front(1), back)
        self.assertEqual(self.b.priority(1, 38566), 3)

    def test_swap_keeps_per_member_hp_and_pp_and_zero_pp_is_selectable(self):
        self.r.hp = 249
        self.r.pp[38568] = 0
        self.r.pp[38567] = 0
        self.assertNotIn(38567, self.b.actions(0))
        self.assertIn(38568, self.b.actions(0))
        self.b.step(38568, 'switch:1')
        self.assertEqual((self.r.lead, self.r.hp, self.r.pp[38568]), ('御', 501, 5))
        self.assertEqual(self.r.reserve.hp, 249)
        self.assertEqual(self.r.reserve.pp[38568], 0)
        self.assertEqual(self.r.charges['择系'], 2)
        self.b.step(38568, 38568)
        self.assertEqual((self.r.lead, self.r.hp, self.r.pp[38568]), ('钺', 249, 0))
        self.assertEqual(self.r.reserve.pp[38568], 4)

    def test_ko_only_one_member_is_not_a_team_death(self):
        self.r.reserve.hp = 333
        self.b.damage(self.c, self.r, 1000, '真实')
        self.b.resolve_ko()
        self.assertEqual((self.r.hp, self.r.lead, self.r.reserve), (333, '御', None))
        self.assertIs(self.b.front(0), self.r)
        self.assertEqual(self.b.priority(0, 38566), 3)
        self.b.damage(self.c, self.r, 1000, '真实')
        self.b.resolve_ko()
        finish_replacement(self.b)
        self.assertEqual(self.b.front(0).uid, 4766)

    def test_invalid_command_is_atomic_even_if_other_side_would_switch(self):
        before = self.b.snapshot()
        rng = self.b.rng.getstate()
        with self.assertRaises(ValueError):
            self.b.step('switch:1', 38566)
        self.assertEqual(self.b.snapshot(), before)
        self.assertEqual(self.b.rng.getstate(), rng)
        self.assertEqual(self.b.turn, 1)

    def test_ailments_control_switching_and_do_not_spend_pp(self):
        self.assertFalse(self.b.inflict(self.c, self.r, '害怕', 1))
        self.assertTrue(self.b.inflict(self.r, self.c, '瘫痪', 1))
        self.assertNotIn('switch:1', self.b.actions(1))
        pp = self.c.pp[31090]
        self.b.step(29467, 31090)
        self.assertEqual(self.c.pp[31090], pp)
        self.assertIn('switch:1', self.b.actions(1))
        self.assertTrue(self.b.inflict(self.c, self.c, '疲惫', 1))
        self.assertIn('switch:1', self.b.actions(1))

    def test_counted_effects_survive_purge_and_guard_distinguishes_soul(self):
        self.c.give('先制', 2, 2)
        self.c.give('固有免控', 2, removable=False)
        self.c.charges['免攻'] = 2
        self.c.give('锁回合', 1)
        self.assertFalse(self.b.purge(self.c))
        self.assertEqual(self.c.value('先制'), 2)
        self.c.effects.pop('锁回合')
        self.assertTrue(self.b.purge(self.c))
        self.assertEqual(self.c.value('先制'), 0)
        self.assertTrue(self.c.value('固有免控'))
        self.assertEqual(self.c.charges['免攻'], 2)

    def test_shield_and_three_secondary_damage_types(self):
        self.c.shield = 180
        self.c.cover = 180
        self.c.resist.update(固定=25, 百分比=50)
        self.b.damage(self.r, self.c, 80, '固定')
        self.assertEqual(self.c.cover, 120)
        self.b.damage(self.r, self.c, 80, '百分比')
        self.assertEqual(self.c.cover, 80)
        self.b.damage(self.r, self.c, 80, '真实')
        self.assertEqual((self.c.hp, self.c.shield, self.c.cover), (self.c.maxhp-80, 180, 80))

    def test_stage_limits_and_reverse_no_bonus_loss(self):
        self.b.change(self.r, 5)
        self.b.change(self.r, 3)
        self.assertEqual(self.r.stages['spe'], 6)
        self.b.change(self.r, -20, ('atk',))
        self.assertEqual(self.r.stages['atk'], -6)
        self.assertEqual(self.b.reverse_down(self.r), {'atk': 6})
        self.assertEqual(set(self.r.stages.values()), {6})

    def test_identical_replay_under_same_seed_and_state_is_independent(self):
        from pvp import Battle
        b2 = Battle([4950, 4766], [{'uid': 3432, 'soul': 748}, 4950], seed=2)
        self.assertEqual(self.b.step(38566, 31086), b2.step(38566, 31086))
        self.assertEqual(self.b.snapshot(), b2.snapshot())
        self.r.pp[38568] = 0
        self.assertNotEqual(self.b.snapshot(), b2.snapshot())


class Rong(unittest.TestCase):
    def setUp(self):
        from pvp import Battle
        # Keep both alive; no reserve team switching or move-order lottery.
        self.b = Battle([{'uid': 4950, 'panel': {'hp': 1800}}],
                        [{'uid': 4950, 'panel': {'hp': 2400, 'spe': 50}}], seed=9)
        self.u, self.v = (self.b.front(i) for i in range(2))

    def test_prior_hit_purges_steals_and_converts_next_damage_only(self):
        b, u, v = self.b, self.u, self.v
        v.give('先制', 2, 1)
        b.change(v, 2, ('def', 'atk'))
        v.status['冻伤'] = 3
        b.execute(u, 38566, True)
        self.assertEqual((u.stages['def'], u.stages['atk'], v.up), (4, 4, 0))
        self.assertFalse(v.value('先制'))
        self.assertFalse(v.status)
        self.assertTrue(v.value('停动'))
        self.assertTrue(v.value('封属'))
        u.hp = 100
        b.damage(v, u, 120, '固定')
        b.damage(v, u, 90, '固定')
        self.assertEqual(u.hp, 130)

    def test_guard_reflects_and_failed_submission_restores_pp(self):
        b, u, v = self.b, self.u, self.v
        u.pp[38567] = 1
        b.execute(u, 29466, True)
        self.assertEqual((u.pp[38567], u.pp[29466]), (3, 5))
        self.assertNotIn('臣服', v.status)
        self.assertTrue(u.value('弹控'))
        v.effects.clear()
        self.assertFalse(b.inflict(v, u, '瘫痪', 1))
        self.assertIn('瘫痪', v.status)

    def test_submission_stops_red_and_pink_but_not_true_damage(self):
        b, u, v = self.b, self.u, self.v
        v.effects.clear()
        b.execute(u, 29466, True)
        self.assertIn('臣服', v.status)
        for kind in ('攻击', '固定', '百分比'):
            self.assertEqual(b.damage(v, u, 35, kind), 0)
        self.assertEqual(b.damage(v, u, 35, '真实'), 35)

    def test_doubled_boost_low_hp_drain_and_next_turn_priority(self):
        b, u, v = self.b, self.u, self.v
        v.status['臣服'] = 4
        u.status['冻伤'] = 4
        u.hp = 60
        b.execute(u, 29467, True)
        self.assertEqual(set(u.stages.values()), {2})
        self.assertEqual((v.effects['禁换'].start, v.effects['禁换'].stop), (2, 5))
        self.assertEqual((v.hp, u.hp), (800, 1660))
        self.assertFalse(u.value('先制'))
        self.assertEqual(u.charges['穿伤'], 2)
        self.assertNotIn('冻伤', u.status)

    def test_yu_has_no_direct_damage_but_tao_still_triggers_and_down_reverses(self):
        b, u, v = self.b, self.u, self.v
        u.body, u.reserve = u.reserve, u.body
        v.effects.clear()
        b.change(u, -3, ('def',))
        c = b.execute(u, 38567, True)
        self.assertEqual(c.damage, 0)
        self.assertEqual(v.hp, 1200)
        self.assertEqual(u.stages['def'], 3)
        self.assertIn('臣服', v.status)

    def test_yu_reacts_only_to_attack_damage_while_alive(self):
        b, u, v = self.b, self.u, self.v
        u.body, u.reserve = u.reserve, u.body
        b.damage(v, u, 120, '固定')
        self.assertEqual(v.hp, v.maxhp)
        b.damage(v, u, 310, '攻击')
        self.assertEqual(v.hp, v.maxhp-310)
        v.effects.clear()
        b.end_phase()
        self.assertTrue(v.status)
        self.assertNotIn('瘫痪', v.status)

    def test_yue_drain_and_summon_are_gated_by_actual_ko(self):
        b, u, v = self.b, self.u, self.v
        u.hp = 200
        v.hp = 20
        b.step(38567, 29466)
        self.assertEqual(len(b.teams[0]), 1)
        self.assertFalse(b.star_aid(u))
        self.assertGreater(u.hp, 200)
        v.hp = 20
        b.step(38567, 29466)
        self.assertEqual([x.uid for x in b.teams[0]], [4950])
        self.assertTrue(b.star_aid(u))
        self.assertTrue(b.done)

    def test_emperor_gift_targets_only_intact_pair(self):
        from pvp import Battle
        b = Battle([4950, 3291], [3432, 3291])
        r, ice = b.front(0), b.front(1)
        r.hp, ice.hp = 120, 120
        b.action_end(r)
        b.action_end(ice)
        b.end_phase()
        self.assertEqual(r.hp, 245)
        self.assertEqual(ice.hp, 120)
        self.assertTrue(b.immune(r, '弱化'))
        self.assertFalse(b.immune(ice, '弱化'))

    def test_supplementary_attack_can_be_equipped_and_resolve_its_own_effects(self):
        from pvp import Battle
        b = Battle([{'uid': 4950, 'moves': [38569, 38562, 38566, 38567]}],
                   [{'uid': 3432, 'soul': 748, 'panel': {'hp': 10000}}])
        u, v = b.front(0), b.front(1)
        u.hp = 100
        v.give('先制', 1, 1)
        b.change(v, 1, ('spe',))
        b.execute(u, 38569, True)
        self.assertEqual(u.hp, u.maxhp)
        self.assertTrue(v.value('禁疗'))
        b.change(v, 1, ('spe',))
        b.execute(u, 38562, True)
        self.assertEqual(u.shield, 500)

    def test_zero_attack_applies_tao_and_fifth_checks_existing_mark(self):
        b, u, v = self.b, self.u, self.v
        b.execute(u, 38568, True)
        self.assertTrue(v.marks['讨'])
        self.assertEqual(v.hp, 1200)
        self.assertFalse(u.value('免攻'))
        b.execute(u, 38568, True)
        self.assertTrue(u.value('免攻'))

    def test_bench_support_target_creates_lianzhu_on_provider(self):
        from pvp import Battle
        b = Battle([4950], [3432, 3291])
        u, v = b.front(0), b.front(1)
        star = b.teams[1][1]
        b.execute(u, 38566, True)
        self.assertTrue(v.marks['讨'])
        self.assertTrue(b.bench_target(star, v))
        self.assertEqual(star.marks['连诛'], 1)
        star.hp = 12
        b.execute(u, 38568, True)
        self.assertEqual(star.hp, 1)
        b.switch(1, 1)
        self.assertEqual(b.heal(star, 120), 0)
        b.execute(u, 38568, True)
        self.assertEqual((u.charges['免攻'], u.charges['免异常']), (2, 2))

    def test_tao_and_crit_shield_effects_end_when_alone(self):
        b, u, v = self.b, self.u, self.v
        v.shield = 700
        u.give('必暴', 1)
        b.execute(u, 38566, True)
        self.assertEqual(v.shield, 700)
        self.assertEqual(v.hp, 1200)
        u.reserve = v.reserve = None
        v.marks.clear()
        b.execute(u, 38566, True)
        self.assertLess(v.shield, 700)
        self.assertNotIn('讨', v.marks)

    def test_next_attack_picks_best_subtype(self):
        from pvp.catalog import best_type
        self.assertEqual(best_type(('次元战斗', '圣灵战斗'), '暗影'), 1)
        self.assertEqual(best_type(('次元战斗', '圣灵战斗'), '机械'), 4)
