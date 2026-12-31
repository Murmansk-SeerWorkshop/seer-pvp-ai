"""Assigned K clauses on the actual default trial moves of 3407, 4942 and 4947."""
import unittest

from pvp import Battle, trial_extra_k_late as late
from pvp.terms import references
from tests.pvp.test_trial_extra_k import cast


def fixture(uid, sid, *, reserves=(), foe=2724):
    return cast(uid, sid, target=foe, target_hp=2000, allies=reserves, foes=(3406,))


def hit(b, c, eid):
    args, = (tuple(a) for e, a in references()['skills'][str(c.id)] if e == eid)
    return late.hit(b, c, eid, args)


class TrialKThunder(unittest.TestCase):
    def test_2478_strict_hp_immunity_conversion_and_late_control(self):
        b, c = fixture(3407, 38407, foe=4422)
        u, v = c.user, c.target
        v.hp = u.hp
        self.assertFalse(hit(b, c, 2478))
        self.assertFalse(u.attempts)
        v.hp += 1
        v.charges['免异常'] = 1
        self.assertFalse(hit(b, c, 2478))
        b.party[v.side]['星执'] = '麻痹'
        self.assertFalse(hit(b, c, 2478))
        self.assertIn('星赐', v.status)
        b.party[v.side].pop('星执')
        v.acted = True
        self.assertTrue(hit(b, c, 2478))
        self.assertEqual(v.status['麻痹'], v.turn + 2)
        self.assertFalse(hit(b, c, 2478))

    def test_38408_priority_is_pure_and_damage_uses_each_phases_status_count(self):
        b, c = fixture(3407, 38408)
        u, v = c.user, c.target
        self.assertEqual(late.priority(b, u, c.id, 2484, ()), 0)
        self.assertFalse(late.prepare(b, c, 2486, (1, 100)))
        self.assertFalse(hit(b, c, 2483))
        v.status.update(冻伤=3, 雷解=4)
        before, rng = b.snapshot(), b.rng.getstate()
        for _ in range(2):
            self.assertEqual(late.priority(b, u, c.id, 2484, ()), 2)
            self.assertEqual(late.priority(b, u, 38407, 2484, ()), 0)
        self.assertEqual((b.snapshot(), b.rng.getstate()), (before, rng))
        c.multiplier = 1.5
        self.assertTrue(late.prepare(b, c, 2486, (1, 100)))
        self.assertEqual(c.multiplier, 4.5)
        # A status applied on hit only changes the subsequent hit terms.
        v.status['麻痹'] = 2
        v.resist['百分比'] = 50
        self.assertTrue(hit(b, c, 2483))
        self.assertEqual((v.hp, c.multiplier), (1100, 4.5))
        v.cover = 900
        self.assertFalse(hit(b, c, 2483))
        self.assertEqual((v.hp, v.cover), (1100, 0))

    def test_2480_no_status_restores_all_moves_including_the_cost_and_fifth(self):
        b, c = fixture(3407, 38408)
        u, v = c.user, c.target
        self.assertFalse(hit(b, c, 2480))
        maximum = u.pp.copy()
        u.spend_pp(c.id)
        b.pp(u, -5, (38407, 38409))
        v.status['星哲'] = 2
        self.assertFalse(hit(b, c, 2480))
        v.status.clear()
        self.assertTrue(hit(b, c, 2480))
        self.assertEqual(u.pp, {k: n - (2 if k in (38407, 38409) else 0) for k, n in maximum.items()})

    def test_2487_shares_the_two_soul_counters_only_on_a_non_ko_verdict(self):
        b, c = fixture(3407, 38409)
        u = c.user
        self.assertEqual(u.soul, 2093)
        for a, d in ((3, 1), (0, 3), (1, 0), (3, 3), (0, 0)):
            with self.subTest(left=a, right=d):
                u.charges['九劫之痕'], u.charges['百炼之炎'] = a, d
                u.charges['免异常'] = 2
                before = u.charges.copy()
                self.assertFalse(late.verdict(b, c, 2487, (), True))
                self.assertEqual(u.charges, before)
                self.assertIs(late.verdict(b, c, 2487, (), False), a != d)
                average = (a+d)//2
                self.assertEqual((u.charges['九劫之痕'], u.charges['百炼之炎'],
                                  u.charges['免异常']), (average, average, 2))


