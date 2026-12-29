"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from pvp import Battle, registry, trial_souls, trial_passives as trial


from pvp.state import Cast
from tests.pvp import NEUTRAL


def old(uid, sid, **data):
    b = Battle(
        [dict(uid=uid, soul=sid, **data)], [dict(uid=NEUTRAL, panel={'hp': 3000})], experimental=True, seed=58
    )
    u, v = b.front(0), b.front(1)
    m = next((k for k in u.skills.values() if k.attack), next(iter(u.skills.values())))
    return b, u, v, Cast(u, v, m, True, power=m.power)


class AlternateMarks(unittest.TestCase):
    def test_alternates_are_signed_individually(self):
        from pvp.soul_variants import HOOKS, MARKS

        self.assertEqual(len(HOOKS), 23)
        self.assertEqual(set(MARKS), set(HOOKS))
        for sid, (uid, eid, args, applied, unknown) in MARKS.items():
            with self.subTest(sid=sid):
                b, u, v, c = old(uid, sid)
                self.assertEqual(u.soul_eid, eid)
                self.assertNotIn(sid, trial_souls.partial_for(10))
                for phase in HOOKS[sid]:
                    self.assertIsNotNone(trial_souls.get_hook(b, u, phase))
                b.step(c.id, b.actions(1)[0])

    def test_thunder_caps_diverge_on_same_species(self):
        for sid, cap in ((2074, 1000), (2103, 800)):
            b, u, v, c = old(4887, sid, panel={'hp': 1000})
            v.temp['精灵先制'] = 3
            self.assertEqual(trial.invoke(b, u, 'incoming_damage', '攻击', 2000, None), cap - 450)
            u.give('先制', 1, 5)
            self.assertEqual(b.priority(0, c.id), 0)
            self.assertEqual(trial.invoke(b, u, 'incoming_damage', '固定', 123, None), 123)

    def test_old_hitter_only_raises_next_priority_if_over_300(self):
        b, u, v, c = old(3506, 819)
        c.damage = 300
        registry.move_hook(b, 'used', c)
        self.assertEqual(trial_souls.priority_bonus(b, u, c.id), 0)
        c.damage = 301
        registry.move_hook(b, 'used', c)
        self.assertEqual(trial_souls.priority_bonus(b, u, c.id), 2)
        b.trigger('use', u, c)
        self.assertEqual(trial_souls.priority_bonus(b, u, c.id), 0)

    def test_both_bedivere_marks_use_voluntary_arrival_only(self):
        for sid, cap, price in ((1408, 600, 5), (1580, 400, 20)):
            b = Battle(
                [NEUTRAL, dict(uid=4184, soul=sid, panel={'hp': 1000})],
                [dict(uid=NEUTRAL, panel={'hp': 3000})],
                experimental=True,
            )
            v = b.front(1)
            mid = max(v.pp, key=v.pp.get)
            before = v.pp[mid]
            b.step('switch:1', mid)
            u = b.front(0)
            self.assertTrue(u.value('机械领域'))
            self.assertEqual(v.pp[mid], max(0, before - price))
            self.assertEqual(trial.invoke(b, u, 'incoming_damage', '攻击', 2000, None), cap)
            b, u, v, c = old(4184, sid)
            self.assertFalse(v.temp['领域耗气'])

    def test_dawn_is_once_and_does_not_activate_alternate(self):
        b, u, v, c = old(3763, 1043)
        b.trigger('start', u)
        self.assertTrue(u.value('攻击转化'))
        u.reset_field()
        b.trigger('start', u)
        self.assertFalse(u.value('攻击转化'))

    def test_replacement_drain_once(self):
        from pvp.soul_variants import successor

        b, u, v, c = old(3592, 886)
        registry.move_hook(b, 'verdict', c, True)
        before = v.hp
        successor(b, v)
        self.assertEqual(v.hp, before - v.maxhp // 3)
        successor(b, v)
        self.assertEqual(v.hp, before - v.maxhp // 3)

    def test_legacy_seal_is_per_slot(self):
        b, u, v, c = old(4333, 1559)
        ids = list(v.pp)
        v.pp[ids[0]] = 0
        b.trigger('enter', u)
        for mid in ids[:2]:
            check = Cast(v, u, v.skills[mid], True)
            self.assertEqual(bool(trial.invoke(b, u, 'mute_hit', check)), mid == ids[0])
        v.turn += 2
        self.assertFalse(trial.invoke(b, u, 'mute_hit', Cast(v, u, v.skills[ids[0]], True)))

    def test_recover_before_threshold(self):
        b, u, v, c = old(3716, 993, panel={'hp': 900})
        u.hp = 200
        v.hp = 500
        b.trigger('battle_end', u)
        self.assertEqual((u.hp, v.hp), (500, 500))
        u.hp = 199
        b.trigger('battle_end', u)
        self.assertEqual((u.hp, v.hp), (499, 200))
