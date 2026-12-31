"""Check diagnostic accounting independently of a strategy or field-specific setup."""
import json
import random
import unittest
from unittest.mock import patch

from pvp import Battle
from pvp import rong, trial_effects
from pvp.snapshot import fork
from pvp.catalog import base_damage
from pvp.ledger import Ledger
from pvp.state import Cast


def battle(target=3432, audit=True):
    # A large target is used only to keep every segment of the same combo alive.
    return Battle([4422], [dict(uid=target, panel={'hp': 30000})], seed=7, audit=audit)


class TrialDamageModifiers(unittest.TestCase):
    def setUp(self):
        # Deliberately report 36391 / 1767 as present. The engine must still
        # reject its unexpected [3, 37] even if the compiler accepted the ID.
        original = trial_effects.has

        def has(sid, eid, *, rules_version):
            if eid not in (697, 1874, 1767):
                return original(sid, eid, rules_version=rules_version)
            self.assertEqual(rules_version, 4)
            return (sid, eid) in {(19103, 697), (29371, 697), (38451, 1874), (38451, 1767),
                                  (36391, 1874), (36391, 1767)}

        self.enterContext(patch.object(trial_effects, 'has', has))

    @staticmethod
    def pair(uid, version=4, defense=300):
        b = Battle([dict(uid=uid, panel={'atk': 300, 'spa': 300})],
                   [dict(uid=2724, panel={'hp': 5000, 'def': defense, 'spd': defense})],
                   seed=1, experimental=True, audit=True, rules_version=version)
        return b, b.front(0), b.front(1)

    def test_697_skips_one_ordinary_cap_but_keeps_reduction_and_shield(self):
        for version in (1, 2, 3, 4):
            with self.subTest(version=version):
                b, u, v = self.pair(2987, version)
                v.give('承伤上限', 2, 10)
                v.give('减伤', 2, .5)
                v.shield = 20
                b.execute(u, 19103, True)
                hit = b.ledger.report(b)['events'][0]
                self.assertEqual(hit['raw'], 376)
                self.assertEqual((hit['adjusted'], hit['shield'], hit['loss']),
                                 (188, 20, 168) if version == 4 else (10, 10, 0))
                if version == 4:
                    self.assertEqual(b.execute(u, 19102, True).damage, 10)

    def test_697_preserves_immunity_and_separate_tianduan_counter(self):
        for key in ('免攻', '免攻击', '天锻'):
            with self.subTest(key=key):
                b, u, v = self.pair(2987)
                if key == '天锻':
                    v.charges[key] = 1
                    v.give('承伤上限', 1, 10)
                else:
                    v.give(key, 1)
                c = b.execute(u, 19103, True)
                self.assertEqual(c.invalid, key == '免攻')
                self.assertEqual(c.damage, 300 if key == '天锻' else 0)
                self.assertEqual(u.maxhp-u.hp, 53 if key == '天锻' else 0)

    def test_attribute_move_29371_does_not_grant_cap_bypass(self):
        b, u, v = self.pair(4000)
        v.give('承伤上限', 2, 1)
        self.assertFalse(b.execute(u, 29371, True).move.attack)
        self.assertFalse(any(e['kind'] == '攻击' for e in b.ledger.report(b)['events']))
        self.assertEqual(b.execute(u, 38422, True).damage, 1)

    def test_inherent_stage_views_change_only_the_attack_formula(self):
        for uid, mid, version, stage, expected in [(4921, 38451, 3, -2, (150, 600)),
                                                   (4921, 38451, 4, -2, (600, 150)),
                                                   (4921, 38451, 4, 1, (450, 200)),
                                                   (4468, 36391, 4, -2, (600, 600))]:
            with self.subTest(mid=mid, version=version, stage=stage):
                b, u, v = self.pair(uid, version)
                b.change(u, stage, ('atk', 'spa'))
                b.change(v, -stage, ('def', 'spd'))
                before = u.stages.copy(), v.stages.copy()
                u.charges['命中失效'] = 1
                self.assertTrue(b.execute(u, mid, True).hit_muted)
                f = b.ledger.report(b)['events'][0]['formula']
                self.assertEqual((f['attack'], f['defense']), expected)
                self.assertEqual((u.stages, v.stages), before)

    def test_1304_applies_to_effective_defense_for_next_two_turns(self):
        # 38173 grants 25%, 29048 grants 24%. A +1 stage takes 301 to 451.
        cases = [(4853, 38172, 3, 25, 301, 451, 451),
                 (4853, 38172, 4, 25, 301, 451, 338),
                 (4762, 37912, 4, 24, 301, 451, 342),
                 (4762, 37912, 4, 24, 1, 1, 1)]
        for uid, mid, version, pct, base, full, reduced in cases:
            with self.subTest(mid=mid, version=version, base=base):
                b, u, v = self.pair(uid, version, defense=base)
                b.change(v, 1, ('def', 'spd'))
                u.give('忽略双防', 2, pct, later=True)
                for turn in range(1, 5):
                    if turn > 1:
                        b.turn = turn
                        b.start()
                    m = u.skills[mid]
                    b.strike(Cast(u, v, m, True, checked_crit=True, power=m.power))
                hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
                self.assertEqual([h['formula']['defense'] for h in hits], [full, reduced, reduced, full])

    def test_1304_is_removable_and_stays_with_the_trial_attacker(self):
        b = Battle([4853, 4422], [dict(uid=2724, panel={'hp': 20000, 'def': 400, 'spd': 400})],
                   experimental=True, audit=True, rules_version=4)
        u, v = b.front(0), b.front(1)
        u.give('忽略双防', 2, 25)
        v.give('忽略双防', 2, 24)
        for _ in range(2):
            b.strike(Cast(u, v, u.skills[38172], True, checked_crit=True, power=100))
        self.assertTrue(b.purge(u))
        b.strike(Cast(u, v, u.skills[38172], True, checked_crit=True, power=100))
        b.switch(0, 1)
        standard = b.front(0)
        standard.give('忽略双防', 2, 25)
        move = next(m for m in standard.skills.values() if m.attack)
        b.strike(Cast(standard, v, move, True, checked_crit=True, power=100))
        hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertEqual([h['formula']['defense'] for h in hits], [300, 300, 400, 400])