class TrialKIceAndFight(unittest.TestCase):
    def test_2532_true_siphon_only_restores_the_actual_loss_to_the_bench(self):
        b = Battle([4942, 3524], [2724], experimental=True, audit=True)
        u, p = b.teams[0]
        v = b.front(1)
        b.set_hp(p, 1, '消耗')
        b.set_hp(v, 43, '消耗')
        b.party[0]['场下受伤'] = 520
        b.execute(u, 29444, True)
        self.assertEqual((v.hp, p.hp), (1, 43))
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_2532_cumulative_lost_bench_hp_per_260_direct_loss_and_all_reserves(self):
        bench = [dict(uid=uid, panel={'hp': 1800}) for uid in (4000, 3524)]
        b, c = fixture(4942, 29444, reserves=bench)
        u, p, q = b.teams[0]
        v = c.target
        b.damage(v, u, 300, '真实')
        b.damage(v, p, 259, '固定')
        self.assertFalse(hit(b, c, 2532))
        b.damage(v, q, 260, '固定')
        v.shield, v.cover = 100, 300
        self.assertTrue(hit(b, c, 2532))
        self.assertEqual((v.hp, v.shield, v.cover), (1740, 100, 300))
        self.assertEqual((u.hp, p.hp, q.hp), (900, 1800, 1800))
        b.damage(v, q, 1, '固定')
        self.assertEqual(b.party[0]['场下受伤'], 520)
        self.assertTrue(hit(b, c, 2532))
        self.assertEqual((v.hp, q.hp), (1220, 1800))

    def test_2532_cannot_restore_more_than_taken_or_revive_a_reserve(self):
        b, c = fixture(4942, 29444, reserves=(4000, 3524))
        _, p, q = b.teams[0]
        p.hp, q.hp, c.target.hp = 1, 0, 43
        b.party[0]['场下受伤'] = 5000
        self.assertTrue(hit(b, c, 2532))
        self.assertEqual((c.target.hp, p.hp, q.hp), (0, 44, 0))
        self.assertFalse(hit(b, c, 2532))

    def test_2567_uses_the_2141_ice_marker_refresh_and_expiry(self):
        b, c = fixture(4942, 29445)
        u = c.user
        self.assertEqual(u.soul, 2141)
        self.assertFalse(u.value('冰呪'))
        self.assertTrue(hit(b, c, 2567))
        self.assertEqual((u.value('冰呪'), u.effects['冰呪'].stop), (1, 4))
        b.purge(u)
        u.turn = 3
        self.assertTrue(u.value('冰呪'))
        self.assertTrue(hit(b, c, 2567))
        self.assertEqual(u.effects['冰呪'].stop, 6)
        u.turn = 6
        self.assertFalse(u.value('冰呪'))

    def test_2568_requires_a_positive_reversal_and_spends_on_one_attribute_move(self):
        b, c = fixture(4942, 38522)
        u, v = c.user, c.target
        self.assertFalse(hit(b, c, 2568))
        u.stages['atk'] = -2
        u.give('锁弱化', 1)
        self.assertFalse(hit(b, c, 2568))
        self.assertEqual(u.stages['atk'], -2)
        b.purge(u)
        u.give('禁止强化', 1)
        self.assertFalse(hit(b, c, 2568))
        self.assertFalse(v.charges['封属'])
        b.purge(u)
        u.stages.update(atk=-2, spe=-3, spd=1)
        self.assertTrue(hit(b, c, 2568))
        self.assertEqual((u.stages['atk'], u.stages['spe'], u.stages['spd']), (2, 3, 1))
        self.assertFalse(b.execute(v, 17226, False).invalid)
        self.assertEqual(v.charges['封属'], 1)
        self.assertTrue(b.execute(v, 23977, False).invalid)
        self.assertFalse(v.charges['封属'])

    def test_2574_both_teams_block_bench_targeting_for_three_turns(self):
        b, c = fixture(4947, 38541, reserves=(4766,))
        for side in (0, 1):
            self.assertTrue(b.bench_target(b.teams[side][1], b.front(side)))
        self.assertTrue(hit(b, c, 2574))
        for b.turn in (1, 3, 4):
            for side in (0, 1):
                for team in b.teams:
                    self.assertIs(b.bench_target(team[1], b.front(side)), b.turn == 4)


