"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from pvp import Battle, trial_effects
from tests.pvp.test_trial_watchers import cast


from pvp.catalog import loadout
from pvp.session import Match
from tests.pvp.test_trial_session import record
from tests.pvp import NEUTRAL

UNUSED = [3378, 3406, 3407, 3467, 3516, 3529]


def team():
    moves = [m.id for m in loadout(4004, experimental=True)]
    moves[0] = 38472
    return [dict(uid=4004, moves=moves), 3432, 3613, 3711, NEUTRAL, 3941]


class Kings(unittest.TestCase):
    def test_backpack_is_not_an_extra_team(self):
        from pvp.trial_kings import kings

        self.assertEqual(len(kings()), 24)
        b = Battle(team(), [NEUTRAL], experimental=True, standby=[UNUSED, []])
        self.assertEqual(len(b.teams[0]), 6)
        self.assertEqual(b.choices(0), [1, 2, 3, 4, 5])
        self.assertEqual(b.standby[0], tuple(UNUSED))
        for ids in ([NEUTRAL], [3378, 3378], ['3516'], [False], [99999], UNUSED + [3022]):
            with self.assertRaises(ValueError):
                Battle(team(), [NEUTRAL], experimental=True, standby=[ids, []])
        for settings in ({}, {'experimental': True, 'rules_version': 10}):
            with self.assertRaises(ValueError):
                Battle([4950], [4950], standby=[UNUSED, []], **settings)

    def test_only_unused_kings_count_at_four_five_six(self):
        for n in (3, 4, 5):
            b = Battle(team(), [NEUTRAL, 2724], experimental=True, standby=[UNUSED[:n], []])
            u, mirror, flower, law, plain, dark = b.teams[0]
            for p in b.teams[0][1:]:
                p.hp -= 150
                b.pp(p, -3)
            c = cast(u, b.front(1))
            c.move = u.skills[38472]
            trial_effects.hit(b, c)
            self.assertEqual(u.hp, int(n >= 5))
            for p in [mirror, flower, law, dark]:
                self.assertEqual(p.hp, p.maxhp)
                self.assertTrue(all(p.pp[k] == m.pp for k, m in p.skills.items()))
            self.assertEqual(plain.hp, plain.maxhp - 150)
            for p, k in ((mirror, '弥沦之镜'), (flower, '灵茉之芯'), (law, '宁界之律'), (dark, '秽黯之根')):
                self.assertEqual(p.memory[k], int(n >= 4))
            mirror.hp -= 20
            trial_effects.hit(b, c)
            self.assertEqual(mirror.hp, mirror.maxhp - 20)

    def test_seal_follows_enemy_side_for_one_real_use(self):
        b = Battle(team(), [NEUTRAL, 3434], experimental=True, standby=[UNUSED, []])
        u = b.front(0)
        b.execute(u, 38472, True)
        b.switch(1, 1)
        v = b.front(1)
        self.assertTrue(b.execute(v, 31098, False).invalid)
        self.assertFalse(b.execute(v, 31098, False).invalid)

    def test_duplicate_and_serialized_standby(self):
        m = Match(team(), [NEUTRAL], experimental=True, standby=[UNUSED, []])
        m.play(38472, 10008)
        saved = record(m)
        replay = Match.replay(saved, experimental=True)
        self.assertEqual(record(replay), saved)
        self.assertEqual(tuple(UNUSED), replay.battle.standby[0])
        self.assertNotIn('standby', record(Match([4950], [4950]))['setup'])

    def test_seerapi_pinned_new_clause_signatures(self):
        from tests.pvp.test_december_effects import supported
        from pvp import trial_kings

        for e, (_, seq, rows) in trial_kings.RULES.items():
            for mid, ar in rows.items():
                with self.subTest(mid=mid, e=e):
                    self.assertTrue(supported(mid, e))
                    self.assertFalse(supported(mid, e, 10))
                    self.assertIsNone(trial_kings.compile_clause(mid, e, ar + (1,)))
