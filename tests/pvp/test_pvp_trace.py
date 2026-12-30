"""Verify the first differing field and preservation of decisions, not just final HP."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects
from pvp.session import Match
from pvp.state import CURRENT_RULES


def record(m):
    with TemporaryDirectory() as d:
        path = Path(d) / '战况.json'
        m.save(path)
        return json.loads(path.read_text(encoding='utf8'))


class Trace(unittest.TestCase):
    def test_untagged_match_keeps_pre_fix_entry_clock_without_enabling_legacy(self):
        # The same commands in the original /2 recorder shortened 迷梦 by one turn.
        for trial in (False, True):
            with self.subTest(trial=trial):
                old = Match([4510, 4676], [3586], seed=42, experimental=trial, rules_version=1)
                old.play(28318, 26056)
                data = record(old)
                del data['setup']['rules_version']
                replay = Match.replay(data, experimental=trial)
                self.assertFalse(replay.battle.legacy_replay)
                self.assertEqual(replay.battle.front(1).info()['effects']['迷梦']['left'], 1)
                self.assertEqual(record(replay)['setup']['rules_version'], 1)
                self.assertEqual(Match(**replay.setup).battle.rules_version, 1)

                new = Match([4510, 4676], [3586], seed=42, experimental=trial, blind_replacement=False)
                new.play(28318, 26056)
                saved = record(new)
                self.assertEqual(saved['setup']['rules_version'], CURRENT_RULES)
                current = Match.replay(saved, experimental=trial)
                self.assertEqual(current.battle.front(1).info()['effects']['迷梦']['left'], 2)
                # Rule 6 records the deployment window before the entry-clock difference.
                saved['setup']['rules_version'] = 1
                with self.assertRaisesRegex(ValueError, '出战时'):
                    Match.replay(saved, experimental=trial)
                previous = Match([4510, 4676], [3586], seed=42, experimental=trial, rules_version=5)
                previous.play(28318, 26056)
                mistagged = record(previous)
                mistagged['setup']['rules_version'] = 1
                with self.assertRaisesRegex(ValueError, '迷梦'):
                    Match.replay(mistagged, experimental=trial)

    def test_unknown_rule_version_is_rejected_before_play(self):
        self.assertEqual(Match(rules_version=4).battle.rules_version, 4)
        for trial in (False, True):
            data = record(Match(experimental=trial))
            for invalid in (True, 0, CURRENT_RULES + 1, None, '2', 3.0):
                with self.subTest(trial=trial, invalid=invalid):
                    data['setup']['rules_version'] = invalid
                    with self.assertRaisesRegex(ValueError, 'rules_version'):
                        Match.replay(data, experimental=trial)

    def test_published_6v6_decision_before_optional_hooks(self):
        # Values recorded on cdf2ee7. The 769 and soul 881 branches differ
        # between versions even though the first attack draws the same numbers.
        def unexpected(*args):
            self.fail('published rules entered a new trial callback')

        for version, loss, pending in [(1, 161, ()), (2, 405, (1,))]:
            with self.subTest(version=version), patch.multiple(
                    trial_effects, create=True, priority_bonus=unexpected,
                    turn_end=unexpected, verdict=unexpected):
                m = Match([3577, 3541, 4866, 4950, 4510, 4422],
                          [2724, 4933, 3414, 3586, 3711, 3432], seed=9,
                          experimental=True, rules_version=version)
                m.play(31846, 23977)
                data = record(m)
                trace = data['steps'][0]['trace']
                self.assertEqual(trace['draws'], [['random', 0.46300735781502145],
                                                  ['random', 0.37331193139504204], ['bits', 6, 8]])
                self.assertEqual([(h['uid'], h['net_loss']) for h in trace['net'] if h['net_loss']],
                                 [(2724, loss)])
                self.assertFalse(any(h['residual'] for h in trace['net']))
                self.assertEqual('战斗阶段结束' in [e['phase'] for e in trace['timeline']], version == 1)
                replay = Match.replay(data, experimental=True)
                self.assertEqual(replay.battle.pending, pending)
                self.assertEqual(Match(**replay.setup).battle.rules_version, version)
                if version == 2:
                    del data['setup']['rules_version']
                    with self.assertRaisesRegex(ValueError, 'opening'):
                        Match.replay(data, experimental=True)

    def test_published_rules_3_trial_verdict_and_draws(self):
        # Recorded on d9f16f9. Soul 881 grants priority and 1128 checks KO.
        # The still-unimplemented 1040 clause must not draw a fatigue roll.
        m = Match([3577], [dict(uid=2724, panel={'hp': 4000})],
                  seed=9, experimental=True, rules_version=3)
        m.play(31847, 23977)
        data = record(m)
        self.assertEqual(data['setup']['rules_version'], 3)
        step = data['steps'][0]
        self.assertIn('先制+1', step['actions'][0])
        trace = step['trace']
        self.assertEqual(trace['draws'], [['random', 0.46300735781502145], ['bits', 6, 23]])
        self.assertEqual([(e['kind'], e['net_loss']) for e in trace['events']],
                         [('攻击', 336), ('百分比', 1333), ('恢复', -1333)])
        self.assertEqual([r['skipped'] for r in trace['rules'] if 'skipped' in r], [['1040']])
        verdicts = [r for r in trace['rules'] if r['phase'] == '击败判定']
        self.assertEqual([(r['skill'], r['seerapi'], r['triggered']) for r in verdicts],
                         [(31847, [{'effect_id': 1128, 'args': [1]}], False)])
        replay = Match.replay(data, experimental=True)
        self.assertEqual(record(replay), data)
        self.assertEqual(Match(**replay.setup).battle.rules_version, 3)

    def test_published_rules_4_resume_after_fatigue_roll(self):
        # Same pair as the rules-3 case. On 8a056b8, effect 1040 used a third draw.
        m = Match([3577], [dict(uid=2724, panel={'hp': 4000})],
                  seed=9, experimental=True, rules_version=4)
        m.play(31847, 23977)
        replay = Match.replay(record(m), experimental=True)
        self.assertEqual(replay.setup['rules_version'], 4)
        self.assertEqual(replay.steps[0]['trace']['draws'], [
            ['random', 0.46300735781502145], ['bits', 6, 23], ['random', 0.2671344216059104]])
        target = replay.battle.front(1)
        self.assertEqual(target.info()['status'], {'疲惫': 1})
        replay.play(26032, 23977)
        self.assertEqual((target.hp, target.pp[23977], target.status), (2331, 4, {}))
        self.assertEqual(replay.steps[1]['trace']['draws'], [])

    def test_published_rules_4_demo_decisions(self):
        # Fixed inputs and readings from 8a056b8, independent of the desktop UI.
        def team(*uids):
            return [dict(uid=uid, panel={'hp': hp}) for uid, hp in zip(uids, (1020, 1010, 975))]

        m = Match(team(4950, 4853, 4358), team(4648, 3541, 3711), seed=17,
                  experimental=True, rules_version=4)
        for pair in ((38567, 37383), (29467, 28737), ('wait', 'switch:1'), (38567, 29016),
                     (38567, 38317), (38568, 29299), (38566, 38319), (38568, 38319),
                     ('switch:1', 'wait'), (38173, 38319), (35809, 38319), (35809, 38318)):
            m.play(*pair)
        replay = Match.replay(record(m), experimental=True)
        self.assertEqual([(s['turn'], s['trace']['pending']) for s in replay.steps if s['trace']['pending']],
                         [(2, [1]), (7, [0])])
        self.assertEqual([len(s['trace']['draws']) for s in replay.steps],
                         [5, 0, 0, 4, 2, 3, 3, 1, 0, 2, 7, 6])
        self.assertEqual([s['state']['teams'][0][0]['lead'] for s in replay.steps[5:7]], ['御', '钺'])
        self.assertEqual(replay.steps[0]['state']['teams'][1][0]['hp'], 331)
        b = replay.battle
        self.assertEqual((b.turn, b.winner, b.front(0).hp, b.front(1).hp), (10, 1, 0, 975))
        self.assertEqual(b.rng.getstate(), m.battle.rng.getstate())

    def test_rules_5_charges_and_entry_penalty_resume_without_extra_draws(self):
        # Isolate the three SeerAPI clauses from any other skill effects.
        def hit(b, c):
            if c.id == 29188:
                b.grant_next_ignore_defense(c.user, 50)
            elif c.id == 25848:
                b.grant_attack_reflect(c.user, 1)
            elif c.id == 34898:
                b.reduce_next_entry_hp(c.target, 10, 30)

        draws = []
        # Keep both versions on the same skill-only path. 1718 adds an ice roll.
        with patch.object(trial_effects, 'hit', hit), patch('pvp.trial_souls.get_hook', return_value=None):
            for version in (4, 5):
                m = Match([4186], [3507, 2724], seed=1, experimental=True, rules_version=version)
                for commands in ((29188, 25848), (34898, 25848), (34898, 'switch:1')):
                    m.play(*commands)
                    saved = record(m)
                    m = Match.replay(saved, experimental=True)
                    self.assertEqual(record(m), saved)
                draws.append([s['trace']['draws'] for s in m.steps])
                attack, *extra = m.steps[1]['trace']['events']
                self.assertEqual(attack['formula']['defense'], 260 if version == 4 else 130)
                self.assertEqual([(e['kind'], e['loss']) for e in extra],
                                 [] if version == 4 else [('真实', 374)])
                replacement = m.battle.front(1)
                self.assertEqual((replacement.maxhp, replacement.hp),
                                 (405, 249) if version == 4 else (364, 208))
        self.assertEqual(draws[0], draws[1])

    def test_separate_pp_cost_and_enemy_effect(self):
        m = Match([dict(uid=4950, panel={'atk': 160})],
                  [dict(uid=4422, panel={'hp': 1100, 'def': 480})])
        b = m.battle
        b.change(b.front(0), 1)
        m.play(38567, 28091)
        trace = m.steps[0]['trace']
        self.assertIn('pp', trace.keys())
        cost = next(x for x in trace['pp'] if x['skill'] == 38567)
        self.assertEqual((cost['move'], cost['before'], cost['after']), (38567, 5, 4))
        cleared = [x for x in trace['pp'] if x['target']['side'] == 0 and x['skill'] == 28091]
        self.assertEqual(len({x['move'] for x in cleared}), 2)
        self.assertEqual([x['after'] for x in cleared], [0, 0])

    def make(self):
        m = Match([4950], [dict(uid=4510, panel={'hp': 1600}), 3432, 3586], seed=42)
        m.play(38567, 28318)
        return m

    def test_pre_lock_record_with_current_rules_keeps_original_input_sequence(self):
        m = Match([4950], [dict(uid=4510, panel={'hp': 1600}), 3432], seed=42,
                  blind_replacement=False)
        m.play(38567, 28318)
        data = record(m)
        del data['setup']['blind_replacement']
        restored = Match.replay(data)
        self.assertEqual(restored.battle.front(1).uid, 3432)
        self.assertEqual(restored.battle.snapshot(), m.battle.snapshot())

    def test_resume_mid_replacement_without_replaying_turn_effects(self):
        data = record(self.make())
        self.assertIn('trace', data['steps'][0])
        m = Match.replay(data)
        self.assertIn(38567, m.battle.actions(0))
        m.play(38567, 'switch:2')
        self.assertEqual(m.steps[1]['decision'], '补位')
        self.assertEqual(m.steps[1]['actions'][0], '已锁定行动')
        self.assertEqual(m.battle.turn, 2)
        saved = record(m)
        self.assertEqual(Match.replay(saved).battle.snapshot(), m.battle.snapshot())
        resumed = Match.replay(saved)
        self.assertEqual(resumed.battle.actions(0), ['wait'])
        resumed.play('wait', 26056)
        self.assertEqual(resumed.battle.front(0).pp[38567], 3)
        self.assertEqual(saved['steps'][1]['trace']['events'], [])
        self.assertIn('阵亡补位', [r['phase'] for r in saved['steps'][1]['trace']['timeline']])

    def test_wrong_hit_rejected_with_path_before_any_later_turn(self):
        m = self.make()
        m.play(38567, 'switch:2')
        data = record(m)
        self.assertIn('trace', data['steps'][0])
        data['steps'][0]['trace']['events'][0]['raw'] += 1
        data['steps'][1]['commands'] = []
        with self.assertRaisesRegex(ValueError, r'第 1 回合.*trace\.events\[0\]\.raw.*记录.*复算'):
            Match.replay(data)

    def test_incompatible_seerapi_snapshot_is_identified_before_replay(self):
        data = record(self.make())
        self.assertIn('soulmark', data['seerapi'])
        data['seerapi']['skill'] = 'old'
        with self.assertRaisesRegex(ValueError, 'seerapi.skill'):
            Match.replay(data)
        del data['seerapi']  # v2 records predating source tagging
        Match.replay(data)

    def test_reserve_pp_and_random_stream_checked(self):
        data = record(self.make())
        self.assertIn('opening_trace', data)
        data['steps'][0]['state']['teams'][0][0]['reserve']['pp']['38567'] = 1
        with self.assertRaisesRegex(ValueError, r'reserve\.pp\.38567'):
            Match.replay(data)
        data = record(self.make())
        self.assertTrue(data['steps'][0]['trace']['draws'])
        data['steps'][0]['trace']['draws'][0][-1] = -1
        with self.assertRaisesRegex(ValueError, r'draws\[0\]'):
            Match.replay(data)

    def test_audited_random_order_and_preview_leave_no_trace_in_real_match(self):
        m = Match([3586], [3586], tie_break='random', seed=8)
        b = Battle(**m.setup)
        m.play(26056, 26056)
        b.step(26056, 26056)
        self.assertEqual(m.battle.rng.getstate(), b.rng.getstate())
        self.assertEqual(m.battle.snapshot(), b.snapshot())
        saved = record(m)
        m.battle.actions(0)
        self.assertEqual(record(m), saved)
        self.assertIn('trace', saved['steps'][0])
        phases = [x['phase'] for x in m.steps[0]['trace']['timeline'] if 'hook' not in x]
        self.assertLess(phases.index('战斗阶段结束'), phases.index('回合结束'))
        self.assertLess(phases.index('回合结束后'), phases.index('被击败时'))
        self.assertLess(phases.index('被击败时'), phases.index('击败判定'))
        self.assertNotIn('队伍结算', phases)

    def test_no_forged_legacy_record_silently_accepted(self):
        data = record(self.make())
        data['format'] = 'seer-pvp-offline/1'
        with self.assertRaises(ValueError):
            Match.replay(data)