def battle(uid, *, foe=4422, allies=(), foes=(), rules=5, foe_hp=9000):
    # Retain real enter/start/soul dispatch, including 2724's two turns of immunity.
    owner = dict(uid=uid, panel={'hp': 6000, 'spe': 550})
    target = dict(uid=foe, panel={'hp': foe_hp, 'spe': 150})
    b = Battle([owner, *allies], [target, *foes], seed=2, audit=True,
               experimental=True, rules_version=rules)
    return b, b.front(0), b.front(1)


def results(b, sid):
    return [(row['effect_id'], rule['triggered']) for rule in b.ledger.report(b)['rules']
            if rule['skill'] == sid for row in rule.get('seerapi', ())
            if row['effect_id'] in late.CASES or row['effect_id'] == 2485]


class TrialKLateIntegration(unittest.TestCase):
    def test_38408_uses_priority_then_extra_factor_then_shield_break_then_per_status(self):
        b, u, v = battle(3407)
        # H's 2485 needs both barriers to survive direct damage. K's 2486
        # sees only the original ailment, 2483 also sees both new ones.
        v.status['失明'] = 3
        v.shield, v.cover = 10000, 500
        self.assertEqual(b.priority(u.side, 38408), 1)
        c = b.execute(u, 38408, True)
        self.assertEqual((c.multiplier, c.damage, v.shield, v.cover), (2, 0, 0, 0))
        self.assertEqual(set(v.status), {'失明', '麻痹', '焚烬'})
        self.assertEqual((v.hp, u.pp[38408]), (900, 4))
        self.assertEqual(results(b, 38408), [(2486, True), (2485, True), (2483, True), (2480, False)])

    def test_38408_reflection_and_muting_keep_inherent_priority(self):
        for mute in (False, True):
            b, u, v = battle(3407)
            v.status['失明'] = 3
            v.give('弹粉', 1)
            u.charges['命中失效'] = int(mute)
            c = b.execute(u, 38408, True)
            self.assertEqual(u.temp['本招先制'], 1)
            self.assertEqual(c.multiplier, 1 if mute else 2)
            self.assertEqual((v.hp, u.hp), (v.maxhp-c.damage, 6000 if mute else 3300))
            self.assertEqual(results(b, 38408), [] if mute else [
                (2486, True), (2485, False), (2483, False), (2480, False)])

    def test_38408_sleep_cleared_by_attack_allows_pp_restore_instead_of_extra_damage(self):
        b, u, v = battle(3407)
        v.status['睡眠'] = 2
        c = b.execute(u, 38408, True)
        self.assertEqual((u.temp['本招先制'], c.multiplier), (1, 2))
        self.assertFalse(v.status)
        self.assertEqual((v.hp, u.pp[38408]), (v.maxhp-c.damage, u.skills[38408].pp))
        self.assertEqual(results(b, 38408), [(2486, True), (2485, False), (2483, False), (2480, True)])

    def test_2487_uses_final_verdict_after_soul_layer_gain_and_immediate_revival(self):
        for mode, expected, triggered in (
                ('正常', (2, 2), True), ('免攻击', (2, 2), True),
                ('封攻', (3, 1), None), ('命中失效', (3, 1), None),
                ('击败', (3, 0), False), ('堕世', (1, 1), True)):
            with self.subTest(mode=mode):
                hp = 1 if mode in ('击败', '堕世') else 9000
                b, u, v = battle(3407, foe=2724, foe_hp=hp, foes=(4422,))
                v.effects.pop('幻影留命', None)  # Preserve 128's independent status immunity.
                u.charges['九劫之痕'] = 3
                if mode in ('免攻击', '堕世'):
                    v.give(mode, 1, removable=False)
                if mode in ('封攻', '命中失效'):
                    u.charges[mode] = 1
                b.step(38409, 17226)
                # 2093's failed paralysis supplies one layer before the verdict.
                self.assertEqual((u.charges['九劫之痕'], u.charges['百炼之炎']), expected)
                self.assertEqual(results(b, 38409), [] if triggered is None else [(2487, triggered)])

    def test_2532_uses_team_history_and_targets_current_living_reserves_only(self):
        reserve = dict(uid=4000, panel={'hp': 2000})
        b, u, v = battle(4942, foe=2724, allies=(reserve, 3524))
        _, p, fallen = b.teams[0]
        fallen.hp = 0
        fallen.out = True
        fallen.memory['消逝'] = 1
        b.damage(v, p, 519, '固定')
        b.step(29444, 17226)
        self.assertEqual((v.hp, p.hp), (8740, 1741))
        b.switch(0, 1)
        b.damage(v, u, 1, '固定')
        b.damage(v, p, 269, '真实')  # No longer a reserve.
        b.switch(0, 0)
        b.step(29444, 17226)
        self.assertEqual((b.party[0]['场下受伤'], v.hp, p.hp), (520, 8220, 1992))
        report = b.ledger.report(b)
        self.assertEqual([(e['kind'], e['target']['uid'], e['raw']) for e in report['events']
                          if e['skill'] == 29444], [('扣除体力', 2724, 520), ('恢复', 4000, 520)])
        self.assertFalse(any(row['residual'] for row in report['net']))

    def test_2567_2568_ice_crit_reversal_and_reflected_follow_up_then_exit(self):
        b, u, v = battle(4942, foe=2724, allies=(4000,))
        b.execute(u, 29445, True)
        u.stages['spa'] = -2
        v.give('弹控', 1, removable=False)
        c = b.execute(u, 38522, True)
        self.assertEqual((c.crit, c.ignore_reduction), (True, .2))
        self.assertEqual((u.stages['spa'], v.charges['封属']), (2, 1))
        self.assertIn('冻伤', u.status)  # Reflection of 2533 leaves the prior seal intact.
        self.assertEqual(u.pp[38522], u.skills[38522].pp)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertFalse(u.value('冰呪'))
        self.assertEqual(b.execute(u, 38522, True).ignore_reduction, 0)
        self.assertEqual(results(b, 38522), [(2568, True), (2568, False)])

    def test_2574_blocks_support_across_a_double_switch_and_expires_on_turn_four(self):
        ally = dict(uid=3407, panel={'hp': 6000})
        foe = dict(uid=4422, panel={'hp': 9000})
        b, u, _ = battle(4947, foe=2724, allies=(ally, 3291), foes=(foe, 4946))
        self.assertTrue(b.star_aid(u))
        for turn, moves in enumerate(((38541, 17226), ('switch:1', 'switch:1'),
                                      (38407, 36141), (38407, 36141)), 1):
            # Skill grants no personal marker. A benched 4946 attempts its
            # team-phase paralysis every turn, even after 4947 has left.
            b.party[1]['辰律待触发'] = True
            b.step(*moves)
            self.assertEqual('麻痹' in b.front(0).status, turn == 4)
            self.assertEqual(b.star_aid(b.front(0)), turn >= 3)
            self.assertNotIn('辰律待触发', b.party[1])

    def test_no_late_effects_in_legacy_battles_or_when_the_cast_is_invalid_or_muted(self):
        for uid, sid in ((3407, 38407), (3407, 38408), (3407, 38409), (4942, 29444),
                         (4942, 29445), (4942, 38522), (4947, 38541)):
            for mode in (1, 2, 3, 4, '封技', '失效'):
                with self.subTest(skill=sid, mode=mode):
                    b, u, v = battle(uid, rules=mode if type(mode) is int else 5)
                    v.status['失明'] = 4
                    if sid == 38408:
                        self.assertEqual(b.priority(u.side, sid), int(b.rules_version == 5))
                    if mode == '封技':
                        u.charges['技能无效'] = 1
                    elif mode == '失效':
                        if u.skills[sid].attack:
                            u.charges['命中失效'] = 1
                        else:
                            u.give('属性命中失效', 1, removable=False)
                    b.step(sid, 36141)
                    self.assertEqual(u.uses[sid], 1)
                    self.assertEqual(results(b, sid), [])
