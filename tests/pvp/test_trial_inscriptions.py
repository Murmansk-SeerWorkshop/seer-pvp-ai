"""Interactions of signed carry clauses with shared combat events."""

import unittest

from pvp import trial_effects
from pvp.catalog import loadout
from tests.pvp.test_trial_classic import paired
from tests.pvp.test_trial_spans import advance
from tests.pvp import NEUTRAL


class InscriptionTests(unittest.TestCase):
    def test_dream_rewrites_reduction_only_on_successful_reflection(self):
        b, c = paired(3491, 29330)
        u, v = c.user, c.target
        b.trigger('start', u)
        original = u.temp['魔君减伤']
        self.assertGreater(original, 0)
        v.give('免异常', 1)
        self.assertFalse(b.inflict(v, u, '疲惫'))
        self.assertFalse(u.charges['梦中转攻'])
        self.assertNotIn('疲惫', u.status)
        v.effects.clear()
        self.assertFalse(b.inflict(v, u, '睡眠'))
        self.assertIn('睡眠', v.status)
        self.assertEqual(u.temp['魔君减伤'], 0)
        self.assertEqual(u.temp['梦中增伤'], original)
        advance(b)
        b.trigger('start', u)
        self.assertEqual(u.temp['梦中增伤'], original)

    def test_immunity_converts_red_only_and_cleanses(self):
        b, c = paired(3554, 38186)
        u, v = c.user, c.target
        u.hp -= 300
        u.status['害怕'] = u.turn + 1
        u.give('免攻击', 1)
        self.assertEqual(b.damage(v, u, 123, '攻击'), 0)
        self.assertEqual(u.hp, u.maxhp - 177)
        self.assertNotIn('害怕', u.status)
        u.shield = 99
        u.effects.clear()
        b.damage(v, u, 50, '攻击')
        self.assertEqual((u.hp, u.shield), (u.maxhp - 177, 49))

    def test_eye_rearms_on_skill_loss_only_and_preserves_red_ledger(self):
        b, c = paired(NEUTRAL, loadout(NEUTRAL, experimental=True)[0].id)
        u, v = c.user, c.target
        b.party[0]['混沌魔眼'] = 1
        b.inflict(u, v, '诅咒')
        b.damage(v, u, 32, '攻击')
        self.assertEqual(u.charges['魔眼已用'], 0)
        b.inflict(u, v, '诅咒')
        b.damage(v, u, 52, '固定')
        self.assertEqual((u.charges['魔眼已用'], u.memory['上次受击'], u.temp['实受攻击伤害']), (1, 32, 32))

    def test_rune_uses_one_ticket_shared_between_seal_and_recoil(self):
        b, c = paired(3741, 29246)
        u, v = c.user, c.target
        c.invalid = True
        trial_effects.used(b, c)
        self.assertTrue(u.value('符文咒印'))
        attack = next(m for m in v.skills.values() if m.attack)
        old = v.hp
        enemy = b.execute(v, attack.id, True)
        self.assertGreater(enemy.damage, 0)
        self.assertEqual(v.hp, old - enemy.damage)
        self.assertFalse(u.value('符文咒印'))

    def test_rune_is_scoped_to_carrier_and_consumed_by_attribute(self):
        b, c = paired(3741, 29246, foe=2724)
        u, v = c.user, c.target
        c.invalid = True
        trial_effects.used(b, c)
        attr = next(m for m in v.skills.values() if not m.attack)
        enemy = b.execute(v, attr.id, True)
        self.assertTrue(enemy.invalid)
        self.assertFalse(u.value('符文咒印'))

    def test_killers_are_counted_per_source_and_do_not_mutate_accuracy(self):
        from pvp.trial_inscriptions import ice_sources

        b, c = paired(4942, 38523, foe=4762)
        v = c.target
        self.assertEqual(ice_sources(b, c.user, 38523), 1)
        v.traits = {'瞬杀'}
        self.assertEqual(ice_sources(b, c.user, 38523), 2)
        self.assertEqual(ice_sources(b, c.user, 1234), 0)

    def test_phase_audit(self):
        for mid, eid in [(29330, 2441), (38523, 2569), (29246, 2394), (29246, 2395)]:
            with self.subTest(mid=mid, eid=eid):
                self.assertTrue(trial_effects.has(mid, eid, rules_version=11))
                self.assertFalse(trial_effects.has(mid, eid, rules_version=10))
