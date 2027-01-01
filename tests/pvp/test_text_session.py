"""Real text sessions exercise the local binary when it is installed."""

from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock, skipUnless

from pvp import items, session
from pvp import text_session as text
from pvp.trace import details


class NativeReport(TestCase):
    def test_extra_notification_is_not_a_second_hit(self):
        from pvp.native_report import report

        extra = dict(kind='extra', actor=0, target=1, amount=101, skill=-1)
        hit = dict(extra, kind='damage', damage_kind=3)
        red = dict(hit, damage_kind=0)
        other = dict(hit, actor=1, target=0)
        heal = dict(extra, kind='heal', target=0, amount=11)
        for tier in (1, 2, 3):
            pink = dict(hit, damage_kind=tier)
            events = [extra, pink, extra, heal, other, red, pink, red]
            tape = [dict(events=events, phase='先手方技能效果结算', hp=[500, 100])]
            raw = deepcopy(tape)
            labels, trace = report(tape, None, None)
            self.assertEqual(labels, ['对方受到额外伤害 101', '对方受到额外伤害 101',
                                      '我方恢复体力 11', '我方受到伤害 101',
                                      '对方受到伤害 101', '对方受到伤害 101'])
            self.assertEqual(labels, trace['native'][0]['lines'])
            self.assertEqual(trace['native'][0]['events'], events)
            self.assertEqual(tape, raw)

    def test_extra_pair_cannot_consume_an_unrelated_hit(self):
        from pvp.native_report import report

        extra = dict(kind='extra', actor=0, target=1, amount=33, skill=-1)
        hit = dict(extra, kind='damage', damage_kind=2)
        tape = [dict(events=[extra, dict(hit, amount=30), dict(hit, actor=1)]),
                dict(events=[hit, hit])]
        labels, _ = report(tape, None, None)
        self.assertEqual(labels, ['对方受到额外伤害 33', '对方受到伤害 30',
                                  '对方受到伤害 33', '对方受到伤害 33', '对方受到伤害 33'])


