"""Rules 11, SeerAPI 4c7b35c4 and glossary 482–483, 544–545."""

import unittest
from unittest.mock import patch

from pvp import Battle, trial_souls
from pvp.state import Cast
from tests.pvp.test_december_effects import supported
from tests.pvp import NEUTRAL


def ghost(*equipped, version=11, fifth=31391, others=()):
    ordinary = [29402, *equipped]
    ordinary.extend([31388, 31390, 25804][: 4 - len(ordinary)])
    team = [dict(uid=3488, moves=ordinary + [fifth], panel={'hp': 900}), *others]
    return Battle(
        team,
        [dict(uid=NEUTRAL, panel={'hp': 2100}), 2724],
        rules_version=version,
        experimental=True,
        seed=13,
        audit=True,
    )


def blades(*equipped, version=11, foe=None):
    ordinary = [*equipped, 37430, 28765, 28766, 37431][:4]
    return Battle(
        [dict(uid=4657, moves=ordinary + [38296])],
        [foe or NEUTRAL],
        seed=31,
        experimental=True,
        rules_version=version,
    )


class TwinBlades(unittest.TestCase):
    def test_equipment_is_never_an_ordinary_cast(self):
        for sid in (28764, 37429):
            b = blades(sid)
            self.assertNotIn(sid, b.actions(0))
            self.assertIsNone(b.execute(b.front(0), sid, True))
            self.assertTrue(supported(sid, 2190))
            self.assertFalse(supported(sid, 2190, 10))

    def test_2190_alters_opposite_chances_only_for_an_eligible_move(self):
        for side, sid, trigger in ((0, 37429, True), (0, 28764, False), (1, 37429, False), (1, 28764, True)):
            b = blades(sid, foe=4657)
            u, v = b.front(0), b.front(1)
            u.shield = u.cover = 100
            source, target = (u, v) if side == 0 else (v, u)
            hook = trial_souls.get_hook(b, u, 'use' if side == 0 else 'opponent_use')
            with patch.object(b.rng, 'random', return_value=0.80):
                hook(b, u, v, Cast(source, target, source.skills[37430], True))
            status = '焚烬' if not side else '冰封'
            self.assertEqual(status in v.status, trigger, (side, sid))

    def test_ordinary_move_and_expired_charge_cannot_trigger(self):
        b = blades(37429, foe=4657)
        u, v = b.front(0), b.front(1)
        u.shield = 50
        h = trial_souls.get_hook(b, u, 'use')
        h(b, u, v, Cast(u, v, u.skills[28765], True))
        self.assertFalse(v.status)
        u.shield = 0
        h(b, u, v, Cast(u, v, u.skills[37430], True))
        self.assertFalse(v.status)

    def test_dual_barrier_transfer_and_after_skill_cost(self):
        b = blades()
        u, v = b.front(0), b.front(1)
        v.shield, v.cover = 34, 17
        b.trigger('enter', u)
        self.assertEqual((u.shield, u.cover, v.shield, v.cover), (34, 17, 0, 0))
        used = trial_souls.get_hook(b, u, 'used')
        c = Cast(u, v, u.skills[37430], True)
        used(b, c)
        self.assertEqual(u.shield + u.cover, 51)
        v.status['烧伤'] = 2
        old = v.hp
        used(b, c)
        self.assertEqual((u.shield + u.cover, old - v.hp), (0, 51))

    def test_legacy_has_no_new_soul_hooks(self):
        b = blades(28764, version=10)
        self.assertIsNone(trial_souls.get_hook(b, b.front(0), 'use'))


class GhostForm(unittest.TestCase):
    def test_mutually_exclusive_forms_change_exactly_one_slot(self):
        for equip, element, converted in (
            ((25415,), '神秘', 38463),
            ((25803,), '邪灵', 38462),
            ((), '邪灵神秘', 31391),
            ((25415, 25803), '邪灵神秘', 31391),
        ):
            b = ghost(*equip)
            u, v = b.front(0), b.front(1)
            self.assertEqual((u.element, b.effective_move(u, 31391).id), (element, converted))
            self.assertEqual(bool(v.value('属性命中失效')), equip == (25415,))
            self.assertEqual(b.effective_move(u, 29402).id, 29402)
            for mid in equip:
                self.assertEqual(b.priority(0, mid), u.skills[mid].priority + int(len(equip) == 1))

    def test_real_fifth_spends_the_original_slot_and_handles_897(self):
        b = ghost(25415)
        u = b.front(0)
        pp = u.pp[31391]
        c = b.execute(u, 31391, True)
        self.assertEqual((c.id, c.pp_slot, u.pp[31391]), (38463, 31391, pp - 1))
        self.assertNotIn(38463, u.pp)
        b.verdict(c)
        self.assertEqual(u.charges['减半'], 1)

    def test_flower_restores_pp_or_team_health_once_per_entry(self):
        b = ghost(25803, others=(2724,))
        u, p = b.teams[0]
        p.hp -= 180
        u.pp[31391] -= 1
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual((p.maxhp - p.hp, u.pp[31391]), (180, u.skills[31391].pp))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(p.maxhp - p.hp, 80)

    def test_soul_1083_uses_fixed_drain_once_per_hit_and_only_actual_loss(self):
        b = ghost()
        u, v = b.front(0), b.front(1)
        u.hp -= 500
        v.cover = 60
        for loss in (90, 250):
            old = u.hp, v.hp
            c = Cast(u, v, u.skills[29402], True)
            self.assertTrue(b._before_impact(c))
            self.assertEqual((u.hp - old[0], old[1] - v.hp), (loss, loss))

    def test_pre_11_does_not_change_move_identity(self):
        b = ghost(25415, version=10)
        u = b.front(0)
        self.assertEqual((u.element, b.effective_move(u, 31391).id), ('邪灵神秘', 31391))
        self.assertFalse(supported(29402, 2545, 10))


if __name__ == '__main__':
    unittest.main()
