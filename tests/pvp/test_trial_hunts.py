"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from pvp import Battle, registry, trial_effects
from tests.pvp.test_trial_watchers import battle, cast
from tests.pvp.test_trial_classic import paired


from pvp.state import bind_faith
from pvp import attack_rules
from tests.pvp import NEUTRAL


class HuntTests(unittest.TestCase):
    def test_hunter_retarget_and_hit(self):
        b = Battle([4745, 3383], [NEUTRAL, 3434, 2724], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertTrue(v.memory['狩杀之的'])
        c = cast(u, v, False)
        c.move = u.skills[29006]
        trial_effects.hit(b, c)
        self.assertFalse(v.memory['狩杀之的'])
        self.assertEqual(sum(p.memory['狩杀之的'] for p in b.teams[1]), 1)

    def test_faith_bypass_only_when_all(self):
        b, u, v = battle(4898)
        bind_faith(v, u)
        c = cast(u, v)
        registry.equipped_event(b, u, 'use', c)
        self.assertFalse(c.bypass)
        bind_faith(b.teams[1][1], u)
        registry.equipped_event(b, u, 'use', c)
        self.assertTrue(c.bypass)
        self.assertTrue(registry.trial_sure_hit(b, u, c.move))

    def test_modal_loss_is_unique(self):
        b = Battle([4898], [dict(uid=i, panel={'hp': 2000}) for i in (NEUTRAL, 3434, 2724)], experimental=True)
        u, v = b.front(0), b.front(1)
        for i, p in enumerate(b.teams[1]):
            bind_faith(p, u)
            p.hp = 1000 if i < 2 else 700
        from pvp.state import Cast

        trial_effects.hit(b, Cast(u, v, u.skills[29339], True))
        self.assertEqual([p.hp for p in b.teams[1]], [1000, 1000, 0])

    def test_2357_bonus_for_robots_only(self):
        b, u, v = battle(4828, bench=4829)
        c = cast(u, v)
        c.move = u.skills[38131]
        v.hp = 0
        u.hp -= 100
        b.verdict(c)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(b.party[0]['和平对抗'], 6)

    def test_supreme_guard_reverts_on_leave(self):
        b, c = paired(4239, 29012, panel={'hp': 3000})
        u = c.user
        ally = b.teams[0][1]
        ally.hp = 1
        u.shield, u.cover = 500, 400
        trial_effects.hit(b, c)
        self.assertEqual(u.maxhp, 3450)
        self.assertEqual(u.hp, 2100)
        self.assertEqual(ally.hp, ally.maxhp)
        b.switch(0, 1)
        self.assertEqual(u.maxhp, 3000)

    def test_before_use_vs_immunity(self):
        b, c = paired(3686, 38232)
        c.target.give('免百分比', 1)
        trial_effects.prepare(b, c)
        self.assertEqual(c.user.temp['增伤'], 1)
        b, c = paired(3554, 38186)
        c.target.give('免百分比', 1)
        c.user.shield = 50
        c.user.cover = 60
        trial_effects.hit(b, c)
        self.assertEqual(c.user.shield + c.user.cover, 0)
        self.assertEqual(c.target.hp, c.target.maxhp * 7 // 10)

    def test_2182_once_at_preparation(self):
        b, c = paired(4646, 37373)
        trial_effects.hit(b, c)
        d = cast(c.user, c.target)
        n = d.user.pp[d.id]
        power = d.power
        registry.equipped_event(b, d.user, 'before_damage', d)
        self.assertEqual(d.user.pp[d.id], 0)
        self.assertEqual(d.power, power * (100 + 10 * n) // 100)

    def test_mid_round_seal(self):
        b, c = paired(4620, 37209)
        self.assertTrue(c.user.charges['烛'])
        trial_effects.hit(b, c)
        self.assertFalse(c.user.charges['烛'])
        self.assertTrue(c.target.value('封属'))
        old = c.target.hp
        trial_effects.hit(b, c)
        self.assertLessEqual(c.target.hp, old - c.target.maxhp // 4)

    def test_fifth_choice_and_floor_at_zero_power(self):
        b, c = paired(4816, 38085, foe=4629)
        v = c.target
        other = next(mid for mid, m in v.skills.items() if not m.fifth)
        fifth = next(mid for mid, m in v.skills.items() if m.fifth)
        self.assertEqual(b.priority(0, c.id, against=other), b.priority(0, c.id, against=fifth) - 3)
        c.user.temp['实受攻击伤害'] = 137
        v.temp['选择编号'] = other
        trial_effects.prepare(b, c)
        self.assertEqual(c.floor, 411)

    def test_perfect_protection_hit_and_loss(self):
        b, c = paired(4635, 37319)
        self.assertTrue(registry.trial_sure_hit(b, c.user, c.move))
        self.assertEqual(registry.priority_bonus(b, c.user, c.id), 1)
        c.target.status['烧伤'] = 3
        self.assertFalse(registry.trial_sure_hit(b, c.user, c.move))
        self.assertEqual(registry.priority_bonus(b, c.user, c.id), 0)

    def test_real_predicate_for_free_pp(self):
        b, c = paired(4186, 38148)
        u = c.user
        u.pp[c.id] = 0
        self.assertNotIn(c.id, b.actions(0))
        u.memory['金祖之龍阵亡'] = 1
        self.assertIn(c.id, b.actions(0))

    def test_forward_linked_effectiveness_charge_once(self):
        b = Battle([4600, 3434, NEUTRAL], [3554], experimental=True)
        p, u, v = b.front(0), b.front(1), b.teams[0][1]
        v.memory['未来链接'] = 2
        c = cast(u, p)
        b.switch(0, 1)
        c = cast(u, v)
        old = sum(p.memory['未来链接'] for p in b.teams[0])
        attack_rules.power_and_type(b, c)
        attack_rules.power_and_type(b, c)
        self.assertEqual(sum(p.memory['未来链接'] for p in b.teams[0]), old)
        v.give('免暴', 1)
        c.crit = True
        b.strike(c)
        self.assertTrue(c.invalid)
        self.assertEqual(sum(p.memory['未来链接'] for p in b.teams[0]), old)
        c = cast(u, v)
        c.checked_crit = True
        b.strike(c)
        self.assertEqual(sum(p.memory['未来链接'] for p in b.teams[0]), old - 1)
        attack_rules.power_and_type(b, c)
        self.assertEqual(sum(p.memory['未来链接'] for p in b.teams[0]), old - 1)

    def test_seerapi_pinned_new_clause_signatures(self):
        from tests.pvp.test_december_effects import supported
        from pvp import trial_hunts

        for e, (_, seq, rows) in trial_hunts.RULES.items():
            for mid, ar in rows.items():
                with self.subTest(mid=mid, e=e):
                    self.assertTrue(supported(mid, e))
                    self.assertFalse(supported(mid, e, 10))
                    self.assertIsNone(trial_hunts.compile_clause(mid, e, ar + (1,)))
