"""New SeerAPI rows, disabled effects and strict legacy replay boundaries."""
from copy import deepcopy
import unittest

from pvp import catalog, terms, trial
from pvp.session import Match, resolve
from pvp.state import Unit
from pvp.trial_effects import covered
from tests.pvp.test_trial_session import record


class ExpandedSimulator(unittest.TestCase):
    def test_retired_pet_is_excluded_even_by_id(self):
        from pvp.draft.rules import DraftState
        from pvp.engine import Battle
        from pvp import trial
        self.assertFalse(12 in catalog.data(experimental=True))
        self.assertFalse('12' in terms.trial_table()['pets'])
        self.assertFalse(12 in trial.roster())
        for name in ('波克尔', '12'):
            with self.assertRaises(ValueError):
                resolve(name, experimental=True)
        for start in (Match, Battle):
            for entry in (12, {'uid': 12}):
                with self.assertRaises(ValueError):
                    start([3056, entry], [3414], experimental=True)
        with self.assertRaises(ValueError):
            DraftState(available=(12,), experimental=True)

    def test_old_record_is_isolated_from_current_games(self):
        from tests.pvp import NEUTRAL
        original = Match([dict(uid=NEUTRAL, panel={'hp': 750})], [3056], experimental=True, seed=77)
        original.play(20017, 24779)
        saved = record(original)
        self.assertEqual(saved['setup']['left'][0]['uid'], 12)
        for size in (165, 242):
            saved['opening'][0] = f'{size} 精灵试验对战 · 未实现的词条跳过，不计入正式评测。'
            replayed = Match.replay(saved, experimental=True)
            self.assertEqual(replayed.battle.front(0).hp, 200)
            self.assertEqual(record(replayed)['steps'], saved['steps'])
            self.assertIs(type(replayed.setup['left'][0]['uid']), int)
            self.assertIs(type(replayed.opening_trace['net'][0]['uid']), int)
            self.assertIs(type(replayed.steps[0]['state']['teams'][0][0]['id']), int)
            self.assertIs(type(replayed.battle.front(0).uid), int)
            with self.assertRaises(ValueError):
                Match(**replayed.setup)
            for play in (replayed.play, replayed.battle.step):
                with self.assertRaisesRegex(ValueError, '只读'):
                    play(20017, 24779)
            Match.replay(record(replayed), experimental=True)
        for size in (120, 241):
            saved['opening'][0] = f'{size} 精灵试验对战 · 未实现的词条跳过，不计入正式评测。'
            with self.assertRaises(ValueError):
                Match.replay(saved, experimental=True)
        with self.assertRaises(ValueError):
            catalog.skill(12, 20017, experimental=True)
        with self.assertRaises(ValueError):
            Match(**saved['setup'])

    def test_retired_standby_is_only_available_during_replay(self):
        from tests.pvp import NEUTRAL
        opts = dict(left=[3056], right=[2987], experimental=True, seed=3)
        with self.assertRaises(ValueError):
            Match(**opts, standby=[[12], []])
        original = Match(**opts, standby=[[NEUTRAL], []])
        original.play(24779, 24640)
        saved = record(original)
        old = Match.replay(saved, experimental=True)
        self.assertTrue(old.battle.replay_only)
        self.assertEqual(old.battle.standby, ((12,), ()))
        with self.assertRaises(ValueError):
            Match(**old.setup)
        saved['setup']['standby'][0].append(12)
        with self.assertRaises(ValueError):
            Match.replay(saved, experimental=True)

    def test_independent_snapshot_and_ownership(self):
        pool = catalog.data(experimental=True)
        extra = terms.expansion()
        original = terms.trial_table(ranked_only=True)
        self.assertEqual(extra['resource_hash'], original['resource_hash'])
        self.assertEqual((len(extra['pets']), len(extra['skills']), len(extra['souls'])), (121, 1696, 146))
        self.assertEqual(set(pool) - set(map(int, original['pets'])), set(map(int, extra['pets'])))
        self.assertFalse(extra['pets'].keys() & original['pets'].keys())
        self.assertEqual({s for pet in extra['pets'].values() for s in pet['souls']}, set(map(int, extra['souls'])))
        self.assertEqual({k for k, row in extra['pets'].items() if not row['souls']}, set())
        for key, pet in extra['pets'].items():
            uid = int(key)
            with self.subTest(uid=uid):
                self.assertNotIn(uid, catalog.data())
                self.assertEqual(resolve(pet['name'], experimental=True), uid)
                self.assertEqual(resolve(key, experimental=True), uid)
                self.assertEqual(list(pool[uid]['stats'].values()), pet['stats'])
                for s in pet['souls'] or [None]:
                    u = Unit(uid, 0, 0, soul=s, experimental=True)
                    self.assertEqual(u.soul, s)
                    if s is not None:
                        self.assertEqual(u.soul_eid, extra['souls'][str(s)][0])
                        self.assertIn(pet['name'], terms.explain('soul', s))
                    self.assertEqual(len(u.skills), 5)
                    self.assertTrue(any(m.attack and m.power for m in u.skills.values()))

    def test_old_header_rejects_a_new_member_even_on_the_bench(self):
        old_banner = '165 精灵试验对战 · 未实现的词条跳过，不计入正式评测。'
        old = Match([3488], [4950], experimental=True, rules_version=10)
        self.assertEqual(list(old.battle.front(0).skills), [31388, 29402, 25804, 31390, 38463])
        saved = record(old)
        saved['opening'][0] = old_banner
        self.assertEqual(Match.replay(saved, experimental=True).battle.snapshot(), old.battle.snapshot())
        current = Match([3488, 4646], [4950], experimental=True)
        self.assertEqual(list(current.battle.front(0).skills), [31388, 29402, 25415, 31390, 38463])
        self.assertIn('241', current.battle.opening[0])
        saved = record(current)
        saved['opening'][0] = old_banner
        with self.assertRaisesRegex(ValueError, '165'):
            Match.replay(saved, experimental=True)

    def test_forms_advanced_fifths_and_no_invented_soul(self):
        duel = Match([3665, 2724], [4762], experimental=True)
        a, b = (duel.battle.front(i) for i in (0, 1))
        self.assertEqual((a.name, a.element, a.soul, a.soul_eid), ('厉魇魔王·咤克斯', '邪灵神秘', 951, 1241))
        self.assertEqual(b.name, '湮灭之主·咤克斯')
        self.assertNotEqual(a.soul, b.soul)
        self.assertEqual(terms.soul_args(951, 1241, 8), (3, 3, 20, 20, 15, 10, 10, 3))
        self.assertTrue(a.skills[32300].fifth)
        self.assertIn('违·万劫不复', terms.explain('skill', 32300))
        self.assertEqual(trial.missing(3665, 32300, rules_version=10), ('933', '910'))
        self.assertEqual(trial.missing(3665, 32300, rules_version=11), ())
        butterfly = duel.battle.teams[0][1]
        self.assertIsNotNone(butterfly.soul)
        self.assertFalse(any(m.fifth for m in butterfly.skills.values()))
        with self.assertRaises(ValueError):
            Unit(2724, 0, 0, soul=951, experimental=True)
        with self.assertRaises(ValueError):
            catalog.loadout(2724, [*butterfly.skills, 32300], experimental=True)
        for soul, fifth, hp in ((917, 32102, 471), (1863, 37464, 475)):
            u = Unit(3623, 0, 0, soul=soul, experimental=True)
            self.assertEqual(u.maxhp, hp)
            self.assertTrue(u.skills[fifth].fifth)
        self.assertEqual({m['id'] for m in catalog.profile(3488, experimental=True)['skills'] if m['fifth']},
                         {31391, 38462, 38463})

    def test_expanded_signatures_do_not_inherit_unrelated_special_scripts(self):
        # Sharing a clause number does not establish the owner, arguments or timing.
        for sid, eid in ((24930, 190), (19893, 931), (30895, 1198), (38431, 1876),
                         (31928, 883), (32297, 921)):
            rows = terms.references()['skills'][str(sid)]
            index, = (i for i, (effect, _) in enumerate(rows) if effect == eid)
            self.assertFalse(covered(sid, rules_version=10)[index], (sid, eid))
            self.assertTrue(covered(sid, rules_version=11)[index], (sid, eid))
        self.assertEqual(covered(32300, rules_version=10), (True, False, False))
        extra = terms.expansion()
        ids = {sid for p in extra['pets'].values() for sid, *_ in p['moves']}
        self.assertEqual(len(ids), 1957)
        for sid in ids:
            self.assertEqual(len(covered(sid)), len(terms.references()['skills'][str(sid)]))
        for key, p in extra['pets'].items():
            for sid, *_ in p['moves']:
                flags = covered(sid)
                rows = terms.references()['skills'][str(sid)]
                expected = tuple(str(eid) for (eid, _), ok in zip(rows, flags, strict=True) if not ok)
                if sid == 11955:
                    self.assertEqual(extra['hidden'][str(sid)], 9)
                    self.assertEqual(trial.missing(int(key), sid, rules_version=10), ('隐藏9',))
                self.assertEqual(trial.missing(int(key), sid), expected)

    def test_legacy_disappearance_is_excluded_before_roster_filter(self):
        # Before rule 5, a disappeared ally was still a roster member but
        # explicitly excluded from the fallen counts for 3524 and 3788.
        for version in (3, 4, 5, 10, 11):
            b = Match([3524, 3788, 4643], [3788], rules_version=version).battle
            p = b.teams[0][2]
            p.hp, p.out = 0, True
            self.assertEqual(b.fallen(0), 1)
            p.memory['消逝'] = 1
            self.assertEqual(b.present(p), version < 5)
            self.assertEqual(b.fallen(0), 0)

    def test_previous_link_note_is_stable_in_openings_and_switches(self):
        for version in (5, 6, 7, 8, 9, 10, 11):
            text = trial.soul_note(4600, 1806, rules_version=version)
            self.assertIn('后备初始化与队友阵亡清链待中央接入' if version < 11 else '同系并列取样、未来奇点与指令待核', text)

    def test_hidden_power_uses_only_enemy_conditions_once(self):
        from pvp.state import Cast
        from pvp.trial_effects import prepare
        for version, negative, muted, expected in [
            (10, True, False, 70), (11, False, False, 70),
            (11, True, False, 140), (11, True, True, 70),
        ]:
            with self.subTest(version=version, target=negative, muted=muted):
                unit = dict(uid=4750, moves=[11955, 29015, 29014, 37875, 37876])
                match = Match([unit], [3788], experimental=True, rules_version=version)
                b = match.battle
                u, v = b.front(0), b.front(1)
                u.status['冻伤'] = 2
                v.stages['atk'] = -2
                if negative:
                    v.status.update({'冻伤': 2, '中毒': 1})
                c = Cast(u, v, u.skills[11955], True, power=70, hit_muted=muted)
                prepare(b, c)
                self.assertEqual(c.power, expected)

    def test_legacy_banner_conversion_is_narrow_and_new_games_replay(self):
        old = '120 精灵试验对战 · 未实现的词条跳过，不计入正式评测。'
        match = Match([2724], [4950], experimental=True)
        match.play(*[match.battle.actions(i)[0] for i in (0, 1)])
        prior = record(match)
        prior['opening'][0] = old
        before = deepcopy(prior)
        loaded = Match.replay(prior, experimental=True)
        self.assertEqual(loaded.battle.snapshot(), match.battle.snapshot())
        self.assertEqual(prior, before)
        prior['opening'][1] += '篡改'
        with self.assertRaises(ValueError):
            Match.replay(prior, experimental=True)
        match = Match([2987], [3665], experimental=True, limit=1)
        match.play(19100, 32300)
        new = record(match)
        self.assertEqual(Match.replay(new, experimental=True).battle.snapshot(), match.battle.snapshot())
        self.assertFalse(any('None' in line for line in new['opening']))
        new['opening'][0] = old
        with self.assertRaises(ValueError):
            Match.replay(new, experimental=True)