class Routing(TestCase):
    def test_old_archives_never_launch_an_external_judge(self):
        original = session.Match(limit=1)
        original.play(38566, 38551)
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / '旧档.json'
            original.save(target)
            data = json.loads(target.read_text('utf8'))
        with mock.patch.dict(os.environ, ASTRASEER_SBS_BUILD='not-a-build'):
            self.assertEqual(text.replay(data).steps, original.steps)
            with self.assertRaises(ValueError):
                text.replay(data, engine='cpp')
            with self.assertRaises(ValueError):
                text.new_match()
            self.assertIsInstance(text.new_match(engine='python'), session.Match)

    @skipUnless(os.name == 'nt', 'Windows 本机安装位置')
    def test_discovery_with_virtualized_local_appdata(self):
        import sys
        from pvp import native

        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder = home / 'AppData' / 'Local' / 'AstraSeer' / 'engines' / 'arena-r17'
            folder.mkdir(parents=True)
            with mock.patch.dict(
                os.environ, LOCALAPPDATA=str(home / 'AC'), ASTRASEER_SBS_BUILD=''
            ), mock.patch.object(sys, 'frozen', True, create=True), mock.patch.object(
                Path, 'home', return_value=home
            ):
                binary = folder / native.EXE
                binary.touch()
                self.assertIsNone(text.resolve_binary())
                (folder / 'choices.json').touch()
                self.assertEqual(text.resolve_binary(), binary.resolve())

    def test_auto_honors_explicit_older_rules_before_discovery(self):
        with mock.patch.object(text, 'resolve_binary', side_effect=AssertionError):
            old = text.new_match(dict(experimental=False, rules_version=2))
            self.assertIsInstance(old, session.Match)
            self.assertEqual(old.battle.rules_version, 2)
        cfg, _ = text.prepare(dict(experimental=False))
        self.assertNotIn('experimental', cfg)

    def test_setup_is_not_a_process_selector(self):
        for k in ('executable', 'engine', 'build', 'cwd', 'program', 'binary'):
            with self.subTest(key=k), self.assertRaises((TypeError, ValueError)):
                text.new_match({k: 'injected'})
        with mock.patch.object(text, 'resolve_binary', return_value=None):
            self.assertIsInstance(text.new_match(), session.Match)
            with self.assertRaisesRegex(ValueError, 'C\\+\\+'):
                text.new_match(engine='cpp')

    def test_stats_are_pre_soul_and_pre_gear(self):
        from pvp import catalog, equipment

        setup = dict(
            left=[dict(uid=4661, panel={'hp': 881})],
            right=[
                dict(
                    uid=4950,
                    traits={'瞬杀': 3},
                    resist={'麻痹': 55, '中毒': 18, '固定': 35},
                    resist_slots=[[], ['中毒'], ['麻痹']],
                )
            ],
            equipment=[dict(suit=447, title=494), {}],
            seed=-3,
        )
        _, request = text.prepare(setup)
        left, right = [s[0] for s in request['teams']]
        expected = catalog.stats(4661)
        expected['hp'] = 881
        self.assertEqual(left['stats'], [expected[k] for k in equipment.STATS])
        self.assertEqual(right['trait'], 1415)
        self.assertEqual(right['resist']['control'], [[0, 0], [0, 0], [0, 55]])
        self.assertEqual(right['resist']['weak'], [[0, 0], [1, 18]])
        self.assertEqual(right['resist']['damage'], [0, 35, 0])
        self.assertEqual(request['seed'], 2**32 - 3)

    def test_every_default_can_be_encoded(self):
        from pvp.catalog import data

        for uid in data(experimental=True):
            cfg, request = text.prepare(dict(experimental=True, left=[uid]))
            row = request['teams'][0][0]
            self.assertEqual((row['id'], len(row['moves'])), (uid, 4 if uid == 2724 else 5))
            self.assertEqual(cfg['left'], [uid])

    def test_no_silent_downgrades(self):
        for cfg in (
            dict(left=[4982]),
            dict(left=[True]),
            dict(host=True),
            dict(seed=True),
            dict(left=[4950, 4950]),
            dict(limit=0),
            dict(limit=1001),
            dict(left=[]),
            dict(blind_replacement=False),
            dict(legacy_replay=True),
            dict(rules_version=1),
            dict(left=[dict(uid=4950, equipment=dict(title=494))]),
            dict(left=[dict(uid=4950, resist={'不存在': 1})]),
            dict(left=[dict(uid=4950, traits=['瞬杀', '回神'])]),
            dict(left=[dict(uid=4950, resist=dict(害怕=25, 睡眠=25, 麻痹=25, 疲惫=25))]),
        ):
            with self.subTest(cfg=cfg), self.assertRaises((TypeError, ValueError)):
                text.prepare(cfg)


