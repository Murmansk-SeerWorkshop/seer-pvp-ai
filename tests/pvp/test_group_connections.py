"""Rule-five group interfaces through public battle operations and the ledger."""
import unittest

from pvp import Battle
from pvp.state import Cast


def pair(uid, foe=3389, *, allies=(), enemies=(), version=5):
    b = Battle([dict(uid=uid, panel={'hp': 2000}), *allies],
               [dict(uid=foe, panel={'hp': 2000}), *enemies],
               experimental=True, rules_version=version, seed=17, audit=True)
    return b, b.front(0), b.front(1)


class TrialRebirthAndCharm(unittest.TestCase):
    def test_1017_first_death_roll_covers_direct_and_true_loss(self):
        for kind in ('真实', '归零'):
            for seed in (1, 2):
                b, u, v = pair(3739, 2724)
                b.rng.seed(seed)
                if kind == '归零':
                    b.ko(v, u)
                else:
                    b.damage(v, u, u.maxhp + 400, kind)
                self.assertEqual(u.memory['玛洛迪斯重生判定'], 1)
                self.assertEqual(u.hp, u.maxhp if seed == 1 else 0)
                self.assertEqual(bool(v.value('封属')), seed == 2)
                rng = b.rng.getstate()
                b.ko(v, u)
                self.assertEqual(u.hp, 0)
                self.assertEqual(b.rng.getstate(), rng)
                self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))

    def test_1999_verdict_redirects_the_next_actual_use_of_a_bleeding_target(self):
        for version in (4, 5):
            b, u, v = pair(4808, 4422, version=version)
            v.status['流血'] = b.turn + 2
            c = b.execute(u, 38053, True)
            b.verdict(c)
            self.assertGreater(v.hp, 0)
            self.assertEqual(v.memory['入魅'], int(version == 5))
            before = dict(v.pp)
            follow = b.execute(v, 28090, False)
            self.assertEqual((follow.id, follow.pp_slot), (13749 if version == 5 else 28090, 28090))
            self.assertEqual(v.pp, {**before, 28090: before[28090]-1})
            self.assertFalse(v.memory['入魅'])
            self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))


class OpeningAndParty(unittest.TestCase):
    def test_bench_panel_changes_once_before_either_entry(self):
        for version in (4, 5):
            b, u, v = pair(3389, allies=(dict(uid=3022, panel={'hp': 1200}), 13311), version=version)
            p = b.teams[0][1]
            full = 1440 if version == 5 else 1200
            self.assertEqual((p.maxhp, p.hp), (full, full))
            self.assertEqual(b.party[0].get('神魂之器'), 15 if version == 5 else None)
            b.switch(0, 1)
            b.switch(0, 0)
            b.switch(0, 1)
            self.assertEqual(p.maxhp, full)
            self.assertEqual(sum(e.get('hook') == 'initialize' and e.get('side') == 0
                                 for e in b.timeline), 2 if version == 5 else 0)

    def test_exile_restricts_only_voluntary_switches(self):
        b, u, v = pair(3986, enemies=(3432, 4421, 3577))
        excluded = [i for i in b.choices(1) if f'switch:{i}' not in b.actions(1)]
        self.assertIn(len(excluded), (1, 2))
        b.ko(u, v)
        b.resolve_ko()
        self.assertEqual(b.pending, (1,))
        self.assertTrue(all(f'switch:{i}' in b.actions(1) for i in excluded))
        b.step('wait', f'switch:{excluded[0]}')
        self.assertEqual(b.front(1).slot, excluded[0])

    def test_oracle_protection_is_strictly_below_half_and_only_hp(self):
        b, _, v = pair(3389, allies=(3986, dict(uid=3432, panel={'hp': 1000})))
        p = b.teams[0][-1]
        p.hp = 500
        self.assertEqual(b.damage(v, p, 1, '固定'), 1)
        self.assertEqual(b.damage(v, p, 100, '固定'), 0)
        b.set_hp(p, 1, '直接扣除', src=v)
        b.ko(v, p)
        self.assertEqual(p.hp, 499)
        self.assertLess(b.pp(p, -1), 0)

    def test_support_target_blocked_by_living_bench_only_until_it_vanishes(self):
        b, u, v = pair(3389, allies=(3432,), enemies=(4000,))
        p = b.teams[0][1]
        self.assertFalse(b.bench_target(p, v))
        b.teams[1][1].memory['消逝'] = 1
        self.assertTrue(b.bench_target(p, v))

    def test_forced_return_does_not_reuse_an_earlier_voluntary_entry(self):
        b, u, v = pair(3389, allies=(3432,))
        b.switch(0, 1)
        first = b.front(0)
        self.assertEqual(first.temp['已切换'], 1)
        b.switch(0, 0, entering=True)
        b.switch(0, 1, entering=True)
        self.assertIs(first, b.front(0))
        self.assertFalse(first.temp['已切换'])

    def test_future_link_transfers_pp_by_slot_only_on_voluntary_switch(self):
        for forced in (False, True):
            b, u, _ = pair(4600, allies=(dict(uid=3432, panel={'hp': 1500}),))
            p = b.teams[0][1]
            p.memory['未来链接'] = 3
            u.hp = 800
            u.pp.update(dict.fromkeys(u.pp, 1))
            before = p.maxhp, p.hp, list(p.pp.values())
            b.switch(0, 1, entering=forced)
            self.assertEqual((p.maxhp, p.hp, list(p.pp.values())),
                             before if forced else (2000, 800, [1]*5))


