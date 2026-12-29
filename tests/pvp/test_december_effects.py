"""Rules 11 and 12. Exercise actual learnsets and the recorded, ordered SeerAPI rows."""

import unittest

from pvp import Battle, trial_effects as effects
from pvp.state import Cast
from pvp.terms import references
from tests.pvp import NEUTRAL


def fixture(uid, sid, *, version=11, target=NEUTRAL, first=True, **spec):
    b = Battle([dict(uid=uid, **spec)], [target], seed=33, experimental=True, audit=True, rules_version=version)
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], first)


def supported(sid, eid, version=11):
    rows = references()['skills'][str(sid)]
    flags = effects.covered(sid, rules_version=version)
    return flags[next(i for i, row in enumerate(rows) if row[0] == eid)]


class ActualRecovery(unittest.TestCase):
    """Healing first, including a capped credit. A drain still debits first."""

    def test_full_and_partial_credit_in_both_rule_paths(self):
        for uid, sid in ((3414, 25605), (3389, 25534)):
            for missing in (0, 37):
                for version in (11, 12):
                    with self.subTest(uid=uid, missing=missing, version=version):
                        b, c = fixture(uid, sid, version=version)
                        u, v = c.user, c.target
                        u.hp -= missing
                        b.step(sid, 20017)
                        self.assertEqual(u.hp, u.maxhp)
                        n = u.maxhp if uid == 3414 else u.maxhp//2
                        self.assertEqual(v.maxhp-v.hp, missing if version >= 12 else min(v.maxhp, n))

    def test_reduction_sealing_and_reaction_are_resolved_before_damage(self):
        for marker, value in (('受疗降低', 50), ('禁疗', 1), ('恢复转伤', 2)):
            with self.subTest(marker=marker):
                b, c = fixture(3389, 25534, version=12)
                u, v = c.user, c.target
                u.hp = u.maxhp//2
                hp = u.hp
                u.give(marker, 2, value)
                b.step(c.id, 20017)
                n = u.maxhp//2
                gain = n//2 if marker == '受疗降低' else 0
                self.assertEqual(u.hp, hp + gain - (n//2 if marker == '恢复转伤' else 0))
                self.assertEqual(v.maxhp-v.hp, gain)

    def test_1239_looks_at_hp_before_recovery(self):
        for low in (False, True):
            b, c = fixture(3586, 26057, version=12)
            u, v = c.user, c.target
            u.hp = (u.maxhp+1)//2 - low
            start = u.hp
            u.give('受疗降低', 2, 50)
            b.step(c.id, 20017)
            self.assertEqual(u.hp - start, u.maxhp//4)
            self.assertEqual(v.maxhp-v.hp, u.maxhp//4 if low else 0)

    def test_1695_retains_explicit_full_hp_alternative(self):
        for missing in (0, 37):
            b, c = fixture(3739, 29211, version=12)
            u, v = c.user, c.target
            u.hp -= missing
            b.step(c.id, 20017)
            self.assertEqual(v.maxhp-v.hp, missing or u.maxhp//3)

    def test_2282_spends_hp_then_heals_and_attaches_on_the_grant(self):
        for immune in (False, True):
            b, c = fixture(4239, 29012, version=12)
            u, v = c.user, c.target
            if immune:
                v.give('免百分比', 2)
            b.step(c.id, 20017)
            self.assertEqual(u.hp, u.maxhp)
            self.assertEqual(v.maxhp-v.hp, u.maxhp//(4 if immune else 3))
            # Four casts including this one. The fifth turn has no live timer.
            self.assertEqual(u.effects['试验反制·29012·2282'].stop, 5)

    def test_26131_healing_and_drain_are_independent(self):
        for missing in (0, 37, 270):
            b, c = fixture(3613, 26131, version=12)
            u, v = c.user, c.target
            u.hp -= missing
            b.step(c.id, 20017)
            gain = min(missing, u.maxhp//3)
            self.assertEqual(v.maxhp-v.hp, gain+v.maxhp//3)
            self.assertEqual(u.hp, min(u.maxhp, u.maxhp-missing+gain+v.maxhp//3))

    def test_2106_and_2099_use_credited_amount_once(self):
        for uid, sid, turns in ((4599, 28583, 1), (4661, 28780, 2)):
            b, c = fixture(uid, sid, version=12)
            u, v = c.user, c.target
            u.hp -= 37
            v.resist['百分比'] = 25
            for _ in range(turns):
                b.step(sid, 20017)
            self.assertEqual(u.hp, u.maxhp)
            self.assertEqual(v.maxhp-v.hp, 37*75//100)

    def test_927_tests_hp_prior_to_heal_and_caps_before_damage(self):
        b, c = fixture(4946, 29456, version=12)
        u, v = c.user, c.target
        u.hp = 200
        b.step(c.id, 20017)
        self.assertEqual((u.hp, v.maxhp-v.hp), (u.maxhp, u.maxhp-200))

    def test_positive_heal_does_not_bypass_cover_and_zero_ignores_it(self):
        for missing in (0, 37):
            b, c = fixture(3414, 25605, version=12)
            u, v = c.user, c.target
            u.hp -= missing
            v.cover = 100
            b.step(c.id, 20017)
            self.assertEqual((v.hp, v.cover), (v.maxhp, 100-missing))
            self.assertEqual(u.hp, u.maxhp)

    def test_799_even_at_full_or_blocked_healing(self):
        for blocked in (False, True):
            for version in (11, 12):
                b, c = fixture(4327, 35650, version=version)
                u, v = c.user, c.target
                if blocked:
                    u.give('禁疗', 1)
                    u.hp -= 37
                effects.hit(b, c)
                self.assertEqual(u.maxhp-u.hp, 37 if blocked else 0)
                self.assertEqual(v.maxhp-v.hp, u.maxhp//4 if version == 11 else 0)

    def test_532_and_1065_count_only_the_credited_heal_on_the_next_move(self):
        for uid, sid in ((3430, 25650), (3237, 25171)):
            b, c = fixture(uid, sid, version=12)
            u, v = c.user, c.target
            effects.hit(b, c)
            effects.used(b, c)
            self.assertEqual(v.maxhp, v.hp)
            u.hp -= 37
            effects.used(b, c)
            self.assertEqual((u.hp, v.maxhp-v.hp), (u.maxhp, 37))
            b.purge(u)
            u.hp -= 37
            effects.used(b, c)
            self.assertEqual((u.maxhp-u.hp, v.maxhp-v.hp), (37, 37))

    def test_interval_starts_on_grant_and_never_fires_twice(self):
        for uid, sid, eid, debit in ((4517, 28339, 1875, 37), (4828, 29177, 1927, 311)):
            for version in (11, 12):
                with self.subTest(uid=uid, version=version):
                    b, c = fixture(uid, sid, version=version)
                    u, v = c.user, c.target
                    u.hp -= 37
                    keys = [phase for phase in ('use', 'used') for mid, f in
                            effects.listeners(u, phase, version) if mid == sid and f.eid == eid]
                    self.assertEqual(keys, ['used' if version >= 12 else 'use'])
                    b.step(sid, 20017)
                    self.assertEqual(v.maxhp-v.hp, debit if version >= 12 else 0)
                    self.assertEqual(u.maxhp-u.hp, 0 if version >= 12 else 37)


class ReviewedBindings(unittest.TestCase):
    def test_alternate_1397_strict_threshold_and_no_retroactive_change(self):
        for version, below, step in ((11, False, 1), (11, True, 2), (10, True, 0)):
            b, c = fixture(4147, 27396, version=version)
            u = c.user
            u.hp = (u.maxhp + 1) // 2 - below
            effects.hit(b, c)
            self.assertEqual(set(u.stages.values()), {step}, (version, below))

    def test_1159_only_grants_a_guard_on_successful_steal(self):
        for raised in (0, 2):
            b, c = fixture(3506, 37278)
            c.target.stages['spd'] = raised
            effects.hit(b, c)
            self.assertEqual(c.user.charges['免异常'], int(bool(raised)))
            self.assertEqual(c.target.stages['spd'], 0)

    def test_cover_uses_the_live_parameter(self):
        b, c = fixture(4338, 35713)
        initial = c.user.cover
        effects.hit(b, c)
        self.assertEqual(c.user.cover, initial + 250)

    def test_2000_queries_priority_and_accuracy_separately(self):
        b, c = fixture(4511, 37339)
        u, v = c.user, c.target
        # 1725 grants both fronts +1 on entry. Exercise 2000 against an unboosted target first.
        self.assertTrue(v.up)
        b.clear_stages(v)
        self.assertEqual(effects.priority_bonus(b, u, c.id), 0)
        v.stages['spe'] = 1
        self.assertEqual(effects.priority_bonus(b, u, c.id), 1)
        self.assertTrue(effects.sure_hit(b, u, c.id))
        v.stages['spe'] = 0
        self.assertFalse(effects.sure_hit(b, u, c.id))

    def test_738_new_source_uses_its_own_timer(self):
        b, c = fixture(3430, 29448)
        effects.hit(b, c)
        self.assertEqual(c.user.value('属性技反制'), 29448)
        self.assertIn((29448, 738), [(mid, h.eid) for mid, h in effects.listeners(c.user, 'opponent_used', 11)])
        self.assertFalse(supported(29448, 738, 10))

    def test_897_only_grants_when_foe_survives(self):
        for ko in (False, True):
            b, c = fixture(3488, 38463)
            if ko:
                c.target.hp = 0
            effects.verdict(b, c, ko)
            self.assertEqual(c.user.charges['减半'], int(not ko))


class NativeParameters(unittest.TestCase):
    def test_multilevel_recurring_boost(self):
        b, c = fixture(4750, 29014)
        u = c.user
        effects.hit(b, c)
        before = u.stages.copy()
        effects.turn_end(b, u, c.target)
        self.assertEqual([u.stages[k] - before[k] for k in u.stages], [0, 2, 2, 2, 1, 1])

    def test_new_attacks_use_own_armor_tags(self):
        from pvp import registry

        for uid, sid, eid in ((4657, 38296, 697), (4865, 38244, 2327), (4511, 37339, 494)):
            b, c = fixture(uid, sid)
            self.assertTrue(registry.trial_attack_has(c, eid, rules_version=11))
            self.assertFalse(registry.trial_attack_has(c, eid, rules_version=10))
        for sid, eid in (
            (29371, 697),
            (36391, 1767),
            (38625, 1962),
            (37742, 883),
            (38275, 1963),
            (37124, 1767),
        ):
            self.assertFalse(supported(sid, eid))

    def test_only_dynamic_attack_reaches_the_alive_gap_bonus(self):
        for sid in (28886, 37763):
            self.assertTrue(supported(sid, 2237))
            self.assertFalse(supported(sid, 2237, 10))

    def test_purge_marks_actual_source_and_only_triggers_once(self):
        b, c = fixture(3763, 29020)
        u, v = c.user, c.target
        effects.hit(b, c)
        self.assertEqual(u.value('消回合反制'), c.id)
        u.attempts.clear()
        b.purge(u)
        b.purge(u)
        self.assertEqual(u.attempts.count(('束缚', 1)), 1)
        self.assertIn('束缚', v.status)

    def test_1959_burn_and_multiplier_are_exclusive(self):
        from pvp import registry

        for removed in (False, True):
            b, c = fixture(4671, 37528)
            if removed:
                c.target.give('必暴', 2)
            self.assertEqual(registry.before_damage(b, c), 1 if removed else 2)
            self.assertEqual('烧伤' in c.target.status, removed)

    def test_2105_removes_only_the_first_eligible_reserve(self):
        b = Battle([3516], [NEUTRAL, 2724, 2987], experimental=True, seed=33)
        u, v = b.front(0), b.front(1)
        x, y = b.teams[1][1:]
        x.hp = y.hp = 0
        x.out = y.out = True
        effects.verdict(b, Cast(u, v, u.skills[38009], True), False)
        self.assertEqual((x.maxhp, x.memory['消逝'], y.memory['消逝']), (0, 1, 0))

    def test_rolled_power_uses_5_percent_and_factor_5(self):
        from unittest.mock import patch

        for roll, expected in ((0.049, 5), (0.05, 1)):
            b, c = fixture(3665, 32297)
            with patch.object(b.rng, 'random', return_value=roll):
                effects.prepare(b, c)
            self.assertEqual(c.multiplier, expected)
            effects.hit(b, c)
            self.assertEqual(bool(c.target.value('封属')), expected == 1)


class ParameterCoverage(unittest.TestCase):
    def test_exact_signatures_have_their_own_dispatch_and_old_replay_fence(self):
        from pvp.trial_bindings import _EXTENSIONS
        from pvp.trial_signatures import SIGNATURES
        from pvp.terms import trigger_tag

        table = references()['skills']
        for eid, sources in [*SIGNATURES.items(), *((k, row[1]) for k, row in _EXTENSIONS.items())]:
            for sid, args in sources.items():
                self.assertIn([eid, list(args)], table[str(sid)])
                self.assertTrue(supported(sid, eid), (sid, eid))
                self.assertFalse(supported(sid, eid, 10), (sid, eid))
                if eid in _EXTENSIONS:
                    i = table[str(sid)].index([eid, list(args)])
                    self.assertIsNone(effects._extra(sid, i, eid, args + (0,), trigger_tag(eid), 11))
                    if args:
                        self.assertIsNone(
                            effects._extra(sid, i, eid, tuple(map(float, args)), trigger_tag(eid), 11)
                        )


if __name__ == '__main__':
    unittest.main()