class Native(TestCase):
    def setUp(self):
        if text.resolve_binary() is None:
            self.skipTest('需要已构建的 C++ 离线裁判')

    def match(self, **settings):
        m = text.new_match(settings)
        self.assertEqual(m.battle.backend, 'cpp')
        self.addCleanup(m.close)
        return m

    def test_real_judge_without_python_resolution(self):
        with mock.patch('pvp.session.Battle', side_effect=AssertionError('second judge')):
            m = self.match(limit=2, seed=-9)
            b = m.battle
            self.assertIn('帝皇之戎', session.summary(b.front(0)))
            self.assertIn('御·幻羽神涤', session.describe(b, 0, 38566))
            self.assertEqual(b.front(0).lead, '钺')
            self.assertEqual(b.front(0).reserve.role, '御')
            before = b.snapshot()
            self.assertEqual(len(b.teams[0]), 3)
            for bad in (True, None, 38566.0, 'switch:-1', 'item:300701', 99999):
                with self.assertRaises(ValueError):
                    m.play(bad, 38551)
            with self.assertRaises(ValueError):
                m.play(38566, 38551, switch_first=1)
            self.assertEqual(before, b.snapshot())
            lines = m.play(38566, 38551)
            self.assertIn('御·幻羽神涤', ' '.join(lines))
            self.assertIn('净扣血', ' '.join(details(m.steps[0]['trace'])))
            self.assertNotEqual(b.snapshot(), before)
            self.assertEqual(m.steps[0]['turn'], 1)
            self.assertEqual(b.front(0).pp[38566], 19)
            m.play('wait', 'wait')
            self.assertTrue(b.done)
            self.assertEqual(session.outcome(b), '未决（练习上限）')
            with self.assertRaises(ValueError):
                m.play('wait', 'wait')

    def test_pink_hit_has_one_line_and_two_verifiable_raw_events(self):
        m = self.match(left=[4354], right=[2724], seed=309, experimental=True)
        lines = m.play(35788, 17226)
        self.assertEqual(lines.count('对方受到额外伤害 101'), 1)
        self.assertNotIn('对方受到伤害 101', lines)
        doc = deepcopy(m.record())
        self.assertEqual(doc.pop('report_version'), 2)
        step = doc['steps'][0]
        sample = next(x for x in step['trace']['native'] if '对方受到额外伤害 101' in x['lines'])
        self.assertEqual([x['kind'] for x in sample['events'][:2]], ['extra', 'damage'])
        self.assertEqual(sample['hp'][1], 304)
        # Reconstruct the old two-line report independently from the new writer.
        for labels in (step['events'], sample['lines']):
            n = labels.index('对方受到额外伤害 101')
            labels.insert(n+1, '对方受到伤害 101')
        saved = deepcopy(doc)
        original = text.replay(doc, experimental=True)
        self.addCleanup(original.close)
        self.assertEqual(original.record(), m.record())
        self.assertEqual(doc, saved)
        sample['events'][1]['amount'] += 1
        with self.assertRaises(ValueError):
            text.replay(doc, experimental=True)
        with self.assertRaises(ValueError):
            text.replay(dict(m.record(), report_version=3), experimental=True)

    def test_hidden_commit_and_inventory(self):
        m = self.match(
            left=[2724, 4982], right=[2724], experimental=True, inventory=items.practice_inventory()
        )
        b = m.battle
        self.assertEqual(len(b.teams[1]), 1)
        m.play(23976, 'wait')
        self.assertEqual(b.pending, (0,))
        self.assertEqual(b.actions(0), ['switch:1'])
        self.assertIn('item:300750', b.actions(1))
        m.play('switch:1', 'item:300750')
        self.assertEqual(m.steps[1]['actions'][1], '已锁定行动')
        self.assertEqual(b.actions(1), ['wait'])
        self.assertTrue(b.committed(1))
        self.assertEqual(items.remaining(b, 1)[300750], 1)
        self.assertIn(38695, b.actions(0))
        self.assertEqual(b.turn, 2)
        m.play(38695, 'wait')
        self.assertEqual(items.remaining(b, 1)[300750], 0)
        self.assertFalse(b.committed(1))
        self.assertEqual(b.turn, 3)

    def test_hotseat_living_side_locks_before_replacement(self):
        from pvp import cli

        for knocked in (0, 1):
            m = self.match(left=[2724, 4982, 4950], right=[2724, 4982, 4950], experimental=True)
            m.play(*([23976, 'wait'] if knocked == 0 else ['wait', 23976]))
            self.assertEqual(m.battle.pending, (knocked,))
            with mock.patch.object(
                cli, 'select', side_effect=['wait', None]
            ) as choose, redirect_stdout(io.StringIO()):
                cli.play(m, False)
            self.assertEqual([c.args[1] for c in choose.call_args_list], [1 - knocked, knocked])
            self.assertEqual(len(m.steps), 1)

    def test_rebuild_rejects_drift_before_first_action(self):
        m = self.match()
        m.initial['text']['revision'] = '0' * 64
        with self.assertRaises(ValueError):
            m._playback_copy()

    def test_unused_backpack_king_threshold(self):
        team = [dict(uid=4004, moves=[38472, 29412, 27067, 33992, 38473]), 2724]
        ids = [3378, 3406, 3407, 3467, 3516]
        for group, expected in ((ids, 1), (ids[:-1], 0), (ids[:-1] + [4982], 0)):
            m = self.match(experimental=True, left=team, right=[4950], standby=[group, []])
            self.assertEqual(len(m.battle.teams[0]), 2)
            m.play(38472, 'wait')
            self.assertEqual(m.battle.front(0).hp, expected)
            self.assertEqual(m.battle.pending, () if expected else (0,))
            self.assertEqual(m.setup['standby'], [group, []])
        for group in ([2724], [3378, 3378], [*ids, 3529, 3022], [True], ['4950'], [12]):
            with self.assertRaises(ValueError):
                text.prepare(dict(left=team, experimental=True, standby=[group, []]))

    def test_save_replay_and_corruption(self):
        m = self.match(
            left=[dict(uid=4950, panel={'hp': 890})],
            right=[4422],
            equipment=[dict(suit=447, title=494), {}],
            limit=3,
        )
        self.assertEqual(m.battle.front(0).maxhp, 990)
        m.play('wait', 'wait')
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / '新档.json'
            m.save(target)
            with self.assertRaises(FileExistsError):
                m.save(target)
            data = json.loads(target.read_text('utf8'))
        self.assertEqual(data['format'], text.CPP_FORMAT)
        self.assertEqual(len(data['revision']), 64)
        replay = text.replay(data)
        self.addCleanup(replay.close)
        self.assertEqual(replay.battle.snapshot(), m.battle.snapshot())
        with self.assertRaises(ValueError):
            text.replay(data, engine='python')
        with self.assertRaises(ValueError):
            text.replay(data, experimental=True)
        for what in ('revision', 'opening', 'step', 'hidden', 'setup'):
            bad = deepcopy(data)
            if what == 'revision':
                bad['revision'] = '0' * 64
            elif what == 'opening':
                bad['opening'] = []
            elif what == 'step':
                bad['steps'][0]['state']['hp'][0][0] = 0
            elif what == 'setup':
                bad['setup']['engine'] = 'python'
            else:
                bad['binary'] = 'untrusted'
            with self.subTest(what=what), self.assertRaises((TypeError, ValueError)):
                text.replay(bad)
        replay.play(38566, 36141)
        self.assertEqual(len(m.steps), 1)

    def test_timeline_replays_real_events_and_branches(self):
        from liveboard.simulation import Timeline

        m = self.match()
        m.play(38566, 38551)
        before = m.battle.snapshot()
        line = Timeline(m)
        self.addCleanup(line.match.close)
        self.assertTrue(any(f.title == '御·幻羽神涤' and f.actor == 0 for f in line.frames))
        self.assertTrue(any(f.front(1).hp < 501 for f in line.frames))
        self.assertEqual(line.frames[-1].front(0).hp, m.battle.front(0).hp)
        line.advance()
        self.assertEqual(before, m.battle.snapshot())
        self.assertEqual(len(line.match.steps), 2)

    def test_full_six_replay_and_visual_timeline(self):
        from random import Random
        from liveboard.simulation import Timeline

        m = self.match(
            left=[2724, 4950, 4982, 4800, 4510, 3432],
            right=[4950, 2724, 3291, 4422, 3586, 4510],
            experimental=True,
            inventory=items.practice_inventory(),
            host=1,
            seed=95,
            equipment=[dict(suit=447, title=494), dict(suit=476)],
        )
        rng = Random(2082)
        m.play(23976, 'wait')
        m.play('switch:2', 'item:300750')
        b = m.battle
        self.assertTrue(b.committed(1))
        for _ in range(108):
            if b.done:
                break
            options = [b.actions(s) for s in (0, 1)]
            m.play(*(rng.choice([a for a in menu if type(a) is int] or menu) for menu in options))
        self.assertTrue(b.done)
        self.assertLessEqual(b.turn, 50)
        restored = text.replay(json.loads(json.dumps(m.record())), experimental=True)
        self.addCleanup(restored.close)
        self.assertEqual(restored.record(), m.record())
        timeline = Timeline(restored)
        self.addCleanup(timeline.match.close)
        self.assertEqual(timeline.match.record(), m.record())
        for s in (0, 1):
            self.assertEqual(timeline.frames[-1].front(s).hp, b.front(s).hp)

    def test_cli_default_and_trial_replay(self):
        from pvp.cli import main

        with TemporaryDirectory() as tmp:
            target = Path(tmp) / '神流.json'
            with redirect_stdout(io.StringIO()) as out:
                main(
                    [
                        '--left',
                        '4982',
                        '--right',
                        '2724',
                        '--limit',
                        '1',
                        '--auto',
                        '--trace',
                        '--save',
                        str(target),
                    ]
                )
                data = json.loads(target.read_text('utf8'))
                self.assertEqual(data['format'], text.CPP_FORMAT)
                self.assertTrue(data['experimental'])
                main(['--replay', str(target), '--experimental'])
            self.assertIn('C++', out.getvalue())
            self.assertIn('校验通过', out.getvalue())
