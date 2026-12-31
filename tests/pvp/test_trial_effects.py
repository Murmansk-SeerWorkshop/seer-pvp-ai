"""Boundary checks against ordered trial clauses, independent of preset selection."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects as trial
from pvp.state import Cast
from pvp.terms import references


def fixture(sid, **options):
    team = [dict(uid=4422, panel={'hp': 1200})]
    b = Battle(team, team, seed=2, audit=True)
    u, v = b.front(0), b.front(1)
    move = replace(u.skills[36141], id=sid)
    return b, Cast(u, v, move, True, power=100, **options)


class TrialHitBranches(unittest.TestCase):
    def test_2533_only_restores_pp_on_failed_status_including_fifth(self):
        for sid, status in ((29502, '疲惫'), (38522, '冻伤')):
            with self.subTest(sid=sid):
                b, c = fixture(sid)
                u, v = c.user, c.target
                u.pp[36141] = 0
                u.pp[36147] -= 1
                before = u.pp.copy()
                trial.hit(b, c)
                self.assertIn(status, v.status)
                self.assertEqual(u.pp, before)
                b.cleanse(v)
                v.give('免异常', 1)
                trial.hit(b, c)
                self.assertNotIn(status, v.status)
                self.assertEqual(u.pp, {k: min(n+2, u.skills[k].pp) for k, n in before.items()})

    def test_1471_requires_clearance_and_heals_once_on_either_failure(self):
        for boost, immune, hp in ((1, False, 400), (0, False, 800), (1, True, 800)):
            with self.subTest(boost=boost, immune=immune):
                b, c = fixture(38492)
                u, v = c.user, c.target
                u.hp, v.stages['spe'] = 400, boost
                if immune:
                    v.give('免异常', 1)
                trial.hit(b, c)
                self.assertEqual((v.up, u.hp), (0, hp))
                self.assertEqual(u.attempts, [('害怕', 1)] if boost else [])
                self.assertEqual('害怕' in v.status, bool(boost and not immune))

    def test_966_probability_boundary_and_immunity_grant_the_configured_boost(self):
        for roll, step in ((.799, 0), (.8, 1)):
            b, c = fixture(27347)
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                trial.hit(b, c)
                draw.assert_called_once_with()
            self.assertEqual('麻痹' in c.target.status, not step)
            self.assertEqual(set(c.user.stages.values()), {step})
        b, c = fixture(28936)
        c.target.give('免异常', 1)
        trial.hit(b, c)
        self.assertEqual(set(c.user.stages.values()), {2})

    def test_1122_status_requires_no_stage_to_change(self):
        for immune, spe, status in ((False, 0, False), (False, -6, True), (True, 0, True)):
            with self.subTest(immune=immune, spe=spe):
                b, c = fixture(27680)
                v = c.target
                v.stages.update(dict.fromkeys(v.stages, -6), spe=spe)
                if immune:
                    v.give('免弱化', 1)
                trial.hit(b, c)
                self.assertEqual(v.stages['spe'], spe if immune else max(-6, spe-1))
                self.assertEqual('麻痹' in v.status, status)

    def test_1058_failed_control_extends_attack_lock_if_target_already_acted(self):
        b, c = fixture(28211)
        trial.hit(b, c)
        self.assertIn('臣服', c.target.status)
        self.assertNotIn('封攻', c.target.effects)
        for acted in (False, True):
            b, c = fixture(28211)
            v = c.target
            v.acted = acted
            v.give('免异常', 1)
            trial.hit(b, c)
            self.assertNotIn('臣服', v.status)
            self.assertEqual(v.value('封攻'), 1)
            v.turn += int(acted) + 1
            self.assertEqual(v.value('封攻'), 1)
            v.turn += 1
            self.assertEqual(v.value('封攻'), 0)

    def test_905_clear_and_872_steal_only_lock_on_success(self):
        for sid, key, gain in ((31847, '禁疗', 0), (36998, '封属', 2)):
            for strength, locked in ((2, False), (0, False), (2, True)):
                with self.subTest(sid=sid, strength=strength, locked=locked):
                    b, c = fixture(sid)
                    u, v = c.user, c.target
                    v.stages['atk'] = strength
                    if locked:
                        # 36998 also purges removable effects before 872 in rule 5.
                        v.give('锁强化', 1, removable=False)
                    trial.hit(b, c)
                    success = bool(strength and not locked)
                    self.assertEqual(v.stages['atk'], strength if locked else 0)
                    self.assertEqual(u.stages['atk'], gain if success else 0)
                    self.assertEqual(bool(v.value(key)), success)
                    v.turn += 2
                    self.assertFalse(v.value(key))

    def test_856_only_heals_after_removing_a_round_effect(self):
        for active, locked, hp in ((True, False, 900), (False, False, 500), (True, True, 500)):
            with self.subTest(active=active, locked=locked):
                b, c = fixture(38548)
                u, v = c.user, c.target
                u.hp = 500
                v.give('停动', 1, removable=False)
                if active:
                    v.give('先制', 2)
                if locked:
                    v.give('锁回合', 1)
                trial.hit(b, c)
                self.assertEqual((u.hp, v.value('先制'), v.value('停动')), (hp, int(locked), 1))

    def test_1119_clear_both_grants_one_next_turn_bonus_for_either_side(self):
        for mine, theirs in ((0, 0), (1, 0), (0, 1), (1, 1)):
            with self.subTest(mine=mine, theirs=theirs):
                b, c = fixture(38548)
                u, v = c.user, c.target
                u.stages['atk'], v.stages['spe'] = mine, theirs
                trial.hit(b, c)
                self.assertEqual((u.up, v.up, u.value('先制')), (0, 0, 0))
                u.turn += 1
                self.assertEqual(u.value('先制'), 2 if mine or theirs else 0)
                u.turn += 1
                self.assertFalse(u.value('先制'))

    def test_1099_clearance_protects_the_user_from_one_status(self):
        for boost in (0, 1):
            b, c = fixture(38419)
            u, v = c.user, c.target
            v.stages['atk'] = boost
            trial.hit(b, c)
            self.assertEqual((v.up, u.charges['免异常']), (0, boost))
            self.assertEqual(b.inflict(v, u, '烧伤'), not boost)
            self.assertTrue(b.inflict(v, u, '冻伤'))

    def test_2158_cleanse_once_and_respect_foe_immunity(self):
        for affected, immune in ((True, False), (False, False), (True, True)):
            with self.subTest(affected=affected, immune=immune):
                b, c = fixture(37386)
                u, v = c.user, c.target
                if affected:
                    u.status.update(烧伤=3, 中毒=2)
                if immune:
                    v.give('免异常', 1)
                trial.hit(b, c)
                self.assertFalse(u.status)
                self.assertEqual(u.attempts, [('冰封', 1)] if affected else [])
                self.assertEqual('冰封' in v.status, affected and not immune)

    def test_922_feedback_transfers_only_debuffs_before_expiration(self):
        for elapsed, locked, transfer in ((0, False, True), (3, False, True),
                                          (4, False, False), (0, True, False)):
            with self.subTest(elapsed=elapsed, locked=locked):
                b, c = fixture(27949)
                u, v = c.user, c.target
                trial.hit(b, c)
                u.turn += elapsed
                u.stages.update(atk=1, spe=-2)
                if locked:
                    u.give('锁弱化', 1)
                b.end_phase()
                self.assertEqual(u.stages['atk'], 1)
                self.assertEqual((u.stages['spe'], v.stages['spe']), (0, -2) if transfer else (-2, 0))


class ActiveRecoveryWindow(unittest.TestCase):
    """Announcements 002, 003 and 006. Zero is different from confirmed defeat."""

    @staticmethod
    def pair(uid, sid, version=15):
        b = Battle([dict(uid=uid, panel={'hp': 1200})], [dict(uid=2724, panel={'hp': 1200})],
                   experimental=True, audit=True, rules_version=version, seed=17)
        u, v = b.front(0), b.front(1)
        return b, Cast(u, v, u.skills[sid], True)

    def test_2630_recovers_after_a_lethal_reaction_only_on_a_valid_hit(self):
        for state in ('pending', 'blocked', 'muted', 'miss', 'out', 'old', 'other_entry'):
            with self.subTest(state=state):
                b, c = self.pair(4971, 38663, 14 if state == 'old' else 15)
                u, v = c.user, c.target
                u.hp, v.hp, c.damage = 0, 300, 125
                if state == 'blocked':
                    u.give('禁疗', 1)
                if state == 'other_entry':
                    u.entries += 1
                u.out, c.hit_muted, c.missed = state == 'out', state == 'muted', state == 'miss'
                b.resolve_hit(c)
                self.assertEqual((u.hp, v.hp), (125, 175) if state == 'pending' else (0, 300))

    def test_927_works_for_trial_and_standard_without_enabling_other_recovery(self):
        from pvp import move_rules
        for uid, sid, key, gain in ((4004, 29412, '随招回血低血附伤', 600), (4946, 29456, '雷怒', 1200)):
            for state in ('pending', 'old', 'expired', 'blocked', 'out', 'extra', 'marked', 'stale'):
                with self.subTest(uid=uid, state=state):
                    b, c = self.pair(uid, sid, 14 if state == 'old' else 15)
                    u, v = c.user, c.target
                    u.hp = 0
                    if state != 'expired':
                        u.give(key, 2, sid)
                    u.give('用招回复', 1, 50)
                    if state == 'blocked':
                        u.give('禁疗', 1)
                    if state == 'stale':
                        v.entries += 1
                    u.out, c.bonus = state == 'out', state == 'extra'
                    u.temp['已判被击败'] = state == 'marked'
                    move_rules.used(b, c)
                    expected = gain if state == 'pending' else 0
                    # 幻影蝶's first-entry floor prevents the last point.
                    self.assertEqual((u.hp, v.hp), (expected, max(1, 1200 - expected)))
                    if expected:
                        self.assertEqual(b.ledger.report(b)['events'][-1]['raw'], expected)

    def test_real_turn_uses_the_restoration_before_interrupt_or_loss(self):
        for uid, sid, credit in ((4004, 29412, 600), (4946, 29456, 1200), (4677, 37513, 400)):
            for version in (14, 15):
                with self.subTest(uid=uid, version=version):
                    b, c = self.pair(uid, sid, version)
                    u, v = c.user, c.target
                    seen = []

                    def reaction(b, phase):
                        if phase == '行动后' and b._acting and b._acting[0] == 0:
                            b.damage(v, u, u.hp, '真实')
                            seen.append(u.hp)

                    b.phase_observer = reaction
                    b.step(sid, 12011)
                    self.assertEqual(seen, [0])
                    restores = [e['recovered'] for e in b.ledger.report(b)['events']
                                if e['phase'] == '行动后' and e['kind'] == '恢复' and e['target']['side'] == 0]
                    self.assertEqual(restores, [credit] if version == 15 else [])
                    self.assertEqual(b.done, version == 14)

    def test_1674_allows_either_party_at_zero_before_the_ko_gate(self):
        from pvp import move_rules
        for state in ('user', 'foe', 'both', 'out', 'blocked', 'not_active', 'old', 'old_foe'):
            with self.subTest(state=state):
                b, c = self.pair(4677, 37513, 14 if state.startswith('old') else 15)
                u, v = c.user, c.target
                if state != 'not_active':
                    u.give('随招吸取未伤追加', 4, c.id)
                u.hp = 100 if state in ('foe', 'out', 'old_foe') else 0
                if state in ('foe', 'both', 'out', 'old_foe'):
                    v.hp = 0
                v.out = state == 'out'
                if state == 'blocked':
                    u.give('禁疗', 1)
                move_rules.used(b, c)
                self.assertEqual((u.hp, v.hp), {
                    'user': (400, 800), 'foe': (500, 0), 'both': (400, 0), 'out': (100, 0),
                    'blocked': (0, 800), 'not_active': (0, 1200), 'old': (0, 1200),
                    'old_foe': (100, 0),
                }[state])


class PinkFollowup(unittest.TestCase):
    def test_explicit_immunity_and_no_damage_are_distinct(self):
        for sid, fallback, explicit in ((27020, 300, False), (27437, 300, False),
                                        (27549, 300, False), (28360, 300, False),
                                        (37513, 300, False), (38421, 260, False), (29048, 250, True)):
            for mode in ('cover', 'immune', 'half_cover', 'forbidden'):
                with self.subTest(sid=sid, mode=mode):
                    b, c = fixture(sid)
                    u, v = c.user, c.target
                    trial.hit(b, c)
                    u.hp = v.hp = 1200
                    if mode == 'cover':
                        v.cover = 2000
                    if mode == 'half_cover':
                        v.cover = 100
                    if mode == 'immune':
                        v.give('免百分比' if sid in (37513, 29048) else '免固定', 1)
                    if mode == 'forbidden':
                        u.give('禁粉伤', 1)
                    trial.used(b, c)
                    damage = (400 if sid in (37513, 29048) else 300) - 100
                    extra = fallback if mode == 'immune' or (mode == 'cover' and not explicit) else 0
                    self.assertEqual(v.hp, 1200 - (damage if mode == 'half_cover' else extra))

    def test_retention_at_one_hp_does_not_count_as_a_missed_packet(self):
        for audit in (True, False):
            for sid in (37513, 38421):
                b = Battle([4677], [2724], audit=audit, experimental=True)
                u, v = b.front(0), b.front(1)
                v.hp = 1
                c = Cast(u, v, replace(next(iter(u.skills.values())), id=sid), True)
                trial.hit(b, c)
                with patch.object(b, 'damage', wraps=b.damage) as issue:
                    trial.used(b, c)
                self.assertNotIn('真实', [item.args[3] for item in issue.call_args_list])
                self.assertEqual(v.hp, 1)


class TrialClauses(unittest.TestCase):
    def test_recurring_clauses_require_a_landed_setup_and_known_shape(self):
        for sid, eid in ((29016, 717), (38421, 1892), (37513, 1674),
                         (27020, 1531), (27925, 1695), (29502, 924)):
            with self.subTest(sid=sid):
                b, c = fixture(sid, hit_muted=True)
                c.user.hp = 500
                trial.hit(b, c)
                c.user.turn += 1
                c.hit_muted = False
                trial.used(b, c)
                self.assertEqual((c.user.hp, c.target.hp), (500, 1200))
                self.assertIn(eid, [code for code, _ in trial._plan(sid).pulses])
        self.assertNotIn(1531, [code for code, _ in trial._plan(29188).pulses])
        self.assertIsNone(trial._effect(29016, 717, (3, 0, 2)))
        self.assertIsNone(trial._effect(27020, 1531, (3, 300, -1)))

    def test_717_only_doubles_recovery_and_refreshes_without_stacking(self):
        b = Battle([dict(uid=3541, panel={'hp': 1800})],
                   [dict(uid=2724, panel={'hp': 1200})], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        u.hp = 899
        v.cover = 100
        b.execute(u, 29016, True)
        self.assertEqual((u.hp, v.hp), (1499, 900))
        u.hp = 900
        u.turn += 1
        c = b.execute(u, 29016, True)
        self.assertEqual((u.hp, v.hp), (1300, 500))
        u.turn += 2
        u.give('禁疗', 1)
        trial.used(b, c)
        self.assertEqual((u.hp, v.hp), (1300, 100))
        u.turn += 1
        trial.used(b, c)
        self.assertEqual((u.hp, v.hp), (1300, 100))

    def test_1892_doubles_fixed_drain_but_never_the_true_damage_fallback(self):
        b, c = fixture(36657)  # 霍光第五
        c.user.hp = 599
        trial.hit(b, c)
        trial.used(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (1099, 700))
        c.user.hp = 600
        c.target.cover = 249
        trial.used(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (601, 699))
        b, c = fixture(38421)
        c.user.hp = 400
        c.target.give('免固定', 1)
        trial.hit(b, c)
        trial.used(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (400, 940))
        self.assertEqual(b.ledger.report(b)['rules'][-1]['seerapi'],
                         [{'effect_id': 1892, 'args': [4, 300, 2, 260]}])

    def test_1674_and_1531_use_actual_damage_for_fallback_and_only_drain_heals(self):
        for sid, amount, fallback, gain in ((37513, 400, 300, 400), (27020, 300, 300, 0)):
            with self.subTest(sid=sid):
                b, c = fixture(sid)
                u, v = c.user, c.target
                u.hp = 400
                v.cover = amount
                trial.hit(b, c)
                trial.used(b, c)
                self.assertEqual((u.hp, v.hp, v.cover), (400, 1200-fallback, 0))
                trial.used(b, c)
                self.assertEqual((u.hp, v.hp), (400+gain, 1200-fallback-amount))
                b.purge(u)
                trial.used(b, c)
                self.assertEqual((u.hp, v.hp), (400+gain, 1200-fallback-amount))

    def test_1695_selects_damage_divisor_at_recovery_time(self):
        b, c = fixture(29026)
        c.user.hp = 1199
        trial.hit(b, c)
        trial.used(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (1200, 1199))
        trial.used(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (1200, 899))

    def test_924_requires_a_landed_attack_during_the_next_turns(self):
        b, c = fixture(29502)
        c.user.hp = 200
        trial.hit(b, c)
        trial.used(b, c)
        self.assertEqual(c.target.hp, 1200)
        c.user.turn += 1
        for other in (replace(c, move=replace(c.move, attack=False)), replace(c, missed=True),
                      replace(c, invalid=True), replace(c, hit_muted=True)):
            trial.used(b, other)
        self.assertEqual(c.target.hp, 1200)
        trial.used(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (600, 800))
        c.user.turn += 2
        trial.used(b, c)
        self.assertEqual(c.target.hp, 800)

    def test_empty_unknown_hidden_and_conflict_are_distinct(self):
        self.assertEqual(trial.covered(10127), ())
        self.assertEqual(trial.covered(-1), ())
        self.assertFalse(trial.hidden_covered(10127))
        self.assertFalse(trial.hidden_covered(38236))
        self.assertFalse(any(trial.covered(38236)))
        self.assertTrue(trial.hidden_covered(10367))
        self.assertTrue(trial.hidden_covered(10369))
        b, c = fixture(10367)
        trial.prepare(b, c)
        self.assertTrue(c.crit)

    def test_every_flag_has_an_input_row_and_calling_twice_is_stable(self):
        for sid, clauses in references()['skills'].items():
            flags = trial.covered(int(sid))
            self.assertEqual(len(flags), len(clauses), sid)
            self.assertTrue(all(type(value) is bool for value in flags))
            self.assertEqual(trial.covered(int(sid)), flags)

    def test_inherent_flags_require_a_known_ordinary_effect(self):
        self.assertTrue(trial.has(33404, 881))
        self.assertTrue(trial.has(33404, 760))
        self.assertTrue(trial.has(19102, 699))
        self.assertFalse(trial.has(19102, 760))
        self.assertFalse(trial.has(36744, 2028, rules_version=4))
        self.assertTrue(trial.has(36744, 2028, rules_version=5))

    def test_v1_replay_keeps_historical_coverage_and_inherent_effects(self):
        from pvp.catalog import data, DEFAULT
        from pvp.terms import trial_table
        ids = {m['id'] for uid, row in data(experimental=True).items()
               if uid not in DEFAULT and str(uid) in trial_table(ranked_only=True)['pets'] for m in row['skills']}
        # Verified against the v2026.12.27-1620 ordinary effect table.
        self.assertEqual(sum(sum(trial.covered(s, rules_version=1)) for s in ids), 1748)
        self.assertTrue(trial.has(36998, 2086))
        self.assertFalse(trial.has(36998, 2086, rules_version=1))
        for sid, eid in ((33404, 881), (33404, 760), (19102, 699)):
            self.assertTrue(trial.has(sid, eid, rules_version=1))

    def test_malformed_packed_stage_is_not_interpreted_as_two_rows(self):
        self.assertEqual(trial.covered(20269, rules_version=10), (True, True, True, True, False))
        self.assertEqual(trial.covered(20269, rules_version=11), (True,)*5)
        b, c = fixture(20269)
        trial.hit(b, c)
        self.assertEqual(tuple(c.user.stages.values()), (1, 1, 1, 1, 0, 0))

    def test_stage_groups_apply_together_and_keep_both_sources(self):
        b, c = fixture(25070)
        trial.hit(b, c)
        self.assertEqual((c.user.stages['spa'], c.user.stages['acc']), (2, 2))
        rows = b.ledger.report(b)['rules']
        self.assertEqual([x['args'] for x in rows[-1]['seerapi']], [[2, 100, 2], [5, 100, 2]])
        b, c = fixture(24889)
        trial.hit(b, c)
        self.assertEqual((c.target.stages['spe'], c.target.stages['acc']), (-1, -1))

    def test_unknown_prefix_does_not_hide_two_different_instances_of_one_id(self):
        b, c = fixture(36744)
        self.assertEqual(trial.covered(36744, rules_version=4), (False, False, False, True, True))
        self.assertEqual(trial.covered(36744), (True, True, True, True, True))
        # Remove the new prefix handler to retain the original partial-coverage regression.
        trial._plan.cache_clear()
        self.addCleanup(trial._plan.cache_clear)
        without_j = tuple(m for m in trial.EXTRAS if not m.__name__.endswith('trial_extra_j'))
        with patch.object(trial, 'EXTRAS', without_j):
            self.assertEqual(trial.covered(36744), (False, True, True, True, True))
        trial.hit(b, c)
        self.assertEqual(c.user.attempts, [('害怕', 1), ('烧伤', 1)])
        terms = [term for row in b.ledger.report(b)['rules'] for term in row.get('seerapi', [])]
        self.assertEqual([term['args'] for term in terms], [[100, 6], [100, 2]])

    def test_duplicate_shared_rows_are_validated_locally_not_by_first_occurrence(self):
        b, c = fixture(999999)
        bad = [[29, [20]], [29, [True]], [43, [0]], [29, [30]], [1605, [100, 99999]]]
        trial._plan.cache_clear()
        self.addCleanup(trial._plan.cache_clear)
        with patch.object(trial, 'references', return_value={'skills': {'999999': bad}, 'conflicts': {}}):
            self.assertEqual(trial.covered(c.id), (True, False, False, True, False))
            trial.hit(b, c)
            self.assertEqual(c.target.hp, 1150)

    def test_timed_effects_start_on_the_correct_action(self):
        b, c = fixture(25502)
        trial.hit(b, c)
        u = c.user
        self.assertEqual((u.stages['atk'], u.value('先制'), u.value('吸取')), (2, 0, 3))
        u.turn += 1
        self.assertEqual(u.value('先制'), 2)
        u.turn += 2
        self.assertEqual(u.value('先制'), 0)
        b, c = fixture(24586)
        c.target.acted = True
        trial.hit(b, c)
        self.assertTrue(c.user.value('弹控'))
        self.assertEqual(c.user.effects['弹控'].stop, c.user.turn+5)

    def test_recovery_and_extra_damage_follow_distinct_clocks(self):
        b, c = fixture(25171)
        c.user.hp = 400
        trial.hit(b, c)
        trial.used(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (1200, 400))
        trial.used(b, c)
        self.assertEqual(c.target.hp, 400)
        c.user.hp -= 31
        trial.used(b, c)
        self.assertEqual(c.target.hp, 369)
        b, c = fixture(25502)
        c.user.hp = 400
        trial.hit(b, c)
        trial.used(b, c)
        self.assertEqual(c.target.hp, 1200)  # engine.after_use owns the shared 吸取 marker

    def test_power_and_immediate_effects_obey_hit_suppression_except_unmarked_multi(self):
        b, c = fixture(10405, hit_muted=True)
        trial.prepare(b, c)
        self.assertEqual(c.power, 100)
        c.bypass = True
        trial.prepare(b, c)
        self.assertEqual(c.power, 200)
        b, c = fixture(10439, hit_muted=True)
        with patch.object(b.rng, 'randint', return_value=3) as roll:
            trial.prepare(b, c)
            self.assertEqual(c.hits, 3)
            roll.assert_called_once_with(2, 3)
        b, c = fixture(25070, hit_muted=True)
        trial.hit(b, c)
        self.assertEqual(c.user.up, 0)
        c.bypass = True
        trial.hit(b, c)
        self.assertEqual(c.user.up, 2)

    def test_random_heal_then_damage_never_draws_twice_for_audit(self):
        b, c = fixture(16765)
        c.user.hp = 500
        with patch.object(b.rng, 'randint', side_effect=(128, 86)) as roll:
            trial.hit(b, c)
            self.assertEqual((c.user.hp, c.target.hp), (628, 1114))
            self.assertEqual([item.args for item in roll.call_args_list], [(100, 180), (80, 150)])

    def test_opponent_pp_loss_precedes_the_selected_slot_check(self):
        b, c = fixture(16686)
        v = c.target
        v.pp[36141] = 2
        v.temp['选择编号'] = 36141
        trial.hit(b, c)
        self.assertEqual(v.pp[36141], 0)
        self.assertTrue(v.value('停动'))
        self.assertFalse(v.effects['停动'].removable)

    def test_repeat_self_statuses_activate_independent_fallbacks(self):
        b, c = fixture(37514)
        trial.hit(b, c)
        self.assertEqual(set(c.user.status), {'星赐', '星哲'})
        self.assertEqual(c.user.up, 0)
        trial.hit(b, c)
        self.assertEqual(set(c.user.stages.values()), {2})

    def test_trial_user_with_partial_skill_logs_only_missing_terms(self):
        for version, expected in ((4, '2028、2055、604'), (5, None)):
            b = Battle([dict(uid=3724, moves=[36744, 28381, 28380, 14816, 36745])],
                       [3378], experimental=True, seed=2, rules_version=version)
            u, v = b.front(0), b.front(1)
            u.give('必中', 1)
            b.execute(u, 36744, True)
            self.assertTrue({'害怕', '烧伤'} <= v.status.keys())
            if expected:
                self.assertTrue(any(f'未实现效果 {expected}，已跳过' in text for text in b.log))
            else:
                self.assertFalse(any('未实现效果' in text for text in b.log))

    def test_trial_engine_executes_shared_drain_once_and_inherent_pierce(self):
        b = Battle([dict(uid=3378, panel={'hp': 1200})],
                   [dict(uid=2987, panel={'hp': 2400})], experimental=True)
        u, v = b.front(0), b.front(1)
        b.execute(u, 25502, True)
        self.assertEqual(v.hp, 1600)
        u.give('免攻', 1)
        v.give('必中', 1)
        action = b.execute(v, 19102, False)
        self.assertTrue(action.pierce)
        self.assertFalse(action.invalid)


class TrialFinishers(unittest.TestCase):
    def test_38626_checks_each_of_the_users_immunities_independently(self):
        for immunity in (None, '异常', '弱化', '百分比', '固定'):
            with self.subTest(immunity=immunity):
                b, c = fixture(38626)
                if immunity:
                    c.user.give('免'+immunity, 1)
                trial.hit(b, c)
                self.assertEqual('疲惫' in c.target.status, immunity != '异常')
                self.assertEqual(c.target.down, 0 if immunity == '弱化' else 6)
                expected = 1200 - (0 if immunity == '百分比' else 240) - (0 if immunity == '固定' else 200)
                self.assertEqual(c.target.hp, expected)
        b, c = fixture(38626)
        c.target.give('免固定', 1)
        c.target.give('免异常', 1)
        trial.hit(b, c)
        self.assertFalse(c.target.status)
        self.assertEqual(c.target.hp, 960)
        self.assertEqual([r['kind'] for r in b.ledger.report(b)['events'] if r['kind'] != '恢复'],
                         ['百分比', '固定'])
        for code in (2606, 2607, 2608, 2609):
            self.assertIsNone(trial._effect(38626, code, (1, 1, 1)))
            self.assertIsNone(trial._effect(38626, code, (0, 0, 1)))

    def test_2619_requires_noncritical_landed_attack(self):
        for crit, muted, expected in ((False, False, 900), (True, False, 500), (False, True, 500)):
            b, c = fixture(38625, crit=crit, hit_muted=muted)
            c.user.hp = 500
            trial.hit(b, c)
            self.assertEqual(c.user.hp, expected)

    def test_accumulating_damage_reads_the_current_move_and_caps_the_percentage(self):
        for sid, values in ((31663, [100, 140, 180, 180]), (38372, [100, 140, 180, 180]),
                            (37381, [240, 360, 480, 480])):
            for uses, amount in enumerate(values, 1):
                with self.subTest(sid=sid, uses=uses):
                    b, c = fixture(sid)
                    c.user.base.update(spa=300, spe=100)
                    c.user.uses[31663] = 5
                    c.user.uses[sid] = uses
                    trial.hit(b, replace(c, hit_muted=True))
                    self.assertEqual(c.target.hp, 1200)
                    trial.hit(b, c)
                    self.assertEqual(c.target.hp, 1200-amount)

    def test_37005_full_hp_status_fallback_and_injured_seal_are_exclusive(self):
        b, c = fixture(37005)
        trial.hit(b, c)
        self.assertIn('束缚', c.target.status)
        self.assertNotIn('降先制', c.target.effects)
        self.assertNotIn('封属', c.target.effects)
        b, c = fixture(37005)
        c.target.give('免异常', 1)
        trial.hit(b, c)
        self.assertFalse(c.target.value('降先制'))
        c.target.turn += 1
        self.assertEqual(c.target.value('降先制'), 1)
        b, c = fixture(37005)
        c.user.hp -= 1
        c.target.acted = True
        trial.hit(b, c)
        self.assertFalse(c.user.attempts)
        self.assertNotIn('降先制', c.target.effects)
        self.assertEqual(c.target.effects['封属'].start, c.target.turn)


class TrialConditionalHits(unittest.TestCase):
    def test_769_no_status_bonus_and_1048_never_stack(self):
        for sid, status, muted, expected in (
                (37133, False, False, 1.5), (37133, True, False, 1),
                (31846, False, False, 1.5), (31846, True, False, 1.5), (31846, False, True, 1)):
            with self.subTest(sid=sid, status=status, muted=muted):
                b, c = fixture(sid, hit_muted=muted)
                if status:
                    c.target.status['烧伤'] = 3
                trial.prepare(b, c)
                self.assertEqual((c.power, c.multiplier), (100, expected))

    def test_925_full_hp_power_uses_skill_percentage(self):
        for sid, hp, expected in ((31844, 1200, 200), (31844, 1199, 100),
                                  (38274, 1200, 199), (19857, 1200, 150)):
            with self.subTest(sid=sid, hp=hp):
                b, c = fixture(sid)
                c.user.hp = hp
                trial.prepare(b, c)
                self.assertEqual((c.power, c.multiplier), (expected, 1))

    def test_1083_second_action_purges_only_removable_unlocked_effects(self):
        for first, locked, remaining in ((True, False, 2), (False, False, 0), (False, True, 2)):
            with self.subTest(first=first, locked=locked):
                b, c = fixture(35813)
                c.first = first
                c.target.give('先制', 2, 2)
                c.target.give('停动', 1, removable=False)
                if locked:
                    c.target.give('锁回合', 1)
                trial.hit(b, c)
                self.assertEqual(c.target.value('先制'), remaining)
                self.assertEqual(c.target.value('停动'), 1)

    def test_1106_requires_strictly_greater_damage_and_respects_immunity(self):
        for sid, damage, status in ((33463, 301, '瘫痪'), (33463, 300, None),
                                    (33463, 299, None), (31480, 281, '冰封')):
            with self.subTest(sid=sid, damage=damage):
                b, c = fixture(sid, damage=damage)
                trial.hit(b, c)
                self.assertEqual(set(c.target.status), {status} if status else set())
        b, c = fixture(33463, damage=301)
        c.target.charges['免异常'] = 1
        trial.hit(b, c)
        self.assertNotIn('瘫痪', c.target.status)
        self.assertFalse(c.target.charges['免异常'])

    def test_1249_extra_damage_uses_credited_recovery_before_resistance(self):
        for status, hp, gain, damage in ((False, 500, 150, 0), (True, 500, 150, 150),
                                         (True, 1199, 1, 1), (True, 1200, 0, 0)):
            with self.subTest(status=status, hp=hp):
                b, c = fixture(34593, damage=301)
                c.user.hp = hp
                if status:
                    c.target.status['烧伤'] = 3
                trial.hit(b, c)
                self.assertEqual((c.user.hp, c.target.hp), (hp+gain, 1200-damage))
        b, c = fixture(34593, damage=300)
        c.user.hp -= 150
        c.target.status['烧伤'] = 3
        c.target.resist['百分比'] = 50
        trial.hit(b, c)
        self.assertEqual(c.target.hp, 1125)

    def test_1120_low_damage_adds_to_existing_shield_below_threshold_only(self):
        for sid, damage, gain in ((31613, 249, 200), (31613, 250, 0), (31613, 251, 0),
                                  (38548, 299, 300)):
            with self.subTest(sid=sid, damage=damage):
                b, c = fixture(sid, damage=damage)
                c.user.shield = 17
                trial.hit(b, c)
                self.assertEqual(c.user.shield, 17+gain)

    def test_1214_fixed_drain_requires_target_status_and_heals_only_actual_loss(self):
        b, c = fixture(33462)
        c.user.hp = 400
        trial.hit(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (400, 1200))
        c.target.status['烧伤'] = 3
        c.target.resist['固定'] = 25
        trial.hit(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (550, 1050))
        c.target.give('免固定', 1)
        trial.hit(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (550, 1050))

    def test_1613_both_fixed_drain_parts_require_no_positive_stages(self):
        for first, stage, loss in ((True, 0, 520), (False, 0, 260), (True, 1, 0), (True, -1, 520)):
            with self.subTest(first=first, stage=stage):
                b, c = fixture(38417)
                c.first = first
                c.user.hp = 300
                c.user.stages['spe'] = stage
                trial.hit(b, c)
                self.assertEqual((c.user.hp, c.target.hp), (300+loss, 1200-loss))
        b, c = fixture(38417)
        c.user.hp = 300
        c.target.give('免固定', 1)
        trial.hit(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (300, 1200))


class TrialDefense(unittest.TestCase):
    def test_741_large_attack_immunity_extends_after_an_acted_target_and_is_strict(self):
        b, c = fixture(38417)
        u, v = c.user, c.target
        v.acted = True
        trial.hit(b, c)
        self.assertEqual(b.damage(v, u, 401, '攻击'), 0)
        u.turn += 1
        self.assertEqual(b.damage(v, u, 401, '攻击'), 0)
        self.assertEqual(b.damage(v, u, 400, '攻击'), 400)
        u.turn += 2
        self.assertFalse(u.value('免大伤'))

    def test_766_requires_clearing_a_boost_before_applying_an_output_cap(self):
        for sid, cap in ((38417, 170), (35911, 250)):
            for boost, locked in ((1, False), (0, False), (1, True)):
                b, c = fixture(sid)
                u, v = c.user, c.target
                v.stages['atk'] = boost
                if locked:
                    v.give('锁强化', 2)
                trial.hit(b, c)
                self.assertEqual(b.damage(v, u, 355, '攻击'), cap if boost and not locked else 355)
                self.assertEqual(b.damage(v, u, 355, '固定'), 355)

    def test_1478_switch_lock_uses_the_move_duration_and_can_be_purged(self):
        for sid, duration in ((26781, 2), (35660, 1)):
            b, c = fixture(sid)
            trial.hit(b, c)
            self.assertFalse(c.target.value('禁换'))
            c.target.turn += duration
            self.assertTrue(c.target.value('禁换'))
            c.target.turn += 1
            self.assertFalse(c.target.value('禁换'))
            trial.hit(b, c)
            b.purge(c.target)
            c.target.turn += 1
            self.assertFalse(c.target.value('禁换'))

    def test_1314_converts_one_attack_and_skips_fixed_damage(self):
        b, c = fixture(28976)
        u, v = c.user, c.target
        trial.hit(b, c)
        u.hp = 500
        b.damage(v, u, 100, '固定')
        self.assertEqual(u.hp, 400)
        b.damage(v, u, 100, '攻击')
        self.assertEqual(u.hp, 500)
        b.damage(v, u, 100, '攻击')
        self.assertEqual(u.hp, 400)


class TrialInvalidEffects(unittest.TestCase):
    def test_normal_missed_or_muted_use_is_not_invalidation(self):
        for sid in (35813, 36998, 38548, 38524):
            for options in ({}, {'missed': True}, {'hit_muted': True}):
                with self.subTest(sid=sid, options=options):
                    b, c = fixture(sid, **options)
                    c.user.hp = 400
                    c.target.give('先制', 2)
                    c.target.stages['atk'] = 1
                    before = b.snapshot()
                    trial.used(b, c)
                    self.assertEqual(b.snapshot(), before)

    def test_1794_heals_half_and_halves_only_the_next_attack(self):
        b, c = fixture(35813, invalid=True)
        u, v = c.user, c.target
        u.hp = 400
        trial.used(b, c)
        self.assertEqual((u.hp, u.charges['减半']), (1000, 1))
        self.assertEqual(b.damage(v, u, 200, '固定'), 200)
        self.assertEqual(b.damage(v, u, 200, '攻击'), 100)
        self.assertEqual(b.damage(v, u, 200, '攻击'), 200)

    def test_2086_attempts_both_removals_and_curses_once_if_either_succeeds(self):
        for timed, boosted in ((True, True), (True, False), (False, True), (False, False)):
            with self.subTest(timed=timed, boosted=boosted):
                b, c = fixture(36998, invalid=True)
                b.rules_version = 4
                if timed:
                    c.target.give('先制', 2)
                if boosted:
                    c.target.stages['atk'] = 2
                trial.used(b, c)
                self.assertFalse(c.target.value('先制') or c.target.up)
                self.assertEqual('诅咒' in c.target.status, timed or boosted)
                self.assertEqual(len(c.user.attempts), int(timed or boosted))

    def test_2593_petrifies_even_if_there_is_nothing_to_purge(self):
        for timed in (True, False):
            with self.subTest(timed=timed):
                b, c = fixture(38548, invalid=True)
                if timed:
                    c.target.give('先制', 2)
                trial.used(b, c)
                self.assertFalse(c.target.value('先制'))
                self.assertIn('石化', c.target.status)

    def test_2280_invalid_fifth_prevents_voluntary_switch_only_next_turn(self):
        b = Battle([4942], [2724, 4586], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        u.give('技能无效', 1)
        self.assertTrue(b.execute(u, 38524, True).invalid)
        self.assertIn('switch:1', b.actions(1))
        v.turn += 1
        self.assertNotIn('switch:1', b.actions(1))
        v.turn += 1
        self.assertIn('switch:1', b.actions(1))


class TrialPhaseCandidates(unittest.TestCase):
    """Exercise the candidate hooks directly, without opening rule 3 to replay files."""

    @staticmethod
    def cast(owner, sid, opponents=(2724,), version=3, **flags):
        b = Battle([owner], opponents, experimental=True, audit=True, rules_version=2)
        b.rules_version = version
        u = b.front(0)
        return b, Cast(u, b.front(1), u.skills[sid], True, **flags)

    def test_phase_rows_match_trial_learnsets_tags_args_and_versions(self):
        from pvp.catalog import DEFAULT, loadout
        from pvp.terms import trial_table, trigger_tag
        rows = {1821: set(), 433: set(), 2302: set()}
        shared = set()
        for key, pet in trial_table(ranked_only=True)['pets'].items():
            uid = int(key)
            if uid in DEFAULT:
                continue
            for sid, fifth, *_ in pet['moves']:
                for i, (eid, args) in enumerate(references()['skills'][str(sid)]):
                    if eid not in rows:
                        continue
                    rows[eid].add((sid, i))
                    if sid == 24622:
                        shared.add(uid)
                    with self.subTest(uid=uid, sid=sid, eid=eid):
                        self.assertEqual(trigger_tag(eid), 'iconInherent' if eid == 2302 else 'iconHit')
                        self.assertEqual([trial.covered(sid, rules_version=v)[i] for v in (1, 2, 3)],
                                         [False, False, True])
                        moves = [m.id for m in loadout(uid, experimental=True)]
                        if sid not in moves:
                            moves[4 if fifth else 0] = sid
                        b, c = self.cast(dict(uid=uid, moves=moves), sid)
                        self.assertEqual(c.move.fifth, fifth)
                        self.check_phase_args(b, c, eid, args)
        self.assertEqual({eid: len(items) for eid, items in rows.items()}, {1821: 7, 433: 10, 2302: 5})
        self.assertEqual(shared, {4258, 4644})

    def test_real_dispatch_and_skipped_notes_follow_the_saved_rule(self):
        from pvp.session import Match
        from pvp.state import CURRENT_RULES
        from tests.pvp.test_trial_session import record
        for version in range(1, min(3, CURRENT_RULES)+1):
            for uid, mid, eid in ((3541, 38372, 1821), (3577, 26032, 433), (4933, 38492, 2302)):
                with self.subTest(version=version, eid=eid):
                    m = Match([uid], [dict(uid=2724, panel={'hp': 2000})], seed=1,
                              experimental=True, rules_version=version)
                    b = m.battle
                    u = b.front(0)
                    delta = int(version == 3)
                    if eid in (433, 2302):  # 3577's soul and 4933's move each gain one.
                        self.assertEqual(b.priority(0, mid), u.skills[mid].priority+delta)
                    m.play(mid, 17226)
                    self.assertEqual(str(eid) in m.steps[0]['actions'][0], version < 3)
                    rules = [r for r in b.ledger.report(b)['rules'] if r['triggered']]
                    if eid == 1821:
                        self.assertEqual(u.pp[mid], 4+delta)
                        self.assertEqual(b.front(1).hp, 1608 if version == 1 else 1458)
                        self.assertEqual([r['phase'] for r in rules if r['name'] == '试验·击败判定'],
                                         ['击败判定']*delta)
                    elif eid == 433:
                        self.assertEqual(u.stages['atk'], 1+delta)
                        self.assertEqual([r['phase'] for r in rules if r['name'] == '试验·回合结束'],
                                         ['回合结束']*delta)
                    saved = record(m)
                    if version == 1:
                        del saved['setup']['rules_version']
                    replay = Match.replay(saved, experimental=True)
                    self.assertEqual(replay.battle.snapshot(), b.snapshot())

    def check_phase_args(self, b, c, eid, args):
        u, v = c.user, c.target
        if eid == 1821:
            u.pp[c.id] = 0
            trial.verdict(b, replace(c, hit_muted=True, bypass=True), False)
            self.assertEqual(u.pp[c.id], args[0])
        elif eid == 2302:
            self.assertEqual(args, [])
            self.assertEqual(trial.priority_bonus(b, u, c.id), 1)  # 幻影蝶的四招仅一格低于 3 PP。
        else:
            trial.hit(b, c)
            base = tuple(u.stages.values())
            for t in range(1, args[0]+2):
                trial.turn_end(b, u, v)
                expected = tuple(n+min(t, args[0])*step for n, step in zip(base, args[1:], strict=True))
                self.assertEqual(tuple(u.stages.values()), expected)
                u.turn += 1

    def test_433_refreshes_once_and_fallen_users_skip_both_late_phases(self):
        b, c = self.cast(4717, 37752)
        for t, level in enumerate((1, 2, 3, 3)):
            if t < 2:
                trial.hit(b, c)
            trial.turn_end(b, c.user, c.target)
            self.assertEqual(set(c.user.stages.values()), {level})
            c.user.turn += 1
        trial.hit(b, c)
        c.user.hp = 0
        trial.turn_end(b, c.user, c.target)
        self.assertEqual(set(c.user.stages.values()), {3})
        b, c = self.cast(3541, 38372)
        c.user.hp = c.user.pp[c.id] = 0
        trial.verdict(b, c, False)
        self.assertEqual(c.user.pp[c.id], 0)

    def test_1821_refills_each_slot_only_on_a_landed_non_ko(self):
        for uid, sid, amount in ((3541, 38372, 2), (4933, 38493, 5)):
            b, c = self.cast(uid, sid)
            u = c.user
            u.pp.update(dict.fromkeys(u.pp, 0))
            u.pp[sid] = u.skills[sid].pp-1
            before = u.pp.copy()
            for blocked in (replace(c, hit_muted=True), replace(c, missed=True), replace(c, invalid=True)):
                trial.verdict(b, blocked, False)
                self.assertEqual(u.pp, before)
            trial.verdict(b, c, False)
            self.assertEqual(u.pp, {s: min(n+amount, u.skills[s].pp) for s, n in before.items()})
        # 修罗百破击 has no other PP reward for a KO.
        u.pp[sid] = 0
        trial.verdict(b, c, True)
        self.assertEqual(u.pp[sid], 0)

    def test_984_non_ko_priority_starts_next_turn_and_expires(self):
        for uid, sid, gain in ((3425, 37198, 2), (4515, 36656, 3)):
            b, c = self.cast(uid, sid)
            trial.verdict(b, c, True)
            self.assertNotIn('先制', c.user.effects)
            trial.verdict(b, c, False)
            for expected in (0, gain, 0):
                self.assertEqual(c.user.value('先制'), expected)
                c.user.turn += 1

    def test_820_and_1218_use_turns_then_priority_with_normal_purge_and_refresh(self):
        for uid, sid, turns, gain in ((4732, 37813, 1, 2), (4444, 38384, 2, 1),
                                      (4586, 37004, 2, 2), (3740, 37807, 2, 1)):
            b, c = self.cast(uid, sid)
            u = c.user
            trial.verdict(b, c, True)
            trial.verdict(b, replace(c, hit_muted=True), False)
            self.assertNotIn('先制', u.effects)
            trial.verdict(b, c, False)
            self.assertFalse(u.value('先制'))
            u.turn += 1
            trial.verdict(b, c, False)
            for _ in range(turns+1):
                self.assertEqual(u.value('先制'), gain)
                u.turn += 1
            self.assertFalse(u.value('先制'))
            trial.verdict(b, c, False)
            b.purge(u)
            u.turn += 1
            self.assertFalse(u.value('先制'))

    def test_1128_follows_the_opposing_team_and_consumes_only_the_next_attack(self):
        b, c = self.cast(3577, 31847, (2724, 4605))
        trial.verdict(b, c, False)
        trial.verdict(b, replace(c, hit_muted=True), True)
        self.assertNotIn('下一攻击无效', b.party[1])
        trial.verdict(b, c, True)
        b.switch(1, 1)
        v = b.front(1)
        self.assertFalse(b.execute(v, 28610, True).invalid)
        self.assertTrue(b.execute(v, 37132, True).invalid)
        self.assertFalse(b.execute(v, 37132, True).invalid)

    def test_779_gives_two_for_any_positive_stage_without_counting_own_boosts(self):
        b, c = self.cast(4947, 38541)
        u, v = c.user, c.target
        u.stages['atk'] = 2
        v.stages['spe'] = -1
        self.assertEqual(trial.priority_bonus(b, u, c.id), 0)
        v.stages.update(acc=1, atk=6)
        self.assertEqual(trial.priority_bonus(b, u, c.id), 2)
        b.rules_version = 2
        self.assertEqual(trial.priority_bonus(b, u, c.id), 0)

    def test_1156_restore_is_exclusive_with_1821_and_has_separate_healing_checks(self):
        for ko, blocked in ((False, False), (True, False), (True, True)):
            b, c = self.cast(3541, 38372)
            u = c.user
            u.hp = 100
            u.pp.update(dict.fromkeys(u.pp, 0))
            if blocked:
                u.give('禁疗', 1)
            trial.verdict(b, c, ko)
            self.assertEqual(u.hp, u.maxhp if ko and not blocked else 100)
            self.assertEqual(u.pp, {s: move.pp if ko else 2 for s, move in u.skills.items()})
            rules = [r for r in b.ledger.report(b)['rules'] if r['name'] == '试验·击败判定']
            self.assertEqual([r['seerapi'][0]['effect_id'] for r in rules if r['triggered']],
                             [1156 if ko else 1821])
        b, c = self.cast(4947, 38541)  # Unexplained [3] in place of [].
        c.user.hp = 100
        trial.verdict(b, c, True)
        self.assertEqual(c.user.hp, 100)

    def test_38372_waits_for_revival_before_selecting_one_pp_reward(self):
        from pvp.state import CURRENT_RULES
        for version in range(2, min(3, CURRENT_RULES)+1):
            for revive in (False, True):
                b = Battle([3541], [dict(uid=2724, panel={'hp': 2600})],
                           seed=42, experimental=True, audit=True, rules_version=version)
                u, v = b.front(0), b.front(1)
                u.pp[31661], v.hp = 1, 1
                if revive:
                    v.give('堕世', 1)
                b.step(38372, 17226)
                self.assertEqual(bool(v.hp), revive)
                reward = 3 if revive else u.skills[31661].pp
                self.assertEqual(u.pp[31661], reward if version == 3 else 1)
                fired = [r['seerapi'][0]['effect_id'] for r in b.ledger.report(b)['rules']
                         if r['phase'] == '击败判定' and r['name'] == '试验·击败判定' and r['triggered']]
                self.assertEqual(fired, [1821 if revive else 1156] if version == 3 else [])

    def test_1960_only_a_ko_locks_boosts_for_the_listed_following_turns(self):
        for uid, sid, turns in ((4622, 37222, 3), (4717, 37752, 2)):
            b, c = self.cast(uid, sid)
            u = c.user
            trial.verdict(b, c, False)
            self.assertNotIn('锁强化', u.effects)
            trial.verdict(b, c, True)
            self.assertFalse(u.value('锁强化'))
            u.stages['atk'] = 2
            for _ in range(turns):
                u.turn += 1
                self.assertFalse(b.clear_stages(u))
                self.assertFalse(b.steal(c.target, u))
            u.turn += 1
            self.assertEqual(b.clear_stages(u), {'atk': 2})

    def test_2105_expires_only_the_first_eligible_defeated_reserve(self):
        b, c = self.cast(4995, 38550, (2724, 4950, 4761, 4808, 4633, 4600))
        _, _, gone, pending, first, last = b.teams[1]
        for p in b.teams[1]:
            p.out, p.hp = True, 0
        gone.memory['消逝'] = 1
        pending.out = False
        trial.verdict(b, c, True)
        trial.verdict(b, replace(c, hit_muted=True), False)
        self.assertFalse(first.memory['消逝'])
        trial.verdict(b, c, False)
        self.assertEqual([p for p in b.teams[1] if p.memory['消逝']], [gone, first])
        self.assertEqual(first.maxhp, 0)
        last.hp = 1
        trial.verdict(b, c, False)
        self.assertFalse(last.memory['消逝'])
        b, c = self.cast(3516, 38009, (2724, 4586))  # Unconfirmed [1] argument.
        other = b.teams[1][1]
        other.out, other.hp = True, 0
        trial.verdict(b, c, False)
        self.assertFalse(other.memory['消逝'])

    def test_2302_and_1002_check_opponent_slots_and_status_independently(self):
        b, c = self.cast(4761, 37929, (4586,))
        u, v = c.user, c.target
        v.pp.update(dict.fromkeys(v.pp, 3))
        u.pp[c.id] = 0
        u.status['烧伤'] = 3
        self.assertEqual(trial.priority_bonus(b, u, c.id), 0)
        self.assertEqual(trial.priority_bonus(b, u, 29055), 0)
        v.pp.update(zip(v.pp, (3, 2, 3, 4, 0)))
        v.status.update(烧伤=3, 冻伤=3)
        before = b.snapshot()
        for _ in range(2):
            self.assertEqual(trial.priority_bonus(b, u, c.id), 2)
            self.assertEqual(trial.priority_bonus(b, u, 29055), 1)
        self.assertEqual(b.snapshot(), before)

    def test_433_boosts_at_turn_end_including_the_setup_turn(self):
        b, c = self.cast(3577, 26032)
        u, v = c.user, c.target
        trial.hit(b, c)  # 585 applies immediately, then 433 raises only attack and speed.
        self.assertEqual(set(u.stages.values()), {1})
        for n in (2, 3, 3):
            trial.turn_end(b, u, v)
            self.assertEqual(tuple(u.stages.values()), (n, 1, 1, 1, n, 1))
            u.turn += 1

    def test_433_mixed_stages_obey_immunity_suppression_and_purge(self):
        b, c = self.cast(4633, 28701)
        u, v = c.user, c.target
        trial.hit(b, replace(c, hit_muted=True))
        trial.turn_end(b, u, v)
        self.assertFalse(u.up or u.down)
        trial.hit(b, c)
        trial.turn_end(b, u, v)
        self.assertEqual(tuple(u.stages.values()), (0, 1, 1, 1, -1, 1))
        u.turn += 1
        u.give('免弱化', 1)
        trial.turn_end(b, u, v)
        self.assertEqual(tuple(u.stages.values()), (0, 2, 2, 2, -1, 2))
        b.purge(u)
        u.turn += 1
        trial.turn_end(b, u, v)
        self.assertEqual(tuple(u.stages.values()), (0, 2, 2, 2, -1, 2))

    def test_old_versions_and_standard_owners_skip_candidate_hooks(self):
        for version in (1, 2):
            b, c = self.cast(4761, 37929, version=version)
            c.target.status['烧伤'] = 3
            self.assertEqual(trial.priority_bonus(b, c.user, c.id), 0)
            self.assertEqual(trial.priority_bonus(b, c.user, 29055), 0)
            b, c = self.cast(4717, 37752, version=version)
            before = b.snapshot()
            trial.hit(b, c)
            trial.turn_end(b, c.user, c.target)
            trial.verdict(b, c, True)
            self.assertEqual(b.snapshot(), before)
        b, c = self.cast(dict(uid=4422, moves=[36135, 28090, 28091, 36146]), 36135)
        trial.verdict(b, c, False)
        self.assertNotIn('先制', c.user.effects)

    def test_late_clauses_validate_tags_arguments_and_conflicts_before_activation(self):
        rows = [[1821, [True]], [984, [0]], [1960, []], [2105, [1]], [1156, [3]],
                [433, [2, 1, 1, 1, 1, -7, 1]], [2302, [1]], [1002, []], [1821, [2]]]
        refs = dict(skills={'91': rows, '92': [[2302, []]], '93': [[1821, [2]]]},
                    conflicts={'93': {}})
        trial._plan.cache_clear()
        self.addCleanup(trial._plan.cache_clear)
        with patch.object(trial, 'references', return_value=refs):
            self.assertEqual(trial.covered(91, rules_version=3), (False,)*8+(True,))
            self.assertEqual(trial.covered(93, rules_version=3), (False,))
            with patch.object(trial, 'trigger_tag', return_value='iconHit'):
                self.assertEqual(trial.covered(92, rules_version=3), (False,))


class TrialPriorityVerdicts(unittest.TestCase):
    """Rule 4 candidates, using the actual trial loadouts and hook inputs."""

    def test_1484_954_836_use_strict_hp_comparisons(self):
        for uid, sid, bonuses in ((3896, 33462, (1, 0, 0)), (3425, 38525, (1, 0, 0)),
                                  (3954, 33755, (0, 0, 1))):
            with self.subTest(sid=sid):
                b, c = TrialPhaseCandidates.cast(dict(uid=uid, panel={'hp': 600}), sid, version=4)
                c.target.hp = 300
                for hp, bonus in zip((299, 300, 301), bonuses):
                    c.user.hp = hp
                    self.assertEqual(trial.priority_bonus(b, c.user, sid), bonus)
                c.target.hp = 350
                self.assertEqual(trial.priority_bonus(b, c.user, sid), int(sid == 38525))

    def test_747_2349_2020_check_the_correct_side_once(self):
        for uid, sid, gain in ((3886, 37809, 1), (4358, 38358, 3), (4125, 29253, 3)):
            with self.subTest(sid=sid):
                b, c = TrialPhaseCandidates.cast(uid, sid, version=4)
                source, other = (c.target, c.user) if sid == 38358 else (c.user, c.target)
                other.stages['atk'] = -1
                other.status['烧伤'] = 3
                self.assertEqual(trial.priority_bonus(b, c.user, sid), 0)
                if sid == 29253:
                    source.status.update(烧伤=2, 冻伤=3)
                else:
                    source.stages.update(atk=-1, spe=-3)
                before = b.snapshot()
                self.assertEqual(trial.priority_bonus(b, c.user, sid), gain)
                self.assertEqual(b.snapshot(), before)
                b.rules_version = 3
                self.assertEqual(trial.priority_bonus(b, c.user, sid), 0)

    def test_2247_last_survivor_ignores_fallen_allies_but_not_a_live_reserve(self):
        b = Battle([4911, 4950, 4586], [2724], experimental=True, rules_version=2)
        b.rules_version = 4
        u, paired, other = b.teams[0]
        other.hp = 0
        self.assertEqual(trial.priority_bonus(b, u, 38418), 0)
        paired.hp = 0
        self.assertEqual(trial.priority_bonus(b, u, 38418), 0)
        paired.reserve = None
        self.assertEqual(trial.priority_bonus(b, u, 38418), 1)

    def test_1962_1963_non_ko_purges_independently_and_skips_unverified_args(self):
        for uid, sid, keep_boost in ((13311, 38625, False), (4872, 38275, True)):
            b, c = TrialPhaseCandidates.cast(uid, sid, version=4)
            v = c.target
            v.stages.update(atk=2, spe=-2)
            v.give('先制', 2)
            trial.verdict(b, c, True)
            trial.verdict(b, replace(c, hit_muted=True), False)
            self.assertTrue(v.value('先制') and v.up)
            trial.verdict(b, c, False)
            self.assertEqual(bool(v.value('先制')), sid == 38625)
            self.assertEqual((v.up, v.down), (int(keep_boost), 1))
        b, c = TrialPhaseCandidates.cast(4872, 38275, version=4)
        c.target.give('锁回合', 2)
        c.target.stages['atk'] = 1
        trial.verdict(b, c, False)
        self.assertTrue(c.target.value('锁回合'))
        self.assertTrue(c.target.up)

    def test_38625_deferred_purge_does_not_cancel_its_own_seal(self):
        b, c = TrialPhaseCandidates.cast(13311, 38625, version=4)
        c.target.acted = True
        trial.hit(b, c)
        trial.verdict(b, c, False)
        self.assertFalse(c.target.value('封属'))
        c.target.turn += 1
        self.assertTrue(c.target.value('封属'))
        self.assertEqual(trial.covered(38625, rules_version=4)[-2:], (False, True))

    def test_1040_fatigue_or_boost_uses_one_roll_only_after_non_ko(self):
        for roll, immune, success in ((.799, False, True), (.8, False, False), (.1, True, False)):
            with self.subTest(roll=roll, immune=immune):
                b, c = TrialPhaseCandidates.cast(3577, 31847, version=4)
                if immune:
                    c.target.give('免异常', 2)
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    trial.verdict(b, replace(c, hit_muted=True), False)
                    trial.verdict(b, c, True)
                    draw.assert_not_called()
                    trial.verdict(b, c, False)
                    draw.assert_called_once_with()
                self.assertEqual(c.target.status.get('疲惫'), c.target.turn+2 if success else None)
                self.assertEqual(set(c.user.stages.values()), {0 if success else 1})

    def test_2075_non_ko_blocks_both_cleanse_and_reversal_starting_next_turn(self):
        for uid, sid, turns in ((4717, 37752, 2), (4902, 38390, 1)):
            b, c = TrialPhaseCandidates.cast(uid, sid, version=4)
            v = c.target
            trial.verdict(b, c, True)
            self.assertNotIn('锁弱化', v.effects)
            trial.verdict(b, c, False)
            self.assertFalse(v.value('锁弱化'))
            v.stages['spe'] = -2
            for _ in range(turns):
                v.turn += 1
                self.assertFalse(b.clear_stages(v, False))
                self.assertFalse(b.reverse_down(v))
            v.turn += 1
            self.assertEqual(b.reverse_down(v), {'spe': 2})

    def test_2351_non_ko_switch_lock_requires_failed_debuff(self):
        for immune in (True, False):
            b, c = TrialPhaseCandidates.cast(4000, 38423, version=4)
            v = c.target
            if immune:
                v.give('免弱化', 1)
            trial.verdict(b, c, True)
            self.assertFalse(v.down or '禁换' in v.effects)
            trial.verdict(b, c, False)
            self.assertEqual(set(v.stages.values()), {0 if immune else -1})
            for locked in (False, immune, immune, False):
                self.assertEqual(bool(v.value('禁换')), locked)
                v.turn += 1

    def test_1040_and_2351_keep_the_attack_restriction_until_verdict(self):
        for uid, sid in ((3577, 31847), (4000, 38423)):
            b, c = TrialPhaseCandidates.cast(uid, sid, [dict(uid=2724, panel={'hp': 3000})], version=4)
            u, v = c.user, c.target
            u.give('迷梦', 1)
            c = b.execute(u, sid, True)
            self.assertFalse(c.invalid or c.missed or u.temp['限制攻效'])
            del u.effects['迷梦']
            with patch.object(b.rng, 'random', return_value=.1) as draw:
                trial.verdict(b, c, False)
                draw.assert_not_called()
            self.assertFalse(v.down or '疲惫' in v.status)
            if sid == 31847:
                self.assertEqual(set(u.stages.values()), {1})
            else:
                v.turn += 1
                self.assertTrue(v.value('禁换'))

    def test_833_non_ko_heals_only_actual_percentage_damage(self):
        b, c = TrialPhaseCandidates.cast(4554, 36857, [dict(uid=2724, panel={'hp': 601})], version=4)
        u, v = c.user, c.target
        u.hp, v.cover = 100, 50
        trial.verdict(b, c, True)
        trial.verdict(b, replace(c, hit_muted=True), False)
        self.assertEqual((u.hp, v.hp, v.cover), (100, 601, 50))
        trial.verdict(b, c, False)
        self.assertEqual((u.hp, v.hp, v.cover), (250, 451, 0))
        u.give('禁疗', 1)
        trial.verdict(b, c, False)
        self.assertEqual((u.hp, v.hp), (250, 251))


class TrialHitCombinations(unittest.TestCase):
    @staticmethod
    def cast(uid, sid, **flags):
        return TrialPhaseCandidates.cast(dict(uid=uid, panel={'hp': 1200}), sid,
                                         [dict(uid=2724, panel={'hp': 1200})], version=4, **flags)

    def test_only_rule_four_covers_these_hit_rows(self):
        rows = ((37813, 1279), (30790, 907), (37324, 1199), (37815, 553), (37815, 894),
                (38455, 1111), (37136, 200), (33692, 857), (35378, 973), (38494, 1477),
                (38423, 1922), (28810, 976), (28810, 935))
        for sid, eid in rows:
            with self.subTest(sid=sid, eid=eid):
                ids = [e for e, _ in references()['skills'][str(sid)]]
                self.assertEqual([trial.covered(sid, rules_version=n)[ids.index(eid)]
                                  for n in (1, 2, 3, 4)], [False, False, False, True])

    def test_1279_907_reverse_before_invalidating_or_clearing_two_random_slots(self):
        for uid, sid, invalid, cleared in ((4732, 37813, 1, 0), (3378, 30790, 0, 2)):
            b, c = self.cast(uid, sid)
            u, v = c.user, c.target
            u.stages['atk'] = -2
            u.give('锁弱化', 1)
            with patch.object(b.rng, 'sample', wraps=b.rng.sample) as draw:
                trial.hit(b, c)
                draw.assert_not_called()
                self.assertEqual((u.stages['atk'], v.charges['技能无效']), (-2, 0))
                u.turn += 1
                trial.hit(b, c)
                if cleared:
                    draw.assert_called_once_with(list(v.pp), cleared)
            self.assertEqual((u.stages['atk'], v.charges['技能无效']), (2, invalid))
            self.assertEqual(list(v.pp.values()).count(0), cleared)

    def test_1199_successful_steal_blocks_skill_healing_for_two_turns(self):
        b, c = self.cast(4636, 37324)
        u, v = c.user, c.target
        trial.hit(b, c)
        self.assertNotIn('禁疗', v.effects)
        v.stages['spe'], v.hp = 2, 500
        trial.hit(b, c)
        self.assertEqual((u.stages['spe'], v.stages['spe']), (2, 0))
        self.assertEqual(b.heal(v, 10, skill=False), 10)
        for healed in (0, 0, 10):
            self.assertEqual(b.heal(v, 10), healed)
            v.turn += 1

    def test_553_894_critical_sleep_is_independent_of_fixed_drain(self):
        for hp, crit, immune, amount in ((500, False, False, 200), (499, True, False, 400),
                                         (501, True, True, 100)):
            b, c = self.cast(4732, 37815, crit=crit)
            u, v = c.user, c.target
            u.hp, v.hp = hp, 500
            if immune:
                v.charges['免异常'], v.resist['固定'] = 1, 50
            trial.hit(b, c)
            self.assertEqual('睡眠' in v.status, crit and not immune)
            self.assertEqual((u.hp, v.hp), (hp+amount, 500-amount))

    def test_1111_failed_control_grants_extra_damage_from_next_turn(self):
        for immune in (False, True):
            b, c = self.cast(3847, 38455)
            c.target.charges['免异常'] = int(immune)
            trial.hit(b, c)
            self.assertEqual('神游' in c.target.status, not immune)
            for bonus in (0, int(immune), int(immune), 0):
                self.assertEqual(c.user.value('额外增伤'), bonus)
                c.user.turn += 1

    def test_200_requires_target_boost_before_rolling(self):
        for roll in (.699, .7):
            b, c = self.cast(4605, 37136)
            c.user.stages['spe'] = 1
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                trial.hit(b, c)
                draw.assert_not_called()
                c.target.stages['atk'] = 1
                trial.hit(b, c)
                draw.assert_called_once_with()
            self.assertEqual('瘫痪' in c.target.status, roll < .7)

    def test_857_first_and_second_use_alternative_debuff_rates(self):
        for first, roll, immune, change in ((True, .9, False, -1), (True, .1, True, 0),
                                            (False, .499, False, -1), (False, .5, False, 0)):
            b, c = self.cast(3940, 33692)
            if immune:
                c.target.give('免弱化', 1)
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                trial.hit(b, replace(c, first=first))
                self.assertEqual(draw.call_count, int(not first))
            self.assertEqual(set(c.target.stages.values()), {change})

    def test_973_1922_require_purge_and_do_not_invalidate_the_whole_move(self):
        for uid, sid in ((4275, 35378), (4000, 38423)):
            b, c = self.cast(uid, sid)
            v = c.target
            v.give('先制', 3)
            v.give('锁回合', 1)
            trial.hit(b, c)
            self.assertFalse('沉默' in v.status or '属性命中失效' in v.effects)
            v.turn += 1
            trial.hit(b, c)
            self.assertFalse(v.value('先制') or v.value('封属') or v.charges['封属'])
            self.assertEqual('沉默' in v.status, sid == 35378)
            for active in (True, True, False):
                self.assertEqual(bool(v.value('属性命中失效')), active and sid == 38423)
                v.turn += 1

    def test_1477_either_positive_clear_drains_once_even_if_both_succeed(self):
        for own, foe in ((0, 0), (1, 0), (0, 1), (1, 1)):
            b, c = self.cast(4933, 38494)
            u, v = c.user, c.target
            u.hp, v.hp = 200, 700
            u.stages.update(atk=own, spe=-1)
            v.stages.update(atk=foe, spe=-1)
            trial.hit(b, c)
            amount = 400 if own or foe else 0
            self.assertEqual((u.hp, v.hp), (200+amount, 700-amount))
            self.assertEqual((u.up, v.up, u.down, v.down), (0, 0, 1, 1))

    def test_976_935_purge_charge_and_strict_hp_bind_are_independent(self):
        for hp, purge in ((499, True), (500, False), (501, False), (501, True)):
            b, c = self.cast(4677, 28810)
            u, v = c.user, c.target
            u.hp, v.hp = hp, 500
            if purge:
                v.give('先制', 2)
            trial.hit(b, replace(c, hit_muted=True))
            self.assertFalse(v.charges['封属'] or '束缚' in v.status)
            trial.hit(b, c)
            self.assertFalse(v.value('先制') or v.value('封属'))
            self.assertEqual(v.charges['封属'], int(purge))
            self.assertEqual('束缚' in v.status, hp > 500)


class TrialFifthV4(unittest.TestCase):
    def test_1878_only_drains_without_removable_effects(self):
        for removable, locked, amount in ((False, False, 400), (True, False, 0), (True, True, 0)):
            b, c = TrialHitCombinations.cast(3847, 38455)
            u, v = c.user, c.target
            u.hp = 100
            v.give('先制', 2, removable=removable)
            if locked:
                v.give('锁回合', 2, removable=False)
            with patch.object(b, 'purge', wraps=b.purge) as purge:
                trial.hit(b, c)
                self.assertEqual(purge.call_count, int(removable))
            self.assertEqual(bool(v.value('先制')), locked or not removable)
            self.assertEqual((u.hp, v.hp), (100+amount, 1200-amount))
        owner = dict(uid=4515, moves=[36655, 28335, 20060, 36654, 36657])
        b, c = TrialPhaseCandidates.cast(owner, 36655, [dict(uid=2724, panel={'hp': 1200})], version=4)
        trial.hit(b, c)
        self.assertEqual(c.target.hp, 900)

    def test_1880_steal_priority_and_locked_boost_are_exclusive(self):
        for boost, locked in ((0, False), (2, False), (2, True)):
            b, c = TrialHitCombinations.cast(4000, 38423)
            u, v = c.user, c.target
            v.stages['atk'] = boost
            if locked:
                v.give('锁强化', 2, removable=False)
            trial.hit(b, c)
            self.assertEqual((u.stages['atk'], v.stages['atk']), (0, boost) if locked else (boost, 0))
            for offset in range(4):
                self.assertEqual(u.value('先制'), int(not boost and offset in (1, 2)))
                self.assertEqual(u.value('增伤'), int(boost > 0 and not locked and offset == 1))
                u.turn += 1

    def test_2117_converts_only_frostbite_without_another_status_attempt(self):
        b, c = TrialHitCombinations.cast(3740, 37808)
        v = c.target
        v.status['烧伤'] = 4
        v.charges['免异常'] = 1
        trial.hit(b, c)
        self.assertEqual(v.status, {'烧伤': 4})
        v.status['冻伤'] = 5
        trial.hit(b, c)
        self.assertEqual(v.status, {'烧伤': 4, '冰封': v.turn+1})
        self.assertEqual(v.charges['免异常'], 1)
        self.assertFalse(c.user.attempts)
        b, c = TrialHitCombinations.cast(3740, 37808)
        c.target.give('先制', 1)
        trial.hit(b, c)  # 1399 first applies frostbite on a successful purge.
        self.assertEqual(c.target.status, {'冰封': c.target.turn+1})

    def test_2627_counts_positive_levels_only_up_to_fifty_percent(self):
        for atk, spe, loss in ((0, 0, 0), (2, 3, 300), (6, 4, 600), (6, 6, 600)):
            b, c = TrialHitCombinations.cast(4971, 38664)
            c.user.stages['atk'] = 6
            c.target.stages.update(atk=atk, spe=spe, acc=-3)
            c.target.hp = 800
            trial.hit(b, c)
            self.assertEqual(c.target.hp, 800-loss)

    def test_989_strict_damage_and_hp_thresholds(self):
        for damage, hp, loss in ((300, 799, 0), (299, 799, 600), (299, 800, 300), (299, 801, 300)):
            b, c = TrialHitCombinations.cast(3491, 31405, damage=damage)
            c.user.hp, c.target.hp = hp, 800
            trial.hit(b, c)
            self.assertEqual(c.target.hp, 800-loss)

    def test_1211_all_four_stage_groups_grant_at_most_one_shield(self):
        for locks in (0, 1, 4):
            b, c = TrialHitCombinations.cast(4706, 28886)
            u, v = c.user, c.target
            u.shield = 50
            for unit in (u, v):
                unit.stages.update(atk=2, spe=-1)
            for unit, key in ((u, '锁强化'), (u, '锁弱化'), (v, '锁强化'), (v, '锁弱化'))[:locks]:
                unit.give(key, 1)
            trial.hit(b, c)
            self.assertEqual((u.up, u.down, v.up, v.down), (1,)*locks+(0,)*(4-locks))
            self.assertEqual(u.shield, 50 if locks == 4 else 350)

    def test_old_rules_skip_all_six_fifth_effects(self):
        for uid, sid in ((3847, 38455), (4000, 38423), (3740, 37808),
                         (4971, 38664), (3491, 31405), (4706, 28886)):
            with self.subTest(sid=sid):
                b, c = TrialHitCombinations.cast(uid, sid, damage=299)
                b.rules_version = 3
                u, v = c.user, c.target
                u.hp, v.stages['atk'], v.status['冻伤'] = 500, 2, 5
                trial.hit(b, c)
                self.assertEqual((u.hp, v.hp, u.shield, v.stages['atk']), (500, 1200, 0, 2))
                self.assertEqual(v.status, {'冻伤': 5})


class TrialConditionalV4(unittest.TestCase):
    def test_1852_removes_own_boost_or_raises_all_stages_once(self):
        for initial, lock, expected in ((0, False, 1), (2, False, 0), (2, True, 2)):
            b, c = TrialHitCombinations.cast(4995, 29463)
            u = c.user
            u.stages['spe'] = initial
            if lock:
                u.give('锁强化', 1)
            trial.hit(b, c)
            self.assertEqual(u.stages['spe'], expected)
            self.assertEqual(u.stages['atk'], int(not initial))
            self.assertFalse(c.target.up)

    def test_1447_strict_third_threshold_and_status_immunity(self):
        for hp, immune in ((399, False), (400, False), (401, False), (401, True)):
            b, c = TrialHitCombinations.cast(4995, 38549)
            c.user.hp = hp
            if immune:
                c.target.give('免异常', 1, removable=False)
            trial.hit(b, c)
            self.assertEqual('束缚' in c.target.status, hp > 400 and not immune)

    def test_1756_failed_purge_or_blocked_sleep_seals_one_status_move(self):
        for case in ('purge', 'empty', 'locked', 'immune', 'muted'):
            b, c = TrialHitCombinations.cast(4761, 37930, hit_muted=case == 'muted')
            v = c.target
            if case != 'empty':
                v.give('先制', 1)
            if case == 'locked':
                v.give('锁回合', 1)
            if case == 'immune':
                v.charges['免异常'] = 1
            trial.hit(b, c)
            self.assertEqual(bool(v.value('先制')), case in ('locked', 'muted'))
            self.assertEqual('睡眠' in v.status, case == 'purge')
            self.assertEqual(v.charges['封属'], int(case in ('empty', 'locked', 'immune')))

    def test_2328_power_requires_acting_second_and_hit_effects(self):
        for first, muted in ((True, False), (False, True), (False, False)):
            b, c = TrialHitCombinations.cast(4808, 38055, hit_muted=muted, power=160)
            c.first = first
            trial.prepare(b, c)
            self.assertEqual(c.power, 160 if first or muted else 256)
            self.assertEqual(c.multiplier, 1)

    def test_2237_only_counts_extra_living_slots_on_an_attack(self):
        from pvp.catalog import loadout
        ids = [m.id for m in loadout(4800, experimental=True)]
        ids[0] = 38103
        b, c = TrialPhaseCandidates.cast(dict(uid=4800, moves=ids), 38103,
                                         (2724, 4950, 3740), version=4)
        _, paired, other = b.teams[1]
        for dead, expected in ((None, 260), (paired, 260), (paired.reserve, 195), (other, 130)):
            if dead:
                dead.hp = 0
            c.power = 130
            trial.prepare(b, c)
            self.assertEqual(c.power, expected)
        self.assertFalse(trial.covered(28886, rules_version=4)[-1])
        self.assertTrue(trial.covered(38103, rules_version=4)[-1])


class TrialInherentV4(unittest.TestCase):
    def test_attack_inherents_follow_learnsets_and_saved_versions(self):
        from pvp.catalog import DEFAULT, loadout
        from pvp.terms import trial_table, trigger_tag
        from pvp.trial import missing

        counts = {697: 0, 1767: 0, 1874: 0}
        for key, pet in trial_table(ranked_only=True)['pets'].items():
            uid = int(key)
            if uid in DEFAULT:
                continue
            for sid, fifth, *_ in pet['moves']:
                for index, (eid, args) in enumerate(references()['skills'][str(sid)]):
                    if eid not in counts:
                        continue
                    counts[eid] += 1
                    with self.subTest(uid=uid, sid=sid, eid=eid):
                        self.assertEqual(trigger_tag(eid), 'iconInherent')
                        self.assertEqual(args, [3, 37] if (sid, eid) == (36391, 1767) else [])
                        moves = [m.id for m in loadout(uid, experimental=True)]
                        if sid not in moves:
                            moves[4 if fifth else 0] = sid
                        owner = dict(uid=uid, moves=moves)
                        _, c = TrialPhaseCandidates.cast(owner, sid, version=4)
                        self.assertEqual(c.move.attack, sid != 29371)
                        self.assertEqual(c.move.fifth, sid == 19103)
                        for version in (1, 2, 3, 4):
                            active = version == 4 and c.move.attack and not args
                            self.assertEqual(trial.has(sid, eid, rules_version=version), active)
                            self.assertEqual(trial.covered(sid, rules_version=version)[index], active)
                            self.assertEqual(str(eid) in missing(uid, sid, rules_version=version), not active)
        self.assertEqual(counts, {697: 9, 1767: 4, 1874: 6})

    def test_rejected_rows_do_not_disable_neighbouring_effects(self):
        # 29371 is a status move. 36391's extra arguments belong to the 1767 row only.
        self.assertFalse(trial.has(29371, 697, rules_version=4))
        self.assertTrue(trial.covered(29371, rules_version=4)[-1])  # 1440
        self.assertEqual(trial.covered(36391, rules_version=4)[-2:], (True, False))
        self.assertTrue(all(trial.has(38451, eid, rules_version=4) for eid in (1767, 1874)))

    def test_inherents_reject_unverified_parameters_and_wrong_tags(self):
        entries = ((19103, 697), (37872, 1767), (37809, 1874))
        trial._plan.cache_clear()
        self.addCleanup(trial._plan.cache_clear)
        for sid, eid in entries:
            with self.subTest(sid=sid):
                rows = [[eid, [1]], [eid, [False]], [eid, None], [881, []]]
                refs = dict(skills={str(sid): rows}, conflicts={})
                with patch.object(trial, 'references', return_value=refs):
                    self.assertEqual(trial.covered(sid, rules_version=4), (False, False, False, True))
                    self.assertFalse(trial.has(sid, eid, rules_version=4))
                trial._plan.cache_clear()
                with patch.object(trial, 'trigger_tag', return_value='iconHit'):
                    index = references()['skills'][str(sid)].index([eid, []])
                    self.assertFalse(trial.has(sid, eid, rules_version=4))
                    self.assertFalse(trial.covered(sid, rules_version=4)[index])


class TrialTimedEffectsV5(unittest.TestCase):
    @staticmethod
    def cast(uid, sid, version=5, *, fifth=False):
        from pvp.catalog import loadout
        moves = [m.id for m in loadout(uid, experimental=True)]
        if sid not in moves:
            moves[4 if fifth else 0] = sid
        owner = dict(uid=uid, moves=moves, panel={'hp': 1200})
        return TrialPhaseCandidates.cast(owner, sid, [dict(uid=2724, panel={'hp': 1200})], version)

    def test_hit_rows_in_real_learnsets_and_older_versions(self):
        from pvp.catalog import DEFAULT
        from pvp.terms import trial_table, trigger_tag

        counts = dict.fromkeys((60, 164, 582, 1044, 1154, 1709), 0)
        for key, pet in trial_table(ranked_only=True)['pets'].items():
            uid = int(key)
            if uid in DEFAULT:
                continue
            for sid, fifth, *_ in pet['moves']:
                for i, (eid, args) in enumerate(references()['skills'][str(sid)]):
                    if eid not in counts:
                        continue
                    with self.subTest(uid=uid, sid=sid, eid=eid):
                        counts[eid] += 1
                        self.assertEqual(trigger_tag(eid), 'iconHit')
                        _, c = self.cast(uid, sid, fifth=fifth)
                        self.assertEqual(c.move.fifth, fifth)
                        self.assertEqual([trial.covered(sid, rules_version=n)[i] for n in range(1, 6)],
                                         [False]*4 + [True])
        self.assertEqual(counts, {60: 6, 164: 7, 582: 4, 1044: 5, 1154: 6, 1709: 5})

    def test_1709_only_heals_actual_extra_loss_after_non_ko_verdict(self):
        for hp, cover, loss, revive in ((800, 50, 250, False), (800, 300, 0, False),
                                        (90, 0, 90, False), (90, 0, 90, True)):
            b, c = self.cast(4605, 37136)
            u, v = c.user, c.target
            u.hp, v.hp, v.cover, v.resist['百分比'] = 150, hp, cover, 25
            c.damage = 123
            trial.hit(b, c)
            self.assertEqual((u.hp, v.hp), (150, hp-loss))
            if revive:
                v.hp = v.maxhp
            trial.verdict(b, c, not v.hp)
            self.assertEqual(u.hp, 150+(loss if v.hp else 0))

    def test_1709_loss_belongs_only_to_the_cast_that_dealt_it(self):
        b, c = self.cast(4605, 37136)
        c.user.hp = 100
        trial.hit(b, c)
        trial.verdict(b, replace(c), False)
        self.assertEqual(c.user.hp, 100)
        trial.verdict(b, c, False)
        trial.verdict(b, c, False)
        self.assertEqual(c.user.hp, 500)

    def test_1709_no_recovery_on_muted_hit_or_blocked_healing(self):
        for muted in (True, False):
            b, c = self.cast(3507, 36573)
            c.user.hp, c.hit_muted = 100, muted
            if not muted:
                c.user.give('禁疗', 1)
            trial.hit(b, c)
            trial.verdict(b, c, False)
            self.assertEqual((c.user.hp, c.target.hp), (100, 1200 if muted else 800))

    def test_1044_successful_steal_doubles_damage_for_next_two_turns(self):
        for boost, locked in ((0, False), (2, True), (2, False)):
            b, c = self.cast(4125, 38247)
            u, v = c.user, c.target
            v.stages['spe'] = boost
            if locked:
                v.give('锁强化', 1)
            trial.hit(b, c)
            gained = 0 if locked else boost
            self.assertEqual((u.stages['spe'], v.stages['spe']), (gained, boost-gained))
            for bonus in (0, bool(gained), bool(gained), 0):
                self.assertEqual(u.value('额外增伤'), bonus)
                u.turn += 1

    def test_582_only_a_valid_non_ko_grants_next_two_turns_of_critical_hits(self):
        b, c = self.cast(3378, 30790)
        trial.hit(b, c)
        trial.verdict(b, replace(c, hit_muted=True), False)
        trial.verdict(b, c, True)
        self.assertNotIn('必暴', c.user.effects)
        trial.verdict(b, c, False)
        for active in (False, True, True, False):
            self.assertEqual(bool(c.user.value('必暴')), active)
            c.user.turn += 1

    def test_164_defers_if_foe_acted_and_respects_chance_and_immunity(self):
        for roll, immune, later in ((.599, False, True), (.6, False, False), (.1, True, False)):
            b, c = self.cast(13311, 23686)
            u, v = c.user, c.target
            v.acted = later
            if immune:
                v.give('免异常', 2)
            trial.hit(b, c)
            self.assertNotIn('受击疲惫', u.effects)
            if later:
                self.assertFalse(u.value('受击附异常'))
                u.turn += 1
                v.turn += 1
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                b.on_attacked(v, u, 10)
                draw.assert_not_called()
                trial.on_attack(b, Cast(v, u, v.skills[12011], False, damage=10))
                draw.assert_called_once_with()
            self.assertEqual(v.status.get('疲惫'), v.turn+2 if roll < .6 and not immune else None)
            u.turn += 1
            self.assertEqual(u.value('受击附异常'), 23686)
            u.turn += 1
            self.assertFalse(u.value('受击附异常'))

    def test_60_fixed_damage_ticks_at_turn_end_including_casting_turn(self):
        for uid, sid, turns, amount in ((4649, 37391, 3, 240), (5000, 10995, 5, 30)):
            b, c = self.cast(uid, sid)
            v = c.target
            v.resist['固定'] = 50
            trial.hit(b, c)
            self.assertEqual(v.hp, 1200)
            for i in range(turns+1):
                b.end_phase()
                self.assertEqual(v.hp, 1200-min(i+1, turns)*(amount//2))
                b.turn += 1
                b.start()

    def test_1154_uses_current_hp_on_each_use_and_distinguishes_damage_kinds(self):
        for sid, turns, kind, loss in ((27067, 3, '固定', 100), (29412, 4, '百分比', 120)):
            b, c = self.cast(4004, sid)
            u, v = c.user, c.target
            v.resist[kind] = 50
            trial.hit(b, c)
            for index in range(turns+1):
                u.hp, v.hp = (701 if index == 2 else 700), (701 if index == 1 else 700)
                before = v.hp
                trial.used(b, replace(c, invalid=index == 1))
                expected = 0 if index == turns else loss*(2 if index == 1 else 1)
                self.assertEqual(v.hp, before-expected)
                u.turn += 1

    def test_missed_activation_and_rule_four_leave_no_delayed_effects(self):
        for uid, sid in ((4649, 37391), (13311, 23686), (3378, 30790),
                         (4125, 38247), (4004, 27067), (4605, 37136)):
            for version in (4, 5):
                with self.subTest(sid=sid, version=version):
                    b, c = self.cast(uid, sid, version)
                    u, v = c.user, c.target
                    v.stages['spe'], c.missed = 2, version == 5
                    trial.hit(b, c)
                    trial.used(b, c)
                    trial.verdict(b, c, False)
                    b.end_phase()
                    self.assertEqual((v.hp, v.stages['spe']), (1200, 2))
                    self.assertFalse({'额外增伤', '必暴', '圣甲气魄', '受击疲惫', '受击附异常'}.intersection(u.effects))


class TrialConditionalHitsV5(unittest.TestCase):
    def test_1530_true_damage_requires_the_enemy_to_counter_the_user(self):
        from pvp.catalog import loadout
        for uid, sid, counter, extra in ((3986, 33890, 3896, 200), (4840, 35712, 3896, 100),
                                         (4219, 35071, 4586, 200)):
            ids = [m.id for m in loadout(uid, experimental=True)]
            if sid not in ids:
                ids[0] = sid
            for version, foe, muted in ((5, counter, False), (5, 2724, False),
                                        (5, counter, True), (4, counter, False)):
                with self.subTest(sid=sid, foe=foe, muted=muted, version=version):
                    b, c = TrialPhaseCandidates.cast(dict(uid=uid, moves=ids), sid, [foe],
                                                     version, hit_muted=muted)
                    v = c.target
                    before = v.hp
                    v.resist.update(固定=50, 百分比=50)
                    trial.hit(b, c)
                    self.assertEqual(before-v.hp, extra if version == 5 and foe == counter and not muted else 0)

    cast = staticmethod(TrialTimedEffectsV5.cast)

    def test_real_hit_rows_are_skipped_through_rule_four(self):
        from pvp.catalog import DEFAULT
        from pvp.terms import trial_table, trigger_tag
        from pvp.trial import missing

        counts = dict.fromkeys((405, 453, 485, 723, 906, 963, 1010, 1066, 1209, 1327, 1450), 0)
        for key, pet in trial_table(ranked_only=True)['pets'].items():
            uid = int(key)
            if uid in DEFAULT:
                continue
            for sid, fifth, *_ in pet['moves']:
                for i, (eid, _) in enumerate(references()['skills'][str(sid)]):
                    if eid in counts:
                        counts[eid] += 1
                        with self.subTest(uid=uid, sid=sid, eid=eid):
                            _, c = self.cast(uid, sid, fifth=fifth)
                            self.assertEqual(c.move.fifth, fifth)
                            self.assertEqual(trigger_tag(eid), 'iconHit')
                            self.assertIn(str(eid), missing(uid, sid, rules_version=4))
                            self.assertTrue(trial.covered(sid, rules_version=5)[i])
        self.assertEqual(counts, {eid: 2 if eid == 1066 else 3 for eid in counts})

    def test_906_counts_actual_uses_and_caps_percent_of_opponent_max_hp(self):
        for uid, sid, amounts in ((5000, 31140, (150, 250, 350, 450, 450)),
                                  (3378, 30791, (200, 300, 400, 400))):
            b, c = TrialPhaseCandidates.cast(dict(uid=uid, panel={'hp': 700}), sid,
                                             [dict(uid=2724, panel={'hp': 1000})], version=5)
            u, v = c.user, c.target
            u.give('必中', 1)
            v.shield = 10000
            for loss in amounts:
                v.hp = 800
                b.execute(u, sid, True)
                self.assertEqual(v.hp, 800-loss)

    def test_963_requires_own_boost_and_only_drains_actual_loss(self):
        b, c = self.cast(3994, 38678)
        u, v = c.user, c.target
        u.hp, v.cover, v.stages['atk'] = 200, 50, 1
        trial.hit(b, c)
        self.assertEqual((u.hp, v.hp, v.cover), (200, 1200, 50))
        u.stages['spe'] = 1
        trial.hit(b, c)
        self.assertEqual((u.hp, v.hp, v.cover), (550, 850, 0))

    def test_1327_strict_threshold_and_shield_follow_loss_even_when_healing_blocked(self):
        # 38163 also drains 20% via 1233 on its first use.
        for uid, sid, threshold, earlier in ((4125, 38247, 300, 0), (4840, 38163, 200, 240),
                                             (3532, 38064, 100, 0)):
            for damage, loss in ((threshold, 0), (threshold-1, 350)):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                u.hp, u.shield, v.cover = 100, 20, earlier+50
                u.give('禁疗', 1)
                trial.hit(b, replace(c, damage=damage))
                # 38064 clears both shields via 1294 before the 1327 reward.
                base = 0 if sid == 38064 else 20
                self.assertEqual((u.hp, v.hp, u.shield), (100, 1200-loss, base+loss))

    def test_1450_any_low_pp_slot_including_fifth_doubles_fixed_drain_once(self):
        for uid, sid, amount, threshold in ((4618, 37203, 300, 2), (4866, 29255, 320, 3)):
            b, c = TrialPhaseCandidates.cast(dict(uid=uid, panel={'hp': 1200}), sid,
                                             [dict(uid=4605, panel={'hp': 1200})], version=5)
            u, v = c.user, c.target
            fifth = next(m.id for m in v.skills.values() if m.fifth)
            v.resist['固定'] = 50
            for low in ((), (fifth,), (fifth, 37132)):
                u.hp, v.hp = 100, 1200
                for mid in v.pp:
                    v.pp[mid] = threshold-int(mid in low)
                trial.hit(b, c)
                # 2031 synchronizes the slots before 1450 tests its threshold.
                if sid == 29255:
                    self.assertEqual(set(v.pp.values()), {5})
                loss = amount if low and sid != 29255 else amount//2
                self.assertEqual((u.hp, v.hp), (100+loss, 1200-loss))
            if sid == 29255:
                u.hp, v.hp, u.pp[sid] = 100, 1200, threshold-1
                trial.hit(b, c)
                self.assertEqual(set(v.pp.values()), {threshold-1})
                self.assertEqual((u.hp, v.hp), (100+amount, 1200-amount))

    def test_28941_removes_purgeable_locks_before_1209_counts_stages(self):
        b, c = self.cast(4717, 28941)
        u, v = c.user, c.target
        u.stages.update(atk=2, spa=-3)
        v.stages.update(spe=4, acc=-1)
        u.give('锁强化', 1)
        v.give('锁弱化', 1)
        trial.hit(b, c)
        self.assertEqual((u.up, u.down, v.up, v.down, v.hp), (0, 0, 0, 0, 1200-10*35))

    def test_1209_counts_only_cleared_positive_and_negative_levels_on_both_sides(self):
        for uid, sid, rate in ((4355, 35794, 50), (4717, 28941, 35)):
            b, c = self.cast(uid, sid)
            u, v = c.user, c.target
            u.stages.update(atk=2, spa=-3)
            v.stages.update(spe=4, acc=-1)
            # On 28941, 1139 purges ordinary timers before 1209.
            u.give('锁强化', 1, removable=False)
            v.give('锁弱化', 1, removable=False)
            trial.hit(b, c)
            self.assertEqual((u.up, u.down, v.up, v.down, v.hp), (1, 0, 0, 1, 1200-7*rate))
            trial.hit(b, c)
            self.assertEqual(v.hp, 1200-7*rate)
            u.turn += 1
            v.turn += 1
            trial.hit(b, c)
            self.assertEqual((u.up, v.down, v.hp), (0, 0, 1200-10*rate))

    def test_405_and_1066_first_strike_and_strict_damage_gate(self):
        # 30854 has both 405 (first) and 1189 (second). Only one applies.
        for uid, sid, damage, first, loss in ((3491, 14769, 0, True, 75), (3491, 14769, 0, False, 0),
                                              (3389, 30854, 0, False, 300), (3389, 30854, 0, True, 300),
                                              (3237, 30134, 300, True, 0), (3237, 30134, 299, True, 450),
                                              (4187, 34906, 299, False, 300)):
            b, c = self.cast(uid, sid)
            trial.hit(b, replace(c, damage=damage, first=first))
            self.assertEqual(c.target.hp, 1200-loss)

    def test_723_only_second_strike_drops_next_turn_priority(self):
        for uid, sid, drop in ((3941, 37240, 2), (3637, 32177, 3)):
            b, c = self.cast(uid, sid)
            v = c.target
            trial.hit(b, c)
            self.assertNotIn('降先制', v.effects)
            trial.hit(b, replace(c, first=False))
            for delta in (0, drop, 0):
                self.assertEqual(v.value('降先制'), delta)
                v.turn += 1

    def test_485_clear_heals_to_full_unless_healing_blocked(self):
        for blocked in (True, False):
            b, c = self.cast(3637, 32178)
            u, v = c.user, c.target
            u.hp, v.stages['spe'] = 123, -2
            trial.hit(b, c)
            self.assertEqual(u.hp, 123)
            v.stages['atk'] = 2
            if blocked:
                u.give('禁疗', 1)
            trial.hit(b, c)
            self.assertEqual((u.hp, v.up, v.down), (123 if blocked else 1200, 0, 1))

    def test_1010_clear_grants_ordinary_bonus_from_next_turn(self):
        for uid, sid, bonuses in ((3541, 31664, (0, 1.5, 0)), (3437, 31114, (0, 1, 1, 0))):
            b, c = self.cast(uid, sid, fifth=sid == 31664)
            v = c.target
            v.stages['spd'] = 2
            v.give('锁强化', 1)
            trial.hit(b, c)
            self.assertNotIn('增伤', c.user.effects)
            v.turn += 1
            trial.hit(b, c)
            self.assertFalse(v.up)
            for bonus in bonuses:
                self.assertEqual(c.user.value('增伤'), bonus)
                c.user.turn += 1

    def test_453_clear_is_required_and_status_immunity_does_not_restore_boosts(self):
        for uid, sid, status in ((4355, 16767, '烧伤'), (3741, 14106, '疲惫'), (3507, 16275, '睡眠')):
            b, c = self.cast(uid, sid)
            v = c.target
            trial.hit(b, c)
            self.assertFalse(v.status)
            v.stages['spe'], v.charges['免异常'] = 2, 1
            trial.hit(b, replace(c, hit_muted=True))
            self.assertTrue(v.up)
            trial.hit(b, c)
            self.assertFalse(v.up or v.status)
            v.stages['spe'] = 1
            trial.hit(b, c)
            self.assertIn(status, v.status)


class TrialRecurringV5(unittest.TestCase):
    def cast(self, uid, sid, eid, args):
        from pvp.terms import trigger_tag
        index = references()['skills'][str(sid)].index([eid, args])
        self.assertEqual(trigger_tag(eid), 'iconHit')
        self.assertEqual([trial.covered(sid, rules_version=n)[index] for n in (4, 5)], [False, True])
        return TrialTimedEffectsV5.cast(uid, sid)

    def test_1067_checks_hp_on_every_use_and_drains_only_below_half(self):
        for uid, sid, divisor in ((3724, 26391, 3), (4618, 28648, 2), (4187, 27500, 3)):
            with self.subTest(sid=sid):
                b, c = self.cast(uid, sid, 1067, [4, divisor, 2, 3])
                u, v = c.user, c.target
                u.hp = 600
                v.maxhp = v.hp = 900
                trial.hit(b, c)
                self.assertEqual(u.hp, 600)
                trial.used(b, c)
                self.assertEqual((u.hp, v.hp), (600+1200//divisor, 900))
                for cover, loss in ((40, 260), (300, 0), (0, 300), (0, 0)):
                    u.turn += 1
                    u.hp, v.cover = 599, cover
                    before = v.hp
                    trial.used(b, c)
                    self.assertEqual((u.hp, v.hp), (599+loss, before-loss))

    def test_762_recalculates_missing_hp_at_turn_end_including_casting_turn(self):
        for uid, sid, turns, rate in ((4853, 38208, 2, 50), (3847, 33206, 3, 50), (4800, 38104, 3, 65)):
            with self.subTest(sid=sid):
                b, c = self.cast(uid, sid, 762, [turns, rate])
                u = c.user
                u.hp = 500
                trial.hit(b, c)
                trial.used(b, c)
                self.assertEqual(u.hp, 500)
                u.hp = 199
                for index in range(turns+1):
                    before = u.hp
                    trial.turn_end(b, u, c.target)
                    gain = (1200-before)*rate//100 if index < turns else 0
                    self.assertEqual(u.hp, before+gain)
                    u.turn += 1

    def test_448_uses_six_stages_and_runs_independently_of_433(self):
        for uid, sid, turns in ((4586, 28532, 4), (4717, 37752, 2), (3237, 16960, 1)):
            with self.subTest(sid=sid):
                b, c = self.cast(uid, sid, 448, [turns]+[-1]*6)
                u, v = c.user, c.target
                if sid == 37752:
                    v.give('免弱化', 1)
                trial.hit(b, c)
                self.assertFalse(u.up or v.down)
                for index in range(turns+1):
                    trial.turn_end(b, u, v)
                    ticks = min(index+1, turns)
                    self.assertEqual(set(u.stages.values()), {ticks if sid == 37752 else 0})
                    self.assertEqual(set(v.stages.values()), {int(sid == 37752)-ticks})
                    u.turn += 1
                    v.turn += 1

    def test_448_cannot_outlast_a_restricted_hit_but_433_still_boosts_the_user(self):
        b, c = TrialTimedEffectsV5.cast(4717, 37752)
        u, v = c.user, c.target
        u.give('迷梦', 1)
        result = b.execute(u, c.id, True)
        self.assertFalse(result.invalid or result.missed or u.temp['限制攻效'])
        del u.effects['迷梦']
        for n in (1, 2):
            trial.turn_end(b, u, v)
            self.assertEqual((set(u.stages.values()), v.down), ({n}, 0))
            u.turn += 1
            v.turn += 1

    def test_blocked_boost_or_healing_does_not_cancel_the_other_side_of_turn_end(self):
        b, c = TrialTimedEffectsV5.cast(4717, 37752)
        c.user.give('禁止强化', 1)
        trial.hit(b, c)
        b.end_phase()
        self.assertEqual((c.user.up, c.target.down), (0, 6))
        b, c = TrialTimedEffectsV5.cast(4853, 38208)
        c.user.hp = 200
        c.user.give('禁疗', 1)
        trial.hit(b, c)
        b.end_phase()
        self.assertEqual(c.user.hp, 200)
        b.turn += 1
        b.start()
        b.end_phase()
        self.assertEqual(c.user.hp, 700)

    def test_old_rules_muted_activation_and_purge_skip_later_ticks(self):
        for uid, sid in ((4586, 28532), (4853, 38208), (4187, 27500)):
            for version, muted in ((4, False), (5, True), (5, False)):
                with self.subTest(sid=sid, version=version, muted=muted):
                    b, c = TrialTimedEffectsV5.cast(uid, sid, version)
                    u, v = c.user, c.target
                    u.hp, c.hit_muted = 200, muted
                    trial.hit(b, c)
                    if version == 5 and not muted:
                        self.assertTrue(b.purge(u))
                    trial.used(b, c)
                    trial.turn_end(b, u, v)
                    self.assertEqual((u.hp, v.hp, v.down), (200, 1200, 0))


class TrialEngineClausesV5(unittest.TestCase):
    """Pass the actual bearer, skill and argument to each engine entry point."""

    attack = {13178: 4942, 33950: 3994, 37883: 4749}
    healing = {33206: (3847, 3, 50), 36386: (4468, 1, 100),
               37094: (4600, 3, 100), 37557: (4677, 3, 30)}
    falls = {67: {10778: (3941, 3), 30791: (3378, 2), 34598: (4126, 3), 36389: (4468, 3)},
             840: {30955: (3407, 3), 33208: (3847, 3), 34900: (4186, 3), 37295: (4186, 2)}}

    @staticmethod
    def cast(uid, sid, version=5):
        from pvp.catalog import skill
        fifth = skill(uid, sid, experimental=True).fifth
        return TrialTimedEffectsV5.cast(uid, sid, version, fifth=fifth)

    def test_bindings_use_the_actual_slots_and_only_the_new_rule(self):
        from pvp.terms import trigger_tag
        from pvp.trial import missing
        for eid, source in ((195, self.attack), (761, self.healing), *self.falls.items()):
            self.assertEqual(trigger_tag(eid), 'iconInherent' if eid == 195 else 'iconHit')
            for sid, spec in source.items():
                with self.subTest(sid=sid):
                    uid, *args = [spec] if eid == 195 else spec
                    _, c = self.cast(uid, sid)
                    self.assertTrue(c.move.attack)
                    row = references()['skills'][str(sid)].index([eid, args])
                    for version in (5, 4, 3, 2, 1, 5):
                        self.assertEqual(trial.covered(sid, rules_version=version)[row], version == 5)
                        self.assertEqual(trial.has(sid, eid, rules_version=version), version == 5 and eid == 195)
                        self.assertEqual(str(eid) in missing(uid, sid, rules_version=version), version != 5)

    def test_wrong_tags_unseen_args_and_unreviewed_sources_stay_out(self):
        from pvp.terms import trigger_tag
        self.addCleanup(trial._plan.cache_clear)
        for sid, eid, wrong in ((13178, 195, [1]), (36386, 761, [3, 30]),
                                (30791, 67, [3]), (30955, 840, [2])):
            raw = references()['skills'][str(sid)]
            args, = (a for code, a in raw if code == eid)
            with self.subTest(sid=sid), patch.dict(references()['skills'], {
                    str(sid): [[eid, wrong]], '10008': [[eid, args]]}):
                trial._plan.cache_clear()
                self.assertEqual(trial.covered(sid, rules_version=5), (False,))
                self.assertEqual(trial.covered(10008, rules_version=5), (False,))
            with patch.object(trial, 'trigger_tag', return_value=(
                    'iconHit' if trigger_tag(eid) == 'iconInherent' else 'iconInherent')):
                trial._plan.cache_clear()
                self.assertFalse(trial.covered(sid, rules_version=5)[raw.index([eid, args])])
            trial._plan.cache_clear()

    def test_761_follows_recipient_turns_and_cleansing(self):
        for sid, (uid, turns, percent) in self.healing.items():
            for late in (False, True):
                with self.subTest(sid=sid, late=late):
                    b, c = self.cast(uid, sid)
                    u, v = c.user, c.target
                    v.acted = late
                    trial.hit(b, replace(c, hit_muted=True))
                    trial.hit(b, replace(c, missed=True))
                    self.assertNotIn('受疗降低', v.effects)
                    trial.hit(b, c)
                    self.assertNotIn('受疗降低', u.effects)
                    self.assertEqual(v.value('受疗降低'), 0 if late else percent)
                    v.turn += int(late)
                    self.assertEqual(v.value('受疗降低'), percent)
                    v.turn += turns-1
                    self.assertEqual(v.value('受疗降低'), percent)
                    v.turn += 1
                    self.assertFalse(v.value('受疗降低'))
                    v.acted = False
                    trial.hit(b, c)
                    self.assertTrue(b.purge(v))
                    self.assertNotIn('受疗降低', v.effects)

    def test_only_a_confirmed_ko_marks_the_target_side_once(self):
        for eid, sources in self.falls.items():
            name = 'reduce_next_entry_hp_fraction' if eid == 67 else 'drain_next_entry'
            for sid, (uid, denominator) in sources.items():
                with self.subTest(sid=sid):
                    b, c = self.cast(uid, sid)
                    with patch.object(b, name, create=True, return_value=True) as grant:
                        trial.hit(b, c)
                        trial.verdict(b, c, False)
                        if c.target.hp:
                            trial.verdict(b, c, True)  # A stale KO after revival cannot grant entry effects.
                        c.target.hp = 0
                        for flags in ({'invalid': True}, {'missed': True}, {'hit_muted': True}):
                            trial.verdict(b, replace(c, **flags), True)
                        b.rules_version = 4
                        trial.verdict(b, c, True)
                        grant.assert_not_called()
                        b.rules_version = 5
                        trial.verdict(b, c, True)
                        grant.assert_called_once_with(c.target, denominator)
                        grant.return_value = False
                        trial.verdict(b, c, True)
                    events = [row for row in b.ledger.report(b)['rules'] if row.get('seerapi') ==
                              [dict(effect_id=eid, args=[denominator])]]
                    self.assertEqual([row['triggered'] for row in events], [False, False, True, False])

    def test_actual_engine_defense_and_recovery_when_rule_five_is_available(self):
        from pvp import attack_rules
        from pvp.state import CURRENT_RULES
        for version in range(4, min(5, CURRENT_RULES)+1):
            for sid, uid in self.attack.items():
                _, c = self.cast(uid, sid, version)
                offense, defense = ('spa', 'spd') if c.move.special else ('atk', 'def')
                for stage in (-2, 0, 2):
                    c.target.stages[defense] = stage
                    c.hit_muted = True
                    _, value = attack_rules.stats(c, offense, defense, rules_version=version)
                    self.assertEqual(value, c.target.stat(defense, ignore_boost=version == 5))
                    self.assertEqual(c.target.stages[defense], stage)
            for sid, (uid, _, percent) in self.healing.items():
                b, c = self.cast(uid, sid, version)
                trial.hit(b, c)
                c.target.hp = 1
                self.assertEqual(b.heal(c.target, 100), 100-percent if version == 5 else 100)

    def test_actual_verdict_then_entry_when_rule_five_is_available(self):
        from pvp.state import CURRENT_RULES
        for version in range(4, min(CURRENT_RULES, 5)+1):
            for sid, uid in ((30791, 3378), (37295, 4186)):
                b = Battle([dict(uid=uid, panel={'hp': 2000})],
                           [3389, dict(uid=3022, soul=395, advanced=True, panel={'hp': 1200})],
                           experimental=True, rules_version=version, seed=1)
                u, v = b.front(0), b.front(1)
                u.hp, v.hp = 100, 1
                c = b.execute(u, sid, True)
                self.assertFalse(v.hp)
                b.verdict(c)
                before = u.hp
                b.resolve_ko()
                incoming = b.front(1)
                self.assertEqual(incoming.hp, 600 if version == 5 else 1200)
                self.assertEqual(incoming.maxhp, 600 if version == 5 and sid == 30791 else 1200)
                self.assertEqual(u.hp-before, 600 if version == 5 and sid == 37295 else 0)


class TrialInherentAttacksV5(unittest.TestCase):
    sources = {494: {35288: 4258, 36130: 4421, 36696: 4329, 37917: 4765, 38676: 3994},
               1750: {35664: 4329, 38677: 3994}, 2554: {38492: 4933, 38493: 4933, 38494: 4933},
               1508: {34590: 4125, 35796: 4355, 37881: 4749}}

    def test_verified_inherents_ignore_hit_suppression_and_preserve_stages(self):
        from pvp import attack_rules, registry
        from pvp.state import CURRENT_RULES
        from pvp.terms import trigger_tag
        for eid, sources in self.sources.items():
            self.assertEqual(trigger_tag(eid), 'iconInherent')
            for sid, uid in sources.items():
                with self.subTest(sid=sid, eid=eid):
                    b, c = TrialEngineClausesV5.cast(uid, sid)
                    u, v = c.user, c.target
                    c.hit_muted = True
                    i = references()['skills'][str(sid)].index([eid, []])
                    for version in (5, 4, 3, 2, 1, 5):
                        self.assertEqual(trial.covered(sid, rules_version=version)[i], version == 5)
                        self.assertEqual(registry.trial_attack_has(c, eid, rules_version=version), version == 5)
                    if CURRENT_RULES < 5:
                        continue
                    self.assertFalse(registry.trial_attack_has(replace(c, bonus=True), eid, rules_version=5))
                    if eid == 1508:
                        u.give('必中', 1)
                        v.charges['免攻'] = 1
                        self.assertTrue(b.execute(u, sid, True).pierce)
                        self.assertEqual(v.charges['免攻'], 1)
                        self.assertTrue(b.execute(u, sid, False).blocked)
                        continue
                    offense, defense = ('spa', 'spd') if c.move.special else ('atk', 'def')
                    u.stages.update(atk=2 if eid == 2554 else -2, spa=-2)
                    v.stages[defense] = 2
                    before = u.stages.copy(), v.stages.copy()
                    a, d = attack_rules.stats(c, offense, defense, rules_version=5)
                    expected = u.stat('atk') + u.stat('spa') if eid == 2554 else (
                        u.base[offense] if eid == 1750 else u.stat(offense))
                    self.assertEqual((a, d), (expected, v.base[defense] if eid == 494 else v.stat(defense)))
                    self.assertEqual((u.stages, v.stages), before)

    def test_foreign_rows_nonempty_parameters_and_wrong_sprite_are_not_active(self):
        self.addCleanup(trial._plan.cache_clear)
        for eid, sources in self.sources.items():
            sid = next(iter(sources))
            with patch.dict(references()['skills'], {str(sid): [[eid, [1]]], '10008': [[eid, []]]}):
                trial._plan.cache_clear()
                self.assertEqual(trial.covered(sid, rules_version=5), (False,))
                self.assertEqual(trial.covered(10008, rules_version=5), (False,))
            with patch.object(trial, 'trigger_tag', return_value='iconHit'):
                trial._plan.cache_clear()
                self.assertFalse(trial.has(sid, eid, rules_version=5))
            trial._plan.cache_clear()


class TrialExtraDispatchV5(unittest.TestCase):
    """Install only synthetic providers. A source ID here confers no real coverage."""

    def setUp(self):
        from pvp.trial import missing
        modules = patch.object(trial, 'EXTRAS', ())
        modules.start()
        self.addCleanup(modules.stop)
        for cache in (trial._plan, missing):
            cache.cache_clear()
            self.addCleanup(cache.cache_clear)

    @staticmethod
    def provider(sid, eid, phase, callback, **overrides):
        from types import SimpleNamespace
        from pvp.terms import trigger_tag
        args, = (tuple(a) for code, a in references()['skills'][str(sid)] if code == eid)
        expected = sid, eid, args
        attrs = dict(TAGS={eid: trigger_tag(eid)},
                     compile_clause=lambda *row: phase if row == expected else None)
        if isinstance(phase, str):
            attrs[phase] = callback
        return SimpleNamespace(**{**attrs, **overrides})

    @staticmethod
    def install(*providers):
        trial.EXTRAS = providers
        trial._plan.cache_clear()

    def test_hit_runs_in_source_order_with_ledger_and_without_older_versions(self):
        from pvp.trial import missing
        calls = []

        def callback(b, c, eid, args):
            calls.append((c.id, eid, args, bool(c.user.value('锁强化'))))
            return False

        self.install(self.provider(27723, 1727, 'hit', callback))
        for version in (1, 2, 3, 4, 5):
            b, c = TrialTimedEffectsV5.cast(4275, 27723, version)
            self.assertEqual('1727' in missing(4275, c.id, rules_version=version), version < 5)
            for flag in ('hit_muted', 'invalid', 'missed'):
                trial.hit(b, replace(c, **{flag: True}))
            self.assertFalse(calls)
            trial.hit(b, c)
            self.assertEqual(len(calls), int(version == 5))
        self.assertEqual(calls, [(27723, 1727, (80, 30, 1, 100), False)])
        self.assertTrue(c.user.value('锁强化'))
        rows = [r for r in b.ledger.report(b)['rules'] if r.get('seerapi')]
        self.assertEqual([r['seerapi'][0]['effect_id'] for r in rows], [191, 1727, 1683, 1684])
        self.assertFalse(rows[1]['triggered'])
        trial.hit(b, replace(c, hit_muted=True, bypass=True))
        self.assertEqual(len(calls), 2)
        b, c = fixture(27723)
        b.rules_version = 5
        trial.hit(b, c)
        self.assertEqual(len(calls), 2)

    def test_priority_invalid_prepare_and_verdict_use_separate_phases(self):
        from unittest.mock import Mock
        priority, invalid, prepare, verdict = (Mock(return_value=v) for v in (1, True, True, False))
        self.install(self.provider(34592, 1080, 'priority', priority),
                     self.provider(37218, 2126, 'invalid', invalid),
                     self.provider(34594, 985, 'prepare', prepare),
                     self.provider(34592, 1131, 'verdict', verdict))
        for version in (1, 2, 3, 4, 5):
            b, c = TrialTimedEffectsV5.cast(4125, 34592, version)
            self.assertEqual(trial.priority_bonus(b, c.user, c.id), int(version == 5))
            self.assertEqual(priority.call_count, int(version == 5))
            if version == 5:
                priority.assert_called_once_with(b, c.user, c.id, 1080, ())
            for flag in ('hit_muted', 'invalid', 'missed'):
                trial.verdict(b, replace(c, **{flag: True}), False)
            verdict.assert_not_called()
            trial.verdict(b, c, True)
            self.assertEqual(verdict.call_count, int(version == 5))
            if version == 5:
                verdict.assert_called_once_with(b, c, 1131, (100, 300, 200, 400), True)
            b, c = TrialTimedEffectsV5.cast(4622, 37218, version)
            trial.used(b, c)
            trial.used(b, replace(c, missed=True))
            invalid.assert_not_called()
            trial.used(b, replace(c, invalid=True))
            self.assertEqual(invalid.call_count, int(version == 5))
            b, c = TrialTimedEffectsV5.cast(4126, 34594, version)
            trial.prepare(b, replace(c, hit_muted=True))
            prepare.assert_not_called()
            trial.prepare(b, c)
            self.assertEqual(prepare.call_count, int(version == 5))
            if version == 5:
                prepare.assert_called_once_with(b, c, 985, (2,))

    def test_rejects_missing_callbacks_unreviewed_phases_tags_and_ambiguous_owners(self):
        def callback(*_):
            self.fail('an incomplete or ambiguous handler must never dispatch')

        valid = self.provider(34594, 985, 'hit', callback)
        for modules in ((valid, valid), (self.provider(34594, 985, 'hit', None),),
                        (self.provider(34594, 985, 'hit', callback, TAGS=None),),
                        (self.provider(34594, 985, 'hit', callback, TAGS={985: 'iconInherent'}),),
                        (self.provider(34594, 985, 'priority', callback),),
                        (self.provider(34594, 985, 'invalid', callback),),
                        (self.provider(34594, 985, 'unsupported', callback),),
                        (self.provider(34594, 985, ('hit', 'prepare'), callback),),
                        (self.provider(34594, 985, 'hit', callback, compile_clause=None),)):
            self.install(*modules)
            self.assertEqual(trial.covered(34594, rules_version=5), (True, False, True))
        for phase in ('prepare', 'verdict'):
            self.install(self.provider(27723, 1727, phase, callback))
            self.assertFalse(trial.covered(27723, rules_version=5)[1])
        self.install(self.provider(34594, 1568, 'hit', callback))
        b, c = TrialTimedEffectsV5.cast(4126, 34594)
        trial.prepare(b, c)
        trial.hit(b, c)
        self.assertTrue(c.ignore_shield)

    def test_inherent_preparation_still_runs_when_only_hit_effects_are_muted(self):
        from unittest.mock import Mock
        callback = Mock(return_value=True)
        self.install(self.provider(35377, 1639, 'prepare', callback))
        b, c = TrialTimedEffectsV5.cast(4275, 35377)
        c.hit_muted = True
        trial.prepare(b, c)
        callback.assert_called_once_with(b, c, 1639, ())
        self.assertTrue(trial.has(35377, 1639, rules_version=5))
        self.assertFalse(trial.has(35377, 1639, rules_version=4))

    def test_refuses_bad_source_integers_conflicts_and_the_ignored_hp_clause(self):
        valid = self.provider(34594, 985, 'hit', lambda *_: True)
        self.install(valid)
        for row in ([985, [2.0]], [985.0, [2]], [985, [False]], [985, [1]], [985, []],
                    [985, (2,)], [985, [2], []]):
            with self.subTest(row=row), patch.dict(references()['skills'], {'34594': [row]}):
                trial._plan.cache_clear()
                self.assertEqual(trial.covered(34594, rules_version=5), (False,))
        with patch.dict(references()['conflicts'], {'34594': True}):
            trial._plan.cache_clear()
            self.assertFalse(any(trial.covered(34594, rules_version=5)))
        self.install(self.provider(31273, 777, 'hit', lambda *_: True))
        with patch.dict(references()['skills'], {'31273': [[777, [True]]]}):
            self.assertEqual(trial.covered(31273, rules_version=5), (False,))
        self.install(valid)
        valid.compile_clause = lambda *_: 'hit'
        with patch.dict(references()['skills'], {'36141': [[985, [2]]]}):
            self.assertEqual(trial.covered(36141, rules_version=5), (False,))
        self.install(self.provider(37742, 883, 'hit', lambda *_: True))
        index = references()['skills']['37742'].index([883, [20, 100]])
        self.assertFalse(trial.covered(37742, rules_version=5)[index])

    def test_complete_event_sets_compile_once_without_activating_callbacks(self):
        from unittest.mock import Mock
        b, c = TrialTimedEffectsV5.cast(4126, 34594)
        events = ('before_opponent_damage', 'after_damage', 'reflect_status', 'after_ko', 'allow_zero_pp', 'use',
                  'enemy_heal', 'segment_hit', 'status_removed',
                  'before_guard', 'before_damage', 'lethal_damage',
                  'enter', 'start', 'finish', 'turn_end', 'after_turn', 'leave', 'action_end',
                  'defeated', 'enemy_entry', 'used', 'missed', 'after_attack', 'on_attack',
                  'opponent_use', 'opponent_used', 'damage_bonus', 'incoming_damage',
                  'shield_broken', 'boosts_cleared', 'purged', 'status_immunity')
        self.assertEqual(trial.EXTRA_EVENTS, frozenset(events))
        callbacks = {name: Mock(return_value=True) for name in ('hit', *events)}
        self.install(self.provider(c.id, 985, ('hit', *events), None, **callbacks))
        self.assertEqual(trial.covered(c.id, rules_version=5), (True, True, True))
        self.assertEqual([phase for phase, _ in trial._plan(c.id, 5).events], list(events))
        before = b.snapshot(), b.rng.getstate()
        for phase in events:
            (sid, extra), = trial.listeners(c.user, phase, 5)
            self.assertEqual((sid, extra.eid, extra.args), (c.id, 985, (2,)))
            self.assertIs(extra.callback, callbacks[phase])
            callbacks[phase].assert_not_called()
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        trial.hit(b, c)
        callbacks['hit'].assert_called_once_with(b, c, 985, (2,))

    def test_rejects_incomplete_multi_stage_handlers_as_a_whole(self):
        from unittest.mock import Mock
        callback = Mock(return_value=True)
        b, c = TrialTimedEffectsV5.cast(4126, 34594)
        for spec in ((), ['hit'], ('hit', 'hit'), ('hit', 'used', 'used'),
                     ('hit', []), ('hit', 'typo'), ('hit', 'invalid'), ('hit', 'leave'),
                     ('prepare', 'priority'), ('priority', 'used'), ('used',), 'used'):
            with self.subTest(spec=spec):
                self.install(self.provider(c.id, 985, spec, callback, hit=callback, prepare=callback,
                                           priority=callback, invalid=callback, used=callback, typo=callback))
                self.assertFalse(trial.covered(c.id, rules_version=5)[1])
                self.assertEqual(tuple(trial.listeners(c.user, 'used', 5)), ())
                trial.hit(b, c)
                callback.assert_not_called()
        self.install(self.provider(c.id, 985, ('hit', 'priority'), None,
                                   hit=callback, priority=lambda *_: 2))
        self.assertEqual(trial.priority_bonus(b, c.user, c.id), 2)
        self.assertEqual(tuple(trial.listeners(c.user, 'priority', 5)), ())

    def test_listeners_obey_slots_then_source_order_and_do_not_filter_departures(self):
        def callback(*_):
            self.fail('listeners must only enumerate')

        owner = dict(uid=4125, moves=[34592, 30749, 27344, 34590, 34593])
        b, c = TrialPhaseCandidates.cast(owner, 34592, version=5)
        self.install(self.provider(30749, 750, 'used', callback),
                     self.provider(34592, 1132, ('hit', 'used'), None, hit=callback, used=callback),
                     self.provider(34592, 1131, ('hit', 'used'), None, hit=callback, used=callback),
                     self.provider(34592, 1080, 'used', callback))
        c.user.hp = 0
        expected = [(34592, 1080), (34592, 1131), (34592, 1132), (30749, 750)]
        self.assertEqual([(s, item.eid) for s, item in trial.listeners(c.user, 'used', 5)], expected)
        for version in (1, 2, 3, 4):
            self.assertFalse(tuple(trial.listeners(c.user, 'used', version)))
            self.assertFalse(trial._plan(c.id, version).events)
        _, standard = fixture(34592)
        standard.user.skills[34592] = c.move
        self.assertFalse(tuple(trial.listeners(standard.user, 'used', 5)))
        self.assertFalse(tuple(trial.listeners(c.user, 'unknown', 5)))
        self.assertFalse(tuple(trial.listeners(b.front(1), 'used', 5)))

    def test_inherent_event_limits_and_compound_tag_keep_unverified_rows_out(self):
        def callback(*_):
            return True

        for phase in ('used', 'missed', 'damage_bonus', 'enter', 'after_turn', 'hit'):
            self.install(self.provider(34592, 1080, phase, callback))
            accepted = phase in ('used', 'missed', 'damage_bonus', 'enter')
            self.assertEqual(trial.covered(34592, rules_version=5)[0], accepted)
            self.assertEqual(trial.has(34592, 1080, rules_version=5), accepted)
        self.install(self.provider(37087, 2079, ('prepare', 'priority'), None,
                                   prepare=callback, priority=callback))
        index = references()['skills']['37087'].index([2079, []])
        self.assertFalse(trial.covered(37087, rules_version=5)[index])


class TrialLatePhasesV5(unittest.TestCase):
    cast = staticmethod(TrialEngineClausesV5.cast)
    costs = {28297: (4502, 574), 28384: (4532, 574), 23975: (2724, 753, 5),
             25861: (3512, 753, 5), 23976: (2724, 754, 2)}
    casts = {24639: (2987, 128, 1), 35913: (4377, 128, 1), 37392: (4649, 128, 1)}
    pp = {28834: (4677, 1655, 3, 0, 2), 29197: (4840, 1655, 3, 1, 1),
          29345: (4444, 1655, 4, 1, 1), 36657: (4515, 1655, 5, 1, 1)}
    recovery = {28334: (4515, 1909, 100, 50), 28335: (4515, 1909, 100, 50),
                28586: (4600, 1909, 100, 50)}
    status = {28441: (4554, 2068, 100, 6), 29211: (3739, 2068, 100, 8),
              38228: (4861, 2068, 100, 16)}

    def test_all_sources_require_exact_shapes_tags_and_versions(self):
        from pvp.terms import trigger_tag
        self.addCleanup(trial._plan.cache_clear)
        for group in (self.costs, self.casts, self.pp, self.recovery, self.status):
            for sid, (uid, eid, *args) in group.items():
                with self.subTest(sid=sid):
                    _, c = self.cast(uid, sid)
                    self.assertEqual(c.id, sid)
                    i = references()['skills'][str(sid)].index([eid, args])
                    self.assertEqual(trigger_tag(eid), 'iconHit')
                    self.assertEqual([trial.covered(sid, rules_version=v)[i] for v in (5, 1, 2, 3, 4)],
                                     [True, False, False, False, False])
                    with patch.dict(references()['skills'], {str(sid): [[eid, args+[1]]]}):
                        trial._plan.cache_clear()
                        self.assertEqual(trial.covered(sid, rules_version=5), (False,))
                    with patch.object(trial, 'trigger_tag', return_value='iconInherent'):
                        trial._plan.cache_clear()
                        self.assertFalse(trial.covered(sid, rules_version=5)[i])
                    trial._plan.cache_clear()

    def test_sacrifice_is_one_atomic_call_only_on_effective_hits(self):
        for sid, (uid, eid, *args) in self.costs.items():
            with self.subTest(sid=sid):
                b, c = self.cast(uid, sid)
                with patch.object(b, 'sacrifice_with_effect', create=True, return_value=False) as retire:
                    for flag in ('missed', 'invalid', 'hit_muted'):
                        trial.hit(b, replace(c, **{flag: True}))
                    b.rules_version = 4
                    trial.hit(b, c)
                    retire.assert_not_called()
                    b.rules_version = 5
                    trial.hit(b, c)
                    retire.assert_called_once_with(c.user, eid, *args)
                    self.assertEqual(c.user.hp, c.user.maxhp)
                    self.assertFalse(b.ledger.report(b)['rules'][-1]['triggered'])

    def test_sacrifice_uses_the_actual_engine_when_activated(self):
        from pvp.state import CURRENT_RULES
        for version in range(4, min(5, CURRENT_RULES)+1):
            for sid, (uid, eid, *args) in self.costs.items():
                with self.subTest(version=version, sid=sid):
                    _, template = self.cast(uid, sid)
                    b = Battle([dict(uid=uid, moves=list(template.user.skills)), 4422], [2724],
                               experimental=True, rules_version=version, audit=True)
                    u = b.front(0)
                    b.execute(u, sid, True)
                    self.assertEqual(u.hp, 0 if version == 5 else u.maxhp)
                    if version == 5:
                        if eid == 574:
                            self.assertEqual(b.party[0]['下招必先必中'], 1)
                            self.assertEqual(b.party[0]['下次命中必暴'], 1)
                        elif eid == 753:
                            self.assertEqual(b.party[1]['全队封属截止'], b.turn+5)
                        else:
                            self.assertEqual(b.party[0]['后继必先必暴必中'], 2)
                        b.resolve_ko()
                        self.assertEqual(b.front(0).uid, 4422)
                        if eid == 754:
                            for key in ('必先', '必暴', '必中'):
                                self.assertEqual(b.front(0).value(key), 1)

    def test_128_timed_conversion_never_uses_charges(self):
        for sid, (uid, *_) in self.casts.items():
            for late in (False, True):
                with self.subTest(sid=sid, late=late):
                    b, c = self.cast(uid, sid)
                    u = c.user
                    c.target.acted = late
                    trial.hit(b, replace(c, hit_muted=True))
                    self.assertNotIn('攻击转化', u.effects)
                    trial.hit(b, c)
                    self.assertEqual(u.charges['攻击转化'], 0)
                    self.assertEqual(bool(u.value('攻击转化')), not late)
                    u.turn += int(late)
                    self.assertTrue(u.value('攻击转化'))
                    u.turn += 1
                    self.assertFalse(u.value('攻击转化'))
                    trial.hit(b, c)
                    b.purge(u)
                    self.assertNotIn('攻击转化', u.effects)

    def test_1655_checks_the_whole_kit_including_the_fifth_after_each_turn(self):
        for sid, (uid, _, turns, loss, gain) in self.pp.items():
            with self.subTest(sid=sid):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                trial.hit(b, c)
                for index in range(turns+1):
                    for mid in u.pp:
                        u.pp[mid] = 0
                    for mid in v.pp:
                        v.pp[mid] = 2
                    trial.turn_end(b, u, v)
                    self.assertEqual(set(u.pp.values()), {0})
                    self.assertEqual(set(v.pp.values()), {2})
                    trial.after_turn(b, u, v)
                    self.assertEqual(set(u.pp.values()), {gain if index < turns else 0})
                    self.assertEqual(set(v.pp.values()), {2-loss if index < turns else 2})
                    u.turn += 1
                    v.turn += 1

    def test_1655_cannot_trigger_after_purge_or_from_an_unowned_source(self):
        for sid, (uid, *_) in self.pp.items():
            b, c = self.cast(uid, sid)
            u, v = c.user, c.target
            trial.hit(b, c)
            b.purge(u)
            u.pp[sid] = 0
            trial.after_turn(b, u, v)
            self.assertEqual(u.pp[sid], 0)
            u.give('回合后恢复PP', 2, next(mid for mid in self.pp if mid not in u.skills))
            trial.after_turn(b, u, v)
            self.assertEqual(u.pp[sid], 0)

    def test_1909_measures_before_assignment_and_repeats_once_above_half(self):
        for sid, (uid, *_) in self.recovery.items():
            for value in (599, 600, 601, 1200):
                with self.subTest(sid=sid, value=value):
                    b, c = self.cast(uid, sid)
                    u, v = c.user, c.target
                    u.give('禁疗', 2)
                    u.hp = value
                    trial.hit(b, replace(c, invalid=True))
                    self.assertEqual(u.hp, value)
                    trial.hit(b, c)
                    self.assertEqual(u.hp, 1200)
                    u.hp = 17
                    b.purge(u)
                    trial.turn_end(b, u, v)
                    self.assertEqual(u.hp, 17)
                    trial.after_turn(b, u, v)
                    self.assertEqual(u.hp, 1200 if value > 600 else 17)
                    u.hp = 20
                    trial.after_turn(b, u, v)
                    self.assertEqual(u.hp, 20)

    def test_2068_only_failed_status_defers_one_purge(self):
        for sid, (uid, *_) in self.status.items():
            for immune in (False, True):
                with self.subTest(sid=sid, immune=immune):
                    b, c = self.cast(uid, sid)
                    u, v = c.user, c.target
                    status = {28441: '害怕', 29211: '睡眠', 38228: '流血'}[sid]
                    if immune:
                        v.charges['免异常'] = 1
                    v.give('先制', 2)
                    trial.hit(b, c)
                    self.assertEqual(status in v.status, not immune)
                    self.assertTrue(v.value('先制'))
                    b.purge(u)
                    trial.turn_end(b, u, v)
                    self.assertTrue(v.value('先制'))
                    trial.after_turn(b, u, v)
                    self.assertEqual(bool(v.value('先制')), not immune)
                    v.give('先制', 2)
                    trial.after_turn(b, u, v)
                    self.assertTrue(v.value('先制'))

    def test_after_turn_skips_inactive_users_and_older_rules(self):
        for uid, sid in ((4600, 28586), (4554, 28441), (4840, 29197)):
            for reason in ('early', 'leave', 'ko', 'old'):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                v.charges['免异常'] = 1
                trial.hit(b, replace(c, missed=reason == 'early'))
                if reason == 'leave':
                    u.reset_field()
                if reason == 'old':
                    b.rules_version = 4
                u.hp = 0 if reason == 'ko' else 1
                u.pp[sid] = 0
                v.give('先制', 2)
                before = b.snapshot()
                trial.after_turn(b, u, v)
                self.assertEqual(before, b.snapshot())

    def test_engine_calls_after_turn_only_after_conditions(self):
        from pvp.state import CURRENT_RULES
        for version in range(4, min(5, CURRENT_RULES)+1):
            b, c = self.cast(4600, 28586, version)
            u, v = c.user, c.target
            trial.hit(b, c)
            u.hp = 900
            if version >= 5:
                self.assertFalse(b.inflict(v, u, '沉默'))  # First charge of 2109.
            self.assertTrue(b.inflict(v, u, '沉默'))
            b.finish_conditions(with_hooks=True)
            self.assertEqual(u.hp, 1200 if version == 5 else 750)


class TrialIncomingV5(unittest.TestCase):
    cast = staticmethod(TrialEngineClausesV5.cast)
    rows = {
        164: {22586: (3491, 3, 30, 8), 23686: (13311, 2, 60, 7), 24299: (3637, 3, 100, 6),
              25035: (3507, 3, 100, 15), 25255: (4861, 3, 100, 8),
              27680: (4258, 4, 100, 2), 28658: (4622, 4, 100, 2)},
        1188: {26031: (3577, 3, 7, 3), 26194: (3637, 3, 7, 3), 26922: (3941, 3, 23, 3),
               27047: (3994, 3, 0, 3), 27066: (4004, 3, 0, 3)},
        1322: {26810: (3896, 3, 100, 19, 1), 27900: (4344, 3, 100, 2, 1)},
    }

    def test_reactions_require_the_observed_shapes_and_expire(self):
        from pvp.terms import status_name
        self.addCleanup(trial._plan.cache_clear)
        for eid, rows in self.rows.items():
            for sid, (uid, *args) in rows.items():
                with self.subTest(sid=sid):
                    i = references()['skills'][str(sid)].index([eid, args])
                    self.assertEqual([trial.covered(sid, rules_version=n)[i] for n in (5, 4, 3, 2, 1)],
                                     [True, False, False, False, False])
                    b, c = self.cast(uid, sid)
                    u, v = c.user, c.target
                    trial.hit(b, c)
                    strike = Cast(v, u, v.skills[12011], False, hit_muted=True, damage=0)
                    with patch.object(b.rng, 'random', return_value=.01):
                        trial.on_attack(b, strike)
                        status = status_name(args[1 if eid == 1188 else 2])
                        self.assertEqual(v.status.get(status), v.turn+2)
                        v.status.clear()
                        u.turn += args[0]
                        trial.on_attack(b, strike)
                        self.assertFalse(v.status)
                    with patch.dict(references()['skills'], {str(sid): [[eid, args[:-1]]]}):
                        trial._plan.cache_clear()
                        self.assertEqual(trial.covered(sid, rules_version=5), (False,))
                    trial._plan.cache_clear()

    def test_reactions_exclude_invalid_missed_non_attacks_and_retired_sources(self):
        for sid, uid in ((23686, 13311), (26194, 3637), (27900, 4344)):
            b, c = self.cast(uid, sid)
            u, v = c.user, c.target
            trial.hit(b, c)
            for flag in ('missed', 'invalid', 'bonus'):
                trial.on_attack(b, Cast(v, u, v.skills[12011], False, **{flag: True}))
            trial.on_attack(b, Cast(v, u, v.skills[23977], False))
            b.rules_version = 4
            trial.on_attack(b, Cast(v, u, v.skills[12011], False))
            b.rules_version = 5
            b.purge(u)
            trial.on_attack(b, Cast(v, u, v.skills[12011], False))
            self.assertFalse(u.attempts)
            self.assertFalse(v.status)

    def test_1188_drains_only_if_status_failed_and_heals_actual_loss(self):
        for sid, (uid, *_) in self.rows[1188].items():
            for immune in (False, True):
                with self.subTest(sid=sid, immune=immune):
                    b, c = self.cast(uid, sid)
                    u, v = c.user, c.target
                    trial.hit(b, c)
                    u.hp, v.hp = 100, 1200
                    v.resist['百分比'] = 25
                    v.charges['免异常'] = int(immune)
                    trial.on_attack(b, Cast(v, u, v.skills[12011], True))
                    self.assertEqual((u.hp, v.hp), (400, 900) if immune else (100, 1200))
                    self.assertEqual(bool(v.status), not immune)

    def test_1322_weakens_every_stage_on_failure_unless_protected(self):
        for sid, (uid, *_) in self.rows[1322].items():
            for protected in (False, True):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                trial.hit(b, c)
                v.charges['免异常'] = 1
                if protected:
                    v.give('免弱化', 1)
                trial.on_attack(b, Cast(v, u, v.skills[12011], False))
                self.assertFalse(v.status)
                self.assertEqual(set(v.stages.values()), {0 if protected else -1})

    def test_27066_blocks_first_attack_before_later_reactions_when_engine_enabled(self):
        from pvp.state import CURRENT_RULES
        for version in range(4, min(5, CURRENT_RULES)+1):
            b, c = self.cast(4004, 27066, version)
            u, v = c.user, c.target
            trial.hit(b, c)
            self.assertTrue(b.execute(v, 12011, False).invalid)
            self.assertFalse(v.status)
            v.give('必中', 1)
            self.assertFalse(b.execute(v, 12011, False).invalid)
            self.assertEqual('麻痹' in v.status, version == 5)

    def test_1959_purge_status_or_double_after_guard_checks(self):
        for uid, sid, status in ((4329, 36696, '睡眠'), (4942, 38524, '冰封')):
            for purgable, immune in ((False, False), (True, False), (True, True)):
                with self.subTest(sid=sid, purgable=purgable, immune=immune):
                    b, c = self.cast(uid, sid)
                    u, v = c.user, c.target
                    if purgable:
                        v.give('先制', 1)
                    if immune:
                        v.charges['免异常'] = 1
                    for flag in ('invalid', 'missed', 'hit_muted'):
                        self.assertEqual(trial.before_damage(b, replace(c, **{flag: True})), 1)
                    self.assertEqual(bool(v.value('先制')), purgable)
                    self.assertFalse(u.attempts)
                    success = purgable and not immune
                    self.assertEqual(trial.before_damage(b, c), 1 if success else 2)
                    self.assertFalse(v.value('先制'))
                    self.assertEqual(status in v.status, success)
                    self.assertEqual(u.attempts, [(status, 1)] if purgable else [])
                    trial.hit(b, c)
                    self.assertEqual(len(u.attempts), int(purgable))
                    self.assertEqual(c.multiplier, 1)

    def test_1949_copies_positive_stages_before_the_purge_without_stealing(self):
        for positive, blocked in ((True, False), (True, True), (False, False)):
            b, c = self.cast(4329, 36696)
            u, v = c.user, c.target
            v.stages.update(atk=2 if positive else 0, spa=-2)
            if blocked:
                u.give('禁止强化', 2)
            original = v.stages.copy()
            self.assertEqual(trial.before_damage(b, c), 2)
            copied = positive and not blocked
            self.assertEqual(u.stages['atk'], 2 if copied else 0)
            self.assertEqual(u.stages['spa'], 0)
            self.assertEqual(u.charges['免异常'], 2 if copied else 0)
            self.assertEqual(v.stages, original)
            rules = b.ledger.report(b)['rules']
            self.assertEqual([r['seerapi'][0]['effect_id'] for r in rules if r.get('seerapi')], [1949, 1959])

    def test_1949_is_not_reported_when_the_1959_dispatch_is_unavailable(self):
        self.addCleanup(trial._plan.cache_clear)
        for bad in ([100, 15], [100, 8.0], [100], [100, 8, 1]):
            with patch.dict(references()['skills'], {'36696': [[1949, [2]], [1959, bad]]}):
                trial._plan.cache_clear()
                self.assertEqual(trial.covered(36696, rules_version=5), (False, False))
                self.assertFalse(trial.has(36696, 1959, rules_version=5))


class TrialOpponentUseV5(unittest.TestCase):
    cases = {1165: ((3407, 25584), (4586, 28534), (4861, 38225)),
             716: ((4258, 27639), (4258, 27681), (4765, 29043)),
             663: ((3954, 26950), (4712, 28935), (4765, 37906)),
             2060: ((4765, 29043), (4605, 37135)), 1717: ((4258, 27681), (4358, 27933))}

    @staticmethod
    def response(uid, sid, attack, late=False):
        b, c = TrialEngineClausesV5.cast(uid, sid)
        u, v = c.user, c.target
        v.acted = late
        trial.hit(b, c)
        v.acted = False
        v.status.clear()
        m = next(m for m in v.skills.values() if m.attack == attack)
        return b, u, v, Cast(v, u, m, not late)

    def test_reviewed_markers_are_bound_to_their_source_and_expire_from_the_next_eligible_action(self):
        for eid, cases in self.cases.items():
            for uid, sid in cases:
                with self.subTest(eid=eid, sid=sid):
                    i, args = next((i, a) for i, (e, a) in enumerate(references()['skills'][str(sid)]) if e == eid)
                    for version in (5, 4, 3, 2, 1, 5):
                        self.assertEqual(trial.covered(sid, rules_version=version)[i], version == 5)
                    for late in (False, True):
                        b, u, v, c = self.response(uid, sid, True, late)
                        key = trial._USE_KEYS[eid]
                        self.assertEqual(u.value(key), 0 if late else sid)
                        u.turn += int(late) + args[0] - 1
                        self.assertEqual(u.value(key), sid)
                        u.turn += 1
                        self.assertFalse(u.value(key))
                        before = b.snapshot(), b.rng.getstate()
                        trial.on_opponent_use(b, c)
                        self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_1165_mutes_status_hits_only_and_1717_reduces_damage_only_on_following_turns(self):
        for eid, key in ((1165, '属性命中失效'), (1717, '攻击伤害减少')):
            for uid, sid in self.cases[eid]:
                for eligible in (False, True):
                    b, u, v, c = self.response(uid, sid, (eid == 1165) == eligible)
                    _, turns, *amount = next(a for e, a in references()['skills'][str(sid)] if e == eid)
                    trial.on_opponent_use(b, replace(c, invalid=True, missed=True, hit_muted=True))
                    for turn in range(turns+2):
                        expected = (amount or [1])[0] if eligible and 1 <= turn <= turns else 0
                        self.assertEqual(v.value(key), expected)
                        self.assertFalse(v.value('封属'))
                        self.assertFalse(v.value('封攻'))
                        v.turn += 1

    def test_716_samples_one_slot_once_even_when_the_sampled_pp_is_already_zero(self):
        for uid, sid in self.cases[716]:
            for empty in (False, True):
                b, u, v, c = self.response(uid, sid, True)
                target = next(iter(v.pp))
                if empty:
                    v.pp[target] = 0
                before = dict(v.pp)
                with patch.object(b.rng, 'sample', return_value=[target]) as sample:
                    trial.on_opponent_use(b, c)
                    sample.assert_called_once_with(list(before), 1)
                self.assertEqual(v.pp, before | {target: 0})
                self.assertEqual(bool(next(rule for rule in reversed(b.ledger.report(b)['rules'])
                                           if rule.get('source_skill') == sid)['triggered']), not empty)

    def test_663_control_survives_the_cast_and_2060_uses_the_actual_heal_on_failure(self):
        for uid, sid, status in ((3954, 26950, '烧伤'), (4712, 28935, '诅咒'), (4765, 37906, '麻痹')):
            b, u, v, c = self.response(uid, sid, True)
            trial.on_opponent_use(b, c)
            self.assertEqual(v.status[status], v.turn + (1 if status == '烧伤' else 2))
        for uid, sid, status in ((4765, 29043, '麻痹'), (4605, 37135, '睡眠')):
            for immune, remaining in ((False, 800), (True, 800), (True, 10), (True, 0)):
                b, u, v, c = self.response(uid, sid, False)
                u.hp = u.maxhp - remaining
                if immune:
                    v.give('免异常', 1)
                v.resist['百分比'] = 50
                trial.on_opponent_use(b, c)
                gain = min(remaining, u.maxhp//3) if immune else 0
                self.assertEqual(status in v.status, not immune)
                self.assertEqual((u.hp, v.hp), (u.maxhp - remaining + gain, v.maxhp - gain//2))

    def test_use_responses_skip_missed_sources_removed_markers_bonus_and_replaced_bearers(self):
        for eid, cases in self.cases.items():
            uid, sid = cases[0]
            for reason in ('purge', 'bonus', 'old', 'dead', 'entry', 'source', 'standard'):
                b, u, v, c = self.response(uid, sid, eid in (1165, 716, 663))
                if reason == 'purge':
                    b.purge(u)
                elif reason == 'old':
                    b.rules_version = 4
                elif reason == 'bonus':
                    c.bonus = True
                elif reason == 'dead':
                    v.hp = 0
                elif reason == 'entry':
                    v.entries += 1
                elif reason == 'source':
                    u.give(trial._USE_KEYS[eid], 1, 10008)
                else:
                    u.trial_only = False
                before = b.snapshot(), b.rng.getstate(), list(b.log)
                trial.on_opponent_use(b, c)
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.log), before)
            b, c = TrialEngineClausesV5.cast(uid, sid)
            for flags in (dict(invalid=True), dict(missed=True), dict(hit_muted=True)):
                trial.hit(b, replace(c, **flags))
                self.assertFalse(c.user.value(trial._USE_KEYS[eid]))


class TrialDamageBonusesV5(unittest.TestCase):
    cases = {1808: ((4586, 36998), (4921, 38452)), 2073: ((4861, 38228), (4902, 38390)),
             1686: ((4599, 37083), (4808, 38054))}

    def test_1808_adds_ordinary_damage_and_only_dispels_on_hit(self):
        for uid, sid in self.cases[1808]:
            for removable, locked in ((False, False), (True, False), (True, True)):
                b, c = TrialEngineClausesV5.cast(uid, sid)
                v = c.target
                v.give('必中', 2, removable=removable)
                if locked:
                    v.give('锁回合', 1, removable=False)
                before = b.snapshot(), b.rng.getstate()
                self.assertEqual(trial.damage_bonus(b, c), int(removable))
                self.assertEqual(c.multiplier, 1)
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)
                trial.hit(b, replace(c, hit_muted=True))
                self.assertTrue(v.value('必中'))
                trial.hit(b, c)
                self.assertEqual(bool(v.value('必中')), locked or not removable)

    def test_36998_purges_a_removable_lock_before_872_checks_for_boosts(self):
        for version in (4, 5):
            b, c = TrialEngineClausesV5.cast(4586, 36998, version)
            u, v = c.user, c.target
            v.stages['atk'] = 2
            v.give('锁强化', 1)
            trial.hit(b, c)
            self.assertEqual(bool(v.value('锁强化')), version == 4)
            self.assertEqual((u.stages['atk'], v.stages['atk']), (2, 0) if version == 5 else (0, 2))
            self.assertEqual(bool(v.value('封属')), version == 5)

    def test_2073_counts_distinct_ailments_without_including_turn_effects(self):
        for uid, sid in self.cases[2073]:
            b, c = TrialEngineClausesV5.cast(uid, sid)
            c.target.give('必中', 2)
            self.assertEqual(trial.damage_bonus(b, c), 0)
            c.target.status.update(冻伤=2, 烧伤=3)
            self.assertEqual(trial.damage_bonus(b, c), 1)
            c.target.status['烧伤'] += 1
            self.assertEqual(trial.damage_bonus(b, c), 1)
            self.assertEqual(c.multiplier, 1)

    def test_1686_first_and_hp_comparisons_have_separate_multipliers(self):
        for uid, sid, ordinary, extra in ((4599, 37083, 1, 1.5), (4808, 38054, .6, 1.4)):
            for first in (False, True):
                for difference in (-1, 0, 1):
                    b, c = TrialEngineClausesV5.cast(uid, sid)
                    c.user.hp, c.target.hp = 500, 500 + difference
                    c.first, c.multiplier = first, 1.25
                    for _ in range(2):
                        self.assertEqual(trial.damage_bonus(b, c), ordinary if first else 0)
                        self.assertEqual(c.multiplier, 1.25)
                    trial.prepare(b, c)
                    self.assertAlmostEqual(c.multiplier, 1.25*(extra if difference > 0 else 1))
                    before = b.snapshot(), b.rng.getstate(), list(b.log), vars(c).copy()
                    for _ in range(2):
                        self.assertEqual(trial.damage_bonus(b, c), ordinary if first else 0)
                    self.assertEqual((b.snapshot(), b.rng.getstate(), b.log, vars(c)), before)

    def test_1686_extra_multiplier_is_skipped_on_bonus_invalid_or_suppressed_hits(self):
        for uid, sid in self.cases[1686]:
            for version in (4, 5):
                b, c = TrialEngineClausesV5.cast(uid, sid, version)
                c.user.hp = 1
                for flags in (dict(bonus=True), dict(invalid=True), dict(missed=True), dict(hit_muted=True)):
                    copy = replace(c, **flags)
                    trial.prepare(b, copy)
                    self.assertEqual(copy.multiplier, 1)
                trial.prepare(b, c)
                self.assertEqual(c.multiplier > 1, version == 5)

    def test_wrong_parameters_and_sources_cannot_attach_on_use_or_damage_handlers(self):
        self.addCleanup(trial._plan.cache_clear)
        for eid, cases in (self.cases | TrialOpponentUseV5.cases).items():
            _, sid = cases[0]
            args = next(a for code, a in references()['skills'][str(sid)] if code == eid)
            wrong = args[:-1] + [args[-1] + 1]
            with patch.dict(references()['skills'], {str(sid): [[eid, wrong]], '10008': [[eid, args]]}):
                trial._plan.cache_clear()
                for mid in (sid, 10008):
                    plan = trial._plan(mid, 5)
                    self.assertEqual(plan.flags, (False,))
                    self.assertFalse(plan.opponent_use or plan.damage or plan.hits)
            with patch.object(trial, 'trigger_tag', return_value='iconInherent'):
                trial._plan.cache_clear()
                plan = trial._plan(sid, 5)
                self.assertFalse(plan.opponent_use or plan.damage)
            trial._plan.cache_clear()

    def test_old_battle_hit_suppression_and_bonus_action_cannot_gain_damage(self):
        for eid, cases in self.cases.items():
            for uid, sid in cases:
                b, c = TrialEngineClausesV5.cast(uid, sid)
                c.target.give('必中', 1)
                c.target.status['烧伤'] = 2
                c.user.hp = 1
                i = next(i for i, (e, a) in enumerate(references()['skills'][str(sid)]) if e == eid)
                for version in (1, 2, 3, 4, 5):
                    self.assertEqual(trial.covered(sid, rules_version=version)[i], version == 5)
                    b.rules_version = version
                    for flags in (dict(hit_muted=True), dict(invalid=True), dict(missed=True), dict(bonus=True)):
                        copy = replace(c, **flags)
                        self.assertEqual(trial.damage_bonus(b, copy), 0)
                        self.assertEqual(copy.multiplier, 1)
                    self.assertEqual(trial.damage_bonus(b, c) > 0, version == 5)


class TrialSigilsV5(unittest.TestCase):
    rows = {2062: (36851, ()), 2063: (28441, ()), 2064: (28442, ()), 2065: (36856, ()),
            2066: (36857, (3,)), 2067: (28441, (3, 100, 40, 1)),
            2077: (28442, (5, 280, 2, 180)), 2078: (36856, (280,))}

    @classmethod
    def clause(cls, eid, version=5):
        sid, args = cls.rows[eid]
        b, c = TrialEngineClausesV5.cast(4554, sid, version)
        return b, c, lambda: trial._cast_effect(b, c, eid, args)

    def test_4554_bindings_require_exact_parameters(self):
        self.addCleanup(trial._plan.cache_clear)
        for eid, (sid, args) in self.rows.items():
            with self.subTest(sid=sid, eid=eid):
                row = references()['skills'][str(sid)].index([eid, list(args)])
                for version in (5, 4, 3, 2, 1, 5):
                    self.assertEqual(trial.covered(sid, rules_version=version)[row], version == 5)
                self.assertIn((eid, args), trial._plan(sid, 5).hits)
                with patch.dict(references()['skills'], {str(sid): [[eid, [*args, 1]]], '10008': [[eid, list(args)]]}):
                    trial._plan.cache_clear()
                    self.assertFalse(trial.covered(sid, rules_version=5)[0])
                    self.assertFalse(trial.covered(10008, rules_version=5)[0])
                trial._plan.cache_clear()

    def test_2063_and_2064_change_form_only_on_valid_hits(self):
        for eid in (2063, 2064):
            for version in (4, 5):
                b, c, _ = self.clause(eid, version)
                u = c.user
                u.memory['形态'] = int(eid == 2063)
                for flags in (dict(invalid=True), dict(missed=True), dict(hit_muted=True)):
                    trial.hit(b, replace(c, **flags))
                    self.assertEqual(u.memory['形态'], int(eid == 2063))
                trial.hit(b, c)
                self.assertEqual(u.memory['形态'], int(eid == (2064 if version == 5 else 2063)))

    def test_2065_holy_draws_distinct_slots_and_dark_seals_for_two_eligible_turns(self):
        for form in (0, 1):
            for acted in (False, True):
                b, c, fire = self.clause(2065)
                u, v = c.user, c.target
                u.memory['形态'], v.acted = form, acted
                state = b.rng.getstate()
                self.assertTrue(fire())
                self.assertEqual(state == b.rng.getstate(), bool(form))
                self.assertEqual(sum(not pp for pp in v.pp.values()), 0 if form else 2)
                self.assertEqual(v.value('封属'), form*(not acted))
                v.turn += int(acted)+1
                self.assertEqual(v.value('封属'), form)
                v.turn += 1
                self.assertFalse(v.value('封属'))

    def test_2062_both_conditions_one_failure_or_neither(self):
        for timed, up, locked, expected in (
                (True, True, False, (0, 0, 238)), (True, False, False, (1, 1, 0)),
                (False, True, False, (1, 1, 0)), (True, False, True, (0, 0, 238)),
                (False, True, True, (0, 0, 238)), (False, False, False, (1, 1, 0))):
            with self.subTest(timed=timed, up=up, locked=locked):
                b, c, fire = self.clause(2062)
                v = c.target
                v.memory.update(圣诰=int(not timed), 邪诲=int(not up))
                if timed:
                    v.give('必中', 1)
                if up:
                    v.stages['atk'] = 2
                if locked:
                    v.give('锁回合' if timed else '免弱化', 1, removable=False)
                fire()
                self.assertEqual((v.memory['圣诰'], v.memory['邪诲'], v.maxhp-v.hp), expected)
                self.assertEqual(v.stages['atk'], (2 if locked else -2) if up else 0)
                self.assertEqual(bool(v.value('必中')), timed and locked)
                self.assertEqual(bool(v.value('湮灭')), bool(expected[2]))

    def test_2066_consumes_one_pair_per_packet_and_stops_on_death(self):
        for holy, dark, hp, expected in ((0, 3, 900, 0), (3, 1, 900, 1), (3, 3, 900, 3), (2, 3, 238, 1)):
            b, c, fire = self.clause(2066)
            v = c.target
            v.hp = hp
            v.memory.update(圣诰=holy, 邪诲=dark, 圣诰已触发=min(1, holy), 邪诲已触发=min(2, dark))
            v.give('受疗降低', 3, 50, removable=False)
            fire()
            self.assertEqual(v.hp, hp - expected*238)
            self.assertEqual((v.memory['圣诰'], v.memory['邪诲']), (holy-expected, dark-expected))
            self.assertEqual((v.memory['圣诰已触发'], v.memory['邪诲已触发']),
                             (max(0, min(1, holy)-expected), max(0, min(2, dark)-expected)))
            b.purge(v)
            self.assertEqual(bool(v.value('湮灭')), bool(expected))
            v.turn += 1
            self.assertFalse(v.value('湮灭'))
            self.assertEqual(v.value('受疗降低'), 50)

    def test_2067_natural_expiry_recovers_all_but_purge_and_renewal_do_not(self):
        for mode in ('expire', 'purge', 'renew', 'late'):
            b, c, fire = self.clause(2067)
            u, v = c.user, c.target
            u.hp = 1
            b.pp(u, -1)
            v.acted = mode == 'late'
            fire()
            self.assertEqual(bool(u.value('闪避攻击')), not v.acted)
            u.turn += int(v.acted)
            self.assertTrue(u.value('闪避攻击'))
            if mode == 'purge':
                b.purge(u)
            trial.after_turn(b, u, v)
            u.turn += 2
            if mode == 'renew':
                fire()
            trial.after_turn(b, u, v)
            ready = mode in ('expire', 'late')
            self.assertEqual(u.hp, u.maxhp if ready else 1)
            self.assertEqual(all(n == u.skills[mid].pp for mid, n in u.pp.items()), ready)
            u.hp = 1
            trial.after_turn(b, u, v)
            self.assertEqual(u.hp, 1)

    def test_2078_counts_actual_loss_and_adds_opposite_sigil_only_below_180(self):
        for form in (0, 1):
            for cover in (0, 100, 101, 280):
                b, c, fire = self.clause(2078)
                u, v = c.user, c.target
                u.hp, v.cover = 100, cover
                u.memory['形态'] = form
                fire()
                self.assertEqual((u.hp, v.hp), (380-cover, 920+cover))
                self.assertEqual(v.memory[('邪诲', '圣诰')[form]], int(cover > 100))
                self.assertFalse(v.memory[('圣诰', '邪诲')[form]])

    def test_2077_uses_current_form_and_hp_and_checks_loss_before_true_damage(self):
        for hp, cover, loss in ((600, 0, 280), (599, 0, 560), (600, 100, 180), (600, 101, 179)):
            b, c, fire = self.clause(2077)
            u, v = c.user, c.target
            fire()
            u.hp, v.cover = hp, cover
            u.memory['形态'] = 1
            u.turn += 1
            trial.on_use(b, replace(c, bonus=True))
            self.assertEqual(v.hp, 1200)
            trial.on_use(b, c)
            self.assertEqual((u.hp, v.hp), (hp+loss, 1200-loss-180*(loss < 180)))
            self.assertEqual(v.memory['邪诲'], int(loss < 180))
            b.purge(u)
            before = b.snapshot()
            trial.on_use(b, c)
            self.assertEqual(b.snapshot(), before)

    def test_sigil_counts_are_capped_and_one_body_cannot_pay_the_same_pair_twice(self):
        b, c, fire = self.clause(2078)
        u, v = c.user, c.target
        v.memory.update(圣诰=1, 邪诲=3)
        v.cover = 300
        fire()
        self.assertEqual(v.memory['邪诲'], 3)
        sid, args = self.rows[2066]
        for _ in range(2):
            trial._cast_effect(b, replace(c, move=u.skills[sid]), 2066, args)
        self.assertEqual((v.hp, v.memory['圣诰'], v.memory['邪诲']), (962, 0, 2))

    def test_sigil_sources_do_not_grant_recovery_or_drain_in_old_or_replaced_stays(self):
        for reason in ('old', 'other', 'moved'):
            b, c, fire = self.clause(2077)
            u, v = c.user, c.target
            fire()
            if reason == 'old':
                b.rules_version = 4
            elif reason == 'other':
                u.give('圣邪吸取', 5, 28441)
            else:
                u.entries += 1
            before = b.snapshot(), b.rng.getstate()
            trial.on_use(b, c)
            self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        b, c, fire = self.clause(2067)
        u, v = c.user, c.target
        u.hp = 50
        fire()
        u.turn += 2
        b.rules_version = 4
        trial.after_turn(b, u, v)
        self.assertEqual(u.hp, 50)

    def test_2059_counts_only_its_own_immunities_and_drains_fixed_damage_with_resistance(self):
        for uid, sid, points in ((4554, 28441, 200), (4622, 28659, 200), (4872, 29269, 99)):
            for version in (4, 5):
                b, c = TrialEngineClausesV5.cast(uid, sid, version)
                u, v = c.user, c.target
                u.charges['免异常'] = 2
                trial.hit(b, c)
                u.hp, v.hp = 10, 1200
                v.resist['固定'] = 50
                for index in range(3):
                    success = version == 5 and index < 2
                    self.assertEqual(trial.spend_status_guard(b, u, v, '石化'), success)
                    loss = (points//2)*min(index+1, 2) if version == 5 else 0
                    self.assertEqual((u.hp, v.hp), (10+loss, 1200-loss))
                    self.assertEqual(u.charges['免异常'], 2)
                self.assertFalse(u.charges['免异常吸取'])
                self.assertFalse(u.charges['免异常吸取来源'])

    def test_2059_rejects_wrong_sources_dead_and_inactive_bearers(self):
        for reason in ('wrong', 'dead', 'old', 'standard'):
            b, c = TrialEngineClausesV5.cast(4554, 28441)
            u, v = c.user, c.target
            trial.hit(b, c)
            if reason == 'wrong':
                u.charges['免异常吸取来源'] = 28659
            elif reason == 'dead':
                u.hp = 0
            elif reason == 'old':
                b.rules_version = 4
            else:
                u.trial_only = False
            before = b.snapshot(), b.rng.getstate()
            self.assertFalse(trial.spend_status_guard(b, u, v, '麻痹'))
            self.assertEqual((b.snapshot(), b.rng.getstate()), before)


class TrialHitPenaltiesV5(unittest.TestCase):
    rows = {1776: ((4364, 35842, 2), (4840, 38161, 2), (4947, 38541, 2)),
            2145: ((4125, 29253, 2), (4677, 37556, 2), (4933, 38492, 2), (4947, 38539, 1)),
            2228: ((3994, 29539, 3, 60), (4000, 38420, 2, 80)),
            2348: ((4800, 29149),)}

    def test_all_ten_penalties_require_their_original_hit_rows(self):
        self.addCleanup(trial._plan.cache_clear)
        for eid, sources in self.rows.items():
            for uid, sid, *args in sources:
                i = references()['skills'][str(sid)].index([eid, args])
                with self.subTest(sid=sid, eid=eid):
                    for version in (5, 4, 3, 2, 1, 5):
                        self.assertEqual(trial.covered(sid, rules_version=version)[i], version == 5)
                    b, c = TrialEngineClausesV5.cast(uid, sid)
                    u, v = c.user, c.target
                    u.status['烧伤'], v.hp, v.stages['atk'] = 3, 100, 3
                    before = b.snapshot(), b.rng.getstate()
                    for flags in (dict(missed=True), dict(invalid=True), dict(hit_muted=True)):
                        trial.hit(b, replace(c, **flags))
                    self.assertEqual((b.snapshot(), b.rng.getstate()), before)
                    with patch.dict(references()['skills'], {str(sid): [[eid, args+[1]]], '10008': [[eid, args]]}):
                        trial._plan.cache_clear()
                        self.assertEqual(trial.covered(sid, rules_version=5), (False,))
                        self.assertEqual(trial.covered(10008, rules_version=5), (False,))
                    trial._plan.cache_clear()

    def test_1776_requires_a_successful_steal_and_preserves_the_status_move(self):
        for uid, sid, turns in self.rows[1776]:
            for blocked, late in (('none', False), ('locked', False), ('banned', False),
                                  ('success', False), ('success', True)):
                b, c = TrialEngineClausesV5.cast(uid, sid)
                u, v = c.user, c.target
                v.acted = late
                v.stages['atk'] = 0 if blocked == 'none' else 2
                if blocked == 'locked':
                    v.give('锁强化', 1)
                if blocked == 'banned':
                    u.give('禁止强化', 1)
                changed = trial._cast_effect(b, c, 1776, (turns,))
                success = blocked == 'success'
                self.assertEqual(bool(changed), success)
                self.assertEqual(u.stages['atk'], 2 if success else 0)
                self.assertFalse(v.value('封攻'))
                for turn in range(4):
                    self.assertEqual(bool(v.value('攻击失效')), success and int(late) <= turn < turns+int(late))
                    v.turn += 1

    def test_2145_depends_on_cleanse_even_against_immunity_and_reflection(self):
        for uid, sid, turns in self.rows[2145]:
            for mode in ('none', 'normal', 'immune', 'reflect', 'later'):
                b, c = TrialEngineClausesV5.cast(uid, sid)
                u, v = c.user, c.target
                if mode != 'none':
                    u.status.update(烧伤=u.turn+2, 冻伤=u.turn+3)
                if mode == 'immune':
                    v.give('免异常', 1)
                elif mode == 'reflect':
                    v.give('弹控', 1)
                v.acted = mode == 'later'
                changed = trial._cast_effect(b, c, 2145, (turns,))
                self.assertEqual(bool(changed), mode != 'none')
                self.assertEqual(bool(u.status), mode == 'reflect')
                if mode in ('normal', 'later'):
                    self.assertEqual(v.status, {'烧伤': v.turn+2, '冻伤': v.turn+3})
                else:
                    self.assertFalse(v.status)
                self.assertEqual(bool(v.value('技能命中失效')), mode not in ('none', 'later'))
                v.turn += int(v.acted)+turns-1
                self.assertEqual(bool(v.value('技能命中失效')), mode != 'none')
                v.turn += 1
                self.assertFalse(v.value('技能命中失效'))

    def test_2228_reduces_only_the_foes_extra_output_and_can_be_purged(self):
        for uid, sid, turns, percent in self.rows[2228]:
            for acted in (False, True):
                b, c = TrialEngineClausesV5.cast(uid, sid)
                u, v = c.user, c.target
                v.acted = acted
                trial.hit(b, c)
                self.assertEqual(v.value('固定百分比输出降低'), 0 if acted else percent/100)
                self.assertFalse(u.value('固定百分比输出降低'))
                v.turn += int(acted) + turns - 1
                self.assertEqual(v.value('固定百分比输出降低'), percent/100)
                self.assertTrue(b.purge(v))
                self.assertFalse(v.value('固定百分比输出降低'))

    def test_2348_uses_current_hp_after_945_while_972_uses_pre_hit_hp(self):
        for own, target, purge, guard, fear in ((500, 500, False, False, False), (501, 500, False, False, True),
                                                (499, 500, False, True, False), (499, 500, True, True, True)):
            b, c = TrialEngineClausesV5.cast(4800, 29149)
            u, v = c.user, c.target
            u.hp, v.hp = own, target
            if purge:
                v.give('必中', 1)
            with patch.object(b, 'grant_attack_immunity', create=True) as grant:
                trial.hit(b, c)
                self.assertEqual(grant.called, guard)
            self.assertEqual(bool(v.value('威怯')), fear)
            b.purge(v)
            v.turn += 2
            self.assertEqual(bool(v.value('威怯')), fear)
            v.turn += 1
            self.assertFalse(v.value('威怯'))


class TrialBeforeDamageV5(unittest.TestCase):
    doubles = ((4000, 38420, '烧伤', '冻伤'), (4933, 38494, '束缚', '臣服'))
    reactions = ((3739, 29211, 4, '混乱', 3), (4861, 38228, 3, '诅咒', 2))

    def test_2498_counts_each_failed_status_only_after_a_successful_purge(self):
        for uid, sid, first, second in self.doubles:
            for blocked, purged, expected in ((0, True, 1), (1, True, 2), (2, True, 4),
                                              (0, False, 4), (1, False, 4)):
                b, c = TrialEngineClausesV5.cast(uid, sid)
                u, v = c.user, c.target
                if purged:
                    v.give('必中', 1)
                v.charges['免异常'] = blocked
                before = b.rng.getstate()
                self.assertEqual(trial.before_damage(b, c), expected)
                self.assertFalse(v.value('必中'))
                self.assertEqual(tuple(v.status), (first, second)[blocked:] if purged else ())
                self.assertEqual(v.charges['免异常'], 0 if purged else blocked)
                self.assertEqual((b.rng.getstate(), c.multiplier, c.raw), (before, 1, 0))
                v.give('锁回合', 2, removable=False)
                v.give('增伤', 1)
                self.assertEqual(trial.before_damage(b, c), 4)
                self.assertTrue(v.value('增伤'))

    def test_2498_and_1481_do_not_run_on_old_muted_invalid_bonus_or_outgoing_stays(self):
        for uid, sid, eid in ((4000, 38420, 2498), (4933, 38494, 2498), (4649, 37388, 1481)):
            b, c = TrialEngineClausesV5.cast(uid, sid)
            c.target.give('必中', 1)
            i = next(i for i, (e, _) in enumerate(references()['skills'][str(sid)]) if e == eid)
            for version in (1, 2, 3, 4, 5):
                b.rules_version = version
                self.assertEqual(trial.covered(sid, rules_version=version)[i], version == 5)
                self.assertEqual(trial.has(sid, eid, rules_version=version), version == 5)
                self.assertFalse(trial.has(sid, 1959, rules_version=version))
                before = b.snapshot(), b.rng.getstate()
                for flags in (dict(hit_muted=True), dict(missed=True), dict(invalid=True), dict(bonus=True)):
                    self.assertEqual(trial.before_damage(b, replace(c, **flags)), 1)
                if version < 5:
                    self.assertEqual(trial.before_damage(b, c), 1)
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)
            c.user.entries += 1
            self.assertEqual(trial.before_damage(b, c), 1)
            self.assertTrue(c.target.value('必中'))

    def test_1481_defers_867_until_after_veto_and_does_not_purge_again_on_hit(self):
        for down, roll, expected in ((True, .99, 2), (False, .49, 2), (False, .50, 1)):
            b, c = TrialEngineClausesV5.cast(4649, 37388)
            v = c.target
            v.stages['spe'] = -int(down)
            v.give('必中', 1)
            with patch.object(b.rng, 'random', return_value=roll) as random:
                self.assertEqual(trial.before_damage(b, c), expected)
                self.assertEqual(random.call_count, int(not down))
            self.assertFalse(v.value('必中'))
            order = [r['seerapi'][0]['effect_id'] for r in b.ledger.report(b)['rules'] if r.get('seerapi')]
            self.assertEqual(order[-2:], [867, 1481])
            v.give('免暴', 1)
            trial.hit(b, c)
            self.assertTrue(v.value('免暴'))
            v.turn += 1
            self.assertEqual(v.value('降先制'), 3)

    def test_867_still_runs_at_hit_if_1481_is_malformed_or_using_rule_four(self):
        self.addCleanup(trial._plan.cache_clear)
        for version, bad in ((4, 50), (5, 49)):
            with patch.dict(references()['skills'], {'37388': [[867, [3]], [1481, [bad]]]}):
                trial._plan.cache_clear()
                b, c = TrialEngineClausesV5.cast(4649, 37388, version)
                c.target.give('必中', 1)
                self.assertEqual(trial.covered(37388, rules_version=version), (True, False))
                self.assertEqual(trial.before_damage(b, c), 1)
                self.assertTrue(c.target.value('必中'))
                trial.hit(b, c)
                self.assertFalse(c.target.value('必中'))

    def test_unknown_double_and_reaction_parameters_do_not_enable_a_dispatch(self):
        self.addCleanup(trial._plan.cache_clear)
        for eid, sid, wrong in ((2498, 38420, [28, 31, 1, 1]), (2498, 38494, [28, 31, 1, 2]),
                                (2355, 29211, [3, 23, 2]), (2355, 38228, [4, 10, 3])):
            with patch.dict(references()['skills'], {str(sid): [[eid, wrong]]}):
                trial._plan.cache_clear()
                self.assertEqual(trial.covered(sid, rules_version=5), (False,))
                self.assertFalse(trial.has(sid, eid, rules_version=5))
            trial._plan.cache_clear()

    def test_2355_is_one_response_per_enemy_purge_even_with_several_removed_markers(self):
        for uid, sid, turns, status, duration in self.reactions:
            for version in (4, 5):
                b, c = TrialEngineClausesV5.cast(uid, sid, version)
                u, v = c.user, c.target
                i = next(i for i, (e, _) in enumerate(references()['skills'][str(sid)]) if e == 2355)
                self.assertEqual(trial.covered(sid, rules_version=version)[i], version == 5)
                args = tuple(references()['skills'][str(sid)][i][1])
                if version == 5:
                    trial._cast_effect(b, c, 2355, args)
                trial.on_opponent_purge(b, u, v, {})
                self.assertFalse(v.status)
                u.turn += turns-1
                trial.on_opponent_purge(b, u, v, {'必中': 1, '增伤': .5})
                self.assertEqual(v.status.get(status), v.turn+duration if version == 5 else None)
                self.assertEqual(len(v.attempts), 0)
                self.assertEqual(len(u.attempts), int(version == 5))
                v.status.clear()
                u.turn += 1
                trial.on_opponent_purge(b, u, v, {'必中': 1})
                self.assertFalse(v.status)

    def test_2355_can_react_to_this_turn_2068_and_is_lost_with_its_own_marker(self):
        for uid, sid, _, status, _ in self.reactions:
            for purge_own in (False, True):
                b, c = TrialEngineClausesV5.cast(uid, sid)
                u, v = c.user, c.target
                v.acted = True
                v.give('免异常', 1)
                trial.hit(b, c)
                self.assertTrue(u.value('回合后消回合'))
                if purge_own:
                    b.purge(u)
                removed = {'免异常': 1}
                v.effects.pop('免异常')
                trial.on_opponent_purge(b, u, v, removed)
                self.assertEqual(status in v.status, not purge_own)


class TrialCurtainV5(unittest.TestCase):
    colors = {38225: (1, 5), 38226: (0, 4), 38227: (0, 3), 38228: (0, 2)}
    primary = (1 << 2) | (1 << 3) | (1 << 4)

    @staticmethod
    def battle(version=5):
        b = Battle([4861, 4422], [dict(uid=2724, panel={'hp': 2400}), 4422],
                   rules_version=4, experimental=True, audit=True)
        b.rules_version = version
        return b, b.front(0), b.front(1)

    def test_original_signatures_are_scoped_to_their_own_slots(self):
        from pvp.trial import missing
        self.addCleanup(trial._plan.cache_clear)
        for sid, args in {**self.colors, 29242: ()}.items():
            eid = 2392 if sid == 29242 else 2391
            for version in (1, 2, 3, 4, 5):
                self.assertEqual(str(eid) in missing(4861, sid, rules_version=version), version < 5)
            wrong = () if args == (1, 5) else (1, 5)
            with patch.dict(references()['skills'], {str(sid): [[eid, list(wrong)]]}):
                trial._plan.cache_clear()
                self.assertEqual(trial.covered(sid, rules_version=5), (False,))
            trial._plan.cache_clear()
        self.assertIn('2175', missing(4861, 29242, rules_version=5))

    def test_painting_targets_and_history_are_independent_and_idempotent(self):
        b, u, v = self.battle()
        for team in b.party:
            team.update(幕=1, 幕记录=1 << 1)
        for sid, (side, color) in self.colors.items():
            c = Cast(u, v, u.skills[sid], True)
            before = [team['幕'] for team in b.party]
            trial.hit(b, replace(c, hit_muted=True))
            trial.hit(b, replace(c, missed=True))
            self.assertEqual([team['幕'] for team in b.party], before)
            trial.hit(b, c)
            self.assertEqual(b.party[side]['幕'], color)
            self.assertEqual(b.party[1-side]['幕'], before[1-side])
            self.assertEqual(b.party[side]['幕变化回合'], b.turn)
            b.turn += 1
            trial.hit(b, c)
            self.assertEqual(b.party[side]['幕变化回合'], b.turn-1)
        self.assertEqual(b.party[0]['幕记录'], self.primary | (1 << 1))
        self.assertEqual(b.party[1]['幕记录'], (1 << 5) | (1 << 1))

    def test_only_the_three_own_colors_enable_one_summon_per_hit(self):
        b, u, v = self.battle()
        c = Cast(u, v, u.skills[29242], True)
        b.party[1]['幕记录'] = self.primary
        for missing in (2, 3, 4):
            b.party[0]['幕记录'] = (self.primary ^ (1 << missing)) | (1 << 5)
            trial.hit(b, c)
            self.assertNotIn('虚之彩', u.memory)
        b.party[0]['幕记录'] = self.primary
        trial.hit(b, replace(c, invalid=True))
        self.assertNotIn('虚之彩', u.memory)
        trial.hit(b, c)
        trial.hit(b, c)
        self.assertEqual(u.memory['虚之彩'], 2)
        self.assertEqual(v.hp, 2400)
        v.shield = v.cover = 400
        trial.action_end(b, u, v)
        self.assertEqual((v.hp, v.shield, v.cover), (2000, 400, 400))
        events = b.ledger.report(b)['events']
        self.assertEqual([row['kind'] for row in events], ['真实', '真实'])
        v.hp = 50
        trial.action_end(b, u, v)
        self.assertEqual(v.hp, 0)
        self.assertEqual(len(b.ledger.report(b)['events']), 3)

    def test_voluntary_and_defeat_cleanup_do_not_erase_history(self):
        for reason in ('主动', '驱逐', '阵亡', '献祭'):
            b, u, v = self.battle()
            b.party[0]['幕记录'] = self.primary
            trial.hit(b, Cast(u, v, u.skills[29242], True))
            if reason in ('阵亡', '献祭'):
                u.hp = 0
            trial.leave(b, u, v, reason=reason)
            self.assertEqual(u.memory['虚之彩'], int(reason == '驱逐'))
            self.assertEqual(b.party[0]['幕记录'], self.primary)
            b.switch(0, 1, entering=True)
            trial.action_end(b, u, v)
            self.assertEqual(v.hp, 2400)

    def test_engine_handoff_retains_only_the_provisional_forced_exit(self):
        from pvp.state import CURRENT_RULES
        for version in range(4, min(5, CURRENT_RULES)+1):
            b, u, v = self.battle(version)
            b.party[0]['幕记录'] = self.primary
            b.execute(u, 29242, True)
            self.assertEqual(v.hp, 2400)
            b.action_end(u)
            self.assertEqual(v.hp, 2200 if version == 5 else 2400)
            b.switch(0, 1, entering=True)
            self.assertEqual(u.memory['虚之彩'], int(version == 5))
            b.switch(0, 0)
            b.switch(0, 1)
            self.assertFalse(u.memory['虚之彩'])
            self.assertEqual(b.party[0]['幕记录'], self.primary)

    def test_real_commands_observe_the_single_pp_and_repeat_only_summon_damage(self):
        from pvp.session import Match
        from pvp.state import CURRENT_RULES
        for version in range(4, min(5, CURRENT_RULES)+1):
            target = dict(uid=2724, moves=[10008, 10390, 20030, 10421],
                          panel=dict(hp=8000, atk=100, spa=100))
            game = Match([dict(uid=4861, panel={'hp': 4000})], [target],
                         experimental=True, rules_version=version, seed=17)
            for sid in (38226, 38227, 38228, 29242):
                game.play(sid, 10390)
            self.assertNotIn(29242, game.battle.actions(0))
            game.play(38225, 10390)
            packets = [sum(event.get('reason') == '虚之彩' for event in step['trace']['events'])
                       for step in game.steps]
            self.assertEqual(packets, [0, 0, 0, 1, 1] if version == 5 else [0]*5)
            self.assertFalse(any(row['residual'] for step in game.steps for row in step['trace']['net']))

    def test_unrelated_source_or_legacy_battles_cannot_spend_summons(self):
        b, u, v = self.battle(4)
        u.memory['虚之彩'] = 2
        trial.action_end(b, u, v)
        self.assertEqual(v.hp, 2400)
        b.rules_version = 5
        v.memory['虚之彩'] = 1
        before = u.hp
        trial.action_end(b, v, u)
        self.assertEqual(u.hp, before)
        u.skills.pop(29242)
        trial.action_end(b, u, v)
        self.assertEqual(v.hp, 2400)


class TrialPoemsV5(unittest.TestCase):
    @staticmethod
    def cast(sid, pages=1, version=5, opponent=2724):
        team = [dict(uid=opponent, panel={'hp': 1200})]
        b, c = TrialPhaseCandidates.cast(dict(uid=4586, panel={'hp': 1200}), sid, team, version)
        c.user.temp['选择编号'] = sid
        c.user.memory['空妄诗章'] = pages
        return b, c

    def test_2086_legacy_and_rule5_have_distinct_payment_and_boundary(self):
        for version in (2, 3, 4, 5):
            for pages in (0, 1, 2):
                with self.subTest(version=version, pages=pages):
                    b, c = self.cast(36998, pages, version)
                    u, v = c.user, c.target
                    v.give('先制', 2)
                    v.stages['atk'] = 2
                    c.invalid = True
                    trial.used(b, c)
                    self.assertEqual(bool(v.up and v.value('先制')), version == 5)
                    self.assertEqual('诅咒' in v.status, version != 5)
                    trial.action_end(b, u, v)
                    trial.action_end(b, u, v)
                    self.assertEqual(bool(v.up or v.value('先制')), version == 5 and not pages)
                    self.assertEqual(len(u.attempts), int(version != 5 or pages > 0))
                    self.assertEqual(u.memory['空妄诗章'], pages-int(version == 5 and pages > 0))

    def test_2086_an_invalid_cast_spends_even_if_neither_removal_succeeds(self):
        for invalid in (False, True):
            b, c = self.cast(36998)
            c.invalid, c.missed = invalid, not invalid
            trial.used(b, c)
            trial.action_end(b, c.user, c.target)
            self.assertEqual(c.user.memory['空妄诗章'], int(not invalid))
            self.assertFalse(c.user.attempts)

    def test_2087_checks_control_at_action_end_and_party_once(self):
        for at_hit, at_end in ((True, False), (False, True), (False, False)):
            b, c = self.cast(28534, pages=2)
            u, v = c.user, c.target
            v.status['害怕' if at_hit else '烧伤'] = v.turn+2
            trial.hit(b, c)
            v.status.clear()
            v.status['疲惫' if at_end else '烧伤'] = v.turn+2
            self.assertFalse(b.party[0].get('免异常次数'))
            trial.action_end(b, u, v)
            trial.action_end(b, u, v)
            self.assertEqual(b.party[0].get('免异常次数', 0), 2*int(at_end))
            self.assertEqual(u.memory['空妄诗章'], 2-int(at_end))

    def test_queued_verse_is_not_counted_as_a_second_positive_trigger(self):
        for pages in (0, 1):
            b, c = self.cast(28534, pages=pages)
            u, v = c.user, c.target
            v.status['石化'] = v.turn+2
            trial.hit(b, c)
            trial.action_end(b, u, v)
            reports = b.ledger.report(b)['rules']
            successes = [r for r in reports if r['triggered'] and any(
                item['effect_id'] == 2087 for item in r.get('seerapi', []))]
            self.assertEqual(len(successes), pages)

    def test_2087_no_unselected_bonus_stale_or_failed_action_and_free_after_defiance(self):
        for case in ('未选', '额外', '无效', '未命中', '失效', '自身重上', '对手重上', '无魂印', '空元之渎'):
            with self.subTest(case=case):
                free = case == '空元之渎'
                b, c = self.cast(28534, pages=0 if free else 2)
                u, v = c.user, c.target
                v.status['冰封'] = v.turn+1
                u.temp['选择编号'] = 28535 if case == '未选' else c.id
                c.bonus, c.invalid = case == '额外', case == '无效'
                c.missed, c.hit_muted = case == '未命中', case == '失效'
                u.memory['空元之渎'] = int(free)
                trial.hit(b, c)
                u.entries += int(case == '自身重上')
                v.entries += int(case == '对手重上')
                if case == '无魂印':
                    u.soul = 0
                trial.action_end(b, u, v)
                self.assertEqual(u.memory['空妄诗章'], 0 if free else 2)
                self.assertEqual(b.party[0].get('免异常次数', 0), 2*int(free))

    def test_2092_uses_pages_before_refill_and_locks_in_action_priority(self):
        for pages, priority, expected in ((0, -1, 1), (0, 4, 5), (1, 4, 4), (6, 2, 6), (0, 14, 12)):
            with self.subTest(pages=pages, priority=priority):
                b, c = self.cast(28535, pages)
                u, v = c.user, c.target
                u.temp['本招先制'] = priority
                trial.hit(b, c)
                self.assertEqual(u.memory['空妄诗章'], expected)
                self.assertEqual(set(u.stages.values()), {2 if pages else 1})
                trial.action_end(b, u, v)
                self.assertEqual(u.memory['空妄诗章'], expected)

    def test_2088_counts_missing_slots_including_fifth_and_uses_next_turn(self):
        for count in (0, 1, 5):
            b, c = self.cast(28535, pages=0, opponent=4586)
            u, v = c.user, c.target
            v.give('无法强化', 1)
            for sid in tuple(v.pp)[::-1][:count]:
                v.pp[sid] -= 2
            trial.hit(b, c)
            self.assertEqual(u.memory['空妄诗章'], 1)
            with patch.object(b, 'element_damage', create=True, return_value=0) as damage:
                trial.action_end(b, u, v)
                if count:
                    damage.assert_called_once_with(u, v, 50*count, '次元龙', reason='空元之诗·柱')
                else:
                    damage.assert_not_called()
            self.assertFalse(u.memory['空妄诗章'] or v.value('禁换'))
            v.turn += 1
            self.assertTrue(v.value('禁换'))

    def test_no_payment_or_substituted_damage_when_typed_engine_is_unavailable(self):
        b, c = self.cast(37004)
        u, v = c.user, c.target
        trial.hit(b, c)
        with patch.object(b, 'element_damage', create=True, new=None):
            trial.action_end(b, u, v)
        self.assertEqual((u.memory['空妄诗章'], u.charges['空元之烙'], v.hp), (1, 0, 1200))
        self.assertTrue(any('属性伤害' in line and '跳过' in line for line in b.log))

    def test_2089_a_fall_from_the_fourth_slot_rune_cancels_the_pending_verse(self):
        b, c = self.cast(37004)
        u, v = c.user, c.target
        v.hp = 120
        trial.hit(b, c)
        b.drain(u, v, v.maxhp*40//100, skill=False)
        with patch.object(b, 'element_damage', create=True, return_value=100) as damage:
            trial.action_end(b, u, v)
            # The same callback cannot resume this action after a revival.
            v.hp = 120
            trial.action_end(b, u, v)
            damage.assert_not_called()
        self.assertEqual((u.memory['空妄诗章'], u.charges['空元之烙']), (1, 0))

    def test_2089_only_first_and_current_pp_reward_survives_until_one_ko(self):
        for first in (False, True):
            b, c = self.cast(37004)
            u, v = c.user, c.target
            u.hp = 350
            u.pp[37004] = 3
            u.pp[37005] = 1
            c.first = first
            trial.hit(b, c)
            with patch.object(b, 'element_damage', create=True, return_value=150) as damage:
                trial.action_end(b, u, v)
                if first:
                    damage.assert_called_once_with(u, v, 150, '次元龙', reason='空元之诗·烙')
                else:
                    damage.assert_not_called()
            self.assertEqual(u.memory['空妄诗章'], int(not first))
            trial.verdict(b, c, False)
            self.assertEqual(u.hp, 350)
            v.hp = 0
            other = Cast(u, v, u.skills[36998], True)
            other.hit_muted = True
            trial.after_ko(b, other)
            self.assertEqual(u.hp, u.maxhp if first else 350)
            self.assertEqual(u.pp[37005], u.skills[37005].pp if first else 1)
            u.hp = 200
            trial.after_ko(b, other)
            self.assertEqual(u.hp, 200)

    def test_2094_read_only_bonus_strict_threshold_and_zero_after_mute(self):
        for pages, muted in ((0, False), (2, False), (3, False), (3, True), (12, False)):
            b, c = self.cast(37005, pages)
            u, v = c.user, c.target
            c.hit_muted = muted
            before = (b.rng.getstate(), b.snapshot())
            for _ in range(2):
                self.assertAlmostEqual(trial.damage_bonus(b, c), 0 if muted else pages*.20)
            self.assertEqual((b.rng.getstate(), b.snapshot()), before)
            trial.hit(b, c)
            self.assertEqual(v.hp, 1200-(pages*50 if pages > 2 and not muted else 0))
            self.assertEqual(u.memory['空妄诗章'], pages)

    def test_2090_current_caps_and_draining_only_the_fifth_if_present(self):
        for uid, maximum, amount in ((4586, 900, 300), (4586, 1200, 0), (4586, 1500, 150),
                                    (2724, 1500, 150)):
            b, c = self.cast(37005, opponent=uid)
            u, v = c.user, c.target
            u.limit_hp(maximum)
            u.pp[c.id] = 0
            before = v.pp.copy()
            trial.hit(b, c)
            with patch.object(b, 'element_damage', create=True, return_value=amount) as damage:
                trial.action_end(b, u, v)
                if amount:
                    damage.assert_called_once_with(u, v, amount, '次元龙', reason='空元之诗·均')
                else:
                    damage.assert_not_called()
            self.assertFalse(u.memory['空妄诗章'])
            drain = before.get(37005, 0) if maximum > 1200 else 0
            self.assertEqual(u.pp[c.id], drain)
            self.assertEqual(v.pp, {k: n-(drain if k == 37005 else 0) for k, n in before.items()})

    def test_only_valid_rule5_skill_rows_and_selected_bearer_can_grant_verses(self):
        from pvp.trial import missing
        self.assertEqual(missing(4586, 37005, rules_version=5), ())
        self.addCleanup(trial._plan.cache_clear)
        for eid, sid, wrong in ((2087, 28534, [0]), (2088, 28535, [1]), (2089, 37004, [1]),
                                (2090, 37005, [2]), (2092, 28535, [1, 2]), (2094, 37005, [20, 1, 50])):
            rows = references()['skills'][str(sid)]
            i = next(i for i, (code, _) in enumerate(rows) if code == eid)
            self.assertTrue(trial.covered(sid, rules_version=5)[i])
            for version in (1, 2, 3, 4):
                self.assertFalse(trial.covered(sid, rules_version=version)[i])
            with patch.dict(references()['skills'], {str(sid): [[eid, wrong]]}):
                trial._plan.cache_clear()
                self.assertEqual(tuple(trial.covered(sid, rules_version=5)), (False,))
            trial._plan.cache_clear()


class TrialSongsV5(unittest.TestCase):
    verses = {2372: 38171, 2373: 29215, 2374: 29216, 2375: 38172}
    direct = {2376: 29216, 2378: 38173, 2384: 38171}

    @staticmethod
    def cast(sid=38173, *, without=0, version=5):
        moves = [38171, 29215, 29216, 38172, 38173]
        if without:
            moves[moves.index(without)] = 38206
        owner = dict(uid=4853, moves=moves, panel={'hp': 1200})
        return TrialPhaseCandidates.cast(owner, sid, [dict(uid=2724, panel={'hp': 1200})], version)

    def test_owner_sources_distinguish_inherent_and_hit_and_reject_wrong_arguments(self):
        from pvp.terms import trigger_tag
        self.addCleanup(trial._plan.cache_clear)
        for eid, sid in {**self.verses, **self.direct}.items():
            rows = references()['skills'][str(sid)]
            index = rows.index([eid, []])
            with self.subTest(eid=eid):
                inherent = eid in self.verses
                self.assertEqual(trigger_tag(eid), 'iconInherent' if inherent else 'iconHit')
                for version in (5, 4, 3, 2, 1, 5):
                    self.assertEqual(trial.covered(sid, rules_version=version)[index], version == 5)
                    self.assertEqual(trial.has(sid, eid, rules_version=version), version == 5 and inherent)
                with patch.dict(references()['skills'], {str(sid): [[eid, [1]]], '38206': [[eid, []]]}):
                    trial._plan.cache_clear()
                    for source in (sid, 38206):
                        self.assertFalse(trial.covered(source, rules_version=5)[0])
                with patch.object(trial, 'trigger_tag', return_value='iconHit' if inherent else 'iconInherent'):
                    trial._plan.cache_clear()
                    self.assertFalse(trial.covered(sid, rules_version=5)[index])
                trial._plan.cache_clear()

    def test_2372_equipped_verse_triggers_once_after_any_use_even_when_invalid(self):
        for case in ('正常', '无效', '未中', '命中失效', '额外', '未携带', '无异常', '旧出场', '旧规则'):
            with self.subTest(case=case):
                b, c = self.cast(without=38171 if case == '未携带' else 0, version=4 if case == '旧规则' else 5)
                u, v = c.user, c.target
                if case != '无异常':
                    v.status['烧伤'] = v.turn+2
                c.invalid, c.missed = case == '无效', case == '未中'
                c.hit_muted, c.bonus = case == '命中失效', case == '额外'
                u.entries += int(case == '旧出场')
                # Copies already earned are dispatched by soul 2038, never here.
                u.memory.update(唱词=3, 唱词2372=2, 唱词2373=1)
                u.pp[c.id] = 0
                trial.used(b, c)
                self.assertEqual(set(u.stages.values()), {int(case in ('正常', '无效', '未中', '命中失效'))})
                self.assertEqual(u.pp[c.id], 0)
                self.assertEqual(u.memory['唱词'], 3)

    def test_2373_frozen_pre_heal_comparison_and_all_pp_including_fifth(self):
        for hp, prior, earned in ((1199, None, True), (1200, None, False), (1200, 1, True), (900, 0, False)):
            b, c = self.cast()
            u, v = c.user, c.target
            b.pp(u, -2)
            before = u.pp.copy()
            u.hp = hp
            if prior is not None:
                u.temp['欢歌原判'] = prior
            trial.finish(b, u, v)
            self.assertEqual(u.pp, {s: n+int(earned) for s, n in before.items()})
        b, c = self.cast(without=29215)
        c.user.hp = c.user.pp[c.id] = 1
        trial.finish(b, c.user, c.target)
        self.assertEqual(c.user.pp[c.id], 1)

    def test_2374_requires_positive_attack_damage_and_keeps_other_sources_separate(self):
        for case in ('正伤', '零伤', '无强化', '无效', '额外', '重上', '未携带', '旧规则'):
            with self.subTest(case=case):
                b, c = self.cast(without=29216 if case == '未携带' else 0, version=4 if case == '旧规则' else 5)
                u, v = c.user, c.target
                v.stages['atk'] = int(case != '无强化')
                v.give('降先制', 2, 2)
                v.give('唱词降先制', 1, 3, later=True)
                attack = Cast(v, u, v.skills[17226], True, damage=int(case != '零伤'), hits=3,
                              invalid=case == '无效', bonus=case == '额外')
                v.entries += int(case == '重上')
                trial.on_attack(b, attack)
                self.assertFalse(v.value('装备降先制'))
                v.turn += 1
                self.assertEqual((v.value('降先制'), v.value('唱词降先制'), v.value('装备降先制')),
                                 (2, 3, int(case == '正伤')))
                v.turn += 1
                self.assertFalse(v.value('装备降先制'))

    def test_2375_reacts_once_to_actual_purge_only_if_foe_has_active_timed_effect(self):
        for case in ('生效', '无移除', '延时', '固有', '未携带', '对方阵亡', '旧规则'):
            b, c = self.cast(without=38172 if case == '未携带' else 0, version=4 if case == '旧规则' else 5)
            u, v = c.user, c.target
            u.hp = 100
            v.give('先制', 1, later=case == '延时', removable=case != '固有')
            if case == '对方阵亡':
                v.hp = 0
            removed = {} if case == '无移除' else {'先制': 1, '增伤': .4}
            trial.on_purge(b, u, v, removed)
            self.assertEqual(u.hp, 300 if case == '生效' else 100)

    def test_2376_counts_granted_lines_only_and_ignores_inherent_slots(self):
        for count, muted in ((0, False), (1, False), (3, False), (0, True)):
            b, c = self.cast(29216)
            u = c.user
            u.memory.update(唱词=count, 唱词2374=count, 唱词曾获2372=1)
            c.hit_muted = muted
            trial.hit(b, c)
            self.assertEqual(set(u.stages.values()), {0 if muted else (1 if count else 2)})

    def test_2378_uses_history_and_current_lines_and_preserves_rng_without_a_choice(self):
        b, c = self.cast(without=38172)
        u = c.user
        # Two held lines and one already spent. A fourth may be earned even
        # without its matching skill. Empty and singleton pools need no draw.
        u.memory.update(唱词=2, 唱词2372=1, 唱词2373=1, 唱词曾获2374=1)
        before = b.rng.getstate()
        self.assertTrue(trial._cast_effect(b, c, 2378, ()))
        self.assertEqual((u.memory['唱词2375'], u.memory['唱词'], u.memory['唱词曾获2375']), (1, 3, 1))
        self.assertEqual(u.temp['本回合获得唱词'], 1)
        self.assertFalse(trial._cast_effect(b, c, 2378, ()))
        self.assertEqual((u.memory['唱词'], u.temp['本回合获得唱词']), (3, 1))
        self.assertEqual(before, b.rng.getstate())

    def test_2378_seeded_draw_uses_eligible_order_and_never_repeats_granted_copy(self):
        b, c = self.cast()
        u = c.user
        u.memory.update(唱词=1, 唱词2373=1)
        c.hit_muted = True
        with patch.object(b.rng, 'choice', side_effect=lambda pool: pool[-1]) as draw:
            trial.hit(b, c)
            draw.assert_not_called()
            c.hit_muted = False
            self.assertTrue(trial._cast_effect(b, c, 2378, ()))
            self.assertEqual(tuple(draw.call_args.args[0]), (2372, 2374, 2375))
            self.assertTrue(trial._cast_effect(b, c, 2378, ()))
            self.assertEqual(tuple(draw.call_args.args[0]), (2372, 2374))
            self.assertEqual(u.memory['唱词'], 3)
            self.assertEqual((u.memory['唱词2375'], u.memory['唱词2374']), (1, 1))

    def test_2384_converts_only_burn_in_place_and_ignores_other_application_rules(self):
        for exposed, burning in ((True, True), (True, False), (False, True)):
            b, c = self.cast(38171)
            u, v = c.user, c.target
            v.memory['曝'] = int(exposed)
            v.status['冻伤'] = v.turn+2
            if burning:
                v.status['烧伤'] = v.turn+2
            v.give('弹控', 1)
            v.give('免异常', 2)
            self.assertEqual(trial._cast_effect(b, c, 2384, ()), exposed and burning)
            self.assertIn('冻伤', v.status)
            self.assertEqual('烧伤' in v.status, burning and not exposed)
            self.assertEqual('焚烬' in v.status, exposed and burning)
            self.assertFalse(u.attempts or u.status)


class TrialStarBonusesV5(unittest.TestCase):
    rows = ((4647, 37380, 2180, '星海之浸'), (4648, 37381, 2179, '星火之灼'),
            (4649, 37382, 2178, '星芳之缠'), (4649, 37391, 2178, '星芳之缠'))

    def test_check_opposite_mark_and_strict_hp_before_attack_once(self):
        for uid, sid, eid, key in self.rows:
            for case in ('体低', '相等', '体高', '过期', '无标记', '命中失效', '无效', '旧规则'):
                with self.subTest(sid=sid, case=case):
                    b, c = TrialEngineClausesV5.cast(uid, sid, 4 if case == '旧规则' else 5)
                    u, v = c.user, c.target
                    v.hp = 800
                    u.hp = {'体低': 799, '体高': 801}.get(case, 800)
                    if case != '无标记':
                        v.give(key, 1, removable=False)
                    v.turn += int(case == '过期')
                    c.hit_muted, c.invalid = case == '命中失效', case == '无效'
                    before = b.snapshot(), b.rng.getstate(), c.multiplier
                    expected = {'体低': 1.5, '体高': .75, '相等': .75}.get(case, 0)
                    for _ in range(2):
                        self.assertEqual(trial.damage_bonus(b, c), expected)
                    self.assertEqual((b.snapshot(), b.rng.getstate(), c.multiplier), before)

    def test_missing_or_changed_source_and_actual_arguments(self):
        self.addCleanup(trial._plan.cache_clear)
        for uid, sid, eid, key in self.rows:
            index = references()['skills'][str(sid)].index([eid, [75]])
            for version in (5, 4, 3, 2, 1, 5):
                self.assertEqual(trial.covered(sid, rules_version=version)[index], version == 5)
            with patch.dict(references()['skills'], {str(sid): [[eid, [50]]], '38206': [[eid, [75]]]}):
                trial._plan.cache_clear()
                for source in (sid, 38206):
                    self.assertEqual(trial.covered(source, rules_version=5), (False,))
            trial._plan.cache_clear()


class TrialCanglanTermsV5(unittest.TestCase):
    moves = [37806, 28972, 26428, 37807, 37808]
    rows = {2262: (28972, ()), 2263: (37807, (250,)), 2264: (37808, (25,))}

    @classmethod
    def clause(cls, eid, *, version=5, soul=1932, maximum=1200):
        sid, args = cls.rows[eid]
        owner = dict(uid=3740, soul=soul, moves=cls.moves, panel={'hp': maximum})
        b, c = TrialPhaseCandidates.cast(owner, sid, [dict(uid=2724, panel={'hp': 2000})], version)
        if not hasattr(b, 'consume_shield'):
            # The pets branch also runs against a pre-rule-5 engine.
            def consume_shield(target):
                saved, target.shield = target.shield, 0
                return saved
            b.consume_shield = consume_shield
        return b, c, lambda: trial._cast_effect(b, c, eid, args)

    def test_sources_require_the_exact_hit_row_on_each_legal_soul(self):
        self.addCleanup(trial._plan.cache_clear)
        for eid, (sid, args) in self.rows.items():
            row = references()['skills'][str(sid)].index([eid, list(args)])
            for soul in (1014, 1932):
                b, c, _ = self.clause(eid, soul=soul)
                self.assertEqual(c.user.soul, soul)
                for version in (5, 4, 3, 2, 1, 5):
                    self.assertEqual(trial.covered(sid, rules_version=version)[row], version == 5)
            with patch.dict(references()['skills'], {str(sid): [[eid, [1]]], '38206': [[eid, list(args)]]}):
                trial._plan.cache_clear()
                for source in (sid, 38206):
                    self.assertFalse(trial.covered(source, rules_version=5)[0])
            trial._plan.cache_clear()

    def test_2262_adds_the_full_enemy_count_only_if_strictly_greater(self):
        for water, tears in ((0, 0), (1, 1), (0, 2), (2, 3), (3, 4), (7, 4)):
            for soul in (1014, 1932):
                b, c, fire = self.clause(2262, soul=soul)
                u, v = c.user, c.target
                u.memory['永恒之水'], v.memory['蚀砚之泪'] = water, tears
                self.assertEqual(bool(fire()), tears > water)
                self.assertEqual(u.memory['永恒之水'], water+tears if tears > water else water)
                self.assertEqual(v.memory['蚀砚之泪'], tears)

    def test_2263_consumes_the_whole_shield_and_grants_one_tear_per_complete_chunk(self):
        for shield in (0, 1, 249, 250, 499, 500, 1299):
            with self.subTest(shield=shield):
                b, c, fire = self.clause(2263)
                u, v = c.user, c.target
                u.shield, u.cover = shield, 425
                u.charges['沧岚登场盾'] = 1
                with patch.object(b, 'clear_shield', side_effect=AssertionError('消耗不等于击破')):
                    fire()
                self.assertEqual((u.shield, u.cover), (0, 425))
                self.assertEqual(v.memory['蚀砚之泪'], min(4, shield//250))
                self.assertEqual(u.attempts, [('冻伤', 2)]*(shield//250))
                self.assertEqual(v.status.get('冻伤'), v.turn+2 if shield >= 250 else None)
                if shield:
                    self.assertFalse(u.charges['沧岚登场盾'])

    def test_2263_immunity_prevents_frost_but_not_tears_and_mute_preserves_shield(self):
        for muted, version in ((False, 5), (True, 5), (False, 4)):
            b, c, _ = self.clause(2263, version=version)
            u, v = c.user, c.target
            c.hit_muted = muted
            v.give('免异常', 1)
            v.memory['蚀砚之泪'] = 3
            u.shield = 500
            trial.hit(b, c)
            self.assertNotIn('冻伤', v.status)
            self.assertEqual((u.shield, v.memory['蚀砚之泪']), (0, 4) if version == 5 and not muted else (500, 3))

    def test_2264_conserves_damage_and_drain_across_all_45_ratios_with_rounding(self):
        for maximum in (1200, 1237):
            amount = maximum//4
            for water in range(9):
                for tears in range(5):
                    with self.subTest(maximum=maximum, water=water, tears=tears):
                        b, c, fire = self.clause(2264, maximum=maximum)
                        u, v = c.user, c.target
                        u.hp = 10
                        u.memory['永恒之水'], v.memory['蚀砚之泪'] = water, tears
                        self.assertTrue(fire())
                        self.assertEqual((2000-v.hp, u.hp-10), (amount, amount*tears//4))
                        events = b.ledger.report(b)['events']
                        true = sum(e['loss'] for e in events if e['kind'] == '真实')
                        percent = sum(e['loss'] for e in events if e['kind'] == '百分比')
                        self.assertEqual((true, percent), (amount*water//8, amount-amount*water//8))
                        self.assertEqual((u.memory['永恒之水'], v.memory['蚀砚之泪']), (water, tears))

    def test_2264_drain_credits_only_actual_loss_and_short_circuits_on_ko(self):
        for defense, damage, recovery in (('护罩', 200, 125), ('免百分比', 150, 75),
                                          ('禁疗', 300, 0), ('低血量', 80, 5)):
            b, c, fire = self.clause(2264)
            u, v = c.user, c.target
            u.hp = 100
            u.memory['永恒之水'], v.memory['蚀砚之泪'] = 4, 2
            if defense == '护罩':
                v.cover = 100
            elif defense == '低血量':
                v.hp = 80
            elif defense == '禁疗':
                u.give('禁疗', 1)
            else:
                v.give(defense, 1)
            start = v.hp
            fire()
            self.assertEqual((start-v.hp, u.hp-100), (damage, recovery))


class TrialSongShieldsV5(unittest.TestCase):
    def test_raw_rows_require_exact_original_arguments_tags_and_skill_ids(self):
        from pvp.terms import trigger_tag
        self.addCleanup(trial._plan.cache_clear)
        for sid, eid, args in ((38171, 2382, []), (38173, 2379, [15]), (38173, 2383, [50, 25])):
            index = references()['skills'][str(sid)].index([eid, args])
            inherent = eid == 2382
            self.assertEqual(trigger_tag(eid), 'iconInherent' if inherent else 'iconHit')
            for version in (5, 4, 3, 2, 1, 5):
                self.assertEqual(trial.covered(sid, rules_version=version)[index], version == 5)
                self.assertEqual(trial.has(sid, eid, rules_version=version), version == 5 and inherent)
            wrong = [1] if not args else [args[0]+1, *args[1:]]
            with patch.dict(references()['skills'], {str(sid): [[eid, wrong]], '38206': [[eid, args]]}):
                trial._plan.cache_clear()
                for source in (sid, 38206):
                    self.assertFalse(trial.covered(source, rules_version=5)[0])
            with patch.object(trial, 'trigger_tag', return_value='iconHit' if inherent else 'iconInherent'):
                trial._plan.cache_clear()
                self.assertFalse(trial.covered(sid, rules_version=5)[index])
            trial._plan.cache_clear()

    def test_2382_checks_current_opponent_only_and_has_no_query_side_effects(self):
        for case in ('曝', '本方', '双方', '没有', '旧版', '错配'):
            b, c = TrialSongsV5.cast(38171, version=4 if case == '旧版' else 5)
            u, v = c.user, c.target
            u.memory['曝'] = int(case in ('本方', '双方'))
            v.memory['曝'] = int(case not in ('没有', '本方'))
            if case == '错配':
                u.soul_eid = 0
            before = b.snapshot(), b.rng.getstate(), list(b.log)
            for _ in range(2):
                self.assertEqual(trial.priority_bonus(b, u, c.id), int(case in ('曝', '双方')))
                self.assertEqual(trial.priority_bonus(b, u, 38173), 0)
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.log), before)

    def test_2383_uses_ignored_points_only_and_2379_arms_once(self):
        for amount in (0, 1, 49, 50, 51, 99, 149, 150, 395):
            b, c = TrialSongsV5.cast()
            u, v = c.user, c.target
            v.shield = 1000
            trial.prepare(b, c)
            self.assertTrue(c.ignore_shield)
            self.assertFalse(u.charges['下次攻击增伤'])
            c.ignored_shield = amount
            trial.hit(b, c)
            self.assertEqual(u.charges['下次攻击增伤'], amount//50*25)
            self.assertEqual(u.charges['阵亡后继增伤抗'], 15)
            self.assertEqual(v.shield, 1000)
            self.assertEqual(u.memory['唱词'], 1)
            self.assertEqual(u.effects['忽略双防'].value, 25)
            trial.hit(b, c)
            self.assertEqual(u.charges['阵亡后继增伤抗'], 15)

    def test_muted_missed_or_legacy_does_not_pierce_shield_or_grant_charges(self):
        for case in ('旧版', '无效', '未中', '命中失效', '突破', '额外', '错配'):
            b, c = TrialSongsV5.cast(version=4 if case == '旧版' else 5)
            c.invalid = case == '无效'
            c.missed = case == '未中'
            c.bonus = case == '额外'
            c.hit_muted, c.bypass = case in ('命中失效', '突破'), case == '突破'
            if case == '错配':
                c.user.soul_eid = 0
            trial.prepare(b, c)
            self.assertEqual(c.ignore_shield, case == '突破')
            c.ignored_shield = 100
            trial.hit(b, c)
            self.assertEqual(c.user.charges['下次攻击增伤'], 50*int(case == '突破'))
            self.assertEqual(c.user.charges['阵亡后继增伤抗'], 15*int(case == '突破'))

    def test_ending_the_target_does_not_cancel_grants_but_an_old_stay_cannot_issue_them(self):
        for case in ('击败', '我方已退场', '对面已退场'):
            b, c = TrialSongsV5.cast()
            trial.prepare(b, c)
            c.ignored_shield = 100
            if case == '击败':
                c.target.hp = 0
            elif case == '我方已退场':
                c.user.entries += 1
            else:
                c.target_entry = c.target.entries
                c.target.entries += 1
            trial.hit(b, c)
            self.assertEqual(c.user.charges['阵亡后继增伤抗'], 15*int(case == '击败'))
            self.assertEqual(c.user.charges['下次攻击增伤'], 50*int(case == '击败'))


class TrialMomoV5(unittest.TestCase):
    @staticmethod
    def cast(uid=4950, version=5):
        b = Battle([dict(uid=uid, panel={'hp': 1500})], [4808], experimental=True, audit=True,
                   rules_version=4)
        b.rules_version = version
        u, v = b.front(0), b.front(1)
        u.hp = 300
        return b, Cast(u, v, trial.momo_move(), True)

    def test_conversion_reuses_the_natural_skill_and_its_exact_hit_clause(self):
        from pvp.catalog import skill
        from pvp.terms import trigger_tag
        self.assertEqual(trigger_tag(450), 'iconHit')
        self.assertEqual(references()['skills']['13749'], [[450, [88, 331]]])
        m = trial.momo_move()
        self.assertEqual(m, skill(4808, 13749, experimental=True))
        self.assertEqual((m.name, m.element, m.attack, m.special, m.pp, m.power, m.priority, m.fifth),
                         ('摸摸', '普通', True, False, 40, 0, 0, False))
        self.assertEqual((m.accuracy, m.sure, m.crit), (1, False, .0625))

    def test_one_roll_on_a_real_hit_for_either_pool_without_editing_the_original_slots(self):
        for uid in (4950, 4586):
            for points in (88, 331):
                b, c = self.cast(uid)
                u = c.user
                before = dict(u.pp), dict(u.skills)
                with patch.object(b.rng, 'randint', return_value=points) as roll:
                    self.assertTrue(trial.momo_hit(b, c))
                    self.assertFalse(trial.momo_hit(b, c))
                    roll.assert_called_once_with(88, 331)
                self.assertEqual((u.pp, u.skills), before)
                self.assertEqual(u.hp, 300+points)
                rows = [e for e in b.ledger.report(b)['rules']
                        if e.get('seerapi') == [dict(effect_id=450, args=[88, 331])]]
                self.assertEqual([e['rolled'] for e in rows], [points])

    def test_no_recovery_or_rng_on_old_interrupted_or_muted_actions(self):
        for case in ('旧规则', '未命中', '技能无效', '额外', '已退场', '旧出场', '命中受限', '原招', '已阵亡'):
            b, c = self.cast(version=4 if case == '旧规则' else 5)
            u = c.user
            c.missed = case == '未命中'
            c.invalid = case == '技能无效'
            c.bonus = case == '额外'
            c.hit_muted = case == '命中受限'
            if case == '已退场':
                c.target_entry = c.target.entries
                c.target.entries += 1
            if case == '旧出场':
                u.entries += 1
            if case == '原招':
                c.move = next(iter(u.skills.values()))
            if case == '已阵亡':
                u.hp = 0
            before = b.snapshot(), b.rng.getstate()
            self.assertFalse(trial.momo_hit(b, c))
            self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_ordinary_healing_restrictions_and_bypass_still_apply_to_the_transformed_hit(self):
        for blocked in (True, False):
            b, c = self.cast()
            c.hit_muted = c.bypass = True
            if blocked:
                c.user.give('禁疗', 1)
            with patch.object(b.rng, 'randint', return_value=200):
                self.assertTrue(trial.momo_hit(b, c))
            self.assertEqual(c.user.hp, 300 if blocked else 500)

    def test_a_changed_tag_or_raw_range_cannot_silently_reuse_the_transform(self):
        self.addCleanup(trial._plan.cache_clear)
        for args, tag in (([87, 331], 'iconHit'), ([88, 331], 'iconInherent')):
            b, c = self.cast()
            with patch.dict(references()['skills'], {'13749': [[450, args]]}), \
                    patch.object(trial, 'trigger_tag', return_value=tag):
                trial._plan.cache_clear()
                before = b.snapshot(), b.rng.getstate()
                self.assertFalse(trial.momo_hit(b, c))
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)
            trial._plan.cache_clear()


class TrialMishuliHitsV5(unittest.TestCase):
    def test_2316_uses_the_shared_conditional_attack_immunity_window(self):
        for version in (4, 5):
            for later in (True, False):
                b, c = TrialPhaseCandidates.cast(4808, 38053, version=version)
                u, v = c.user, c.target
                v.acted = later
                trial.hit(b, c)
                if version < 5:
                    self.assertNotIn('五圣', u.effects)
                    continue
                effect = u.effects['五圣']
                self.assertEqual((effect.start, effect.stop), (1+later, 4+later))
                self.assertTrue(effect.removable)
                b.purge(u)
                self.assertFalse(u.value('五圣'))

    def test_2327_requires_boosts_and_tries_bleeding_only_if_not_full_after_drain(self):
        for case in ('正常', '无强化', '已满', '禁疗', '护罩', '旧版', '命中失效'):
            b, c = TrialPhaseCandidates.cast(dict(uid=4808, panel={'hp': 1200}), 38055,
                                            [dict(uid=2724, panel={'hp': 900})], 4 if case == '旧版' else 5)
            u, v = c.user, c.target
            u.hp = 900 if case == '已满' else 500
            if case != '无强化':
                v.stages['spe'] = 2
            if case == '禁疗':
                u.give('禁疗', 1)
            if case == '护罩':
                v.cover = 300
            c.hit_muted = case == '命中失效'
            trigger = case not in ('旧版', '无强化', '命中失效')
            before = u.hp
            # 978 comes later in the same skill and may steal the stage.
            # Observe only the ignore-and-drain clause here.
            with patch.dict(references()['skills'], {'38055': [[2327, [3, 16]]]}):
                trial._plan.cache_clear()
                trial.hit(b, c)
            trial._plan.cache_clear()
            self.assertEqual(v.hp, 900-300*int(trigger and case != '护罩'))
            self.assertEqual(u.hp, before+300*int(trigger and case not in ('护罩', '禁疗')))
            self.assertEqual('流血' in v.status, trigger and case != '已满')
            self.assertEqual(v.stages['spe'], 0 if case == '无强化' else 2)

    def test_2316_and_2327_are_hit_clauses_with_exact_skill_bindings(self):
        self.addCleanup(trial._plan.cache_clear)
        for sid, eid, args in ((38053, 2316, [3]), (38055, 2327, [3, 16])):
            index = references()['skills'][str(sid)].index([eid, args])
            for version in (4, 5, 1, 2, 3):
                self.assertEqual(trial.covered(sid, rules_version=version)[index], version == 5)
                self.assertEqual(trial.has(sid, eid, rules_version=version), version == 5 and eid == 2327)
            for values, tag in (([4, 22], 'iconHit'), (args, 'iconInherent')):
                with patch.dict(references()['skills'], {str(sid): [[eid, values]], '38054': [[eid, args]]}), \
                        patch.object(trial, 'trigger_tag', return_value=tag):
                    trial._plan.cache_clear()
                    for mid in (sid, 38054):
                        self.assertFalse(trial.covered(mid, rules_version=5)[0])
                        self.assertFalse(trial.has(mid, eid, rules_version=5))
                trial._plan.cache_clear()