class CastAndSurvival(unittest.TestCase):
    def test_zero_pp_selection_is_distinct_from_a_free_use(self):
        for uid, mid in ((4421, 28088), (4586, 28534)):
            b, u, _ = pair(uid)
            u.memory['龙胆'] = 7
            u.pp[mid] = 0
            snapshot, rng = b.snapshot(), b.rng.getstate()
            self.assertEqual(mid in b.actions(0), uid == 4586)
            self.assertEqual((b.snapshot(), b.rng.getstate()), (snapshot, rng))
            self.assertEqual(b.execute(u, mid, True) is None, uid == 4421)
            if uid == 4421:
                u.pp[mid] = 2
                self.assertIsNotNone(b.execute(u, mid, True))
                self.assertEqual(u.pp[mid], 2)

    def test_marked_priority_cap_applies_only_to_skill_vs_skill(self):
        b, u, v = pair(4502)
        v.give('先制', 1, 15)
        mid, other = next(iter(u.skills)), next(iter(v.skills))
        raw = b.priority(1, other)
        self.assertGreater(raw, u.value('迹限先'))
        self.assertEqual(b._priorities((mid, other))[1], u.value('迹限先'))
        self.assertEqual(b._priorities(('wait', other)), (0, 0))
        self.assertEqual(b.priority(1, other), raw)

    def test_pre_use_damage_can_end_a_cast_before_invalidation(self):
        b, u, v = pair(4697)
        u.give('华光附伤', 1, 350)
        v.hp = 300
        mid = next(mid for mid, m in u.skills.items() if not m.attack)
        old = u.pp[mid]
        cast = b.execute(u, mid, True)
        self.assertEqual((v.hp, u.pp[mid], cast.invalid), (0, old - 1, True))

    def test_pending_loss_not_projected_damage_and_save_lasts_one_turn(self):
        b, u, v = pair(4586)
        b.set_hp(u, 100, '消耗')
        u.shield = 200
        self.assertEqual(b.damage(v, u, 250, '攻击'), 50)
        self.assertEqual(u.memory['空元之渎'], 0)
        self.assertEqual(b.damage(v, u, 200, '固定'), 49)
        self.assertEqual((u.hp, u.memory['空元之渎']), (1, 1))
        self.assertEqual(b.damage(v, u, 5, '百分比'), 0)
        self.assertEqual(b.damage(v, u, 5, '真实'), 1)
        self.assertFalse(any(x['residual'] for x in b.ledger.report(b)['net']))

    def test_deity_form_costs_once_per_actual_immunity(self):
        b, u, v = pair(13311)
        b.set_hp(u, 300, '消耗')
        u.shield = 400
        self.assertEqual(b.damage(v, u, 400, '攻击'), 0)
        self.assertEqual(b.party[0]['神魂之器'], 15)
        self.assertEqual(b.damage(v, u, 400, '攻击'), 0)
        self.assertEqual((u.hp, u.element, b.party[0]['神魂之器']), (300, '神灵', 7))
        self.assertEqual(b.damage(v, u, 160, '百分比'), 0)
        self.assertEqual(u.hp, 260)
        self.assertEqual(b.damage(v, u, 160, '固定'), 160)
        self.assertFalse(any(x['residual'] for x in b.ledger.report(b)['net']))

    def test_team_status_immunity_starts_after_first_success(self):
        b, u, v = pair(3389, allies=(4186,))
        self.assertTrue(b.inflict(v, u, '疲惫'))
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertIn('疲惫', u.status)
        self.assertNotIn('麻痹', u.status)

    def test_replacement_reflection_retains_duration_and_cannot_bounce(self):
        b, u, v = pair(3941)
        self.assertFalse(b.inflict(v, u, '中毒', turns=3, later=True))
        self.assertEqual(v.status, {'害怕': 5})
        self.assertFalse(u.status)
        v.give('弹控', 1)
        self.assertFalse(b.inflict(v, u, '麻痹', turns=5))
        self.assertEqual(v.status, {'害怕': 5})
        self.assertFalse(u.status)

    def test_410_counter_counts_attack_and_typed_skill_only(self):
        b, u, v = pair(4712, 3056)
        b.set_hp(v, 100, '消耗')
        self.assertEqual(b.damage(u, v, 30, '攻击'), 30)
        self.assertEqual(b.damage(u, v, 20, '固定'), 20)
        self.assertEqual(b.element_damage(u, v, 50, '普通'), 50)
        self.assertEqual((u.hp, v.hp), (1920, 0))
        self.assertEqual((v.temp['技能承伤'], v.temp['属性承伤']), (30, 50))
        self.assertFalse(any(x['residual'] for x in b.ledger.report(b)['net']))

    def test_true_damage_gains_a_layer_without_reducing_the_packet(self):
        b, u, v = pair(3886)
        old = u.memory['寂杀之魄']
        self.assertEqual(b.damage(v, u, 321, '真实'), 321)
        self.assertEqual(u.memory['寂杀之魄'], old + 1)
        bonus = Cast(v, u, v.skills[30852], True, bonus=True)
        self.assertEqual(b.damage(v, u, 321, '真实', cast=bonus), 321)
        self.assertEqual(u.memory['寂杀之魄'], old + 1)

    def test_burn_blocks_healing_of_current_opponent_only(self):
        b, u, v = pair(4622, enemies=(3432,))
        p = b.teams[1][1]
        for who in (v, p):
            who.hp -= 100
            who.status['烧伤'] = 3
        self.assertEqual(b.heal(v, 50, skill=False), 0)
        self.assertEqual(b.heal(p, 50, skill=False), 50)
        b.cleanse(v)
        self.assertEqual(b.heal(v, 50), 50)


