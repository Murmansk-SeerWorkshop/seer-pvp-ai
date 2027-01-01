"""Public offline interface and reproducibility. Never contact a running game."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pvp import Battle


class ManualActions(TestCase):
    def test_listing_leaves_state_entropy_and_previous_log_untouched(self):
        b = Battle([4950, 4766], [3432, 4946], seed=4)
        before = b.snapshot(), b.rng.getstate(), b.log[:]
        original = list(b.actions(0))
        self.assertIn('switch:1', original)
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log))
        b.rng.random()
        self.assertEqual(original, list(b.actions(0)))

    def test_no_disabled_skill_or_blocked_switch(self):
        b = Battle([4950, 4766], [3432, 4946])
        u = b.front(0)
        u.pp.update(dict.fromkeys(u.pp, 0))
        u.give('禁换', 1)
        self.assertEqual(list(b.actions(0)), [38568])

    def test_default_prompts_both_sides_in_engine_order(self):
        from pvp.cli import main
        with patch('builtins.input', side_effect=['', '1']) as ask, redirect_stdout(io.StringIO()) as out:
            main(['--limit', '1'])
        self.assertEqual(ask.call_count, 2)
        self.assertIn('请手动选择双方动作', out.getvalue())
        self.assertNotIn('★', out.getvalue())


class Play(TestCase):
    def run_cli(self, *argv):
        from pvp.cli import main
        with redirect_stdout(io.StringIO()) as out:
            main(list(argv))
        return out.getvalue()

    def test_references_via_cli(self):
        self.assertIn('局部',self.run_cli('--audit'))
        self.assertIn('钺·破夜黎明',self.run_cli('--examples','帝皇之戎'))
        self.assertIn('无为觉者',self.run_cli('--examples','4661'))

    def test_catalog_roster_and_moves_provide_ids_and_custom_names(self):
        self.assertIn('4950', self.run_cli('--list'))
        moves = self.run_cli('--skills', '帝皇之戎')
        self.assertIn('38568', moves)
        self.assertIn('御·幻羽神涤', moves)
        self.assertIn('38553', self.run_cli('--skills', '3432'))

    def test_auto_replay_validates_full_trace_and_refuses_overwrite(self):
        from pvp.session import Match
        with TemporaryDirectory() as folder:
            path = Path(folder)/'模拟.json'
            report = self.run_cli('--engine','python','--auto','--left','帝皇之戎,4766','--right','3432，4946',
                                  '--seed','789','--limit','3','--save',str(path))
            self.assertIn('帝皇之戎', report)
            self.assertIn('校验通过', self.run_cli('--replay',str(path)))
            data = json.loads(path.read_text('utf8'))
            self.assertTrue(data['steps'])
            self.assertEqual(data['setup']['left'], [4950, 4766])
            game = Match.replay(data)
            self.assertTrue(game.battle.done)
            with self.assertRaises(FileExistsError):
                game.save(path)
            data['steps'][0]['events'].append('并未发生')
            with self.assertRaisesRegex(ValueError, '第 1 回合'):
                Match.replay(data)

    def test_load_custom_setup_use_hotseat_and_exit(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'指定配招.json'
            path.write_text(json.dumps(dict(left=[{'uid':4950,'moves':[38569,38566,29466,38567]}],
                                            right=[4766], seed=4, limit=2)), encoding='utf8')
            with patch('builtins.input', side_effect=['1','1','q']):
                s = self.run_cli('--setup', str(path), '--both')
            self.assertIn('卫·极光圣芒', s)
            self.assertIn('战·破元归衍', s)
            self.assertIn('第 2 回合', s)

    def test_optional_lead_replacement_and_compact_display(self):
        from pvp.session import Match, summary, describe
        m = Match(left=[4950, 4766], right=[4946], limit=2)
        self.assertIn('副位', summary(m.battle.front(0)))
        self.assertIn('御·幻羽神涤', describe(m.battle, 0, 38566))
        self.assertIn('盖亚', describe(m.battle, 0, 'switch:1'))
        self.assertIn('PP', describe(m.battle, 0, 38568))
        self.assertIn('跳过', describe(m.battle, 0, 'wait'))