class AttackReflect(unittest.TestCase):
    """816 counts incoming attack skills, while each segment has its own damage."""

    @staticmethod
    def pair(attacker=4422, target=3507, *, version=5, hp=8000):
        b = Battle([dict(uid=attacker, panel={'hp': hp})],
                   [dict(uid=target, panel={'hp': 8000}), 2724],
                   experimental=True, audit=True, seed=1, rules_version=version)
        return b, b.front(0), b.front(1)

    def test_refresh_keeps_the_larger_count_until_switch(self):
        b, u, v = self.pair()
        for bad in (True, 0, -1, 1.5, '2'):
            self.assertFalse(b.grant_attack_reflect(v, bad))
        self.assertFalse(b.grant_attack_reflect(b.teams[1][1], 1))
        self.assertEqual([b.grant_attack_reflect(v, n) for n in (1, 1, 2, 1)],
                         [True, False, True, False])
        v.give('先制', 1)
        self.assertTrue(b.purge(v))
        self.assertEqual(v.charges['免伤反真'], 2)
        b.switch(1, 1)
        self.assertFalse(v.charges['免伤反真'])
        u.hp = 0
        self.assertFalse(b.grant_attack_reflect(u, 1))

    def test_pierce_does_not_bypass_reflection_after_reductions(self):
        b, u, v = self.pair(4125)
        v.give('免攻', 1)
        v.give('抵减', 1, 21)
        v.give('减伤', 1, .5)
        v.charges['攻击转化'] = 1
        u.shield = v.shield = 200
        u.give('转化', 1)
        b.grant_attack_reflect(v, 1)
        # Stop at the hit hook. 1327 can subsequently drain and grant a shield.
        with patch.object(b, 'resolve_hit') as hit:
            c = b.execute(u, 38247, True)  # 699 pierces 免攻. (89 - 21) / 2 = 34.
        hit.assert_called_once_with(c)
        self.assertEqual((c.pierce, c.invalid, c.raw, c.damage), (True, False, 89, 0))
        self.assertEqual((v.charges['攻击转化'], u.shield, v.shield), (1, 200, 200))
        attack, counter = b.ledger.report(b)['events']
        self.assertEqual((attack['loss'], counter['parent']), (0, attack['seq']))
        self.assertEqual((counter['kind'], counter['reason'], counter['loss']), ('真实', '免伤反真', 34))
        self.assertEqual((counter['source']['uid'], counter['target']['uid']), (3507, 4125))

    def test_first_positive_segment_spends_once_and_hit_effect_survives(self):
        b, u, v = self.pair()
        b.grant_attack_reflect(v, 2)
        v.charges['抵减'] = 1000  # The first segment is zero before immunity.
        v.give('承伤上限', 1, 10)
        c = b.execute(u, 36147, True)
        report = b.ledger.report(b)
        hits = [e for e in report['events'] if e['kind'] == '攻击']
        counters = [e for e in report['events'] if e['kind'] == '真实']
        self.assertEqual((c.hits, len(hits), c.invalid, c.damage), (14, 14, False, 0))
        self.assertEqual([(e['parent'], e['loss']) for e in counters], [(e['seq'], 10) for e in hits[1:]])
        self.assertEqual((v.charges['免伤反真'], u.maxhp-u.hp, v.maxhp-v.hp), (1, 130, 40))
        self.assertFalse(any(row['residual'] for row in report['net']))
        self.assertEqual(b.execute(u, 36147, True).damage, 0)
        self.assertFalse(v.charges['免伤反真'])
        self.assertGreater(b.execute(u, 36147, True).damage, 0)

    def test_no_charge_for_other_damage_bonus_actions_or_prior_immunity(self):
        b, u, v = self.pair()
        b.grant_attack_reflect(v, 1)
        for kind in ('攻击', '固定', '百分比', '真实'):
            self.assertEqual(b.damage(u, v, 20, kind), 20)
        extra = Cast(u, v, u.skills[36147], True, bonus=True)
        self.assertEqual(b.damage(u, v, 20, '攻击', cast=extra), 20)
        v.give('免攻', 1)
        self.assertTrue(b.execute(u, 36147, True).invalid)
        v.effects.clear()
        v.give('免攻击', 1)
        self.assertEqual(b.execute(u, 36147, True).damage, 0)
        self.assertEqual((v.charges['免伤反真'], u.hp), (1, u.maxhp))

    def test_zero_after_reduction_or_existing_guard_preserves_charge(self):
        for target in (3507, 3414):
            b, u, v = self.pair(target=target)
            if target == 3507:
                v.give('抵减', 1, 1000)
            b.grant_attack_reflect(v, 1)
            c = b.execute(u, 36147, True)
            self.assertEqual((c.damage, c.damage_guard), (0, target == 3414))
            self.assertEqual((v.charges['免伤反真'], u.hp), (1, u.maxhp))

    def test_miss_and_damaging_attribute_move_leave_the_next_attack_protected(self):
        b, u, v = self.pair(3541)
        b.grant_attack_reflect(v, 1)
        v.temp['闪避'] = 1
        self.assertTrue(b.execute(u, 31661, True).missed)
        self.assertFalse(b.execute(u, 29016, True).move.attack)
        self.assertLess(v.hp, v.maxhp)  # 荒芜之诏 still deals percentage damage.
        self.assertEqual(v.charges['免伤反真'], 1)
        c = b.execute(u, 31663, True)
        self.assertTrue(c.reflect_guard)
        self.assertEqual((c.damage, v.charges['免伤反真']), (0, 0))

    def test_true_counter_triggers_revival_once_and_balances_the_ledger(self):
        b, u, v = self.pair(3311, hp=100)
        b.grant_attack_reflect(v, 1)
        b.execute(u, 38633, True)
        report = b.ledger.report(b)
        attack, counter, revival = report['events'][:3]
        self.assertEqual((attack['prevented'], counter['raw'], counter['loss']), (157, 157, 100))
        self.assertEqual((revival['parent'], revival['reason'], revival['recovered']),
                         (counter['seq'], '重生', 100))
        self.assertEqual((u.hp, u.memory['重生']), (100, 1))
        self.assertFalse(any(row['net_loss'] or row['residual'] for row in report['net']))

    def test_reflected_ko_stops_the_next_segment_and_uses_actual_loss(self):
        b, u, v = self.pair(hp=1)
        b.grant_attack_reflect(v, 1)
        b.execute(u, 36147, True)
        report = b.ledger.report(b)
        self.assertEqual(sum(e['kind'] == '攻击' for e in report['events']), 1)
        counter, = [e for e in report['events'] if e['kind'] == '真实']
        self.assertEqual((counter['raw'], counter['loss'], u.hp), (25, 1, 0))
        self.assertFalse(any(row['residual'] for row in report['net']))

    def test_counter_ko_interrupts_the_turn_before_reserve_takeover(self):
        b, u, v = self.pair(4950, hp=1)
        b.grant_attack_reflect(v, 1)
        before = v.pp[25848]
        b.step(38567, 25848)
        self.assertEqual((u.lead, u.hp, u.reserve, v.pp[25848]), ('御', 1, None, before))
        report = b.ledger.report(b)
        self.assertEqual([(e['target']['role'], e['net_loss']) for e in report['events']
                          if e['kind'] == '真实'], [('钺', 1)])
        self.assertFalse(any(row['residual'] for row in report['net']))

    def test_older_rules_do_not_read_the_new_charge(self):
        for version in (1, 2, 3, 4):
            b, u, v = self.pair(version=version)
            v.charges['免伤反真'] = 1
            self.assertGreater(b.execute(u, 36147, True).damage, 0)
            self.assertEqual((v.charges['免伤反真'], u.hp), (1, u.maxhp))


