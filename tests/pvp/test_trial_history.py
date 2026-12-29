"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from unittest.mock import patch
from pvp import Battle, trial_effects
from tests.pvp.test_trial_watchers import battle, cast
from tests.pvp.test_trial_spans import advance
from tests.pvp.test_trial_classic import paired


from pvp import attack_rules, move_rules
from pvp.state import Cast
from tests.pvp import NEUTRAL


class HistoryTests(unittest.TestCase):
    def test_previous_true_does_not_read_this_turn(self):
        b, u, v = battle(4000)
        base = b.priority(0, 38420)
        b.damage(u, v, 22, '真实')
        self.assertEqual(b.priority(0, 38420), base)
        advance(b)
        b.damage(v, u, 10, '真实')
        self.assertEqual(b.priority(0, 38420), base + 3)
        c = Cast(u, v, u.skills[38420], True)
        trial_effects.prepare(b, c)
        self.assertTrue(attack_rules.power_and_type(b, c))
        self.assertEqual(
            c.factor, __import__('pvp.catalog', fromlist=['effectiveness']).effectiveness('神灵', v.element)
        )

    def test_clear_pp_effect_not_normal_debit(self):
        b, u, v = battle(4000)
        base = b.priority(0, 38422)
        b.pp(u, -1)
        advance(b)
        self.assertEqual(b.priority(0, 38422), base)
        b.pp(u, -99, [38421])
        advance(b)
        self.assertEqual(b.priority(0, 38422), base + 3)

    def test_siphon_uses_actual_restore(self):
        b, c = paired(4000, 38422)
        u, v = c.user, c.target
        b.pp(u, -3, [38421])
        u.temp['本招先制'] = 2
        trial_effects.hit(b, c)
        self.assertEqual(v.maxhp - v.hp, 17 * 3 * 4)
        self.assertEqual(u.pp[38421], u.skills[38421].pp)

    def test_rider_and_type_from_active_status(self):
        b, c = paired(4000, 29371)
        u, v = c.user, c.target
        v.base['atk'] = 520
        hit = cast(v, u)
        b.damage(v, u, 20, '攻击', cast=hit)
        advance(b)
        c.user.status['烧伤'] = u.turn + 3
        with patch.object(b, 'element_damage', return_value=20) as shock:
            trial_effects.hit(b, c)
        self.assertEqual(shock.call_args.args[2:4], (1020, '神灵'))

    def test_immunity_is_specific_to_entry_and_removed_condition(self):
        b = Battle([4000, NEUTRAL, 2724], [NEUTRAL], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertFalse(b.inflict(v, u, '烧伤'))
        u.status['烧伤'] = u.turn + 2
        trial_effects.hit(b, Cast(u, v, u.skills[29371], True))
        b.switch(0, 1)
        self.assertFalse(b.inflict(v, b.front(0), '烧伤'))
        self.assertTrue(b.inflict(v, b.front(0), '中毒'))

    def test_returned_anchor_only_triggers_after_clean_turn(self):
        b, c = paired(3430, 29448)
        u, v = c.user, c.target
        v.give('测试', 5)
        trial_effects.hit(b, c)
        self.assertTrue(v.value('测试'))
        b.cleanse(u)
        b.finish_conditions(with_hooks=True)
        advance(b)
        trial_effects.hit(b, c)
        self.assertFalse(v.value('测试'))
        self.assertIn('神游', v.status)

    def test_hero_transfer_to_members_only_on_exit(self):
        team = [4800, dict(uid=3311, resist={'烧伤': 40, '麻痹': 40, '固定': 50}), NEUTRAL]
        b = Battle(team, [2724], experimental=True)
        u, v = b.front(0), b.front(1)
        a, other = b.teams[0][1:]
        cap = a.maxhp
        trial_effects.hit(b, Cast(u, v, u.skills[38087], True))
        self.assertFalse(u.hp)
        self.assertEqual(a.maxhp, cap)
        b.resolve_ko()
        self.assertTrue(u.memory['消逝'])
        self.assertEqual(a.maxhp, cap + 65)
        self.assertEqual(a.resist['固定'], 50)
        self.assertEqual(a.resist['烧伤'], 100)
        self.assertEqual(a.resist['麻痹'], 100)
        self.assertFalse(other.memory['英雄之诫'])

    def test_rage_cancels_after_forced_roll_once(self):
        b, u, v = battle(3994)
        c = b.execute(u, 38676, True)
        self.assertFalse(c.crit)
        self.assertTrue(u.charges['斥空必暴'])
        old = v.hp
        move_rules.attack_end(b, c)
        self.assertEqual(old - v.hp, v.maxhp * 30 // 100)

    def test_fifth_one_per_entry(self):
        b, u, v = battle(3994)
        c = Cast(u, v, u.skills[38678], True, crit=True, power=160)
        trial_effects.prepare(b, c)
        c._rage_source = True
        c._rage_count = 2
        c.damage = 200
        v.memory['鸣銮之罚'] = 3
        move_rules.attack_end(b, c)
        self.assertEqual(v.maxhp - v.hp, 120)
        self.assertEqual(v.memory['鸣銮之罚'], 2)
        # An independent second crit still consumes one normal penalty.
        d = Cast(u, v, u.skills[38678], True, crit=True, power=160, damage=200)
        trial_effects.prepare(b, d)
        d._rage_source = True
        d._rage_count = 2
        move_rules.attack_end(b, d)
        self.assertEqual(v.maxhp - v.hp, 160)
        self.assertEqual(v.memory['鸣銮之罚'], 1)

    def test_fifth_deferred_debit_to_replacement(self):
        b, u, v = battle(3994)
        c = Cast(u, v, u.skills[38678], True, crit=True, power=160, damage=200)
        trial_effects.prepare(b, c)
        c._rage_source = True
        c._rage_count = 2
        v.hp = 0
        move_rules.attack_end(b, c)
        self.assertEqual(len(b.party[1]['天殛余罚']), 2)
        b.switch(1, 1, replacement=True)
        p = b.front(1)
        b.end_phase()
        self.assertEqual(p.maxhp, p.hp)
        advance(b)
        b.end_phase()
        self.assertEqual(p.maxhp - p.hp, 80)
        self.assertNotIn('天殛余罚', b.party[1])

    def test_seerapi_pinned_new_clause_signatures(self):
        from tests.pvp.test_december_effects import supported
        from pvp import trial_history

        for e, (_, seq, rows) in trial_history.RULES.items():
            for mid, ar in rows.items():
                with self.subTest(mid=mid, e=e):
                    self.assertTrue(supported(mid, e))
                    self.assertFalse(supported(mid, e, 10))
                    self.assertIsNone(trial_history.compile_clause(mid, e, ar + (1,)))
