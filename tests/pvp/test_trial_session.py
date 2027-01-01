"""Opt-in boundaries for trial team selection, CLI and reproducible saves."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pvp.cli import main
from pvp.session import FORMAT, LEGACY, TRIAL_FORMAT, Match, describe, lineup, resolve


def record(match):
    with TemporaryDirectory() as folder:
        path = Path(folder) / '回放.json'
        match.save(path)
        return json.loads(path.read_text(encoding='utf8'))


class TrialSession(unittest.TestCase):
    def test_trial_entry_matches_selected_soul_and_does_not_claim_full_coverage(self):
        from pvp.trial import soul_note
        from pvp.trial_souls import PARTIAL
        for soul, mark in PARTIAL.items():
            with self.subTest(soul=soul):
                battle = Match([dict(uid=mark.owner, soul=soul)], [4586], experimental=True).battle
                entry = next(x for x in battle.opening if f'EID {mark.eid}）' in x)
                self.assertIn(soul_note(mark.owner, soul), entry)
                self.assertIn('部分接入', entry)
                self.assertIn(mark.missing, entry)
                self.assertTrue(any('魂印 1791 部分接入' in x for x in battle.opening))
        legacy = Match([2724], [4586], experimental=True, rules_version=4).battle
        self.assertTrue(any('魂印 1791 未实现' in x for x in legacy.opening))

    def test_untagged_trial_keeps_original_damage_and_action_notes(self):
        # Fixed seed and commands checked against v2026.12.27-1620. The new
        # 769 multiplier and soul 881 must not run when replaying this record.
        for version, hp in ((2, 317), (1, 878), (2, 317)):
            with self.subTest(version=version):
                m = Match([3577], [dict(uid=2724, panel={'hp': 1200})], seed=1,
                          experimental=True, rules_version=version)
                m.play(31846, 17226)
                self.assertEqual(m.battle.front(1).hp, hp)
                saved = record(m)
                if version == 1:
                    del saved['setup']['rules_version']
                    self.assertIn('魂印 881（EID 1164）未实现', saved['opening'][2])
                    self.assertIn('【未实现 769】  【魂印 881 未实现】', saved['steps'][0]['actions'][0])
                replay = Match.replay(saved, experimental=True)
                self.assertEqual(replay.battle.front(1).hp, hp)
                self.assertEqual(record(replay)['setup']['rules_version'], version)
                saved['steps'][0]['actions'][0] += 'x'
                with self.assertRaisesRegex(ValueError, 'actions'):
                    Match.replay(saved, experimental=True)

    def test_trial_skipped_rows_and_switch_labels_follow_replay_version(self):
        for version, ids in ((1, '2094、2095、2097、2090'), (2, '2094、2090')):
            with self.subTest(version=version):
                m = Match([4586, 3577], [dict(uid=2724, panel={'hp': 1200})],
                          experimental=True, rules_version=version)
                self.assertEqual('部分接入' in describe(m.battle, 0, 'switch:1'), version == 2)
                m.play(37005, 17226)
                step = m.steps[0]
                self.assertIn('【未实现 ' + ids + '】', step['actions'][0])
                self.assertTrue(any('未实现效果 ' + ids + '，已跳过' in e for e in step['events']))
                self.assertEqual('封属' in m.battle.front(1).effects, version == 2)

    def test_normal_match_keeps_original_format_and_scope(self):
        match = Match([4950], [3432])
        self.assertFalse(match.battle.experimental)
        saved = record(match)
        self.assertEqual(saved['format'], FORMAT)
        self.assertNotIn('experimental', saved)
        self.assertNotIn('experimental', saved['setup'])
        with self.assertRaises(ValueError):
            Match.replay(saved, experimental=True)
        with self.assertRaises(ValueError):
            resolve('幻影蝶')
        self.assertEqual(lineup('幻影蝶，帝皇之戎,4586', experimental=True), [2724, 4950, 4586])
        with self.assertRaises(ValueError):
            Match([2724], [4586])

    def test_four_move_unit_and_unimplemented_effect_warnings(self):
        from pvp.trial import skill_note, soul_note
        b = Match([4468, 2724], [4950], experimental=True).battle
        u = b.front(0)
        self.assertEqual(len(b.teams[0][1].skills), 4)
        self.assertFalse(any(m.fifth for m in b.teams[0][1].skills.values()))
        sid = 36391
        self.assertIn('1767', skill_note(u.uid, sid))
        covered = Match([4861], [4950], experimental=True).battle.front(0)
        self.assertFalse(any(skill_note(covered.uid, m) for m in covered.skills))
        text = describe(b, 0, sid)
        self.assertIn(skill_note(u.uid, sid), text)
        self.assertTrue(soul_note(u.uid, u.soul))
        self.assertIn(soul_note(u.uid, u.soul), text)
        self.assertIn('幻影蝶', describe(b, 0, 'switch:1'))
        formal = Match([4766], [4950]).battle
        self.assertEqual(describe(b, 1, 38566), describe(formal, 1, 38566))

    def test_trial_requires_three_consistent_markers_and_explicit_replay_mode(self):
        from pvp import trial
        match = Match([2724], [4586], experimental=True)
        b = match.battle
        match.play(b.actions(0)[0], b.actions(1)[0])
        saved = record(match)
        self.assertIs(b.experimental, True)
        self.assertIs(saved['experimental'], True)
        self.assertIs(saved['setup']['experimental'], True)
        self.assertEqual(saved['format'], TRIAL_FORMAT)
        self.assertEqual(saved['seerapi'], trial.source_versions())
        self.assertEqual(Match.replay(saved, experimental=True).battle.snapshot(), b.snapshot())
        with self.assertRaises(ValueError):
            Match.replay(saved)
        for group in (None, 'setup'):
            for marker in (False, 1, 'true', None):
                with self.subTest(group=group, marker=marker):
                    changed = deepcopy(saved)
                    target = changed[group] if group else changed
                    if marker is None:
                        del target['experimental']
                    else:
                        target['experimental'] = marker
                    with self.assertRaises(ValueError):
                        Match.replay(changed, experimental=True)
        for fmt in (FORMAT, LEGACY):
            changed = dict(saved, format=fmt)
            with self.assertRaises(ValueError):
                Match.replay(changed)
            del changed['experimental']
            with self.assertRaises(ValueError):
                Match.replay(changed)

    def test_trial_replay_checks_data_version_trace_and_commands(self):
        match = Match([2724], [4586], experimental=True)
        b = match.battle
        match.play(b.actions(0)[0], b.actions(1)[0])
        saved = record(match)
        for key in ('seerapi', 'opening_trace'):
            changed = saved.copy()
            del changed[key]
            with self.assertRaisesRegex(ValueError, key):
                Match.replay(changed, experimental=True)
        saved['steps'][0]['commands'][0] = -1
        with self.assertRaisesRegex(ValueError, 'commands'):
            Match.replay(saved, experimental=True)

    def test_nested_and_non_boolean_flags_cannot_override_mode(self):
        for marker in (1, 0, None, 'false'):
            with self.assertRaises(ValueError):
                Match(experimental=marker)
        with self.assertRaises(ValueError):
            Match(experimental=True, legacy_replay=True)
        for trial in (False, True):
            saved = record(Match([4950], [3432], experimental=trial))
            for row in (dict(uid=4950, experimental=True),
                        dict(uid=4950, resist={'experimental': False})):
                with self.assertRaisesRegex(ValueError, 'experimental'):
                    Match([row], [3432], experimental=trial)
                saved['setup']['left'] = [row]
                with self.assertRaisesRegex(ValueError, 'experimental'):
                    Match.replay(saved, experimental=trial)

    def test_pre_versioned_legacy_record_uses_original_mode(self):
        saved = record(Match([4950], [3432], tie_break='host', turn_end_order='initiative',
                             legacy_replay=True))
        saved['format'] = LEGACY
        del saved['seerapi'], saved['opening_trace']
        for key in ('legacy_replay', 'tie_break', 'turn_end_order'):
            del saved['setup'][key]
        replayed = Match.replay(saved)
        self.assertTrue(replayed.battle.legacy_replay)
        self.assertFalse(replayed.battle.experimental)


class TrialCli(unittest.TestCase):
    def run_cli(self, *args):
        with redirect_stdout(io.StringIO()) as out:
            main(list(args))
        return out.getvalue()

    def rejected(self, *args):
        with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as result:
            self.run_cli(*args)
        self.assertEqual(result.exception.code, 2)
        self.assertIn('experimental', err.getvalue())

    def test_full_pool_by_default_with_standard_filter(self):
        formal = self.run_cli('--standard', '--list')
        trial = self.run_cli('--list')
        self.assertEqual(trial, self.run_cli('--experimental', '--list'))
        self.assertEqual(sum(s[:1].isdigit() for s in formal.splitlines()), 24)
        self.assertEqual(sum(s[:1].isdigit() for s in trial.splitlines()), 242)
        self.assertNotIn('幻影蝶', formal)
        self.assertIn('幻影蝶', trial)
        skills = self.run_cli('--experimental', '--skills', '2724')
        self.assertIn('试验版', skills)
        self.assertEqual(sum(s.startswith('★') for s in skills.splitlines()), 4)
        self.assertIn('未配置第五技能', skills)
        self.assertNotIn(' 38236 ', self.run_cli('--experimental', '--skills', '4861'))

    def test_expansion_by_name_or_number_and_strict_replay_boundary(self):
        self.assertIn('违·万劫不复', self.run_cli('--skills', '3665'))
        for retired in ('波克尔', '12'):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.run_cli('--skills', retired)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.run_cli('--standard', '--skills', '3665')
        with TemporaryDirectory() as folder:
            path = Path(folder) / '扩展.json'
            run = self.run_cli('--engine','python','--auto', '--left', '厉魇魔王·咤克斯', '--right', '2724',
                               '--limit', '1', '--save', str(path))
            self.assertIn('242 只试验版', run)
            self.assertIn('魂印 951 部分接入', run)
            self.assertIn('校验通过', self.run_cli('--experimental', '--replay', str(path)))
            saved = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(saved['setup']['left'], [3665])
            self.assertEqual(saved['setup']['right'], [2724])
            self.assertEqual(saved['format'], TRIAL_FORMAT)
            self.rejected('--replay', str(path))

    def test_choose_accepts_full_pool_and_retries_bad_teams(self):
        from unittest.mock import patch
        with patch('builtins.input', side_effect=['?', '2724,2724', '2724、3665', '月冕', 'q']):
            run = self.run_cli('--choose')
        self.assertIn('可选 242 只', run)
        self.assertIn('不同的精灵', run)
        self.assertIn('幻影蝶 / 厉魇魔王·咤克斯', run)
        self.assertIn('对方 月冕', run)
        with patch('builtins.input', side_effect=['12', '', 'q']):
            run = self.run_cli('--choose', '--standard')
        self.assertIn('可选 24 只', run)
        self.assertIn('尚未收录 12', run)

    def test_auto_save_and_replay_need_explicit_trial_mode(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / '试验.json'
            report = self.run_cli('--experimental', '--auto', '--left', '幻影蝶,4950', '--right', '4586',
                                  '--seed', '36', '--limit', '2', '--save', str(path))
            self.assertIn('试验版', report)
            saved = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(saved['setup']['left'], [2724, 4950])
            self.assertTrue(saved['steps'])
            self.rejected('--replay', str(path))
            self.assertIn('校验通过', self.run_cli('--experimental', '--replay', str(path)))

    def test_setup_file_cannot_enable_trial_by_itself(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / '配置.json'
            config = dict(left=[2724], right=[4586], limit=1, experimental=True)
            path.write_text(json.dumps(config), encoding='utf8')
            self.rejected('--auto', '--setup', str(path))
            self.assertIn('幻影蝶', self.run_cli('--experimental', '--auto', '--setup', str(path)))
            config['left'] = [dict(uid=4950, experimental=True)]
            del config['experimental']
            path.write_text(json.dumps(config), encoding='utf8')
            self.rejected('--auto', '--setup', str(path))

    def test_real_evidence_modes_cannot_be_mixed_with_trial(self):
        self.rejected('--experimental', '--audit')
        self.rejected('--experimental', '--examples', '帝皇之戎')
