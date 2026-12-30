"""Concrete effects of the high-usage lineup, including threshold and timing cases."""
import unittest
from tests.pvp import finish_replacement
from pvp import Battle
from pvp.catalog import effectiveness


def unit(uid, hp=3000, **opts):
    return dict(uid=uid, panel={'hp': hp}, **opts)


def duel(left, right, seed=9):
    b = Battle([left], [right], seed)
    return b, b.front(0), b.front(1)


class Warriors(unittest.TestCase):
    def test_element_discrepancies_follow_current_relations(self):
        self.assertEqual(effectiveness('战斗', '邪灵'), .5)
        self.assertEqual(effectiveness('圣灵', '邪灵'), 1)
        self.assertEqual(effectiveness('轮回', '虚空'), .5)

    def test_blood_evil_heaven_gate_and_cycle(self):
        b, g, r = duel(unit(4766), unit(4950))
        self.assertEqual(g.marks['武道'], '血')
        c = b.execute(r, 38566, True)
        self.assertTrue(c.invalid)
        self.assertEqual((g.hp, g.marks['武道']), (3000, '邪'))
        self.assertGreater(g.memory['抵挡'], 0)
        self.assertNotIn('讨', g.marks)
        r.stay = 2
        self.assertFalse(b.execute(r, 38566, True).invalid)
        r.stay = 3
        self.assertTrue(b.execute(r, 38566, True).invalid)
        self.assertEqual(g.marks['武道'], '天')
        g.pp[37911] = 0
        r.give('必暴', 1)
        self.assertFalse(b.execute(r, 38566, True).invalid)
        self.assertEqual(g.marks['武道'], '天')
        r.effects.clear()
        self.assertTrue(b.execute(r, 38566, True).invalid)
        self.assertEqual(g.pp[37911], 5)
        self.assertEqual(g.marks['武道'], '血')

    def test_gaia_preempt_timed_clear_and_recovery(self):
        b, g, v = duel(unit(4766), unit(3432, soul=748))
        v.give('弹控', 4)
        c = b.execute(g, 37909, True)
        self.assertFalse(c.missed)
        self.assertTrue(all(v.pp[mid] == 0 for mid, m in v.skills.items() if m.attack))
        self.assertEqual(v.pp[25652], 5)
        self.assertEqual(g.marks['武道'], '邪')
        self.assertEqual(v.hp, 2000-c.damage)
        g.hp = 900
        b.end_phase()
        self.assertEqual(g.hp, 1400)

    def test_gaia_reversal_uses_capped_blocked_amount_once(self):
        b, g, v = duel(unit(4766, 600), unit(3432, 5000, soul=748))
        g.memory['抵挡'] = 1200
        v.give('免攻', 3)
        c = b.execute(g, 37910, True)
        self.assertFalse(c.invalid)
        self.assertEqual((v.hp, g.memory['抵挡']), (5000-c.damage-900-5000//6, 0))
        self.assertTrue(g.marks['逆转'])
        g.hp = 210
        b.execute(g, 29046, True)
        self.assertFalse(g.marks['逆转'])
        self.assertEqual(g.hp, 600)

    def test_gaia_attack_immunity_does_not_consume_path(self):
        b, g, v = duel(unit(4766), unit(3291))
        b.execute(g, 29045, True)
        self.assertEqual(v.hp, 2750)
        self.assertFalse(b.change(g, -2))
        self.assertTrue(g.value('弹控'))
        self.assertTrue(b.execute(v, 30380, False).invalid)
        self.assertEqual(g.marks['武道'], '血')

    def test_fifth_priority_steal_and_shield_bypass(self):
        b, g, v = duel(unit(4766), unit(3432, soul=748))
        b.change(v, 2, ('def',))
        v.shield = 300
        self.assertEqual(b.priority(0, 37911), 4)
        b.execute(g, 37911, True)
        self.assertEqual(v.shield, 300)
        self.assertTrue(v.value('禁疗'))
        self.assertEqual(g.stages['def'], 2)

    def test_incaros_shield_spending_and_expiration(self):
        b, u, v = duel(unit(3586), unit(3432, soul=748))
        self.assertFalse(b.inflict(v, u, '麻痹'))
        b.execute(u, 26057, True)
        self.assertEqual(u.shield, 400)
        c = b.execute(u, 38119, True)
        self.assertEqual(u.shield, 0)
        self.assertIn('流血', v.status)
        self.assertLess(v.hp, 2200)
        self.assertEqual(v.down, 0)
        b.verdict(c)
        self.assertEqual(v.down, 6)
        self.assertEqual(v.effects['降先制'].value, 2)

    def test_incaros_no_shield_floor_includes_spent_hp(self):
        b, u, v = duel(unit(3586), unit(3432, 18000, soul=748))
        u.hp = 100
        c = b.execute(u, 38119, True)
        self.assertEqual(c.damage, 2999*12//10)
        self.assertEqual((u.hp, v.hp), (3000, 18000-99-c.damage))
        u.hp = 3000
        b.change(v, -1, ('atk',))
        c = b.execute(u, 38119, True)
        self.assertGreaterEqual(c.damage, 540)
        self.assertEqual(u.hp, 2100)

    def test_incaros_one_blessing_and_same_round_lethal_guard(self):
        b, u, v = duel(unit(3586), unit(3432))
        b.change(v, 3)
        v.give('先制', 1, 3)
        b.damage(v, u, 9000, '真实')
        self.assertEqual((u.hp, v.hp, v.up), (1500, 1500, 0))
        self.assertFalse(v.value('先制'))
        b.damage(v, u, 9000, '真实')
        self.assertEqual((u.hp, v.hp), (1500, 1500))
        b.turn += 1
        b.start()
        b.damage(v, u, 9000, '真实')
        self.assertEqual(u.hp, 0)

    def test_incaros_threshold_excludes_exactly_280(self):
        b, u, v = duel(unit(3586), unit(3432))
        b.on_attacked(v, u, 280)
        self.assertEqual((u.up, v.down), (0, 0))
        b.on_attacked(v, u, 279)
        self.assertEqual((u.up, sum(p == 0 for p in v.pp.values())), (3, 1))
        b.on_attacked(v, u, 281)
        self.assertEqual(v.down, 3)
        self.assertEqual(u.effects['减伤'].value, .5)


class IceKing(unittest.TestCase):
    def test_mirror_uses_actual_savings_and_integer_percentage(self):
        b, u, v = duel(unit(3432, 2000), unit(3432, soul=748))
        self.assertEqual(u.soul, 2150)
        self.assertEqual(b.damage(v, u, 210, '攻击'), 189)
        self.assertEqual(b.damage(v, u, 1000, '攻击'), 500)
        self.assertEqual((u.memory['弥沦之镜'], u.memory['镜计量']), (1, 21))
        b.damage(v, u, 100, '固定')
        self.assertEqual(u.memory['镜计量'], 21)
        b.damage(u, v, 400, '攻击')
        self.assertEqual((u.hp, u.memory['镜计量']), (1291, 101))

    def test_mirror_effective_stat_does_not_create_real_boost(self):
        b, u, v = duel(unit(3432), unit(4950))
        u.memory['弥沦之镜'] = 2
        b.change(v, 1, ('spe',))
        b.change(v, 4, ('atk',))
        self.assertEqual(u.stat('spe'), u.base['spe']*2)
        self.assertEqual(u.stat('atk'), u.base['atk']*3)
        self.assertEqual(u.stat('def'), u.base['def'])
        self.assertEqual(u.up, 0)
        b.clear_stages(v)
        self.assertEqual(u.stat('spe'), u.base['spe'])

    def test_old_soul_strict_threshold_and_low_bonus(self):
        b, u, v = duel(unit(3432, 2000, soul=748), unit(4950))
        self.assertEqual(b.damage(v, u, 1000, '攻击'), 1000)
        self.assertEqual(b.damage(v, u, 502, '攻击'), 251)
        b.turn += 1
        b.start()
        self.assertEqual(b.priority(0, 31090), 1)
        self.assertEqual(u.temp['增伤'], 1)
        b.damage(u, v, 200, '攻击')
        self.assertEqual(u.hp, 849)
        u.hp = 1500
        b.end_phase()
        self.assertEqual(u.effects['弹控'].stop, 5)

    def test_attached_transfer_restores_pp_and_hits_current_balance(self):
        b, u, v = duel(unit(3432), unit(4950))
        u.memory['弥沦之镜'] = 1
        u.hp = 700
        u.pp[38552] = 1
        b.inflict(v, v, '雷解', 3)
        b.inflict(v, v, '麻痹', 2)
        b.end_phase()
        self.assertNotIn('雷解', v.status)
        self.assertIn('麻痹', v.status)
        self.assertIn('雷解', u.status)
        self.assertEqual((u.hp, u.pp[38552]), (1600, 2))

    def test_high_start_copies_attempt_and_moon_covers_switch(self):
        b = Battle([3432], [3788, 4766], seed=9)
        b.start()
        u, v = b.front(0), b.front(1)
        u.give('免异常', 1)
        self.assertFalse(b.inflict(v, u, '疲惫', chance=0))
        b.inflict(u, u, '冻伤', 2)
        b.inflict(v, v, '中毒', 2)
        b.end_phase()
        self.assertIn('疲惫', v.status)
        self.assertFalse(u.status)
        self.assertEqual(b.party[1]['没夜之月'], 3)
        b.switch(1, 1)
        b.turn += 1
        b.start()
        self.assertIn('魇昧', b.front(1).status)
        self.assertFalse(b.inflict(b.front(1), u, '麻痹'))
        self.assertTrue(b.inflict(b.front(1), u, '瘫痪'))

    def test_first_four_fifths_drain_and_reverse(self):
        b, u, v = duel(unit(3432, soul=748), unit(4946, 10000))
        b.change(v, 2, ('spe',))
        for rate in (20, 30, 40, 40):
            v.hp = v.maxhp
            c = b.execute(u, 31091, True)
            self.assertEqual(v.hp, 10000-c.damage-rate*100)
            self.assertGreaterEqual(c.factor, 1)
        self.assertEqual((u.stages['spe'], v.stages['spe']), (2, -2))

    def test_ice_chant_passes_negatives_and_moon_drain(self):
        b, u, v = duel(unit(3432, soul=748), unit(4946))
        b.change(u, -2, ('spe',))
        self.assertEqual(b.priority(0, 31090), 3)
        b.execute(u, 31090, True)
        self.assertEqual((u.stages['spe'], v.stages['spe']), (2, -2))
        b.inflict(v, v, '麻痹', 2)
        v.hp, u.hp = v.maxhp, 1000
        b.execute(u, 25653, False)
        self.assertEqual((u.stages['atk'], u.hp, v.hp), (2, 3000, 1000))

    def test_advance_has_separate_stats_and_four_new_moves(self):
        b, u, v = duel(3432, {'uid': 3432, 'soul': 748})
        self.assertEqual((u.maxhp, v.maxhp), (501, 455))
        self.assertEqual(tuple(u.pp), (38551, 25652, 29465, 38552, 38553))
        self.assertIn(31091, v.pp)

    def test_fog_moon_adds_mirror_duration_or_reduces_both_statuses(self):
        b, u, v = duel(unit(3432), unit(4946))
        u.memory['弥沦之镜'] = 2
        b.execute(u, 38551, True)
        self.assertEqual(b.party[1]['没夜之月'], 4)
        self.assertTrue(u.value('闪避攻击'))
        b.inflict(u, u, '烧伤', 2)
        b.inflict(u, v, '寄生', 2)
        b.execute(u, 38551, True)
        self.assertEqual((u.status['烧伤'], v.status['寄生']), (2, 2))
        self.assertTrue({'冰封', '害怕'} <= v.status.keys())

    def test_new_fifth_siphon_and_freeze_gate(self):
        b, u, v = duel(unit(3432), unit(4946))
        u.memory['弥沦之镜'] = 3
        c = b.execute(u, 38553, True)
        b.verdict(c)
        self.assertEqual(v.hp, 1800-c.damage)
        self.assertIn('魇昧', v.status)
        b.change(v, 1)
        b.execute(u, 38552, True)
        self.assertEqual(v.status['冰封'], 4)
        self.assertTrue(u.charges['已破先制'])
        self.assertTrue(b.party[1]['融冬'])

    def test_advanced_moon_steals_field(self):
        b, u, v = duel(unit(3432), unit(4946))
        b.party[1]['没夜之月'] = 3
        b.execute(u, 29465, True)
        self.assertEqual(b.party[0]['没夜之月'], 3)
        self.assertNotIn('没夜之月', b.party[1])
        self.assertEqual(u.effects['最低伤害'].value, 400)


class Guardian(unittest.TestCase):
    def test_first_slot_lock_expel_is_random_without_extra_turn(self):
        b = Battle([3788], [3432, 4946], seed=1)
        self.assertEqual(b.front(1).uid, 4946)
        self.assertNotIn('switch:0', b.actions(1))
        self.assertEqual((b.front(1).stay, b.front(1).field_turns), (0, 0))
        b.start()
        self.assertEqual((b.front(1).stay, b.front(1).field_turns), (1, 1))
        b = Battle([3788], [3432, 4946], seed=2)
        self.assertEqual(b.front(1).uid, 3432)
        self.assertNotIn('switch:1', b.actions(1))
        b = Battle([3432, 3788], [4946, 4766], seed=1)
        b.switch(0, 1)
        self.assertIn('switch:1', b.actions(1))

    def test_xin_shares_all_but_true_damage_and_new_battle_once(self):
        b = Battle([unit(3788), 4950], [unit(4946)])
        u, v = b.front(0), b.front(1)
        self.assertEqual(u.memory['辛'], 3000)
        for kind in ['攻击', '固定', '百分比']:
            self.assertEqual(b.damage(v, u, 500, kind), 200)
        self.assertEqual(b.damage(v, u, 200, '真实'), 200)
        self.assertEqual((u.hp, u.memory['辛']), (2200, 2100))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(u.memory['辛'], 2100)
        b.turn += 1
        b.start()
        self.assertAlmostEqual(u.temp['增伤'], .1)

    def test_legacy_xin_death_fusion_starts_next_round_and_expels_once(self):
        b = Battle([unit(3788)], [unit(4946), unit(4766)], seed=2, rules_version=5)
        u, v = b.front(0), b.front(1)
        u.memory['辛'] = 60
        b.damage(v, u, 100, '攻击')
        self.assertEqual(u.memory['辛'], 0)
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)
        b.turn += 1
        b.start()
        self.assertEqual(b.front(1).uid, 4766)
        self.assertEqual(b.damage(b.front(1), u, 100, '固定'), 0)
        self.assertFalse(b.change(u, -1))
        self.assertEqual(b.priority(0, 32907), 4)
        b.turn += 1
        b.start()
        self.assertEqual(b.front(1).uid, 4766)

    def test_xin_alive_snapshots_ailment_and_down(self):
        b, u, v = duel(unit(3788), unit(3432, soul=748))
        b.inflict(u, u, '烧伤', 3)
        b.change(u, -1, ('acc',))
        b.turn += 1
        b.start()
        self.assertEqual(sum(n == 0 for n in v.pp.values()), 1)
        b.clear_stages(u, False)
        b.end_phase()
        self.assertEqual(v.hp, 2250)

    def test_team_three_round_mark_after_fall(self):
        b = Battle([unit(3788), unit(3432, soul=748)], [unit(4946)], seed=9)
        u, v = b.front(0), b.front(1)
        b.damage(v, u, 4000, '真实')
        b.resolve_ko()
        self.assertEqual(u.memory['辛'], 0)
        finish_replacement(b)
        w = b.front(0)
        for turn in (2, 3, 4):
            b.turn = turn
            b.start()
            self.assertEqual(w.stay, turn-1)
            self.assertTrue(b.immune(w, '固定'))
            self.assertTrue(b.immune(w, '百分比'))
            self.assertTrue(b.immune(w, '异常'))
            self.assertTrue(b.immune(w, '弱化'))
            self.assertTrue(b.execute(w, 31090, True).crit)
        b.turn = 5
        b.start()
        self.assertFalse(b.immune(w, '固定'))

    def test_shackle_before_damage_and_pp_on_attribute(self):
        b, u, v = duel(unit(3788), unit(3432, soul=748))
        u.hp = 1000
        b.execute(u, 26542, True)
        v.give('免攻击', 1)
        c = b.execute(v, 31090, False)
        self.assertEqual((v.hp, u.hp), (2000, 2000-c.damage))
        self.assertEqual(v.effects['属性命中失效'].start, 2)
        self.assertNotIn('封属', v.effects)
        before = sum(v.pp.values())
        b.execute(v, 25652, False)
        self.assertEqual(before-sum(v.pp.values()), 11)
        self.assertFalse(b.inflict(v, u, '中毒'))

    def test_fifth_threshold_and_heal(self):
        b, u, v = duel(unit(3788), unit(3432, soul=748))
        u.hp = 1000
        c = b.execute(u, 32912, True)
        self.assertEqual(u.hp, 1000+c.damage//2)
        b.verdict(c)
        self.assertEqual(u.effects['先制'].value, 2)
        b.change(u, -1)
        c = b.execute(u, 32911, True)
        self.assertLess(c.damage, 300)
        self.assertIn('疲惫', v.status)
        self.assertEqual((u.up, v.value('封属')), (6, 1))


class Thunder(unittest.TestCase):
    def test_unboosted_target_has_reduction_limited_to_thirty_percent(self):
        b, u, v = duel(unit(4946), unit(3432, 2000))
        b.start()
        self.assertEqual(b.damage(u, v, 1000, '攻击'), 700)
        self.assertEqual(v.memory['镜计量'], 300)

    def test_bench_chance_is_strict_is_capped_and_runs_once(self):
        b = Battle([3432, 4946], [4766])
        u, v = b.front(0), b.front(1)
        ray = b.teams[0][1]
        ray.hp = ray.maxhp//2
        b.inflict(v, u, '中毒', chance=ray.hp/ray.maxhp)
        self.assertNotIn('辰律', b.party[0])
        for _ in range(6):
            b.inflict(v, u, '麻痹', chance=0)
        self.assertEqual(b.party[0]['辰律'], 4)
        b.change(v, 1)
        v.give('先制', 3)
        b.team_phase()
        self.assertEqual((v.up, v.value('先制')), (0, 0))
        self.assertIn('麻痹', v.status)
        b.cleanse(v)
        b.team_phase()
        self.assertNotIn('麻痹', v.status)
        b.switch(0, 1)
        b.turn += 1
        b.start()
        self.assertEqual(ray.memory['雷辰'], 4)
        self.assertEqual(b.party[0].get('辰律', 0), 0)
        b.end_phase()
        self.assertEqual(ray.effects['觉醒'].start, 3)

    def test_changing_to_one_unnamed_move_disables_named_passive(self):
        b, u, v = duel(unit(4946, moves=[10006, 29455, 29456, 38537]), unit(3432, soul=748))
        b.start()
        b.execute(u, 10006, True)
        self.assertNotIn('麻痹', v.status)
        self.assertEqual(b.priority(0, 10006), 1)

    def test_named_attack_and_blocked_failure_heal(self):
        b, u, v = duel(unit(4946), unit(4766))
        b.start()
        self.assertEqual(b.priority(0, 38536), 4)
        u.hp = 100
        v.give('先制', 3)
        c = b.execute(u, 38536, True)
        self.assertTrue(c.invalid)
        self.assertEqual(u.hp, u.maxhp)
        self.assertFalse(v.value('先制'))
        self.assertIn('麻痹', v.status)

    def test_cap_splash_snapshot_fixed_per_boost(self):
        b, u, v = duel(unit(4946), unit(3432, soul=748))
        b.change(v, 2, ('atk','spe'))
        b.turn += 1
        b.start()
        self.assertEqual(b.priority(0, 38536), 3)
        c = b.execute(u, 38536, True)
        self.assertEqual(v.hp, v.maxhp-c.damage-140)
        self.assertTrue(u.value('免攻击'))
        self.assertTrue('麻痹' in v.status)

    def test_reflect_cap_once_and_protected_boost_and_pink(self):
        b, u, v = duel(unit(4946), unit(3432, soul=748))
        b.execute(u, 29455, True)
        b.change(u, 2)
        self.assertFalse(b.steal(v, u))
        self.assertEqual(b.damage(v, u, 800, '攻击'), 300)
        self.assertEqual(v.hp, 2650)
        self.assertEqual(b.damage(v, u, 800, '攻击'), 800)
        self.assertEqual(b.damage(v, u, 350, '固定'), 70)
        self.assertEqual(b.damage(v, u, 350, '百分比'), 70)

    def test_low_once_awakening_lasts_three_full_turns(self):
        b, u, v = duel(unit(4946), unit(3432, 9000, soul=748))
        v.shield = 600
        v.give('转化', 5)
        u.hp = 1000
        b.end_phase()
        self.assertEqual(u.hp, 1000)
        u.hp = 999
        b.change(u, -1)
        b.inflict(u, u, '疲惫', 3)
        b.end_phase()
        self.assertEqual((u.hp, u.down, u.status, v.shield, v.value('转化')), (3000, 0, {}, 0, 0))
        for turn in [2, 3, 4]:
            b.turn = turn
            b.start()
            self.assertTrue(b.immune(u, '弱化'))
            self.assertFalse(b.inflict(v, u, '麻痹'))
            u.pp[38538] = 0
            self.assertIn(38538, b.actions(0))
            self.assertEqual(b.priority(0, 38538), 2)
        u.hp = 2000
        c = b.execute(u, 38538, True)
        self.assertEqual((c.crit, c.power, u.hp), (True, 320, 3000))
        b.turn = 5
        b.start()
        self.assertEqual(u.memory['雷辰'], 0)
        u.hp = 200
        b.end_phase()
        self.assertEqual(u.hp, 200)

    def test_lit_kill_is_bound_to_target_and_spends_one_light(self):
        b = Battle([unit(4946)], [unit(3432, 5000, soul=748), unit(4766)])
        u, v = b.front(0), b.front(1)
        u.memory['雷辰'] = 2
        c = b.execute(u, 38537, True)
        self.assertEqual(c.damage, 0)
        b.verdict(c)
        self.assertEqual(u.memory['雷辰'], 1)
        b.switch(1, 1)
        b.execute(u, 38536, True)
        self.assertTrue(b.front(1).hp)
        b.switch(1, 0)
        b.execute(u, 38536, True)
        self.assertFalse(v.hp)

    def test_fifth_disconnects_support_restores_pp_when_not_kill(self):
        b = Battle([unit(4946)], [unit(3432, 12000, soul=748), 4766])
        u, v = b.front(0), b.front(1)
        u.pp[38537] = 0
        c = b.execute(u, 38538, True)
        b.verdict(c)
        self.assertEqual(u.pp[38537], 1)
        self.assertFalse(b.bench_target(b.teams[1][1], v))
        self.assertEqual(u.effects['增伤'].start, 2)


class Star(unittest.TestCase):
    def test_extra_attack_uses_no_pp_and_no_second_skill_hit(self):
        b, u, v = duel(unit(3291), unit(3432, soul=748))
        u.charges['怒概率'] = 1
        v.give('增伤', 2)
        b.change(v, 2, ('spe',))
        c = b.execute(u, 30376, True)
        self.assertEqual(u.pp[30376], 19)
        self.assertEqual(u.uses[30376], 1)
        self.assertEqual(u.memory['星皇之怒'], 1)
        self.assertEqual(sum(n == 0 for n in v.pp.values()), 2)
        self.assertEqual(u.effects['星怒加成'].value, .2)
        self.assertLess(v.hp, 2000-c.damage)

    def test_disabled_attack_may_rage_without_triggering_blessing(self):
        b, u, v = duel(unit(3291), unit(3586))
        u.give('封攻', 2)
        u.charges['怒概率'] = 1
        v.hp = 1
        c = b.execute(u, 30380, True)
        self.assertTrue(c.invalid)
        self.assertEqual((c.damage, v.hp, v.memory['已祝福']), (0, 0, 0))
        self.assertTrue(v.temp['不触发遗愿'])
        self.assertEqual(u.pp[30380], 4)

    def test_extra_attack_does_not_activate_gaia_second_gate(self):
        b, u, v = duel(unit(3291), unit(4766))
        u.charges['怒概率'] = 1
        u.stay = 5
        c = b.execute(u, 30380, True)
        self.assertTrue(c.invalid)
        self.assertLess(v.hp, v.maxhp)
        self.assertEqual(v.marks['武道'], '邪')

    def test_enhancement_pending_charges_and_fifth_crit(self):
        b, u, v = duel(unit(3291), unit(3432, 10000, soul=748))
        b.execute(u, 25295, True)
        self.assertEqual((u.up, u.charges['怒概率']), (6, 2))
        u.give('必暴', 1)
        b.execute(u, 30381, True)
        self.assertEqual((u.charges['怒概率'], u.charges['怒威力']), (1, 2))
        self.assertEqual(b.priority(0, 30381), 2)
        b.execute(u, 30380, True)
        self.assertEqual((u.charges['怒概率'], u.charges['怒威力']), (0, 1))

    def test_gate_pp_and_counterstrike_and_counted_immunity(self):
        b, u, v = duel(unit(3291), unit(3432, soul=748))
        b.party[0]['星皇之佑'] = 0
        b.execute(u, 25294, True)
        self.assertFalse(b.inflict(v, u, '中毒'))
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertTrue(b.inflict(v, u, '流血'))
        before = sum(v.pp.values())
        b.execute(v, 25653, False)
        self.assertGreaterEqual(before-sum(v.pp.values()), 6)
        v.hp = v.maxhp
        b.execute(v, 31090, False)
        self.assertEqual(v.hp, 2000)

    def test_aid_action_timing_and_first_slot_only(self):
        b = Battle([unit(3432, 2400, soul=748), unit(3291)], [unit(4766)])
        v = b.front(0)
        v.hp = 600
        b.action_end(v)
        self.assertEqual(v.hp, 900)
        b.end_phase()
        self.assertEqual(v.hp, 900)
        self.assertFalse(b.inflict(b.front(1), v, '麻痹'))
        b.switch(0, 1)
        self.assertTrue(b.inflict(b.front(1), b.front(0), '麻痹'))
