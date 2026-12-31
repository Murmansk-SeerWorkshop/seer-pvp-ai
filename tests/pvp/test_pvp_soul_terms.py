"""Client helper 179 distinguishes damage blocking from an invalid attack."""
import unittest
from unittest.mock import patch

from pvp import Battle


class SorensenGuard(unittest.TestCase):
    def duel(self, seed=1, legacy=False):
        b = Battle([4422], [dict(uid=3414, panel={'hp': 3000})], seed=seed,
                   audit=True, legacy_replay=legacy)
        if not legacy:
            b.start()
        return b, b.front(0), b.front(1)

    def test_landed_hit_still_purges_and_drains_on_either_initiative(self):
        for first in (True, False):
            with self.subTest(first=first):
                b, user, target = self.duel()
                target.give('诱饵', 2)
                user.hp = 10
                cast = b.execute(user, 36141, first)
                self.assertFalse(cast.invalid or cast.missed or cast.blocked)
                self.assertGreater(cast.raw, 0)
                self.assertEqual(cast.damage, 0)
                self.assertTrue(cast.damage_guard)
                self.assertFalse(target.value('诱饵'))
                self.assertIn('沉默', target.status)
                drain = 400 if first else 200
                self.assertEqual(target.hp, target.maxhp-drain)
                self.assertEqual(user.hp, 10+drain)
                self.assertGreater(b.execute(user, 36141, False).damage, 0)

    def test_one_cast_over_many_hits_preserves_shield_and_conversion(self):
        b, user, target = self.duel()
        target.shield = 150
        target.charges['攻击转化'] = 1
        cast = b.execute(user, 36147, True)
        self.assertGreater(cast.hits, 1)
        self.assertFalse(cast.invalid)
        self.assertEqual((cast.damage, target.shield, target.charges['攻击转化']), (0, 150, 1))
        attacks = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertEqual([e['formula']['hits'] for e in attacks], [cast.hits])
        self.assertEqual(attacks[0]['reason'], '魔君抵挡')
        self.assertLess(target.hp, target.maxhp)  # separate fixed-damage hit effect

    def test_attack_immunity_precedes_damage_guard_and_interruption_does_not_spend_it(self):
        b, user, target = self.duel()
        target.charges['免攻'] = 1
        self.assertTrue(b.execute(user, 36141, True).invalid)
        user.give('停动', 1)
        self.assertIsNone(b.execute(user, 36141, True))
        user.effects.clear()
        self.assertTrue(b.execute(user, 36141, True).damage_guard)
        self.assertFalse(b.execute(user, 36141, False).damage_guard)

    def test_both_guards_can_trigger_in_same_turn(self):
        b = Battle([3414], [3414], seed=4, audit=True)
        b.step(30992, 30992)
        guarded = [e for e in b.ledger.report(b)['events'] if e['reason'] == '魔君抵挡']
        self.assertEqual([e['target']['side'] for e in guarded], [1-s for s in b.initiative])
        self.assertTrue(all(e['loss'] == 0 for e in guarded))

    def test_legacy_replays_preserve_old_whole_skill_block(self):
        b, user, target = self.duel(legacy=True)
        c = b.execute(user, 36141, True)
        self.assertTrue(c.invalid and c.blocked)
        self.assertEqual(target.hp, target.maxhp)

    def test_probability_failure_grants_reduction_on_every_attack(self):
        b, user, target = self.duel(seed=2)
        for first in (True, False):
            c = b.execute(user, 36141, first)
            self.assertEqual(c.damage, c.raw//2)
            self.assertFalse(c.damage_guard)


class SoulInputs(unittest.TestCase):
    def test_xin_bonus_uses_completed_twenty_percent_steps(self):
        b = Battle([dict(uid=3788, panel={'hp': 1001})], [4422])
        u = b.front(0)
        for missing, bonus in ((200, 0), (201, .1), (400, .1), (401, .2)):
            u.reset_turn()
            u.memory['辛'] = u.maxhp - missing
            b.trigger('start', u)
            self.assertEqual(u.temp['增伤'], bonus)

    def test_unsupported_parameter_revision_does_not_silently_change_rules(self):
        from pvp import soul_terms
        with patch('pvp.terms.references', return_value={'souls': {
                '728': [1011, [2, 1, 3, 50, 51, 1]],
                '1061': [1357, [50, 100, 90, 20, 4, 100, 3, 6]]}}):
            for parse in (soul_terms.sorensen, soul_terms.guardian):
                with self.assertRaisesRegex(ValueError, '未核对'):
                    parse()

    def test_eid_inputs_show_up_when_the_bound_hook_runs(self):
        b = Battle([3788], [3414], seed=1, audit=True)
        b.start()
        a, d = b.front(0), b.front(1)
        self.assertEqual(b.damage(d, a, 101, '攻击'), 41)
        self.assertEqual(b.damage(d, a, 101, '真实'), 101)
        rules = b.ledger.report(b)['rules']
        self.assertTrue(any(r.get('eid') == 1011 and r['soul'] == 728 for r in rules))
        self.assertTrue(any(r.get('eid') == 1357 and r['soul'] == 1061 for r in rules))


class OtherSoulInputs(unittest.TestCase):
    @staticmethod
    def duel(uid, soul, hp=1001):
        b = Battle([dict(uid=uid, soul=soul, panel={'hp': hp})], [4422])
        return b, b.front(0), b.front(1)

    def test_forest_caps_and_inheritance_are_versioned(self):
        for soul, limit in ((909, 500), (1825, 333)):
            b, u, v = self.duel(3613, soul)
            b.trigger('selected', u, None, 36141)
            self.assertEqual(u.temp['芳馨上限'], limit)
            self.assertEqual(sum(n == 0 for n in v.pp.values()), 1)
            b.trigger('defeated', u)
            self.assertEqual((b.party[0]['后继护盾'], b.party[0]['后继护罩']), (500, 500))
            self.assertIn('免异常次数' if soul == 909 else '芳馨之祝', b.party[0])

    def test_blessings_are_gained_and_spent_in_separate_windows(self):
        b = Battle([dict(uid=3711, soul=987), 4422], [3056])
        u = b.front(0)
        self.assertEqual(u.memory['自然祝福'], 4)
        u.temp['使用技能'] = 1
        b.trigger('battle_end', u, b.enemy(u))
        self.assertEqual(u.memory['自然祝福'], 3)
        u.temp['使用技能'] = 0
        b.trigger('battle_end', u, b.enemy(u))
        self.assertEqual(u.memory['自然祝福'], 4)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(u.memory['自然祝福'], 2)

    def test_radiance_last_attack_share_and_two_turn_revival(self):
        from pvp import radiance
        from pvp.state import Cast
        b, u, v = self.duel(3311, 638)
        b.damage(v, u, 101, '攻击')
        radiance.used(b, Cast(u, v, u.skills[38633], True))
        self.assertEqual(v.maxhp-v.hp, 50)
        b.ko(v, u)
        effect = u.effects['复活增威']
        self.assertEqual(effect.stop-effect.start, 2)

    def test_original_sand_shield_and_priority_use_strict_hp_thresholds(self):
        b, u, v = self.duel(4354, 1578, 1000)
        b.start()
        self.assertEqual(b.damage(v, u, 777, '攻击'), 500)
        b.trigger('battle_end', u, v)
        self.assertNotIn('先制', u.effects)
        u.hp -= 1
        b.trigger('battle_end', u, v)
        self.assertEqual((u.effects['先制'].start, u.effects['先制'].value), (2, 2))

    def test_ice_reduction_uses_current_hp_and_low_hp_grants_half_lifesteal(self):
        from pvp import ice
        b, u, v = self.duel(3432, 748)
        u.hp = 400
        self.assertEqual(ice.reduce(b, u, 200, 0, 1), 200)
        self.assertEqual(ice.reduce(b, u, 201, 0, 1), 100)
        u.reset_turn()
        b.trigger('start', u)
        self.assertEqual((u.temp['先制'], u.temp['增伤']), (1, 1))
        ice.lifesteal(b, u, 101)
        self.assertEqual(u.hp, 450)
        u.hp = u.maxhp
        b.trigger('end', u, v)
        effect = u.effects['弹控']
        self.assertEqual(effect.stop-effect.start, 2)

    def test_mechanical_gaia_survives_counter_and_recovers_after_action(self):
        b, u, v = self.duel(3056, 410)
        b.damage(v, u, u.hp, '攻击')
        self.assertEqual((u.hp, v.hp), (1, 0))
        b.trigger('after_turn', u, v)
        self.assertEqual(u.hp, 1)
        u.charges['已出手'] = 1
        b.trigger('after_turn', u, v)
        self.assertEqual(u.hp, 334)