class AttackImmunity(unittest.TestCase):
    """972 blocks incoming attack damage without invalidating the skill."""

    def test_972_spends_once_per_skill_preserves_hit_and_never_reflects(self):
        b, u, v = AttackReflect.pair()
        self.assertTrue(b.grant_attack_immunity(v, 2))
        v.charges['抵减'] = 1000
        v.give('承伤上限', 1, 10)
        c = b.execute(u, 36147, True)
        report = b.ledger.report(b)
        hits = [e for e in report['events'] if e['kind'] == '攻击']
        self.assertEqual((c.invalid, c.damage, c.hits), (False, 0, 14))
        self.assertEqual([e.get('prevented', 0) for e in hits], [0] + [10]*13)
        self.assertEqual((u.hp, v.hp, v.charges['免攻击']), (u.maxhp, v.maxhp-40, 1))
        self.assertFalse(any(e['kind'] == '真实' for e in report['events']))
        self.assertFalse(any(e['residual'] for e in report['net']))
        self.assertEqual(b.execute(u, 36147, True).damage, 0)
        self.assertGreater(b.execute(u, 36147, True).damage, 0)

    def test_972_after_prior_immunity_before_conversion_shield_and_reflection(self):
        b, u, v = AttackReflect.pair(4125)
        b.grant_attack_immunity(v, 1)
        b.grant_attack_reflect(v, 1)
        v.charges['攻击转化'] = 1
        v.shield = 300
        v.give('免攻', 1)
        v.give('免攻击', 1)
        with patch.object(b, 'resolve_hit') as hit:
            self.assertEqual(b.execute(u, 38247, True).damage, 0)
            self.assertEqual(v.charges['免攻击'], 1)
            v.effects.pop('免攻击')
            c = b.execute(u, 38247, True)
        self.assertTrue(c.pierce and not c.invalid)
        self.assertEqual((c.damage, v.shield, v.charges['攻击转化']), (0, 300, 1))
        self.assertEqual((hit.call_count, v.charges['免攻击'], v.charges['免伤反真']), (2, 0, 1))

    def test_no_972_charge_for_misses_invalid_skills_bonus_or_extra_damage(self):
        b, u, v = AttackReflect.pair(3541)
        self.assertTrue(b.grant_attack_immunity(v, 1))
        v.temp['闪避'] = 1
        self.assertTrue(b.execute(u, 31661, True).missed)
        u.charges['技能无效'] = 1
        self.assertTrue(b.execute(u, 31663, True).invalid)
        self.assertFalse(b.execute(u, 29016, True).move.attack)
        for kind in ('攻击', '固定', '百分比', '真实'):
            self.assertEqual(b.damage(u, v, 20, kind), 20)
        extra = Cast(u, v, u.skills[31663], True, bonus=True)
        self.assertEqual(b.damage(u, v, 20, '攻击', cast=extra), 20)
        v.give('抵减', 1, 9000)
        self.assertEqual(b.execute(u, 31663, True).damage, 0)
        self.assertEqual(v.charges['免攻击'], 1)

    def test_972_refresh_purge_departure_and_old_rules(self):
        for version in range(1, 5):
            b, u, v = AttackReflect.pair(version=version)
            self.assertFalse(b.grant_attack_immunity(v, 1))
            v.charges['免攻击'] = 1
            self.assertGreater(b.execute(u, 36147, True).damage, 0)
            self.assertEqual(v.charges['免攻击'], 1)
        b, u, v = AttackReflect.pair()
        for bad in (True, -1, 0, 1.5, '1'):
            self.assertFalse(b.grant_attack_immunity(v, bad))
        self.assertFalse(b.grant_attack_immunity(b.teams[1][1], 1))
        self.assertEqual([b.grant_attack_immunity(v, n) for n in (1, 1, 2, 1)],
                         [True, False, True, False])
        v.give('免攻击', 2)
        self.assertTrue(b.purge(v))
        self.assertEqual(v.charges['免攻击'], 2)
        b.switch(1, 1)
        self.assertFalse(v.charges['免攻击'])


