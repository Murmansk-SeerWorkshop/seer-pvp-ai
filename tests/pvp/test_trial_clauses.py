"""Resolved skill timing on legal lineups, with a frozen rule-10 control."""

import unittest
from unittest.mock import patch

from pvp import Battle, registry, trial_actions, trial_effects
from pvp.state import Cast
from tests.pvp.test_december_effects import fixture, supported
from tests.pvp import NEUTRAL


class BattleClauses(unittest.TestCase):
    def test_programs_are_signed_and_versioned(self):
        for eid, (_, _, table) in trial_actions.RULES.items():
            for mid, args in table.items():
                with self.subTest(mid=mid, eid=eid):
                    self.assertTrue(supported(mid, eid))
                    self.assertFalse(supported(mid, eid, 10))
                    self.assertIsNone(trial_actions.compile_clause(mid, eid, (*args, 0)))

    def test_2319_only_plants_when_percentage_damage_not_taken(self):
        b, c = fixture(3516, 38009)
        u, v = c.user, c.target
        v.memory['留魂之蛊'] = 1
        old = v.hp
        trial_effects.hit(b, c)
        self.assertEqual(old - v.hp, (u.stat('def') + u.stat('spd')) // 4)
        self.assertEqual(u.memory['封邪之嶂'], 0)
        v.cover = 3000
        for guard, curse in [(1, 2), (2, 4), (3, 4), (4, 4), (4, 4)]:
            trial_effects.hit(b, c)
            self.assertEqual((u.memory['封邪之嶂'], v.memory['留魂之蛊']), (guard, curse))

    def test_1725_uses_previous_actual_attack_loss_and_expires(self):
        for first, loss in [(True, 81), (False, 121)]:
            b, c = fixture(4554, 36857, first=first, target=dict(uid=NEUTRAL, panel={'hp': 900}))
            v = c.target
            v.temp['造成攻击伤害'] = 81
            v.temp['造成伤害'] = 210
            v.reset_turn()
            v.temp['造成攻击伤害'] = 12
            with patch.object(b, 'damage', wraps=b.damage) as apply:
                trial_effects.hit(b, c)
                self.assertTrue(any(t.args[2:4] == (loss, '百分比') for t in apply.call_args_list))
            v.reset_turn()
            v.reset_turn()
            self.assertFalse(v.temp['上回合攻击伤害'])

    def test_933_team_charges_transfer_and_do_not_double_spend(self):
        b = Battle([4732, NEUTRAL], [dict(uid=2724, panel={'hp': 2500})], experimental=True, rules_version=11)
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[37812], True)
        trial_effects.verdict(b, c, True)
        self.assertNotIn('己方下次攻击必暴', b.party[0])
        trial_effects.verdict(b, c, False)
        b.switch(0, 1)
        with patch.object(b.rng, 'random', return_value=0.60):
            b.execute(b.front(0), 20017, True)
            self.assertEqual(b.party[0]['己方下次攻击必暴'], 1)
            self.assertTrue(b.execute(b.front(0), 10008, True).crit)
            self.assertFalse(b.party[0].get('己方下次攻击必暴'))
            self.assertFalse(b.execute(b.front(0), 10008, True).crit)

    def test_731_excludes_the_move_that_earned_the_guarantee(self):
        b, c = fixture(3683, 32395)
        u = c.user
        c.crit = True
        trial_effects.hit(b, c)
        self.assertFalse(u.value('其他攻击必暴'))
        u.turn += 1
        with patch.object(b.rng, 'random', return_value=0.63):
            self.assertTrue(trial_actions.forced_crit(b, u, 32393))
            self.assertFalse(trial_actions.forced_crit(b, u, 32395))
        u.turn += 1
        self.assertFalse(trial_actions.forced_crit(b, u, 32393))

    def test_2496_swaps_only_with_zero_attack_loss(self):
        b, c = fixture(3683, 38526)
        u, v = c.user, c.target
        u.hp = 130
        v.hp = 230
        v.status['疲惫'] = 3
        c.damage = 20
        trial_effects.hit(b, c)
        self.assertEqual((u.hp, v.hp), (130, 230))
        c.damage = 0
        trial_effects.hit(b, c)
        self.assertEqual((u.hp, v.hp), (230, 130))

    def test_1308_actual_ko_required_and_next_entry_consumes_once(self):
        b = Battle([3550, NEUTRAL], [NEUTRAL, 2724], experimental=True, rules_version=11)
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[31582], True)
        field = '帝君下次登场不削弱'
        trial_effects.verdict(b, c, True)
        self.assertFalse(u.memory[field])
        v.hp = 0
        trial_effects.verdict(b, c, True)
        self.assertEqual(u.memory[field], 1)
        b.switch(1, 1, replacement=True)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(u.memory[field], 0)

    def test_2552_next_status_skill_consumes_a_single_mark(self):
        b, c = fixture(4004, 38473)
        u, v = c.user, c.target
        v.memory['荣光之裁'] = 2
        trial_effects.verdict(b, c, False)
        status = next(x for x in u.skills.values() if not x.attack)
        with patch.object(b, 'element_damage', return_value=9) as elemental:
            registry.trial_event(b, u, 'use', c)
            elemental.assert_not_called()
            for _ in range(2):
                registry.trial_event(b, u, 'use', Cast(u, v, status, True))
            self.assertEqual(elemental.call_count, 1)
            self.assertEqual(elemental.call_args.args, (u, v, u.stat('spe') * 30 // 100, '圣灵电'))
        self.assertEqual(v.memory['荣光之裁'], 1)

    def test_2237_when_28886_has_become_a_real_attack_only(self):
        for ver, expected in [(10, 160), (11, 360)]:
            b = Battle([4706], [NEUTRAL, 2724, 2987], experimental=True, rules_version=ver)
            u, v = b.front(0), b.front(1)
            self.assertTrue(u.skills[28886].attack)
            c = Cast(u, v, u.skills[28886], True, power=160)
            trial_effects.prepare(b, c)
            self.assertEqual(c.power, expected)
        b = Battle([4706, NEUTRAL], [NEUTRAL, 2724, 2987], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertFalse(u.skills[28886].attack)
        self.assertFalse(b.execute(u, 28886, True).damage)


if __name__ == '__main__':
    unittest.main()
