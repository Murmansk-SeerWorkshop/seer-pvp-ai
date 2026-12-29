"""Natural expiry, late renewal and the transformed fifth of 4677."""

import unittest
from unittest.mock import patch

from pvp import Battle, attack_rules, trial_effects
from pvp.state import Cast
from tests.pvp.test_december_effects import supported
from tests.pvp import NEUTRAL


def duel(atk=300, spa=200, *, version=11, iv=31):
    b = Battle(
        [dict(uid=4677, iv=iv, panel={'atk': atk, 'spa': spa, 'hp': 1000}), 2724],
        [dict(uid=NEUTRAL, panel={'hp': 3000})],
        seed=11,
        experimental=True,
        rules_version=version,
        audit=True,
    )
    return b, b.front(0), b.front(1)


class Clock(unittest.TestCase):
    def test_fifth_transformation_uses_current_state_and_original_pp_slot(self):
        for atk, spa, flag, special, bonus in [(300, 200, '星赐', False, 0), (200, 300, '星哲', True, 1)]:
            b, u, v = duel(atk, spa)
            self.assertIn(flag, u.status)
            self.assertEqual(b.priority(0, 28810), bonus)
            m = b.effective_move(u, 28810)
            self.assertTrue(m.attack)
            self.assertEqual((m.special, m.element, m.crit), (special, u.element, 0.0625))
            self.assertFalse(u.skills[28810].attack)
            c = b.execute(u, 28810, True)
            self.assertEqual((c.pp_slot, c.move.id, c.power, u.pp[28810]), (28810, 28810, 180, 4))
            self.assertEqual(c.move.special, special)
            self.assertFalse(u.skills[28810].attack)
            u.status.update(星赐=4, 星哲=4)
            self.assertFalse(b.effective_move(u, 28810).attack)
        for b, u, v in [duel(240, 240), duel(version=10)]:
            self.assertFalse(u.status)
            self.assertFalse(b.effective_move(u, 28810).attack)

    def test_talent_thresholds_and_shared_1470(self):
        self.assertTrue(supported(28810, 2210))
        self.assertFalse(supported(28810, 2210, 10))
        for iv, base in [
            (0, 100),
            (10, 100),
            (11, 120),
            (20, 120),
            (21, 140),
            (25, 140),
            (26, 160),
            (30, 160),
            (31, 180),
        ]:
            b, u, v = duel(iv=iv)
            self.assertEqual(b.effective_move(u, 28810).power, base)
            b = Battle([dict(uid=3896, iv=iv)], [NEUTRAL], seed=1, experimental=True)
            u = b.front(0)
            c = Cast(u, b.front(1), u.skills[33463], True)
            trial_effects.prepare(b, c)
            self.assertEqual(c.power, base)
        for sid in (33463, 33653, 33903, 37964):
            self.assertTrue(supported(sid, 1470))
            self.assertFalse(supported(sid, 1470, 10))

    def test_front_stats_do_not_change_and_defenses_are_not_summed(self):
        for ver, atk in [(10, 300), (11, 500)]:
            b, u, v = duel(version=ver)
            c = Cast(u, v, u.skills[37515], True)
            self.assertEqual(attack_rules.stats(c, 'atk', 'def', rules_version=ver), (atk, v.stat('def')))
            self.assertEqual((u.stat('atk'), u.stat('spa')), (300, 200))

    def test_ailment_immunity_is_conditional(self):
        b, u, v = duel()
        self.assertFalse(b.inflict(v, u, '疲惫'))
        self.assertTrue(b.inflict(v, u, '害怕'))
        b.cleanse(u)
        u.status['星哲'] = 3
        self.assertFalse(b.inflict(v, u, '害怕'))
        u.status['星赐'] = 3
        self.assertFalse(b.inflict(v, u, '睡眠'))
        self.assertTrue(b.inflict(v, u, '烧伤'))

    def test_cleanse_does_not_tick_and_expiry_rotates_once(self):
        b, u, v = duel()
        b.cleanse(u)
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.memory['星盘'], 0)
        b, u, v = duel()
        u.status['星赐'] = 2
        u.pp[37513] = 0
        b.finish_conditions(with_hooks=True)
        self.assertEqual((u.memory['星盘'], u.pp[37513]), (1, 2))
        self.assertNotIn('星赐', u.status)
        self.assertTrue(all(v.pp.values()))
        b.turn += 1
        b._reset_turn()
        b.start()
        hp = u.hp
        self.assertEqual(b.damage(v, u, 200, '固定'), 2)
        self.assertEqual(b.damage(v, u, 100, '百分比'), 1)
        self.assertEqual(b.damage(v, u, 120, '真实'), 120)
        self.assertEqual(hp - u.hp, 123)
        b.finish_conditions(with_hooks=True)
        self.assertEqual(sum(not pp for pp in v.pp.values()), 1)
        self.assertEqual(u.status['星赐'], b.turn + 3)
        self.assertEqual(u.pp[37513], 2)

    def test_wisdom_heals_after_the_debit_and_can_renew(self):
        b, u, v = duel(180, 260)
        u.hp = 100
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.hp, 350)
        b.turn += 1
        b._reset_turn()
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.hp, 350)
        b.turn += 1
        b._reset_turn()
        b.start()
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.hp, 600)
        self.assertEqual(u.status['星哲'], b.turn + 3)

    def test_returning_uses_an_extra_action_even_while_disabled(self):
        b, u, v = duel()
        u.memory['星盘'] = 11
        u.status['星赐'] = 2
        b.finish_conditions(with_hooks=True)
        self.assertEqual((u.memory['星盘'], u.memory['星盘回返']), (12, 1))
        b.turn += 1
        b._reset_turn()
        u.status['睡眠'] = b.turn + 2
        b.start()
        self.assertTrue(u.value('免攻'))
        with patch.object(b, 'element_damage', return_value=15) as elemental:
            b.step(37515, 20017)
        self.assertEqual(elemental.call_count, 1)
        self.assertEqual(elemental.call_args.args, (u, v, 120, '神秘轮回'))
        self.assertEqual(u.memory['星盘'], 11)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual((u.memory['星盘'], u.memory['星盘回返']), (11, 1))

    def test_2208_and_2209_scale_with_progress(self):
        for returning, boost in [(0, 45), (1, 90)]:
            b = Battle(
                [{'uid': 4677, 'moves': [37512, 37515, 37513, 37514, 28810]}],
                [dict(uid=NEUTRAL, panel={'hp': 1500})],
                seed=8,
                experimental=True,
            )
            u, v = b.front(0), b.front(1)
            u.memory.update({'星盘': 3, '星盘回返': returning})
            c = Cast(u, v, u.skills[37512], True, power=90)
            trial_effects.prepare(b, c)
            self.assertEqual(c.power, 90 + boost)
            u.hp = 100
            v.cover = 50
            trial_effects.hit(b, Cast(u, v, u.skills[37515], True))
            self.assertEqual((1500 - v.hp, u.hp), (90, 190) if returning else (40, 140))


if __name__ == '__main__':
    unittest.main()
