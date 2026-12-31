"""Rule 5 trial callbacks, using native casts and state without registering hooks."""
import unittest
from unittest.mock import patch

from pvp import Battle, registry, soul_group_b_late as souls, trial_souls
from pvp.soul_terms import _verified
from pvp.state import Cast, RESTRICT


def fixture(mark, *, allies=(), foe=2724):
    # Keep opening effects on both sides independent of later rule-5 registration.
    uid = souls.MARKS[mark][0]
    left = [dict(uid=uid, soul=mark, panel={'hp': 1200}), 2724, *allies]
    b = Battle(left, [dict(uid=foe, panel={'hp': 3000})], experimental=True, audit=True, rules_version=4)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, attack=True, **flags):
    return Cast(u, v, next(m for m in u.skills.values() if m.attack == attack), True, **flags)


def advance(u):
    u.turn += 1
    u.reset_turn()


class LateSoulTests(unittest.TestCase):
    def test_get_hook_legacy_versions_eid_and_slot_isolation(self):
        for mark in souls.MARKS:
            b, u, v = fixture(mark)
            for phase in ('enter', 'start', 'opponent_use', 'on_attack', 'incoming_damage',
                          'boosts_cleared', 'leave', 'turn_end', 'after_turn'):
                with self.subTest(mark=mark, phase=phase):
                    for version in (1, 2, 3, 4):
                        b.rules_version = version
                        self.assertIsNone(trial_souls.get_hook(b, u, phase))
                    b.rules_version = 5
                    self.assertIsNotNone(trial_souls.get_hook(b, u, phase))
                    u.soul_eid += 1
                    self.assertIsNone(trial_souls.get_hook(b, u, phase))
                    u.soul_eid -= 1
                    b.index[0] = 1
                    self.assertIsNone(trial_souls.get_hook(b, u, phase))
                    b.index[0] = 0

    def test_all_bindings_and_unrelated_soul(self):
        self.assertEqual(set(souls.MARKS), {1356, 2051, 1357, 1389, 1409, 2028, 1410, 1438, 1992})
        for mark, (uid, eid, args, active, missing) in souls.MARKS.items():
            with self.subTest(mark=mark):
                _, u, _ = fixture(mark)
                self.assertEqual((u.uid, u.soul_eid), (uid, eid))
                self.assertEqual(_verified(mark, eid, args), args)
                self.assertTrue(active and missing)
        b, u, v = fixture(1389)
        u.soul = 1690   # Existing soul of 4163 must never receive 1389.
        u.stages['atk'] = 1
        c = cast(u, v, damage=100)
        before = b.snapshot(), b.rng.getstate()
        souls.enter(b, u, v)
        souls.start(b, u, v)
        souls.prepare(b, c)
        souls.after_attack(b, c)
        souls.used(b, c)
        souls.opponent_used(b, u, cast(v, u))
        souls.finish(b, u, v)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_1356_2051_abnormal_shield_and_one_pp_clear(self):
        for mark in (1356, 2051):
            for owner in (None, 'self', 'opponent'):
                with self.subTest(mark=mark, owner=owner):
                    b, u, v = fixture(mark)
                    if owner:
                        (u if owner == 'self' else v).status['冻伤'] = 2
                    souls.start(b, u, v)
                    self.assertEqual(u.shield, 400 if owner else 0)
                    self.assertEqual(sum(n == 0 for n in v.pp.values()), int(bool(owner) and mark == 1356))

    def test_1356_2051_priority_tracks_previous_use_through_prepare_only(self):
        for mark in (1356, 2051):
            b, u, v = fixture(mark)
            attack, status = cast(u, v), cast(u, v, False)
            self.assertEqual(souls.priority_bonus(b, u, attack.id), 0)
            u.last_move = attack.id   # engine sets this before prepare
            souls.prepare(b, attack)
            self.assertEqual(u.temp['增伤'], 0)
            souls.used(b, attack)
            state = b.snapshot(), b.rng.getstate()
            self.assertEqual([souls.priority_bonus(b, u, c.id) for c in (attack, status, attack)], [1, 0, 1])
            self.assertEqual((b.snapshot(), b.rng.getstate()), state)
            with patch.object(b.rng, 'randint', return_value=100) as draw:
                souls.prepare(b, attack)
                self.assertEqual(u.temp['增伤'], 1 if mark == 1356 else .5)
                self.assertEqual(draw.call_count, int(mark == 1356))
            souls.used(b, attack)
            self.assertEqual(u.temp['增伤'], 0)
            u.reset_field()
            self.assertEqual(souls.priority_bonus(b, u, attack.id), 0)

    def test_1356_2051_change_type_heal_and_status_failures(self):
        for mark in (1356, 2051):
            b, u, v = fixture(mark)
            souls.used(b, cast(u, v, missed=True))
            self.assertEqual(u.attempts, [])
            v.give('免异常', 1)
            u.hp = 1100
            souls.used(b, cast(u, v, False, invalid=True))
            self.assertEqual(u.hp, 1200)
            self.assertEqual(v.hp, 2600 if mark == 1356 else 1900)
            self.assertEqual(len(u.attempts), 1)
            if mark == 2051:
                self.assertNotIn(u.attempts[0][0], RESTRICT)
            souls.finish(b, u, v)
            self.assertEqual(v.hp, 1600 if mark == 1356 else 1900)

    def test_1356_success_does_not_schedule_end_drain(self):
        b, u, v = fixture(1356)
        souls.used(b, cast(u, v))
        souls.used(b, cast(u, v))
        self.assertEqual(len(v.status), 1)
        souls.finish(b, u, v)
        self.assertEqual(v.hp, 3000)

    def test_2051_first_use_layers_and_pp_threshold(self):
        b, u, v = fixture(2051)
        move = cast(u, v)
        for _ in range(6):
            souls.used(b, move)
            u.reset_field()
        self.assertEqual(u.memory['旧日之晷'], 5)
        u.hp = 200
        u.pp[move.id] -= 11
        souls.start(b, u, v)
        self.assertEqual(u.hp, 200)
        advance(u)
        u.pp[move.id] -= 1
        souls.start(b, u, v)
        self.assertEqual((u.hp, u.pp[move.id]), (u.maxhp, move.move.pp))

    def test_2051_abnormal_at_start_vs_shield_at_finish_and_stay(self):
        b, u, v = fixture(2051)
        u.hp = 200
        souls.start(b, u, v)
        u.shield, v.shield = 200, 150
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 550)
        self.assertIn('衰弱', v.status)
        souls.used(b, cast(u, v))
        advance(u)
        souls.start(b, u, v)
        b.cleanse(v)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 550)
        self.assertEqual(v.status, {})

    def test_effective_shield_query_respects_disabled_points_without_consuming_them(self):
        # The pre-049d9d7 engine lacks the query. Simulate only its documented
        # input on that baseline, using the engine itself when available.
        for mark in (2051, 1389):
            b, u, v = fixture(mark)
            u.shield, v.shield = 200, 150
            u.memory['蚀砚之泪'] = 3
            if not hasattr(b, 'effective_shield'):
                b.effective_shield = lambda p: 0 if p.memory['蚀砚之泪'] >= 3 else p.shield
            if mark == 2051:
                u.hp = 200
                souls.start(b, u, v)
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 350)
            else:
                u.stages['atk'] = 2
                with patch.object(b.rng, 'random', return_value=.1) as draw:
                    souls.after_attack(b, cast(u, v, damage=100))
                    draw.assert_not_called()
                self.assertEqual(v.hp, 2950)
            self.assertEqual((u.shield, v.shield), (200, 150))

    def test_2051_one_pp_at_declaration_only_matching_type_once_per_entry(self):
        b, u, v = fixture(2051, foe=4126)
        attack, status = cast(v, u), cast(v, u, False)
        other = next(mid for mid, m in v.skills.items() if m.attack and mid != attack.id)
        v.pp[other] = 1
        souls.opponent_use(b, u, v, attack)
        self.assertFalse(attack.invalid)
        souls.used(b, cast(u, v))
        souls.opponent_use(b, u, v, status)
        self.assertFalse(status.invalid)
        souls.opponent_use(b, u, v, attack)
        self.assertTrue(attack.invalid)
        self.assertFalse(b.execute(v, attack.id, True).invalid)
        u.reset_field()
        v.pp[other] = 2
        v.pp[attack.id] = 2
        c = b.execute(v, attack.id, True)
        self.assertFalse(c.invalid)  # 2 -> 1 on the current skill
        self.assertEqual(v.pp[attack.id], 1)
        c = b.execute(v, attack.id, True)
        self.assertTrue(c.invalid)   # 1 -> 0
        self.assertEqual(v.pp[attack.id], 0)
        self.assertEqual(u.memory['旧日之晷'], 1)

    def test_2051_extra_invalidation_and_ambiguous_double_cost(self):
        b, u, v = fixture(2051, foe=4126)
        u.memory['旧日之晷'] = 1
        u.pp[cast(u, v).id] -= 12
        souls.start(b, u, v)
        mid = cast(v, u).id
        v.give('耗竭双倍', 1)
        v.pp[mid] = 2
        self.assertFalse(b.execute(v, mid, True).invalid)
        advance(v)
        v.pp[mid] = 1
        self.assertTrue(b.execute(v, mid, True).invalid)
        v.pp[mid] = 1
        self.assertTrue(b.execute(v, mid, True).invalid)
        v.pp[mid] = 1
        self.assertFalse(b.execute(v, mid, True).invalid)

    def test_2051_pre_use_snapshot_overrides_pp_after_cost_and_effects(self):
        for previous, actual in ((1, 5), (2, 0), (0, 1)):
            b, u, v = fixture(2051, foe=4126)
            u.memory['旧日之晷'] = 1
            c = cast(v, u)
            c.pp_before_use = previous
            v.last_move, v.pp[c.id] = c.id, actual
            souls.opponent_use(b, u, v, c)
            self.assertEqual(c.invalid, previous == 1)
            self.assertEqual(u.charges['旧日之晷已用'], int(previous == 1))

    def test_2051_named_damage_source_survives_owner_swap_without_double_reduction(self):
        b, u, v = fixture(2051)
        u.status['麻痹'] = 3
        souls.start(b, u, v)
        c = cast(v, u)
        # Direct attacks on the caster keep the existing incoming_damage path.
        self.assertIsNone(souls.tether_damage(b, v, u, '攻击', 101, c))
        self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 101, c), 50)
        for kind in ('百分比', '固定', '属性'):
            self.assertEqual(souls.tether_damage(b, v, u, kind, 101, None), 50)
            self.assertIsNone(souls.incoming_damage(b, u, v, kind, 101, None))
        b.switch(0, 1)
        ally = b.front(0)
        self.assertEqual(souls.tether_damage(b, v, ally, '攻击', 101, cast(v, ally)), 50)
        for src, target, kind, event in ((None, ally, '属性', None), (v, ally, '真实', None),
                                         (v, ally, '攻击', c), (v, ally, '攻击', cast(v, ally, bonus=True)),
                                         (v, v, '固定', None), (v, u, '固定', None)):
            self.assertIsNone(souls.tether_damage(b, src, target, kind, 101, event))
        v.stay += 1
        self.assertIsNone(souls.tether_damage(b, v, ally, '百分比', 101, None))
        v.stay = 1
        b.rules_version = 4
        self.assertIsNone(souls.tether_damage(b, v, ally, '百分比', 101, None))
        b.rules_version = 5
        u.soul_eid = 0
        self.assertIsNone(souls.tether_damage(b, v, ally, '百分比', 101, None))

    def test_2051_tethers_persist_status_and_halve_identified_damage(self):
        b, u, v = fixture(2051)
        c = cast(v, u)
        u.status['冻伤'] = u.turn+1
        souls.start(b, u, v)
        self.assertEqual(v.charges['宙变之殢'], 1)
        self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 105, c), 52)
        self.assertIsNone(souls.incoming_damage(b, u, v, '真实', 105, c))
        self.assertIsNone(souls.incoming_damage(b, u, v, '固定', 105, None))
        v.stay = 2
        self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 105, c))
        v.give('免异常', 2)
        souls.finish(b, u, v)
        self.assertEqual(v.charges['宙变之殢'], 4)
        self.assertEqual(souls.incoming_damage(b, u, v, '百分比', 104, c), 52)
        v.status['烧伤'] = v.turn+1
        b.finish_conditions(with_hooks=True)
        self.assertEqual(v.status['烧伤'], v.turn+2)
        self.assertFalse(u.status)
        souls.start(b, u, v)
        souls.finish(b, u, v)
        self.assertEqual(v.charges['宙变之殢'], 5)
        v.reset_field()
        self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 105, c))

    def test_2051_tether_and_star_redemption_do_not_extend_same_status_twice(self):
        b, u, v = fixture(2051)
        v.status.update(星赎=3, 烧伤=3, 凝滞=3)
        souls.start(b, u, v)
        b.finish_conditions(with_hooks=True)
        self.assertEqual(v.status, dict(星赎=4, 烧伤=4, 凝滞=4))

    def test_1357_paralysis_is_sampled_twice_at_different_phases(self):
        b, u, v = fixture(1357)
        v.status['麻痹'] = 2
        souls.start(b, u, v)
        souls.finish(b, u, v)
        self.assertEqual(u.value('魂印先制'), 0)
        b.cleanse(v)
        for c in (cast(u, v, invalid=True), cast(u, v, missed=True),
                  cast(u, v, hit_muted=True), cast(u, v, False)):
            souls.used(b, c)
        self.assertEqual(v.hp, 3000)
        souls.used(b, cast(u, v, damage=0))
        self.assertEqual(v.hp, 2000)
        souls.finish(b, u, v)
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 0)
        advance(u)
        self.assertEqual([souls.priority_bonus(b, u, i) for i in u.skills], [1]*5)
        souls.used(b, cast(u, v, damage=20))
        self.assertEqual(v.hp, 2000)
        advance(u)
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 0)

    def test_1357_blood_shield_only_on_active_switch_turn(self):
        b, u, v = fixture(1357)
        with patch.object(b.rng, 'randint', return_value=25) as draw:
            self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 100, cast(v, u)))
            b.switch(0, 1)
            b.switch(0, 0)
            self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 100, cast(v, u)), 75)
            self.assertIsNone(souls.incoming_damage(b, u, v, '百分比', 100, None))
            self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 100, cast(v, u, bonus=True)))
            b.switch(0, 1, entering=True)
            b.switch(0, 0, entering=True)
            self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 100, cast(v, u)))
            advance(u)
            u.stay = 1
            self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 100, cast(v, u)))
            draw.assert_called_once_with(25, 50)

    def test_1357_active_departure_passes_pact_once_to_the_next_front(self):
        b, owner, v = fixture(1357, allies=(4125,))
        owner.stages['spe'] = 6
        amount = owner.base['spe']*70//100
        souls.leave(b, owner, v, '主动')
        b.switch(0, 2)
        u = b.front(0)
        souls.successor_enter(b, u)
        self.assertFalse(u.value('神王血盾'))
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertFalse(b.purge(u))
        attack, status = cast(u, v, hits=4), cast(u, v, False)
        self.assertEqual(b.priority(0, attack.id), attack.move.priority+2)
        self.assertEqual(b.priority(0, status.id), status.move.priority)
        souls.successor_used(b, attack)
        self.assertEqual(v.hp, 3000-amount)
        self.assertIsNone(souls.successor_damage(b, u, '攻击', 100, cast(v, u)))
        advance(u)
        souls.successor_enter(b, u)  # no second grant
        self.assertFalse(u.value('免异常'))
        u.hp = 10
        souls.successor_used(b, status)
        self.assertEqual(u.hp, 10+amount)
        self.assertEqual(sum(pp == 0 for pp in v.pp.values()), 1)
        advance(u)
        self.assertEqual(u.value('攻击先制'), 2)
        advance(u)
        self.assertFalse(u.value('攻击先制') or u.value('神王血契'))
        b.switch(0, 1)
        souls.successor_enter(b, b.front(0))
        self.assertFalse(b.front(0).value('神王血契'))

    def test_1357_death_grants_both_on_first_replacement_turn(self):
        b, owner, v = fixture(1357, allies=(4125,))
        owner.hp = 0
        b.resolve_ko()
        self.assertEqual((owner.out, b.pending), (True, (0,)))
        souls.leave(b, owner, v, '阵亡')
        b.step('switch:2', 'wait')
        u = b.front(0)
        souls.successor_enter(b, u)
        self.assertTrue(u.value('神王血契') and u.value('神王血盾'))
        with patch.object(b.rng, 'randint', return_value=50) as draw:
            self.assertEqual(souls.successor_damage(b, u, '攻击', 101, cast(v, u)), 50)
            self.assertIsNone(souls.successor_damage(b, u, '真实', 101, None))
            self.assertIsNone(souls.successor_damage(b, u, '固定', 101, None))
            self.assertIsNone(souls.successor_damage(b, u, '攻击', 101, cast(v, u, missed=True)))
            advance(u)
            self.assertIsNone(souls.successor_damage(b, u, '攻击', 101, cast(v, u)))
            draw.assert_called_once_with(25, 50)
        before = b.snapshot(), b.rng.getstate()
        for c in (cast(u, v, bonus=True), cast(u, v, missed=True), cast(u, v, invalid=True)):
            souls.successor_used(b, c)
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        stale = cast(u, v)
        v.entries += 1
        souls.successor_used(b, stale)
        self.assertEqual(v.hp, 3000)
        b.switch(0, 1)
        self.assertFalse(u.value('神王血契'))

    def test_1357_no_legacy_for_ineligible_departure_or_wrong_version(self):
        for reason, flag in (('驱逐', ''), ('献祭', ''), ('阵亡', '不触发遗愿'),
                             ('主动', '旧版'), ('主动', '错 EID'), ('主动', '非试验')):
            b, owner, v = fixture(1357)
            if reason in ('阵亡', '献祭'):
                owner.out, owner.hp = True, 0
            if flag == '旧版':
                b.rules_version = 4
            elif flag == '错 EID':
                owner.soul_eid = 0
            elif flag == '非试验':
                b.experimental = False
            elif flag:
                owner.temp[flag] = 1
            before = b.snapshot()
            souls.leave(b, owner, v, reason)
            self.assertEqual(b.snapshot(), before, (reason, flag))

    def test_1357_successor_does_not_overwrite_timed_bonuses(self):
        b, owner, v = fixture(1357, allies=(4125,))
        souls.leave(b, owner, v, '主动')
        b.previous[0], b.index[0] = 0, 2
        u = b.front(0)
        u.give('免异常', 4)
        u.give('攻击先制', 1, 3)
        souls.successor_enter(b, u)
        self.assertEqual(u.value('攻击先制'), 3)
        self.assertTrue(u.effects['攻击先制'].removable)
        self.assertTrue(souls.pact_immunity(b, u))
        advance(u)
        self.assertFalse(souls.pact_immunity(b, u))
        self.assertTrue(u.value('免异常'))
        self.assertFalse(u.value('攻击先制'))

    def test_1357_innate_pact_survives_purge_and_does_not_recurse(self):
        b, owner, v = fixture(1357, allies=(4125,))
        souls.leave(b, owner, v, '主动')
        b.previous[0], b.index[0] = 0, 2
        u = b.front(0)
        u.give('免异常', 2)
        souls.successor_enter(b, u)
        self.assertTrue(b.purge(u))
        self.assertTrue(souls.pact_immunity(b, u))
        self.assertFalse(souls.pact_immunity(b, owner))
        c = cast(u, v, hits=4)
        damage = b.damage
        def nested(*args):
            if not getattr(nested, 'active', False):
                nested.active = True
                souls.successor_used(b, c)
            return damage(*args)
        with patch.object(b, 'damage', side_effect=nested) as charge:
            souls.successor_used(b, c)
            self.assertEqual(charge.call_count, 1)
        self.assertEqual(v.hp, v.maxhp-owner.base['spe']*70//100)
        owner.soul_eid = 0
        self.assertFalse(souls.pact_immunity(b, u))

    def test_1389_sum_positive_levels_only_and_shield_fallback(self):
        for shield, chance, immune, damage, bonus in (
                (0, .1, False, 75, 0), (1, .49, False, 90, 0),
                (1, .5, False, 90, 1), (1, .1, True, 90, 1)):
            b, u, v = fixture(1389)
            u.stages.update(atk=2, spe=1, spa=-2)
            u.shield = shield
            if immune:
                v.give('免异常', 1)
            with patch.object(b.rng, 'random', return_value=chance) as draw:
                souls.after_attack(b, cast(u, v))
                souls.after_attack(b, cast(u, v, damage=100))
                self.assertEqual(draw.call_count, shield)
            self.assertEqual((v.hp, u.stages['atk']), (3000-damage, 2+bonus))
            self.assertEqual('石化' in v.status, bool(shield and not bonus))

    def test_1389_status_conversion_is_failure_and_ko_stops_followup(self):
        b, u, v = fixture(1389)
        u.shield = 10
        b.party[v.side]['星执'] = '石化'
        with patch.object(b.rng, 'random', return_value=.1):
            souls.after_attack(b, cast(u, v, damage=1))
            self.assertEqual((u.up, list(v.status)), (6, ['星赐']))
            v.hp = 1
            souls.after_attack(b, cast(u, v, damage=1))
        self.assertEqual((v.hp, len(u.attempts)), (0, 1))

    def test_1389_zero_loss_vs_miss_and_single_payment_for_multi_hit(self):
        b, u, v = fixture(1389)
        u.stages['atk'] = 2
        for c in (cast(u, v, invalid=True), cast(u, v, missed=True),
                  cast(u, v, False), cast(u, v, bonus=True), cast(u, v, hit_muted=True)):
            souls.used(b, c)
        self.assertEqual(v.hp, 3000)
        for n, hp in ((0, 2950), (60, 2900)):
            c = cast(u, v, hits=3, raw=60, damage=n, limited=not n)
            souls.after_attack(b, c)
            souls.used(b, c)
            self.assertEqual(v.hp, hp)

    def test_1389_positive_removal_petrifies_or_both_purge_and_shield(self):
        for immune, locked in ((False, False), (True, False), (True, True)):
            b, u, v = fixture(1389)
            if immune:
                v.give('免异常', 1, removable=False)
            v.give('必中', 1)
            if locked:
                v.give('锁回合', 1, removable=False)
            for gone in ({}, {'atk': -1}, {'def': 0}):
                souls.boosts_cleared(b, u, v, gone)
            self.assertEqual(u.attempts, [])
            souls.boosts_cleared(b, u, v, {'atk': 1, 'spa': 2})
            self.assertEqual(u.attempts, [('石化', 1)])
            self.assertEqual('石化' in v.status, not immune)
            self.assertEqual(u.shield, 400 if immune else 0)
            self.assertEqual(v.value('必中'), int(locked or not immune))

    def test_1409_entry_survivors_and_damage_reduction(self):
        for mode, shield, loss in (('alive', 350, 100), ('fallen', 250, 75), ('vanished', 250, 100)):
            b, u, v = fixture(1409)
            ally = b.teams[0][1]
            if mode != 'alive':
                ally.hp, ally.out = 0, True
                ally.memory['消逝'] = int(mode == 'vanished')
            souls.enter(b, u, v)
            self.assertEqual(u.shield, shield)
            self.assertFalse(b.purge(u))
            for kind in ('固定', '百分比'):
                self.assertEqual(b.damage(v, u, 100, kind), loss)

    def test_1409_hit_counter_or_pp_and_status_recovery(self):
        for abnormal, roll, fixed, pp in ((False, .49, 300, 0), (False, .5, 0, 2), (True, .1, 0, 0)):
            b, u, v = fixture(1409)
            u.hp = 300
            if abnormal:
                u.status['疲惫'] = 2
            souls.start(b, u, v)
            b.cleanse(u)
            self.assertEqual(u.value('镇世克制上限'), 2 if abnormal else 0)
            with patch.object(b.rng, 'random', return_value=roll), patch.object(b.rng, 'randint', side_effect=max):
                for c in (cast(v, u, invalid=True), cast(v, u, missed=True),
                          cast(v, u, hit_muted=True), cast(v, u, False), cast(v, u)):
                    souls.opponent_used(b, u, c)
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp), (700 if abnormal else 300, 3000-fixed))
            self.assertEqual(v.pp, {i: max(0, m.pp-pp) for i, m in v.skills.items()})
            advance(u)
            self.assertEqual(u.value('镇世克制上限'), 0)

    def test_2028_dragon_or_life_state_counts_once_without_playable_extras(self):
        b, u, v = fixture(2028, allies=(4586, 4126, 3022))
        _, other, dragon, fallen, vanished = b.teams[0]
        dragon.hp = fallen.hp = vanished.hp = 0
        vanished.memory['消逝'] = 1
        souls.enter(b, u, v)
        self.assertEqual((u.shield, len(b.teams[0])), (500, 5))
        c = cast(u, v)
        souls.prepare(b, c)
        self.assertAlmostEqual(u.temp['增伤'], .5)
        souls.used(b, c)
        for c in (cast(u, v, False), cast(u, v, invalid=True)):
            souls.prepare(b, c)
            self.assertEqual(u.temp['增伤'], 0)
        other.hp = 0
        c = cast(u, v)
        souls.prepare(b, c)
        self.assertAlmostEqual(u.temp['增伤'], .6)

    def test_2028_counter_once_on_landed_zero_and_absorb_actual_pp_by_slot(self):
        b, u, v = fixture(2028, foe=4126)
        souls.start(b, u, v)
        b.pp(u, -2)
        v.pp.update(dict(zip(v.pp, (2, 0, 1, 3, 0))))
        before = tuple(u.pp.values())
        for c in (cast(v, u, invalid=True), cast(v, u, missed=True), cast(v, u, False),
                  cast(v, u, hit_muted=True), cast(v, u, bonus=True)):
            souls.on_attack(b, u, v, c)
        self.assertEqual((v.hp, tuple(u.pp.values())), (3000, before))
        b.after_use(cast(v, u, raw=400, hits=4, limited=True))
        self.assertEqual(v.hp, 2760)
        self.assertEqual(tuple(v.pp.values()), (1, 0, 0, 2, 0))
        self.assertEqual([new-old for new, old in zip(u.pp.values(), before)], [1, 0, 1, 1, 0])
        self.assertFalse(v.value('封攻'))
        advance(v)
        self.assertTrue(v.value('封攻'))
        advance(v)
        self.assertFalse(v.value('封攻'))

    def test_2028_new_status_heals_after_clock_even_if_ailment_expires(self):
        b, u, v = fixture(2028, foe=4126)
        u.hp = 700
        souls.start(b, u, v)
        v.pp.update(dict(zip(v.pp, (2, 0, 3, 3, 0))))
        self.assertTrue(b.inflict(v, u, '中毒'))
        souls.on_attack(b, u, v, cast(v, u, damage=200))
        self.assertEqual((u.hp, v.hp), (700, 3000))
        b.finish_conditions(with_hooks=True)
        self.assertEqual((u.hp, u.status), (940, {}))
        self.assertEqual(tuple(v.pp.values()), (1, 0, 2, 2, 0))
        advance(v)
        self.assertFalse(v.value('封攻'))  # empty slots did not newly reach zero

    def test_2028_previous_status_and_immunity_not_receipt_and_full_heal_still_drains(self):
        b, u, v = fixture(2028)
        u.status['烧伤'] = u.turn + 3
        u.give('免异常', 1)
        souls.start(b, u, v)
        self.assertFalse(b.inflict(v, u, '中毒'))
        souls.on_attack(b, u, v, cast(v, u))
        expected = {mid: m.pp-1 for mid, m in v.skills.items()}
        self.assertEqual((v.hp, v.pp), (2760, expected))
        b.finish_conditions(with_hooks=True)
        self.assertEqual(v.pp, expected)
        advance(u)
        souls.start(b, u, v)
        self.assertTrue(b.inflict(v, u, '中毒'))
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(v.pp, {mid: max(0, n-1) for mid, n in expected.items()})

    def test_2028_received_then_cleansed_does_not_leak_across_reentry(self):
        b, u, v = fixture(2028)
        u.hp = 500
        souls.start(b, u, v)
        b.inflict(v, u, '麻痹')
        c = cast(v, u)
        souls.on_attack(b, u, v, c)
        b.cleanse(u)
        u.reset_field()
        u.entries += 1
        souls.enter(b, u, v)
        souls.on_attack(b, u, v, c)
        b.finish_conditions(with_hooks=True)
        self.assertEqual((u.hp, v.hp), (500, 3000))
        v.hp = 0
        b.inflict(v, u, '中毒')
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.hp, 740)
        self.assertEqual(v.pp, {i: m.pp for i, m in v.skills.items()})

    @patch.object(souls, '_has_loss_event', return_value=False)
    def test_2028_xuan_dragon_strict_threshold_once_and_no_underflow(self, _legacy):
        b, u, v = fixture(2028)
        def attack(loss=1, after=None):
            c = cast(u, v, damage=loss)
            souls.prepare(b, c)
            v.hp = v.hp-loss if after is None else after
            souls.after_attack(b, c)
            souls.used(b, c)
        v.hp = 241
        attack()
        self.assertEqual((u.maxhp, v.hp), (1200, 240))
        attack(240, after=239)  # lethal damage followed by survival
        for c in (cast(u, v, damage=0), cast(u, v, invalid=True, damage=1),
                  cast(u, v, missed=True, damage=1), cast(u, v, bonus=True, damage=1)):
            souls.after_attack(b, c)
        self.assertEqual((u.maxhp, v.hp), (1200, 239))
        attack()
        self.assertEqual((u.hp, u.maxhp, v.hp), (1200, 1440, 0))
        self.assertEqual(u.memory['玄源之㡣阵亡'], 1)
        v.hp = 201
        u.reset_field()
        souls.enter(b, u, v)
        attack()
        self.assertEqual((u.maxhp, v.hp), (1440, 200))

    def test_2028_nonlethal_attack_waits_for_target_healing(self):
        # 2026-11-20 and 11-21, entries 004/059. 101 HP alone is not a KO.
        from dataclasses import replace
        for version in (14, 15):
            for adjacent in (True, False):
                for side in (0, 1):
                    with self.subTest(version=version, adjacent=adjacent, side=side):
                        teams = [[dict(uid=4186, panel={'hp': 1200})],
                                 [dict(uid=4000, panel={'hp': 1200}), 3056]]
                        b = Battle(*(teams[::-1] if side else teams), experimental=True,
                                   seed=44, rules_version=version, audit=True)
                        u, v = b.front(side), b.front(1-side)
                        if not adjacent:
                            b.teams[v.side][1].hp = 0
                        v.hp = 101
                        sid = 38148
                        u.skills[sid] = replace(u.skills[sid], power=1)
                        c = b.execute(u, sid, True)
                        self.assertTrue(1 < c.damage < 101)
                        saved = version == 15 and adjacent
                        self.assertEqual((u.maxhp, v.hp), (1200, 501 - c.damage) if saved else (1440, 0))
                        self.assertEqual(bool(u.memory['玄源之㡣阵亡']), not saved)

    def test_2028_dragon_uses_lethality_before_retention_after_shields(self):
        # Both targets would finish at 1 HP, but only 404 is a nonlethal hit.
        for version, cover, lost, expected_hp, consumed in (
                (15, 0, 404, 1, False), (15, 1, 404, 0, True),
                (14, 0, 404, 0, True), (15, 405, 0, 405, False)):
            for audit in (True, False):
                with self.subTest(rules=version, cover=cover, audit=audit):
                    b = Battle([4186], [2724], experimental=True, audit=audit, rules_version=version)
                    u, v = b.front(0), b.front(1)
                    self.assertEqual(v.hp, 405)
                    v.cover = cover
                    self.assertEqual(b.damage(u, v, 405, '固定'), lost)
                    self.assertEqual(v.hp, expected_hp)
                    self.assertEqual(bool(u.memory['玄源之㡣阵亡']), consumed)
                    self.assertEqual(u.maxhp, 646 if consumed else 539)

    def test_2028_xuan_before_survival_each_kind_requires_actual_loss(self):
        for kind in ('攻击', '固定', '百分比', '真实', '属性'):
            with self.subTest(kind=kind):
                b, u, v = fixture(2028)
                c = cast(u, v) if kind == '攻击' else None
                v.hp = 0
                souls.dealt_damage(b, u, v, kind, 400, c)
                v.hp = 240
                souls.dealt_damage(b, u, v, kind, 1, c)
                v.hp = 239
                souls.dealt_damage(b, u, v, kind, 0, c)
                self.assertEqual((u.maxhp, v.hp), (1200, 239))
                souls.dealt_damage(b, u, v, kind, 1, c)
                self.assertEqual((u.hp, u.maxhp, v.hp), (1200, 1440, 0))
                v.hp = 15
                souls.dealt_damage(b, u, v, kind, 2, c)
                self.assertEqual((u.maxhp, v.hp), (1440, 15))

    @patch.object(souls, '_has_loss_event', return_value=True)
    def test_2028_xuan_does_not_guess_from_totals_or_react_to_old_cast(self, _current):
        b, u, v = fixture(2028)
        v.hp = 244
        c = cast(u, v, damage=10)
        souls.prepare(b, c)
        v.hp = 234
        souls.after_attack(b, c)
        v.entries += 1
        souls.dealt_damage(b, u, v, '攻击', 10, c)
        b.rules_version = 4
        souls.dealt_damage(b, u, v, '真实', 10, None)
        self.assertEqual((u.maxhp, v.hp), (1200, 234))

    def test_2028_reentrant_on_attack_only_counter_and_siphon_once(self):
        b, u, v = fixture(2028)
        c = cast(v, u, raw=100, hits=4)
        before = tuple(v.pp.values())
        damage = b.damage
        def nested(*args, **kwargs):
            souls.on_attack(b, u, v, c)
            return damage(*args, **kwargs)
        with patch.object(b, 'damage', side_effect=nested) as called:
            souls.on_attack(b, u, v, c)
            souls.on_attack(b, u, v, c)
        self.assertEqual(called.call_count, 1)
        self.assertEqual(v.hp, 2760)
        self.assertEqual(tuple(v.pp.values()), tuple(n - 1 for n in before))

    def test_2028_native_damage_and_legacy_registered_event(self):
        b, u, v = fixture(2028)
        u.hp = 600
        if 'lethal_damage' not in registry.GROUP_SOUL_PHASES:
            # 51dfd30 exposes this event without calling it from Battle.damage.
            adjusted = registry.trial_event(b, u, 'incoming_damage', '攻击', 600, cast(v, u))
            self.assertEqual((adjusted, u.memory['金祖之龍阵亡']), (360, 1))
            return
        kinds = ['攻击', '固定', '百分比', '真实']
        if hasattr(b, 'element_damage'):
            kinds.append('属性')
        for kind in kinds:
            with self.subTest(kind=kind):
                b, u, v = fixture(2028)
                u.hp = 600
                def hit(src, dst, n):
                    if kind == '属性':
                        return b.element_damage(src, dst, n, '普通')
                    return b.damage(src, dst, n, kind, cast=cast(src, dst) if kind == '攻击' else None)
                if kind in ('攻击', '固定', '百分比'):
                    if kind == '攻击':
                        u.shield = 750
                    else:
                        u.cover = 750
                    self.assertEqual(hit(v, u, 600), 0)
                    self.assertFalse(u.memory['金祖之龍阵亡'])
                self.assertEqual(hit(v, u, 750), 360)
                self.assertEqual((u.hp, u.memory['金祖之龍阵亡']), (240, 1))
                self.assertEqual(hit(v, u, 100), 100 if kind == '真实' else 80)
                if souls._has_loss_event():
                    v.hp = 250
                    self.assertEqual(hit(u, v, 10), 10)
                    self.assertEqual((u.maxhp, v.hp), (1200, 240))
                    self.assertEqual(hit(u, v, 10), 10)
                    self.assertEqual((u.maxhp, v.hp), (1440, 0))

    @patch.object(registry, 'GROUP_SOUL_PHASES', frozenset())
    def test_2028_pre_lethal_hook_engine_only_unambiguous_direct_damage(self):
        b, u, v = fixture(2028)
        c = cast(v, u)
        u.hp = 400  # four living/dragon entries count for the entry shield
        self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 400, c))
        u.hp = 601
        self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 600, c))
        u.shield = 100
        self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 650, c))
        u.shield = 0
        u.charges['转化'] = 1
        self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 650, c))
        u.spend('转化')
        self.assertIsNone(souls.incoming_damage(b, u, v, '真实', 650, None))
        self.assertFalse(u.memory['金祖之龍阵亡'])
        with patch('pvp.trial_effects.listeners', return_value=[('other', None)]):
            self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 650, c))
        self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 650, c), 361)
        self.assertEqual(u.memory['金祖之龍阵亡'], 1)
        u.reset_field()
        for kind in ('攻击', '固定', '百分比'):
            self.assertEqual(souls.incoming_damage(b, u, v, kind, 650, c if kind == '攻击' else None), 520)
        self.assertIsNone(souls.incoming_damage(b, u, v, '真实', 650, None))

    @patch.object(registry, 'GROUP_SOUL_PHASES', frozenset(('lethal_damage',)))
    def test_2028_final_packet_after_absorption_never_spends_early(self):
        for kind in ('攻击', '百分比', '固定', '真实', '属性'):
            with self.subTest(kind=kind):
                b, u, v = fixture(2028)
                c = cast(v, u) if kind == '攻击' else None
                u.hp = 600
                self.assertIsNone(souls.incoming_damage(b, u, v, kind, 670, c))
                self.assertFalse(u.memory['金祖之龍阵亡'])
                self.assertIsNone(souls.lethal_damage(b, u, v, kind, 599, c))
                self.assertFalse(u.memory['金祖之龍阵亡'])
                # True and elemental packets may still have both barriers up.
                u.shield = u.cover = 300 if c is None else 0
                self.assertEqual(souls.lethal_damage(b, u, v, kind, 600, c), 360)
                self.assertEqual((u.hp, u.memory['金祖之龍阵亡']), (600, 1))
                u.hp -= 360
                self.assertEqual(souls.incoming_damage(b, u, v, kind, 600, c),
                                 None if kind == '真实' else 480)
                self.assertIsNone(souls.lethal_damage(b, u, v, kind, 480, c))
                self.assertEqual(u.memory['金祖之龍阵亡'], 1)

    def test_2028_post_shield_strict_entry_shield_threshold_and_low_hp(self):
        b, u, v = fixture(2028)
        u.hp = 100
        self.assertIsNone(souls.lethal_damage(b, u, v, '真实', 400, None))
        self.assertFalse(u.memory['金祖之龍阵亡'])
        self.assertEqual(souls.lethal_damage(b, u, v, '真实', 401, None), 0)
        self.assertEqual(u.hp, 100)  # no invented healing when already below 20%
        b, u, v = fixture(2028)
        u.hp = 320
        b.teams[0][1].hp = 0
        self.assertEqual(souls.lethal_damage(b, u, v, '固定', 320, None), 80)

    def test_2028_no_retention_on_unrelated_old_or_stale_events(self):
        b, u, v = fixture(2028)
        stale = cast(v, u)
        u.entries += 1
        for c in (stale, cast(v, u, bonus=True), cast(v, u, missed=True), cast(v, u, invalid=True)):
            self.assertIsNone(souls.lethal_damage(b, u, v, '攻击', 2000, c))
        for kind in ('归零', '消耗', '复活'):
            self.assertIsNone(souls.lethal_damage(b, u, v, kind, 2000, None))
        b.rules_version = 4
        self.assertIsNone(souls.lethal_damage(b, u, v, '真实', 2000, None))
        b.rules_version = 5
        b.index[0] = 1
        self.assertIsNone(souls.lethal_damage(b, u, v, '真实', 2000, None))
        self.assertFalse(u.memory['金祖之龍阵亡'])
        b, u, v = fixture(1409)
        self.assertIsNone(souls.lethal_damage(b, u, v, '真实', 2000, None))

    def test_1389_2051_use_effective_shield_without_consuming_it(self):
        for mark in (1389, 2051):
            b, u, v = fixture(mark)
            u.hp = 300
            u.stages['atk'] = 2
            souls.start(b, u, v)
            with patch.object(b, 'effective_shield', create=True,
                              side_effect=lambda p: 130 if p is u else 250):
                if mark == 1389:
                    souls.after_attack(b, cast(u, v, damage=1))
                    self.assertEqual(v.hp, 2940)
                else:
                    souls.finish(b, u, v)
                    self.assertEqual(u.hp, 680)
            self.assertEqual((u.shield, v.shield), (0, 0))

    def test_ordinary_bonus_adds_to_existing_increase_across_segments_then_resets(self):
        for mark in (1356, 2051, 2028):
            with self.subTest(mark=mark):
                b, u, v = fixture(mark)
                u.give('增伤', 1, .2)
                u.temp['增伤'] = .1
                souls.used(b, cast(u, v))
                first = cast(u, v, power=100)
                with patch.object(b.rng, 'randint', return_value=50):
                    souls.prepare(b, first)
                for segment in (first, cast(u, v, power=100)):
                    b.strike(segment)
                    self.assertAlmostEqual(segment.multiplier, 1.6 if mark == 2028 else 1.8)
                souls.used(b, first)
                self.assertEqual((u.value('增伤'), u.temp['增伤']), (.2, .1))

    def test_interrupted_bonus_does_not_leak_on_same_turn_reentry(self):
        b, u, v = fixture(2028)
        u.temp['增伤'] = .2
        souls.prepare(b, cast(u, v))
        self.assertEqual(u.temp['增伤'], .5)
        u.reset_field()
        u.entries += 1
        souls.enter(b, u, v)
        self.assertEqual(u.temp['增伤'], .2)

    def test_1410_steal_only_if_an_opposing_boost_exists(self):
        for boost, locked in ((0, False), (2, False), (2, True)):
            b, u, v = fixture(1410)
            u.status['烧伤'] = 2
            v.stages['atk'] = boost
            if locked:
                v.give('锁强化', 1)
            souls.start(b, u, v)
            self.assertEqual(u.stages['atk'], 0 if locked else boost)
            self.assertEqual(len(v.status), 0 if boost else 2)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 100)

    def test_1410_strict_damage_threshold_after_reduction(self):
        b, u, v = fixture(1410)
        souls.start(b, u, v)
        for raw in (600, 602):
            c = cast(v, u)
            c.damage = b.damage(v, u, raw, '攻击', cast=c)
            self.assertEqual(c.damage, raw//2)
            souls.opponent_used(b, u, c)
            self.assertEqual('失明' in v.status, raw > 600)
        advance(u)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)

    def test_1409_1410_non_attack_retaliation_excludes_bonus_and_stale_casts(self):
        for mark in (1409, 1410):
            b, u, v = fixture(mark)
            souls.start(b, u, v)
            before = b.snapshot(), b.rng.getstate()
            souls.opponent_used(b, u, cast(v, u, bonus=True, damage=350))
            stale = cast(v, u, damage=350)
            stale.target_entry -= 1
            souls.opponent_used(b, u, stale)
            self.assertEqual((b.snapshot(), b.rng.getstate()), before)
            if mark == 1410:
                b.after_use(cast(v, u, hits=3, damage=350))
                self.assertEqual(u.attempts, [('失明', 1)])

    def test_1438_1992_burn_priority_and_distinct_stage_floors(self):
        for mark, expected in ((1438, 2), (1992, -1)):
            b, u, v = fixture(mark)
            v.stages.update(atk=3, spe=-2, spa=-6)
            v.status['烧伤'] = 2
            v.give('必中', 1)
            souls.finish(b, u, v)
            self.assertEqual((v.stages['atk'], v.stages['spe'], v.stages['spa']), (expected, -3, -6))
            self.assertEqual(v.value('必中'), 1)
            advance(u)
            self.assertEqual([souls.priority_bonus(b, u, i) for i in u.skills], [1]*5)

    def test_1438_1992_purge_success_vs_protection_and_actual_heal(self):
        for mark in (1438, 1992):
            b, u, v = fixture(mark)
            u.hp = 1150
            v.give('必中', 1)
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp, v.value('必中')), (1150, 3000, 0))
            v.give('锁回合', 1)
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp), (1200, 2950 if mark == 1992 else 2600))

    def test_1992_pp_fifth_first_only_after_failed_purge_and_partial_recovery(self):
        for initial in (100, 1000):
            b, u, v = fixture(1992, foe=4126)
            u.hp = initial
            v.pp.update(dict(zip(v.pp, (7, 1, 0, 3, 4))))
            before = list(v.pp.values())
            souls.finish(b, u, v)
            self.assertEqual(list(v.pp.values()), [3, 0, 0, 2, 3] if initial == 100 else before)
        b, u, v = fixture(1992)
        u.hp = 100
        before = v.pp.copy()
        souls.finish(b, u, v)
        self.assertEqual(v.pp, before)

    def test_1438_1992_35067_forces_each_segment_and_expires_after_use(self):
        for mark in (1438, 1992):
            with self.subTest(mark=mark):
                b, u, v = fixture(mark)
                souls.enter(b, u, v)
                if mark == 1438:
                    u.give('灼心之焰', 1, removable=False)
                u.stages['atk'] = 1
                v.stages['def'] = -1
                u.give('必中', 1)
                with patch.object(b, 'strike', wraps=b.strike) as strikes, patch.object(
                        b.rng, 'random', return_value=.9):
                    b.execute(u, 35067, True)
                    self.assertEqual([k.args[0].crit for k in strikes.call_args_list], [True]*3)
                    self.assertNotIn('必暴', u.effects)
                    strikes.reset_mock()
                    b.execute(u, 35067, True)
                    self.assertTrue(strikes.call_count > 1)
                    self.assertFalse(any(k.args[0].crit for k in strikes.call_args_list))

    def test_1992_interrupted_flame_does_not_replace_or_remove_independent_crit(self):
        b, u, v = fixture(1992)
        souls.enter(b, u, v)
        u.stages['atk'] = 1
        c = Cast(u, v, u.skills[35067], True)
        souls.prepare(b, c)
        self.assertTrue(u.value('必暴'))
        souls.leave(b, u, v, '主动')
        self.assertNotIn('必暴', u.effects)
        souls.prepare(b, c)
        u.give('必暴', 2, later=True)
        grant = u.effects['必暴']
        souls.used(b, c)
        self.assertIs(u.effects['必暴'], grant)
        souls.enter(b, u, v)
        souls.prepare(b, c)
        souls.leave(b, u, v, '主动')
        self.assertIs(u.effects['必暴'], grant)
        self.assertFalse(u.value('必暴'))
        advance(u)
        self.assertTrue(u.value('必暴'))

    def test_1992_blessing_consumed_by_hit_only(self):
        b, u, v = fixture(1992)
        souls.enter(b, u, v)
        for c in (cast(u, v, False), cast(u, v, missed=True), cast(u, v, invalid=True)):
            self.assertEqual(souls.priority_bonus(b, u, c.id), int(c.move.attack))
            souls.prepare(b, c)
            souls.used(b, c)
            self.assertFalse(c.crit)
            self.assertEqual(u.up, 0)
        c = cast(u, v)
        souls.prepare(b, c)
        self.assertTrue(c.crit)
        souls.used(b, cast(u, v, hit_muted=True))
        self.assertEqual(u.up, 0)
        souls.used(b, c)
        self.assertEqual(set(u.stages.values()), {1})
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)

    def test_1438_clear_reaction_and_next_attack_only(self):
        for immune in (False, True):
            b, u, v = fixture(1438)
            if immune:
                v.give('免异常', 1)
            attack, status = cast(u, v, hits=3), cast(u, v, False)
            souls.boosts_cleared(b, u, v, {'spe': 2})
            self.assertEqual('焚烬' in v.status, not immune)
            self.assertEqual(souls.priority_bonus(b, u, attack.id), 0)
            advance(u)
            before = b.snapshot(), b.rng.getstate()
            for _ in range(2):
                self.assertEqual(souls.priority_bonus(b, u, status.id), 0)
                self.assertEqual(souls.priority_bonus(b, u, attack.id), int(immune))
            self.assertEqual((b.snapshot(), b.rng.getstate()), before)
            souls.prepare(b, attack)
            self.assertEqual(attack.crit, immune)
            souls.used(b, attack)
            self.assertEqual((u.up, sum(u.stages.values())), (2, 2) if immune else (0, 0))
            self.assertEqual(souls.priority_bonus(b, u, attack.id), 0)
            advance(u)
            self.assertEqual(souls.priority_bonus(b, u, attack.id), 0)

    def test_1438_no_hit_bonus_and_refresh_survives_previous_expiration(self):
        for flags in (dict(missed=True), dict(invalid=True), dict(hit_muted=True)):
            b, u, v = fixture(1438)
            v.give('免异常', 3)
            souls.boosts_cleared(b, u, v, {'def': 1})
            advance(u)
            souls.boosts_cleared(b, u, v, {'atk': 1})
            attack = cast(u, v, **flags)
            souls.used(b, attack)
            self.assertEqual(u.up, 0)
            advance(u)
            self.assertEqual(souls.priority_bonus(b, u, attack.id), 1)
            u.reset_field()
            self.assertEqual(souls.priority_bonus(b, u, attack.id), 0)

    def test_1992_dual_status_only_renews_flame_if_neither_applies(self):
        for immune, status, flame in (('', {'烧伤', '焚烬'}, 0), ('免异常', set(), 1),
                                      ('免弱化异常', {'焚烬'}, 0)):
            b, u, v = fixture(1992)
            souls.enter(b, u, v)
            souls.used(b, cast(u, v))
            self.assertEqual(u.charges['灼阳之焰'], 0)
            if immune:
                v.give(immune, 1)
            souls.boosts_cleared(b, u, v, {'atk': 1})
            self.assertEqual(set(v.status), status)
            self.assertEqual(u.charges['灼阳之焰'], flame)

    def test_1992_counter_element_means_pet_not_move_and_requires_flame(self):
        b, u, v = fixture(1992)
        souls.enter(b, u, v)
        souls.opponent_use(b, u, v, cast(v, u))
        v.element = '水'
        souls.opponent_use(b, u, v, cast(v, u, False))
        souls.opponent_use(b, u, v, cast(v, u, bonus=True))
        stale = cast(v, u)
        v.entries += 1
        souls.opponent_use(b, u, v, stale)
        self.assertEqual(u.up, 0)
        souls.opponent_use(b, u, v, cast(v, u, missed=True))
        souls.opponent_use(b, u, v, cast(v, u, invalid=True))
        self.assertEqual(set(u.stages.values()), {1})
        u.stages = dict.fromkeys(u.stages, 0)
        u.spend('灼阳之焰')
        souls.opponent_use(b, u, v, cast(v, u))
        self.assertEqual(u.up, 0)

    def test_no_effect_on_defeated_or_departed_targets(self):
        for mark in (1357, 1389, 1992):
            b, u, v = fixture(mark)
            u.stages['atk'] = 2
            v.status['麻痹'] = 2
            souls.start(b, u, v)
            c = cast(u, v, damage=100)
            v.entries += 1
            souls.used(b, c)
            souls.after_attack(b, c)
            self.assertEqual(v.hp, 3000)
            u.hp, v.hp = 100, 0
            souls.finish(b, u, v)
            self.assertEqual(u.hp, 100)