class CrossGroupEffects(unittest.TestCase):
    def test_star_seal_prevents_structure_but_not_actual_use_or_pp_debit(self):
        b = Battle([dict(uid=4644, panel={'hp': 5000}), 4636],
                   [dict(uid=4648, panel={'hp': 5000})], experimental=True, seed=1, audit=True)
        u, v = b.front(0), b.front(1)
        u.give('必中', 4)
        v.give('停动', 1)
        b.step(37354, 37381)  # 37354 clears the halt, so 37381 really is used.
        self.assertEqual((v.uses[37381], u.value('星海之浸')), (1, 1))
        before = u.pp[28725]
        v.give('停动', 1)
        b.step(28725, 37381)
        self.assertEqual((u.uses[28725], u.pp[28725]), (1, before-1))
        self.assertEqual((u.charges['构造I'], u.charges['构造II']), (1, 0))

    def test_attempt_before_roll_and_replacement_ward(self):
        b, u, v = pair(4995, allies=(4853,))
        # An attempted non-reflected status counts even though the roll fails.
        for _ in range(2):
            self.assertFalse(b.inflict(v, u, '中毒', chance=0))
        self.assertFalse(u.status)
        self.assertEqual((u.memory['气吞山河'], v.memory['曝']), (1, 1))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertNotIn('后继余晖', b.party[0])
        self.assertTrue(u.value('余晖弹控'))
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertIn('烧伤', v.status)
        b.turn += 1
        b.start()
        self.assertFalse(u.value('余晖弹控'))

    def test_ice_successor_is_chosen_at_replacement_and_only_once(self):
        b, u, v = pair(4942, allies=(3432, 3577))
        b.ko(v, u)
        b._defeated_at()
        self.assertIn('冰封', v.status)
        self.assertNotIn('后继冰呪', b.party[0])
        b.resolve_ko()
        self.assertEqual((b.pending, b.party[0]['后继冰呪']), ((0,), 3))
        b.step('switch:1', 'wait')
        w = b.front(0)
        self.assertNotIn('后继冰呪', b.party[0])
        self.assertEqual(w.effects['冰呪'].stop, w.turn + 3)
        self.assertFalse(b.teams[0][2].value('冰呪'))
        c = Cast(w, v, w.skills[38551], True, power=30, ignore_reduction=.1)
        b.strike(c)
        self.assertEqual((c.crit, c.ignore_reduction), (True, .2))
        b.switch(0, 2)
        self.assertFalse(b.front(0).value('冰呪'))

    def test_bench_flower_growth_is_once_per_turn(self):
        b, _, _ = pair(3389, foe=3432, allies=(4761,))
        self.assertEqual(b.party[0]['希望之花'], 0)
        b.finish_conditions(with_hooks=True)
        self.assertEqual(b.party[0]['希望之花'], 2)
        b.turn += 1
        b.start()
        b.teams[0][1].memory['消逝'] = 1
        b.finish_conditions(with_hooks=True)
        self.assertEqual(b.party[0]['希望之花'], 2)

    def test_moon_reaction_can_finish_battle_before_direct_damage(self):
        b, u, v = pair(3507)
        b.set_hp(v, 99, '消耗')
        u.give('必中', 1)
        c = b.execute(u, 31478, True)
        self.assertTrue(c.interrupted)
        self.assertEqual((c.damage, c.raw, c.invalid, c.missed, v.hp), (0, 0, False, False, 0))
        self.assertFalse(any(x['kind'] == '攻击' for x in b.ledger.report(b)['events']))
        self.assertEqual(u.uses[31478], 1)
        b.verdict(c)
        b.resolve_ko()
        self.assertTrue(b.done)
        self.assertEqual(b.winner, 0)

    def test_positive_heal_credit_and_subsequent_parasite_loss_are_separate(self):
        for version, first in ((14, (1620, 1680)), (15, (1660, 1640))):
            for audit in (False, True):
                b = Battle([dict(uid=3516, panel={'hp': 2000})], [dict(uid=3389, panel={'hp': 2000})],
                           experimental=True, audit=audit, rules_version=version)
                u, v = b.front(0), b.front(1)
                v.memory['留魂之蛊'] = 2
                for p in (u, v):
                    b.set_hp(p, 1600, '消耗')
                self.assertEqual(b.heal(v, 100), 100)
                self.assertEqual((v.hp, u.hp), first)
                self.assertEqual(b.heal(v, 100), 100)
                self.assertEqual((v.hp, u.hp), (1720, 1680))
                if audit:
                    report = b.ledger.report(b)
                    self.assertFalse(any(x['residual'] for x in report['net']))
                    drains = [(e['kind'], e['loss']) for e in report['events'] if e.get('kind') in ('真实', '汲取')]
                    self.assertEqual(drains, [('汲取', 80)] if version == 14 else [('真实', 40)] * 2)

    def test_emperor_bench_priority_and_last_enemy_action_healing(self):
        b, u, _ = pair(3389, allies=(3550,))
        self.assertEqual(b.priority(0, 25534), 1 + u.skills[25534].priority)
        b, _, v = pair(3550)
        b.set_hp(v, 100, '消耗')
        self.assertEqual(b.heal(v, 25), 25)
        b.action_start(v, 25534)
        self.assertEqual(b.heal(v, 25, skill=False), 0)
        b.action_end(v)
        self.assertEqual(b.heal(v, 25, skill=False), 25)

    def test_attribute_restriction_blocks_status_but_not_stage_drop(self):
        b, u, v = pair(4422)
        before = b.priority(0, 28090)
        u.charges['格劳恩斯·属性限制'] = 2
        self.assertEqual([b.priority(0, 28090) for _ in range(2)], [before - 2]*2)
        self.assertEqual(u.charges['格劳恩斯·属性限制'], 2)
        b.execute(u, 28090, True)
        self.assertEqual(v.stages['atk'], -1)
        self.assertNotIn('冰封', v.status)
        self.assertEqual(u.charges['格劳恩斯·属性限制'], 1)
        u.give('封属', 1)
        self.assertTrue(b.execute(u, 28090, True).invalid)
        self.assertEqual(u.charges['格劳恩斯·属性限制'], 0)
        self.assertNotIn('属性招禁异常', u.temp)
        self.assertTrue(b.inflict(u, v, '冰封'))