class TimedAttackConversion(unittest.TestCase):
    """128 is a timed conversion of direct attack damage, distinct from 1314."""

    def test_128_only_live_on_rule_five_and_after_the_requested_start(self):
        for version in range(1, 6):
            b = Battle([2724], [dict(uid=2987, panel={'hp': 3000})], rules_version=version,
                       experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            b.set_hp(v, 1500, '消耗')
            v.give('攻击转化', 1, later=True)
            self.assertEqual(b.damage(u, v, 100, '攻击'), 100)
            b.turn = 2
            b.start()
            self.assertEqual(b.damage(u, v, 100, '攻击'), 0 if version == 5 else 100)
            self.assertEqual(v.hp, 1500 if version == 5 else 1300)
            b.turn = 3
            b.start()
            self.assertEqual(b.damage(u, v, 100, '攻击'), 100)
            self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_128_converts_after_limit_before_shields_and_spares_one_shot_conversions(self):
        b = battle(3056)
        u, v = b.front(0), b.front(1)
        b.set_hp(v, 1000, '消耗')
        v.shield = 50
        v.charges.update(转化=1, 攻击转化=1)
        v.give('攻击转化', 1)
        v.give('承伤上限', 1, 90)
        for _ in range(2):
            self.assertEqual(b.damage(u, v, 150, '攻击'), 0)
        self.assertEqual((v.hp, v.shield, v.charges['转化'], v.charges['攻击转化']), (1180, 50, 1, 1))
        self.assertTrue(b.purge(v))
        for _ in range(2):
            self.assertEqual(b.damage(u, v, 150, '攻击'), 0)
        self.assertEqual((v.hp, v.shield, v.charges['转化'], v.charges['攻击转化']), (1480, 50, 0, 0))
        self.assertEqual(b.damage(u, v, 150, '攻击'), 100)
        report = b.ledger.report(b)
        self.assertEqual([e['raw'] for e in report['events'] if e['kind'] == '恢复'], [90, 90, 150, 150])
        self.assertFalse(any(e['residual'] for e in report['net']))

    def test_128_does_not_convert_fixed_percent_or_true_damage_or_bypass_antihealing(self):
        b = battle(3056)
        u, v = b.front(0), b.front(1)
        v.give('攻击转化', 1)
        for kind in ('固定', '百分比', '真实'):
            self.assertEqual(b.damage(u, v, 100, kind), 100)
        v.give('禁疗', 1)
        self.assertEqual(b.damage(u, v, 200, '攻击'), 0)
        self.assertEqual(v.hp, v.maxhp-300)
        hit, heal = b.ledger.report(b)['events'][-2:]
        self.assertEqual((hit['reason'], heal['reason']), ('转化为恢复', '禁疗'))


class HealingReduction(unittest.TestCase):
    """761 reduces recovery on the recipient, including non-skill recovery."""

    def test_only_rules_five_reads_a_valid_percentage(self):
        for version in (1, 2, 3, 4, 5):
            with self.subTest(version=version):
                b = Battle([4422], [3056], rules_version=version)
                v = b.front(1)
                v.hp = 1
                v.give('受疗降低', 3, 30)
                self.assertEqual(b.heal(v, 101), 70 if version == 5 else 101)
                # Multiplying by the binary float 0.7 would round 63 down to 62.
                self.assertEqual(b.heal(v, 90), 63 if version == 5 else 90)
                for bad in (True, 0, -1, 101, 50.0, '50'):
                    v.hp = 1
                    v.give('受疗降低', 3, bad)
                    self.assertEqual(b.heal(v, 100), 100)
                v.give('受疗降低', 3, 1)
                self.assertEqual(b.heal(v, 100), 99 if version == 5 else 100)

    def test_delayed_start_expiry_purge_and_switch(self):
        b = Battle([4422], [3056, 4422], rules_version=5)
        v = b.front(1)
        v.hp = 1
        v.acted = True
        v.give('受疗降低', 1, 100, later=v.acted)
        self.assertEqual(b.heal(v, 50), 50)
        b.turn = 2
        b.start()
        self.assertEqual(b.heal(v, 50, skill=False), 0)
        b.turn = 3
        b.start()
        self.assertEqual(b.heal(v, 50), 50)
        v.give('受疗降低', 3, 50)
        self.assertTrue(b.purge(v))
        self.assertEqual(b.heal(v, 50), 50)
        v.give('受疗降低', 3, 50)
        b.switch(1, 1)
        b.switch(1, 0)
        self.assertEqual(b.heal(v, 50), 50)

    def test_standard_half_healing_uses_the_stronger_rate_once(self):
        # Provisional overlap rule for 761 and the two standard half-heal flags.
        for key in ('抑疗', '减疗'):
            with self.subTest(key=key):
                b = battle(3056)
                u, v = b.front(0), b.front(1)
                v.hp = 1
                u.give(key, 3)
                for rate, gain in ((30, 50), (50, 50), (100, 0)):
                    v.give('受疗降低', 3, rate)
                    self.assertEqual(b.heal(v, 100, skill=False), gain)

    def test_761_stays_with_recipient_if_originator_leaves(self):
        b = Battle([4422, 3586], [3056], rules_version=5)
        v = b.front(1)
        v.hp = 1
        v.give('受疗降低', 3, 30)
        b.switch(0, 1)
        self.assertEqual(b.heal(v, 90), 63)
        b.set_hp(v, 250, '体力设置')
        self.assertEqual(v.hp, 250)

    def test_star_redemption_and_passive_adjustment_before_hp_cap(self):
        b = Battle([4510], [3056], audit=True, rules_version=5)
        v = b.front(1)
        v.hp -= 20
        v.status['星赎'] = 3
        v.give('受疗降低', 3, 30)
        self.assertEqual(b.heal(v, 100), 20)
        event = b.ledger.report(b)['events'][-1]
        # +30% from 星赎, -30% from 761, then soul 1723 halves the result.
        self.assertEqual((event['raw'], event['adjusted'], event['recovered']), (100, 45, 20))

    def test_drain_reduces_only_recovery_after_resistance_and_cover(self):
        b = battle(3056)
        u, v = b.front(0), b.front(1)
        u.resist['百分比'], u.cover = 25, 5
        v.hp = 1
        v.give('受疗降低', 3, 30)
        v.give('禁疗', 3)
        b.ledger = Ledger(b)
        self.assertEqual(b.heal(v, 100), 0)
        self.assertEqual(b.drain(v, u, 100, skill=False), 70)
        report = b.ledger.report(b)
        blocked, hit, heal = report['events']
        self.assertEqual(blocked['reason'], '禁疗')
        self.assertEqual((hit['adjusted'], hit['cover'], hit['loss']), (75, 5, 70))
        self.assertEqual((heal['raw'], heal['adjusted'], heal['recovered']), (70, 49, 49))
        self.assertEqual([(r['net_loss'], r['residual']) for r in report['net']], [(70, 0), (-49, 0)])


class MultiHit(unittest.TestCase):
    def test_late_overkill_updates_limited_and_counts_nested_revival_once(self):
        # Seed 1, 3056: original hits 24+13+13, HP removed 24+13+12.
        # 3311 revives once inside the series, before subsequent segments.
        for uid, total, revivals in [(3056, 49, 0), (3311, 98, 1)]:
            for version in (1, 2, 3):
                with self.subTest(uid=uid, version=version):
                    b = Battle([4422], [dict(uid=uid, panel={'hp': 49})], seed=1,
                               audit=True, rules_version=version)
                    c = b.execute(b.front(0), 36147, True)
                    report = b.ledger.report(b)
                    hits = [e for e in report['events'] if e['kind'] == '攻击']
                    self.assertLess(len(hits), c.hits)
                    self.assertEqual(sum(e['reason'] == '重生' for e in report['events']), revivals)
                    self.assertEqual((c.damage, c.limited), (total, version >= 3))
                    self.assertEqual(c.raw, sum(e['raw'] for e in hits))
                    self.assertEqual(c.damage, sum(e['loss'] for e in hits))
                    self.assertEqual((report['net'][1]['net_loss'], report['net'][1]['residual']), (49, 0))

    def test_one_pierce_charge_covers_the_whole_move(self):
        # Inject 1926 on a multi-hit owner to check the cast boundary.
        for version in (2, 3):
            b = Battle([4422], [dict(uid=4766, panel={'hp': 6000})], seed=1,
                       audit=True, rules_version=version)
            u = b.front(0)
            u.charges['穿免攻'] = 2
            c = b.execute(u, 36147, True)
            hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
            self.assertEqual((c.pierce, u.charges['穿免攻'], len(hits)), (True, 1, c.hits))
            self.assertEqual(any(e['reason'] == '武道抵挡' for e in hits), version == 2)
            self.assertEqual(c.damage == c.raw, version == 3)


class ComboSettlement(unittest.TestCase):
    """Bilibili 137, 139, 140 and answer 49. Real damage pipeline, controlled panels."""

    def test_1141_stops_at_first_trigger_even_if_immune(self):
        # 极夜幻象光 on a neutral target. Seed 1 misses two rolls then procs,
        # seed 19 would trigger on all three hits if we kept trying.
        for seed, attempts in ((1, 3), (19, 1)):
            with self.subTest(seed=seed):
                b = Battle([dict(uid=4105, moves=(34484, 37989, 27296, 27295))],
                           [dict(uid=3056, panel={'hp': 30000})],
                           seed=seed, experimental=True)
                v = b.front(1)
                v.charges['免异常'] = 7
                with patch.object(b, 'inflict', wraps=b.inflict) as attach:
                    b.step(34484, 19366)
                self.assertEqual(v.charges['免异常'], 6)
                self.assertEqual(sum(c.args[2] == '诅咒' for c in attach.call_args_list), attempts)
                self.assertNotIn('诅咒', v.status)

    def test_combined_formula_at_roll_endpoints(self):
        for power, atk, defense, factor, n, critical, expected in (
            (1, 933, 501, .75, 90, False, (270, 360)),
            (1, 933, 505, .75, 90, False, (180, 270)),
            (25, 321, 464, 1.5, 6, False, (186, 222)),
            (25, 321, 464, 1.5, 6, True, (240, 288)),
        ):
            for roll, damage in zip((217, 255), expected):
                with self.subTest(defense=defense, roll=roll, critical=critical):
                    b = battle(target=3056)  # No passive reduction after the base roll.
                    u, v = b.front(0), b.front(1)
                    v.resist['暴击'] = 35
                    c = Cast(u, v, u.skills[36147], True, power=power, factor=factor, hits=n,
                             checked_crit=True, crit=critical)
                    with (patch('pvp.attack_rules.power_and_type', return_value=True),
                          patch('pvp.attack_rules.stats', return_value=(atk, defense)),
                          patch.object(b.rng, 'randint', return_value=roll)):
                        b.strike(c)
                    self.assertEqual((c.raw, c.damage), (damage, damage))

    def test_ice_vs_sat_cap_applies_to_all_ninety_hits(self):
        for side in (0, 1):
            teams = ([3886], [4354]) if side == 0 else ([4354], [3886])
            cmds = (37809, 27923) if side == 0 else (27923, 37809)
            b = Battle(*teams, seed=42, experimental=True, audit=True)
            target = b.front(1-side)
            b.step(*cmds)
            attacks = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
            self.assertEqual(len(attacks), 1)
            self.assertEqual(attacks[0]['formula']['hits'], 90)
            self.assertEqual((target.maxhp, target.hp), (503, 252))
            self.assertEqual(attacks[0]['loss'], 251)

    def test_historical_combo_keeps_separate_events(self):
        b = Battle([3886], [4354], experimental=True, audit=True, seed=42, rules_version=14)
        b.step(37809, 27923)
        self.assertEqual(b.front(1).hp, 0)
        self.assertGreater(sum(e['kind'] == '攻击' for e in b.ledger.report(b)['events']), 1)

    def test_light_keeps_positive_hit_across_empty_attacks(self):
        b = Battle([3311], [4422], seed=50)
        u, v = b.front(0), b.front(1)
        b.damage(v, u, 102, '攻击')
        b.execute(v, 28090, True)
        b.damage(v, u, 0, '攻击')
        self.assertEqual(u.memory['上次受击'], 102)

    def test_priority_skips_numeric_level_only_for_a_non_skill(self):
        b = Battle([3886], [4354, 4982], seed=42, experimental=True)
        b._lock_initiative([37809, 'switch:1'])
        self.assertEqual(b.initiative, (0, 1))
        self.assertEqual(b.front(0).temp['精灵先制'], 0)
        b._lock_initiative([37809, 27923])
        self.assertEqual(b.front(0).temp['精灵先制'], 3)


class DamageLedger(unittest.TestCase):
    def test_combo_records_original_rolls_without_any_extra_random_draw(self):
        live, reference = battle(), battle(audit=False)
        self.assertIsNone(reference.ledger)
        for b in (reference, live):
            b.front(1).shield = b.front(1).cover = 100
            cast = b.execute(b.front(0), 36147, True)
        self.assertEqual(live.rng.getstate(), reference.rng.getstate())
        self.assertEqual(live.log, reference.log)
        self.assertEqual(live.snapshot(), reference.snapshot())
        report = live.ledger.report(live)
        self.assertEqual(report, json.loads(json.dumps(report)))
        events = report['events']
        hits = [e for e in events if e['kind'] == '攻击']
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]['formula']['hits'], cast.hits)
        self.assertGreater(cast.hits, 1)
        self.assertEqual(sum(e['loss'] for e in hits), cast.damage)
        self.assertEqual(sum(e['raw'] for e in hits), cast.raw)
        self.assertEqual(sum(e['shield'] for e in hits), 100-live.front(1).shield)
        self.assertEqual(sum(e['cover'] for e in events), 100-live.front(1).cover)
        self.assertTrue(all(e['skill'] == 36147 for e in events))
        self.assertEqual(events[-1]['kind'], '固定')
        self.assertEqual([e['seq'] for e in events], list(range(1, len(events)+1)))
        self.assertEqual(report['net'][1]['residual'], 0)
        replay = random.Random(7)
        for e in hits:
            f = e['formula']
            self.assertEqual(f['crit']['roll'], replay.random())
            self.assertEqual(e['crit'], f['crit']['roll'] < f['crit']['probability'])
            self.assertEqual(f['roll'], replay.randint(217, 255))
            typed = int((42*f['power']*f['attack']/(50*f['defense'])+2) * f['coefficient'])
            per_hit = typed * f['roll'] // 255
            if e['crit']:
                per_hit = (per_hit * (100-f['crit_resist']) // 100) * 2
            self.assertEqual(f['per_hit'], per_hit)
            self.assertEqual(f['base'], per_hit * cast.hits)

    def test_old_combo_keeps_individual_rolls_and_ledger_format(self):
        b = Battle([4422], [dict(uid=3432, panel={'hp': 30000})], seed=7, audit=True, rules_version=14)
        cast = b.execute(b.front(0), 36147, True)
        hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertEqual(len(hits), cast.hits)
        self.assertGreater(len(hits), 1)
        replay = random.Random(7)
        for e in hits:
            f = e['formula']
            self.assertNotIn('hits', f)
            self.assertEqual(f['crit']['roll'], replay.random())
            self.assertEqual(f['roll'], replay.randint(217, 255))
            self.assertEqual(f['base'], base_damage(f['power'], f['attack'], f['defense'],
                                                     f['coefficient'], f['roll']))

    def test_absorption_then_shared_loss_and_true_damage_bypass(self):
        # Before 403's immediate immunity, a second packet still spent the cover.
        b = Battle([4422], [dict(uid=3788, panel={'hp': 30000})], seed=7, audit=True, rules_version=5)
        u, v = b.front(0), b.front(1)
        v.shield, v.cover = 100, 20
        v.resist['固定'] = 25
        v.memory['辛'] = 50
        b.damage(u, v, 200, '攻击')
        b.damage(u, v, 100, '固定')
        v.shield = v.cover = 100
        b.damage(u, v, 30, '真实')
        report = b.ledger.report(b)
        atk, fixed, direct = report['events']
        # Share is the amount redirected; the remaining pool can be smaller.
        self.assertEqual((atk['shield'], atk['shared'], atk['share_before'], atk['share_after'],
                          atk['net_loss']), (100, 60, 50, 0, 40))
        self.assertEqual((fixed['adjusted'], fixed['cover'], fixed['loss']), (75, 20, 55))
        self.assertEqual((direct['shield'], direct['cover'], direct['loss']), (0, 0, 30))
        self.assertEqual(report['net'][1]['net_loss'], 125)
        self.assertEqual(report['net'][1]['residual'], 0)

    def test_survival_and_revival_do_not_become_false_net_damage(self):
        b = battle(3311)
        u, v = b.front(0), b.front(1)
        v.hp = 99
        b.ledger = Ledger(b)
        self.assertEqual(b.damage(u, v, 999, '真实'), 99)
        row, revival = b.ledger.report(b)['events']
        self.assertEqual((row['raw'], row['loss'], row['before'], row['after']),
                         (999, 99, 99, v.maxhp))
        self.assertEqual((row['total_loss'], row['net_loss']), (99-v.maxhp, 99))
        self.assertEqual((revival['parent'], revival['reason'], revival['recovered']),
                         (row['seq'], '重生', v.maxhp))
        b.damage(u, v, 99999, '真实')
        total = b.ledger.report(b)['net'][1]
        self.assertEqual((total['net_loss'], total['residual']), (99, 0))

    def test_critical_block_records_attempt_and_forced_crit_does_not_draw(self):
        b = battle(4950)
        u = b.front(0)
        u.give('必暴', 1)
        b.execute(u, 36141, True)
        event = b.ledger.report(b)['events'][0]
        self.assertTrue(event['crit'])
        self.assertNotIn('crit', event['formula'])
        self.assertEqual(event['reason'], '双人魂印免疫暴击伤害')
        self.assertGreater(event['raw'], 0)
        self.assertEqual((event['loss'], event['net_loss']), (0, 0))

    def test_nested_conversion_and_hit_recovery_not_counted_twice(self):
        b = battle()
        u, v = b.front(0), b.front(1)
        v.hp -= 70
        v.give('转化', 1)
        b.ledger = Ledger(b)
        b.damage(u, v, 100, '固定')
        v.status['砥砺'] = 2
        b.damage(u, v, 100, '真实')
        report = b.ledger.report(b)
        convert, heal, hit, recovered = report['events']
        self.assertEqual((convert['net_loss'], heal['recovered'], heal['parent']), (0, 70, 1))
        self.assertEqual((hit['net_loss'], recovered['net_loss'], recovered['parent']), (100, -80, 3))
        self.assertEqual((report['net'][1]['net_loss'], report['net'][1]['residual']), (-50, 0))
        v.give('禁疗', 2)
        self.assertEqual(b.heal(v, 100), 0)
        self.assertEqual(b.ledger.report(b)['events'][-1]['reason'], '禁疗')

    def test_duo_members_and_reflection_are_accounted_separately_even_after_a_fall(self):
        b = battle(4950)
        u, v = b.front(0), b.front(1)
        b.damage(u, v, 250, '攻击')
        rong.exchange(v)
        b.damage(u, v, 80, '攻击')
        b.ko(u, v)
        b.resolve_ko()
        self.assertEqual(v.lead, '钺')
        report = b.ledger.report(b)
        first, second, bounce, ko = report['events']
        self.assertEqual((first['target']['role'], second['target']['role']), ('钺', '御'))
        self.assertEqual((bounce['source']['role'], bounce['parent'], bounce['reason']),
                         ('御', second['seq'], '御反伤'))
        self.assertEqual((ko['kind'], ko['target']['role']), ('归零', '御'))
        losses = {r['role']: r['net_loss'] for r in report['net']}
        self.assertEqual(losses, {'': 80, '御': v.maxhp, '钺': 250})
        self.assertTrue(all(r['residual'] == 0 for r in report['net']))

    def test_report_is_detached_and_direct_changes_stay_visible(self):
        b = battle()
        u, v = b.front(0), b.front(1)
        v.hp -= 33
        b.damage(u, v, 10, '真实')
        b.ledger.rule(b, u, '测试效果', True)
        report = b.ledger.report(b)
        self.assertEqual((report['net'][1]['net_loss'], report['net'][1]['residual']), (43, 33))
        report['events'][0]['target']['uid'] = 0
        report['rules'][0]['name'] = '篡改'
        self.assertIsNone(fork(b, 7).ledger)
        fresh = b.ledger.report(b)
        self.assertEqual(fresh['events'][0]['target']['uid'], v.uid)
        self.assertEqual(fresh['rules'][0]['name'], '测试效果')

    def test_cap_reduction_records_both_members_without_extra_hits(self):
        b = battle(4950)
        u, v = b.front(0), b.front(1)
        v.hp -= 70
        b.ledger = Ledger(b)
        b.limit_hp(v, v.maxhp-100, src=u)
        report = b.ledger.report(b)
        self.assertEqual([(e['target']['role'], e['kind'], e['net_loss']) for e in report['events']],
                         [('钺', '体力上限', 30), ('御', '体力上限', 100)])
        self.assertTrue(all(e['max_before']-e['max_after'] == 100 for e in report['events']))
        self.assertTrue(all(n['residual'] == 0 for n in report['net']))

    def test_audit_rotates_each_step_and_does_not_mutate_earlier_turns(self):
        b = battle(4422)
        b.step(36147, 36147)
        first = b.ledger
        saved = first.report(b)
        self.assertTrue(any(e['phase'] == '使用技能时' for e in saved['events']))
        self.assertFalse(b.done)
        b.step(b.actions(0)[0], b.actions(1)[0])
        self.assertIsNot(first, b.ledger)
        current = b.ledger.report(b)
        self.assertEqual([r['before'] for r in current['net']], [r['after'] for r in saved['net']])
        self.assertTrue(all(r['residual'] == 0 for r in current['net']))
