"""Rule 11. Signed variants of basic techniques across different learnsets."""

import unittest
from tests.pvp import finish_replacement

from pvp import Battle, attack_rules, registry, trial_effects
from pvp.catalog import loadout, skill
from pvp.state import Cast
from tests.pvp.test_december_effects import supported
from tests.pvp import NEUTRAL


def paired(uid, sid, foe=NEUTRAL, **kwargs):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    b = Battle(
        [dict(uid=uid, moves=moves, **kwargs), 2724 if uid != 2724 else NEUTRAL],
        [dict(uid=foe, panel={'hp': 5000})],
        seed=93,
        experimental=True,
        audit=True,
    )
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], True, power=u.skills[sid].power)


class EarlyTables(unittest.TestCase):
    def test_negative_self_modifier_and_flattened_rows(self):
        b, c = paired(4507, 28310)
        trial_effects.hit(b, c)
        self.assertEqual((c.user.stage('spe'), c.target.stage('spe')), (-2, 0))
        b, c = paired(3022, 20269)
        trial_effects.hit(b, c)
        self.assertEqual(tuple(c.user.stages.values()), (1, 1, 1, 1, 1, 0))
        b, c = paired(3791, 25763)
        trial_effects.hit(b, c)
        self.assertEqual([c.user.stage(k) for k in ('spa', 'def', 'spd')], [2, 1, 0])

    def test_repeated_186_and_defense_scalar(self):
        b, c = paired(3434, 31101)
        c.first = False
        trial_effects.hit(b, c)
        self.assertEqual([c.user.stage(k) for k in ('atk', 'spe')], [1, 1])
        b, c = paired(4001, 16134)
        trial_effects.hit(b, c)
        self.assertEqual(c.target.maxhp - c.target.hp, c.target.stat('spd'))

    def test_low_threshold_refund_boundary(self):
        b, c = paired(4345, 35746)
        u = c.user
        b.pp(u, -2)
        c.damage = 200
        trial_effects.hit(b, c)
        self.assertEqual(u.skills[35746].pp - u.pp[35746], 2)
        c.damage = 199
        trial_effects.hit(b, c)
        self.assertEqual(u.skills[35746].pp - u.pp[35746], 1)

    def test_one_ordinal_per_positive_level_in_correct_pair(self):
        for uid, sid, both, excluded in [
            (4605, 10032, ('atk', 'def'), ('spa', 'spd')),
            (4468, 36384, ('spa', 'spd'), ('atk', 'def')),
        ]:
            b, c = paired(uid, sid)
            v = c.target
            b.change(v, 2, both)
            b.change(v, 3, excluded)
            other, baseline = paired(uid, sid)
            registry.prepare(other, baseline)
            registry.prepare(b, c)
            self.assertEqual(c.power, baseline.power + 80)

    def test_check_power_then_remove_the_matching_defensive_buff(self):
        b, c = paired(4147, 34698)
        v = c.target
        v.status['烧伤'] = 3
        b.change(v, 2)
        old = c.power
        registry.prepare(b, c)
        self.assertEqual(c.power, 2 * old)
        self.assertEqual((v.stage('def'), v.stage('spd')), (0, 2))

    def test_timed_element_swap_expires_and_clears_on_leave(self):
        b, c = paired(4938, 38509)
        u, v = c.user, c.target
        before = (u.element, v.element)
        trial_effects.hit(b, c)
        self.assertEqual((v.element, u.element), before)
        u.turn += 5
        v.turn += 5
        self.assertEqual((u.element, v.element), before)
        trial_effects.hit(b, c)
        b.switch(0, 1)
        self.assertEqual(u.element, before[0])

    def test_contact_caps_are_not_reused(self):
        b, c = paired(NEUTRAL, 10057, foe=3434)
        u, v = c.user, c.target
        v.hp = 20
        registry.prepare(b, c)
        b.damage(u, v, 60, '攻击', cast=c)
        self.assertEqual(v.hp, 1)
        b.damage(u, v, 1, '固定')
        self.assertFalse(v.hp)

    def test_strength_comes_from_foe_only_for_this_skill(self):
        b, c = paired(4680, 37524)
        u, v = c.user, c.target
        v.base['spa'] = 793
        v.base['atk'] = 401
        before = u.base.copy()
        registry.prepare(b, c)
        atk, _ = attack_rules.stats(c, 'atk', 'def')
        self.assertEqual(atk, 793)
        self.assertEqual(u.base, before)

    def test_910_only_reaches_the_next_actual_replacement_after_ko(self):
        b = Battle([3665], [2724, NEUTRAL], experimental=True)
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[32300], True)
        trial_effects.verdict(b, c, False)
        self.assertFalse(u.charges['击败后继910'])
        v.hp = 0
        trial_effects.verdict(b, c, True)
        b.resolve_ko()
        finish_replacement(b)
        self.assertTrue(b.front(1).value('封属'))
        self.assertFalse(u.charges['击败后继910'])

    def test_version_boundary_and_independent_status_projection(self):
        for sid, eid in (
            (28310, 4),
            (38509, 55),
            (28313, 45),
            (36384, 35),
            (34698, 188),
            (38129, 980),
            (35680, 719),
            (37524, 719),
            (37038, 188),
            (36704, 539),
            (37727, 415),
        ):
            self.assertTrue(supported(sid, eid))
            self.assertFalse(supported(sid, eid, 10))