class StandardAttackLoss(unittest.TestCase):
    def test_811_uses_attack_hp_loss_only_without_changing_old_replays(self):
        owner = dict(uid=3586, moves=(31896, 26056, 26057, 38119, 31897))
        for version in (4, 5):
            b = Battle([owner], [dict(uid=3056, panel={'hp': 3000})], seed=2, rules_version=version)
            u, v = b.front(0), b.front(1)
            self.assertEqual(b.damage(u, v, 150, '固定'), 150)
            self.assertEqual(b.damage(u, v, 100, '攻击'), 100)
            u.give('必中', 1)
            c = b.execute(u, 31896, True)
            self.assertGreater(c.damage, 0)
            self.assertEqual(u.temp['造成伤害'], 250+c.damage)
            self.assertEqual(u.charges['抵减'], (100 if version == 5 else 250)+c.damage)


class OriginalOwnerDispatch(unittest.TestCase):
    def test_feathers_start_on_bench_and_support_either_side_after_healing_phase(self):
        for side in (0, 1):
            for version in (4, 5):
                teams = [[2724], [2724]]
                teams[side] = [dict(uid=4950, panel={'hp': 1400}), dict(uid=4732, panel={'hp': 1500})]
                b = Battle(*teams, experimental=True, rules_version=version, audit=True)
                u, p = b.teams[side]
                self.assertEqual(p.memory.get('神羽'), 7 if version == 5 else None)
                b.set_hp(u, 499, '准备')
                u.give('禁疗', 2)
                b.finish_conditions(with_hooks=True)
                self.assertEqual((u.hp, p.memory.get('神羽')), (1400, 6) if version == 5 else (499, None))
                self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))

    def test_feather_reduction_and_turn_end_read_current_living_team(self):
        b, u, v = pair(4732, 2724, allies=(4950, 3389))
        self.assertEqual(b.damage(v, u, 500, '攻击'), 450)
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.hp, u.maxhp-100)
        b.teams[0][1].memory['消逝'] = 1
        self.assertEqual(b.damage(v, u, 500, '攻击'), 475)

    def test_equipped_zero_pp_seal_blocks_attribute_but_not_charged_attack(self):
        for soul in (740, 1030):
            owner = dict(uid=3425, soul=soul, moves=(38525, 25636, 25635, 31056, 37198))
            b = Battle([owner], [2724], experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            u.pp[37198] = 0
            self.assertTrue(b.execute(v, 23977, True).invalid)
            self.assertFalse(b.execute(v, 17226, True).invalid)
            events = [s for r in b.ledger.report(b)['rules'] for s in r.get('seerapi', ())
                      if s['effect_id'] == 2125]
            self.assertEqual(len(events), 1)


class CarrierDispatch(unittest.TestCase):
    def test_initialization_and_status_history_include_a_standard_ally(self):
        b, u, _ = pair(3389, 3507, allies=(4599, 4600, dict(uid=4258, soul=2139)))
        _, keeper, issuer, executor = b.teams[0]
        self.assertEqual((keeper.memory['命起'], keeper.memory['魂落']), (2, 2))
        self.assertEqual((u.memory['未来链接'], issuer.memory['未来链接']), (3, 0))
        self.assertEqual(executor.memory['执行者'], 5)
        u.status['烧伤'] = 4
        b.switch(0, 1)
        self.assertEqual(u.marks['离场异常'], ('烧伤',))
        self.assertNotIn('烧伤', u.status)

    def test_victory_support_counts_once_before_battle_ends(self):
        for soul, expected in ((1901, 1100), (1940, 1200)):
            b, u, v = pair(3389, 3507, allies=(dict(uid=4706, soul=soul),))
            b.set_hp(u, 500, '准备')
            b.damage(u, v, 5000, '真实')
            self.assertEqual(u.hp, 500)
            b.resolve_ko()
            self.assertEqual((b.done, b.winner, u.hp), (True, 0, expected))
            self.assertEqual(b.teams[0][1].memory['命运晨星'], 1)
            self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_critical_block_cleanse_precedes_the_next_segment(self):
        b, u, v = pair(2724, 3896)
        v.status['烧伤'] = 5
        c = Cast(u, v, u.skills[17226], True, power=40, crit=True)
        b.strike(c)
        self.assertTrue(c.invalid and c.blocked)
        self.assertNotIn('烧伤', v.status)
        self.assertIn('超频', v.status)
        self.assertFalse(v.charges['伽玛抵暴'])
