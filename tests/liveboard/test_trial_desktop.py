"""Native offline simulator checks. No screen capture or visible windows."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class PlaybackTrace(unittest.TestCase):
    def test_recorded_double_switch_survives_visualization(self):
        from liveboard.simulation import Timeline
        from pvp.session import Match
        m = Match([2987, 3740], [4866, 3512], experimental=True)
        m.play('switch:1', 'switch:1', switch_first=0)
        self.assertEqual(Timeline(m).match.steps, m.steps)

    def test_recorded_phases_are_isolated_and_preserve_the_exact_battle(self):
        from liveboard.simulation import Timeline, demo
        game = demo()
        state = game.battle.snapshot()
        entropy = game.battle.rng.getstate()
        view = Timeline(game)
        self.assertIsNot(view.match, game)
        self.assertEqual(game.battle.snapshot(), state)
        self.assertEqual(game.battle.rng.getstate(), entropy)
        self.assertEqual(view.match.battle.rng.getstate(), entropy)
        self.assertEqual(view.match.steps, game.steps)
        self.assertEqual(view.frames[0].phase, '开局')
        first = next(f for f in view.frames if f.phase == '先手行动')
        self.assertEqual((first.actor, first.title), (0, '钺·破夜黎明'))
        self.assertEqual(first.front(1).hp, 331)
        self.assertIn('讨 ×1', first.front(1).tags)
        self.assertEqual(view.frames[0].front(1).hp, 1020)
        self.assertEqual(view.frames[-1].title, '对方获胜')
        self.assertTrue(any('1848' in line for f in view.frames for line in f.lines))
        self.assertTrue(any('未实现' in line for f in view.frames for line in f.lines))
        self.assertTrue(any(f.phase == '阵亡补位' and f.turn == 2 for f in view.frames))
        self.assertTrue(any(f.front(0).role == '御' for f in view.frames))
        self.assertTrue(any(f.front(0).name == '杰特洛' for f in view.frames))
        self.assertEqual(len(view.frames[-1].teams[0]), 3)

    def test_playback_rechecks_source_and_never_changes_an_old_ruleset(self):
        from liveboard.simulation import Timeline
        from pvp.session import Match
        game = Match([3577], [4605], experimental=True, rules_version=3)
        game.play(31847, game.battle.actions(1)[0])
        self.assertEqual(Timeline(game).match.battle.rules_version, 3)
        game.steps[0]['state']['teams'][0][0]['hp'] += 1
        with self.assertRaisesRegex(ValueError, 'hp'):
            Timeline(game)

    def test_auto_from_current_position_and_switch_do_not_advance_the_source(self):
        from liveboard.simulation import Timeline
        from pvp.session import Match
        game = Match([4950, 3788], [4766, 3711], seed=9, limit=3)
        game.play('switch:1', 'switch:1')
        view = Timeline(game)
        swap = next(f for f in view.frames if f.phase == '切换')
        self.assertEqual(swap.active, (1, 1))
        self.assertEqual((swap.front(0).uid, swap.front(1).uid), (3788, 3711))
        self.assertIsNone(swap.change(0, view.frames[0]))
        n = len(view.frames)
        while not view.match.battle.done:
            view.advance()
        self.assertGreater(len(view.frames), n)
        self.assertEqual(len(game.steps), 1)
        self.assertFalse(game.battle.done)
        self.assertEqual(view.frames[-1].title, '未决（练习上限）')


@unittest.skipUnless(importlib.util.find_spec('PySide6') and importlib.util.find_spec('PIL'),
                     'Desktop dependencies')
class TrialDesktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from liveboard import text_arena as ui
        cls.ui = ui
        cls.app = QApplication.instance() or QApplication(['trial-tests', '-platform', 'offscreen'])
        cls.app.setStyleSheet(ui.STYLE)

    def dialog(self, widget, *args, **kwargs):
        dialog = widget(*args, **kwargs)
        self.addCleanup(dialog.close)
        return dialog

    def test_double_switch_picker_is_per_step_and_survives_undo(self):
        game = self.dialog(self.ui.Arena)
        game.rebuild(left=[2987, 3740], right=[4866, 3512], experimental=True)
        self.assertTrue(game.switch_order.isHidden())
        for q in game.move:
            q.setCurrentIndex(q.findData('switch:1'))
        self.assertFalse(game.switch_order.isHidden())
        game.switch_order.setCurrentIndex(game.switch_order.findData(0))
        game.step()
        self.assertTrue(game.switch_order.isHidden())
        self.assertEqual(game.match.steps[-1]['switch_first'], 0)
        first = game.match.steps[0]
        game.step()
        game.back()
        self.assertEqual(game.match.steps, [first])
        game.rebuild(left=[2987, 3740], right=[4866, 3512], experimental=True, rules_version=5)
        for q in game.move:
            q.setCurrentIndex(q.findData('switch:1'))
        self.assertTrue(game.switch_order.isHidden())
        game.step()
        self.assertNotIn('switch_first', game.match.steps[-1])

    def test_inventory_dialog_preserves_sides_and_undo_restores_item(self):
        ui = self.ui
        game = self.dialog(ui.Arena)
        cfg = self.dialog(ui.Formation, game.match.setup, game)
        dlg = self.dialog(ui.Supplies, cfg.inventory, cfg)
        dlg.set_all(0)
        dlg.counts[0][300749].setValue(1)
        dlg.counts[1][300750].setValue(2)
        cfg.inventory = dlg.settings()
        cfg.update_supplies()
        self.assertIn('1 / 2', cfg.supply_button.text())
        game.rebuild(**cfg.settings())
        for q, cmd in zip(game.move, ('item:300749', 'item:300750')):
            q.setCurrentIndex(q.findData(cmd))
            self.assertEqual(q.currentData(), cmd)
        game.step()
        self.assertEqual(game.match.steps[0]['commands'], ['item:300749', 'item:300750'])
        self.assertEqual(game.move[0].findData('item:300749'), -1)
        game.back()
        self.assertGreaterEqual(game.move[0].findData('item:300749'), 0)
        dlg.set_all(0)
        cfg.inventory = dlg.settings()
        self.assertNotIn('inventory', cfg.settings())

    def test_pool_switch_filters_by_name_and_id_and_restores_trial_slots(self):
        ui = self.ui
        setup = ui.Match(left=[dict(uid=4950, panel={'hp': 876})], right=[3788]).setup
        cfg = self.dialog(ui.Formation, setup, None)
        self.assertFalse(cfg.mode.currentData())
        self.assertNotIn('experimental', cfg.settings())
        self.assertTrue(all(q.count() == 25 for team in cfg.rows for q in team))
        cfg.mode.setCurrentIndex(cfg.mode.findData(True))
        self.assertTrue(all(q.count() == 243 for team in cfg.rows for q in team))
        self.assertGreater(cfg.rows[0][1].findData(4646), 0)
        q = cfg.rows[0][1]
        for search, count in (('艾欧丽娅', 3), ('3437', 2)):
            cfg.search.setText(search)
            self.assertEqual(q.count(), count)
            self.assertEqual(q.itemData(1), 3437)
        q.setCurrentIndex(1)
        cfg.items[0, 1, 3437] = dict(uid=3437, panel={'hp': 1111})
        cfg.search.setText('不存在的精灵')
        self.assertEqual(q.currentData(), 3437)
        cfg.mode.setCurrentIndex(0)
        self.assertEqual(cfg.settings()['left'], setup['left'])
        self.assertIsNone(q.currentData())
        cfg.mode.setCurrentIndex(1)
        self.assertEqual(q.currentData(), 3437)
        self.assertEqual(cfg.settings()['left'][1]['panel']['hp'], 1111)
        self.assertTrue(cfg.settings()['experimental'])
        cfg.mode.setCurrentIndex(0)
        q.setCurrentIndex(q.findData(4946))
        cfg.mode.setCurrentIndex(1)
        self.assertEqual(q.currentData(), 4946)

    def test_six_per_side_and_invalid_teams(self):
        ui = self.ui
        cfg = self.dialog(ui.Formation, ui.Match().setup, None)
        cfg.mode.setCurrentIndex(1)
        extra = sorted(ui.data(experimental=True).keys() - ui.data().keys())[:12]
        for side, slots in enumerate(cfg.rows):
            for i, q in enumerate(slots):
                q.setCurrentIndex(q.findData(extra[side*6+i]))
        b = ui.Match(**cfg.settings()).battle
        self.assertEqual([len(team) for team in b.teams], [6, 6])
        first, second = cfg.rows[0][:2]
        second.setCurrentIndex(first.currentIndex())
        with patch.object(ui.QMessageBox, 'warning') as warning:
            cfg.accept()
            warning.assert_called_once()
            for q in cfg.rows[0]:
                q.setCurrentIndex(0)
            cfg.accept()
            self.assertEqual(warning.call_count, 2)
        self.assertFalse(cfg.result())

    def test_trial_loadout_displays_notes_for_each_selected_skill_and_soul(self):
        from pvp.trial import skill_detail, skill_note, soul_note
        ui = self.ui
        cfg = self.dialog(ui.Loadout, dict(uid=3437, panel={'hp': 1027}), None, experimental=True)
        self.assertEqual(len(cfg.slots), 5)
        self.assertEqual(cfg.soul_note.text(), soul_note(3437, cfg.soul.currentData()))
        self.assertTrue(cfg.soul_note.text())
        # The default 3437 loadout now has handlers for every ordinary clause.
        # The immutable conflict fixture below exercises a genuinely missing row.
        self.assertFalse(any(note.text() for note in cfg.move_notes))
        for select, note in zip(cfg.slots, cfg.move_notes):
            self.assertEqual(note.text(), skill_note(3437, select.currentData()))
            for i in range(select.count()):
                detail = skill_detail(3437, select.itemData(i))
                if detail:
                    self.assertIn(detail, select.itemData(i, ui.Qt.ItemDataRole.ToolTipRole))
            if note.text():
                self.assertIn(skill_detail(3437, select.currentData()), select.toolTip())
        initial = cfg.soul.currentIndex()
        self.assertGreater(cfg.soul.count(), 1)
        first = cfg.slots[0]
        first.setCurrentIndex(next(i for i in range(first.count())
                                   if first.itemData(i) not in cfg.settings()['moves']))
        edited = cfg.settings()
        self.assertEqual(cfg.move_notes[0].text(), skill_note(3437, cfg.slots[0].currentData()))
        cfg.soul.setCurrentIndex(1-initial)
        self.assertEqual(cfg.soul_note.text(), soul_note(3437, cfg.soul.currentData()))
        self.assertEqual(cfg.settings()['panel']['hp'], 1027)
        ui.Unit(side=0, slot=0, experimental=True, **cfg.settings())
        cfg.soul.setCurrentIndex(initial)
        self.assertEqual(cfg.settings(), edited)

    def test_four_slot_species_and_conflicting_skill_are_handled_without_guessing(self):
        ui = self.ui
        butterfly = self.dialog(ui.Loadout, 2724, None, experimental=True)
        self.assertEqual(len(butterfly.slots), 4)
        item = butterfly.settings()
        self.assertEqual(len(item['moves']), 4)
        game = self.dialog(ui.Arena)
        game.rebuild(left=[item], right=[4861], experimental=True)
        commands = [game.move[0].itemData(i) for i in range(game.move[0].count())]
        self.assertEqual([c for c in commands if type(c) is int], item['moves'])
        self.assertEqual([c for c in commands if type(c) is not int],
                         ['wait'] if getattr(game.match.battle, 'backend', None) == 'cpp' else [])
        self.assertNotIn(38236, game.match.battle.front(1).skills)
        palette = self.dialog(ui.Loadout, 4861, None, experimental=True)
        self.assertTrue(all(select.findData(38236) < 0 for select in palette.slots))
        game.advance.click()
        self.assertEqual(len(game.match.steps), 1)

    def test_unresolved_883_appears_only_when_equipped(self):
        from pvp.trial import skill_detail, skill_note
        cfg = self.dialog(self.ui.Loadout, 4712, None, experimental=True)
        slot = next(i for i, q in enumerate(cfg.slots) if q.findData(37742) >= 0)
        select, note = cfg.slots[slot], cfg.move_notes[slot]
        original = select.currentIndex()
        select.setCurrentIndex(select.findData(37742))
        self.assertIn('883', note.text())
        self.assertIn(skill_detail(4712, 37742), select.toolTip())
        select.setCurrentIndex(original)
        self.assertEqual(note.text(), skill_note(4712, select.currentData()))

    def test_default_arena_finds_both_forms_and_excludes_retired_members(self):
        ui = self.ui
        game = self.dialog(ui.Arena)
        cfg = self.dialog(ui.Formation, game.match.setup, game)
        self.assertTrue(cfg.mode.currentData())
        self.assertEqual(len(cfg.pool), 242)
        self.assertIn('242', cfg.count.text())
        cfg.search.setText('神流')
        self.assertGreaterEqual(cfg.rows[0][0].findData(4982), 0)
        cfg.search.setText('咤克斯')
        q = cfg.rows[0][0]
        self.assertTrue(all(q.findData(uid) >= 0 for uid in (3665, 4762)))
        q.setCurrentIndex(q.findData(3665))
        cfg.search.setText('波克尔')
        q = cfg.rows[1][0]
        self.assertEqual(q.findData(12), -1)
        cfg.search.setText('幻影蝶')
        q.setCurrentIndex(q.findData(2724))
        editor = self.dialog(ui.Loadout, 2724, None, experimental=True)
        self.assertEqual(len(editor.slots), 4)
        game.rebuild(**cfg.settings())
        self.assertEqual(game.match.battle.front(0).uid, 3665)
        self.assertEqual(game.match.battle.front(1).uid, 2724)
        game.step()
        self.assertEqual(len(game.match.steps), 1)

    def test_historical_replay_can_be_watched_but_not_restarted(self):
        from liveboard.simulation_view import Playback
        from tests.pvp import NEUTRAL
        from tests.pvp.test_trial_session import record

        ui = self.ui
        game = self.dialog(ui.Arena)
        prior = ui.Match([NEUTRAL, 3740], [4866, 3512], experimental=True)
        prior.play('switch:1', 'switch:1', switch_first=0)
        game.match = ui.Match.replay(record(prior), experimental=True)
        game.update_match()
        self.assertTrue(game.match.battle.archived)
        for button in (game.advance, game.undo, game.restart_btn):
            self.assertFalse(button.isEnabled())
        view = self.dialog(Playback, game.match, game)
        view.timeline.advance()
        self.assertEqual(len(view.timeline.match.steps), len(prior.steps))
        self.assertEqual(view.source.findData('auto'), -1)
        self.assertEqual(len(view.timeline.match.steps), 1)
        cfg = self.dialog(ui.Formation, game.match.setup, game)
        self.assertIsNone(cfg.rows[0][0].currentData())
        self.assertEqual(cfg.rows[0][0].findData(12), -1)
        self.assertEqual(cfg.rows[0][1].currentData(), 3740)
        game.rebuild(**cfg.settings())
        self.assertFalse(game.match.battle.archived)
        self.assertTrue(game.advance.isEnabled())

    def test_all_trial_loadout_editors_round_trip_each_available_soul(self):
        ui = self.ui
        rows = ui.data(experimental=True)
        self.assertEqual(len(rows), 242)
        for uid in rows:
            editor = ui.Loadout(uid, None, experimental=True)
            try:
                for index in range(editor.soul.count()):
                    with self.subTest(uid=uid, index=index):
                        editor.soul.setCurrentIndex(index)
                        settings = editor.settings()
                        self.assertTrue(all(settings['moves']))
                        unit = ui.Unit(side=0, slot=0, experimental=True, **settings)
                        self.assertEqual(list(unit.skills), settings['moves'])
                        self.assertEqual(unit.soul, editor.soul.itemData(index))
            finally:
                editor.close()

    def test_replay_preserves_trial_warning_and_undo_then_switches_back(self):
        from pvp.session import TRIAL_FORMAT
        from pvp.trial import skill_detail, skill_note, soul_note
        ui = self.ui
        game = self.dialog(ui.Arena)
        self.assertFalse(game.trial_banner.isHidden())
        self.assertIn('242', game.windowTitle())
        # TRIAL_FORMAT and the partial coverage notes belong to the Python verifier.
        game.rebuild(left=[3437], right=[4364], experimental=True, seed=2, engine='python')
        self.assertFalse(game.trial_banner.isHidden())
        self.assertIn('试验', game.windowTitle())
        u = game.match.battle.front(0)
        self.assertIn(soul_note(u.uid, u.soul), game.soul_notes[0].text())
        for i in range(game.move[0].count()):
            game.move[0].setCurrentIndex(i)
            note = skill_note(u.uid, game.move[0].currentData())
            self.assertEqual(note, game.move_notes[0].text())
            if note:
                self.assertIn(skill_detail(u.uid, game.move[0].currentData()), game.move[0].toolTip())
        game.advance.click()
        state = game.match.battle.snapshot()
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root) / 'trial.json')
            with patch.object(ui.QFileDialog, 'getSaveFileName', return_value=(path, '')):
                game.save()
            record = json.loads(Path(path).read_text(encoding='utf8'))
            self.assertEqual(record['format'], TRIAL_FORMAT)
            game.rebuild()
            with patch.object(ui.QFileDialog, 'getOpenFileName', return_value=(path, '')), \
                    patch.object(ui.QMessageBox, 'warning') as warning:
                game.load()
                warning.assert_not_called()
        self.assertEqual(game.match.battle.snapshot(), state)
        game.undo.click()
        self.assertEqual(game.match.steps, [])
        self.assertTrue(game.match.battle.experimental)
        game.restart()
        self.assertFalse(game.trial_banner.isHidden())
        game.rebuild()
        self.assertTrue(game.trial_banner.isHidden())
        self.assertNotIn('试验', game.windowTitle())

    def test_old_trial_replay_undo_and_restart_keep_original_skill_and_soul_notes(self):
        ui = self.ui
        game = self.dialog(ui.Arena)
        game.rebuild(left=[3577, 3425], right=[4586], experimental=True, rules_version=1)
        game.move[0].setCurrentIndex(game.move[0].findData(31846))
        game.advance.click()
        game.undo.click()
        for restart in (False, True):
            if restart:
                game.restart()
            self.assertEqual(game.match.setup['rules_version'], 1)
            self.assertIn('旧版规则', game.windowTitle())
            self.assertEqual(game.soul_notes[0].text(), '魂印 881 未实现')
            game.move[0].setCurrentIndex(game.move[0].findData(31846))
            self.assertEqual(game.move_notes[0].text(), '未实现 769')
            self.assertIn('769', game.move[0].toolTip())
            game.move[0].setCurrentIndex(game.move[0].findData('switch:1'))
            self.assertNotIn('部分接入', game.move_notes[0].text())
        formation = self.dialog(ui.Formation, game.match.setup, game)
        game.rebuild(**formation.settings(), engine='python')
        self.assertNotIn('旧版规则', game.windowTitle())
        self.assertIn('部分接入', game.soul_notes[0].text())
        game.move[0].setCurrentIndex(game.move[0].findData(31846))
        self.assertEqual(game.move_notes[0].text(), '')

    def test_rule_two_replay_is_labeled_in_both_pools(self):
        game = self.dialog(self.ui.Arena)
        for experimental in (False, True):
            game.rebuild(experimental=experimental, rules_version=2)
            self.assertIn('旧版规则 2', game.windowTitle())
            game.restart()
            self.assertIn('旧版规则 2', game.windowTitle())
            game.rebuild(experimental=experimental)
            self.assertNotIn('旧版规则', game.windowTitle())

    def test_visual_playback_paints_vanished_front_and_bench(self):
        from PySide6.QtGui import QImage, QPainter
        from liveboard.simulation import Timeline
        from liveboard.simulation_view import BattleStage

        stage = self.dialog(BattleStage)
        image = QImage(460, 210, QImage.Format.Format_ARGB32)
        for version in (1, 4):
            m = self.ui.Match([4950], [dict(uid=4643, panel={'hp': 100}), 3711],
                              rules_version=version, seed=17)
            m.play(38567, 37349)
            frames = Timeline(m).frames
            i = next(i for i, f in enumerate(frames) if f.front(1).maxhp == 0)
            self.assertEqual(frames[i-1].front(1).maxhp, 100)
            self.assertEqual(frames[-1].active[1], 1)
            for j in (i-1, i, len(frames)-1):
                stage.display(frames[j], frames[j-1], True)
                painter = QPainter(image)
                try:
                    stage._team(painter, 1, image.width(), image.height())
                finally:
                    painter.end()
                if j < i:
                    self.assertNotIn('消逝', stage.toolTip())
                else:
                    self.assertEqual(frames[j].teams[1][0].maxhp, 0)
                    self.assertIn('消逝', stage.toolTip())
                    self.assertEqual('消逝' in stage.accessibleName(), j == i)

    def test_visual_playback_controls_timer_and_trial_sample(self):
        from liveboard.simulation_view import Playback
        game = self.dialog(self.ui.Arena)
        game.visual.click()
        view = game.findChild(Playback)
        self.assertIsNotNone(view)
        self.addCleanup(view.close)
        self.assertEqual(view.source.currentData(), 'auto')
        view.source.setCurrentIndex(view.source.findData('demo'))
        self.assertEqual(view.source.currentData(), 'demo')
        self.assertIn('规则 4', view.notice.text())
        self.assertIn('试验', view.notice.text())
        self.assertFalse(view.prev_btn.isEnabled())
        view.next_btn.click()
        self.assertEqual(view.slider.value(), 1)
        self.assertIn('钺·破夜黎明', view.detail.toPlainText())
        self.assertEqual(view.stage.frame.front(1).hp, 331)
        view.speed.setCurrentIndex(2)
        view.play_btn.click()
        self.assertTrue(view.timer.isActive())
        view.tick()
        self.assertEqual(view.slider.value(), 2)
        self.assertIn('1848', view.detail.toPlainText())
        view.slider.setValue(view.slider.maximum())
        self.assertFalse(view.timer.isActive())
        self.assertFalse(view.next_btn.isEnabled())
        view.play_btn.click()
        self.assertEqual(view.slider.value(), 0)
        self.assertTrue(view.timer.isActive())
        view.skip_to(3)
        self.assertFalse(view.timer.isActive())
        self.assertEqual(view.table.currentRow(), 3)
        view.prev_btn.click()
        self.assertEqual(view.slider.value(), 2)
        view.resize(800, 525)
        self.app.processEvents()
        self.assertLessEqual(view.width(), 800)
        self.assertLessEqual(view.height(), 525)
        self.assertGreaterEqual(view.stage.height(), 168)
        self.assertGreater(view.detail.height(), 64)
        self.assertFalse(game.match.steps)
        view.play_btn.click()
        view.close()
        self.assertFalse(view.timer.isActive())

    def test_visual_playback_can_watch_a_rule_three_save_or_continue_a_copy(self):
        from liveboard.simulation_view import Playback
        game = self.dialog(self.ui.Arena)
        game.rebuild(left=[4950, 4766], right=[3711, 3788], rules_version=3, limit=3)
        blank = self.dialog(Playback, game.match, game)
        self.assertEqual(blank.source.currentData(), 'auto')
        self.assertEqual(blank.stage.frame.front(0).uid, 4950)
        self.assertFalse(blank.save_btn.isEnabled())
        self.assertTrue(blank.next_btn.isEnabled())
        blank.close()
        game.match.play('switch:1', 'switch:1')
        game.update_match()
        before = game.match.battle.snapshot()
        view = self.dialog(Playback, game.match, game)
        self.assertEqual(view.source.currentData(), 'record')
        self.assertIn('规则 3', view.notice.text())
        view.source.setCurrentIndex(view.source.findData('auto'))
        end = view.slider.maximum()
        view.skip_to(end)
        view.next_btn.click()
        self.assertEqual(view.slider.value(), end+1)
        self.assertEqual(len(view.timeline.match.steps), 2)
        self.assertEqual(game.match.battle.snapshot(), before)
        self.assertEqual(len(game.match.steps), 1)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / '复盘.json'
            with patch.object(self.ui.QFileDialog, 'getSaveFileName', return_value=(str(path), '')):
                view.save()
            replay = self.ui.Match.replay(json.loads(path.read_text(encoding='utf8')))
            self.assertEqual(replay.battle.rules_version, 3)
            self.assertEqual(len(replay.steps), 2)

    def test_rule_four_replay_lookup_tracks_current_and_released_rules(self):
        game = self.dialog(self.ui.Arena)
        teams = dict(left=[2987], right=[4648], experimental=True)
        game.rebuild(**teams, rules_version=3)
        game.open_terms()
        lookup = game.term_view
        lookup.code.setValue(19103)
        for version in (3, 4, 3):
            game.rebuild(**teams, rules_version=version)
            self.assertEqual('旧版规则 3' in game.windowTitle(), version == 3)
            lookup.kind.setCurrentIndex(lookup.kind.findData('skill'))
            lookup.code.setValue(19103)
            row = next(t for t in lookup.content.toPlainText().splitlines() if '效果 697 ' in t)
            self.assertIn('新增精灵已接入' if version == 4 else '新增精灵未实现', row)
            lookup.kind.setCurrentIndex(lookup.kind.findData('soul'))
            lookup.code.setValue(1848)
            self.assertIn('试验池部分接入' if version == 4 else '魂印效果未实现', lookup.content.toPlainText())

    def test_open_lookup_tracks_skill_and_soul_coverage_across_replay_versions(self):
        game = self.dialog(self.ui.Arena)
        teams = dict(left=[3577], right=[4605], experimental=True)
        game.rebuild(**teams, rules_version=2)
        game.open_terms()
        lookup = game.term_view
        lookup.kind.setCurrentIndex(lookup.kind.findData('skill'))
        lookup.code.setValue(26032)

        def effect_433():
            return next(line for line in lookup.content.toPlainText().splitlines() if '效果 433 ' in line)

        self.assertIn('新增精灵未实现', effect_433())
        game.rebuild(**teams)
        self.assertIn('新增精灵已接入', effect_433())
        lookup.kind.setCurrentIndex(lookup.kind.findData('soul'))
        lookup.code.setValue(1810)
        self.assertIn('试验池部分接入', lookup.content.toPlainText())
        game.rebuild(**teams, rules_version=2)
        self.assertIn('魂印效果未实现', lookup.content.toPlainText())
        lookup.code.setValue(881)
        self.assertIn('试验池部分接入', lookup.content.toPlainText())
        self.assertNotIn('所有技能先制 +1', lookup.content.toPlainText())
        game.rebuild(**teams, rules_version=1)
        self.assertIn('魂印效果未实现', lookup.content.toPlainText())
        game.rebuild(**teams)
        self.assertIn('所有技能先制 +1', lookup.content.toPlainText())

    def test_mislabeled_replay_cannot_enable_experimental_mode(self):
        from pvp.session import FORMAT
        ui = self.ui
        game = self.dialog(ui.Arena)
        previous = game.match
        record = dict(format=FORMAT, setup=dict(left=[3437], right=[4950], experimental=True), steps=[])
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'bad.json'
            path.write_text(json.dumps(record), encoding='utf8')
            with patch.object(ui.QFileDialog, 'getOpenFileName', return_value=(str(path), '')), \
                    patch.object(ui.QMessageBox, 'warning') as warning:
                game.load()
                warning.assert_called_once()
        self.assertIs(game.match, previous)
        self.assertEqual(game.trial_banner.isHidden(), not previous.battle.experimental)

    def test_referee_choice_is_local_and_respects_the_archive(self):
        ui = self.ui
        game = self.dialog(ui.Arena)
        cfg = self.dialog(ui.Formation, game.match.setup, game)
        self.assertEqual(cfg.referee.currentData(), 'auto')
        cfg.referee.setCurrentIndex(cfg.referee.findData('python'))
        self.assertNotIn('engine', cfg.settings())
        # Exercise a real Qt modal dialog. Replacing virtual methods on a
        # PySide class can invalidate Qt's mapping of signals to slots.
        from PySide6.QtCore import QTimer

        def select_verifier():
            form = self.app.activeModalWidget()
            form.referee.setCurrentIndex(form.referee.findData('python'))
            form.accept()

        QTimer.singleShot(0, select_verifier)
        game.configure()
        self.assertIsInstance(game.match, ui.Match)
        game.restart()
        self.assertIn('Python', game.windowTitle())
        if ui.text_session.resolve_binary():
            cfg.referee.setCurrentIndex(cfg.referee.findData('cpp'))
            game.rebuild(engine=cfg.current_engine(), **cfg.settings())
            self.assertIn('C++', game.windowTitle())
            self.assertIn('Python 验证', game.trial_banner.text())
            self.assertNotIn('未实现', game.soul_notes[0].text())
            game.step()
            game.back()
            self.assertEqual(game.match.record()['format'], ui.text_session.CPP_FORMAT)

    def test_compact_layouts_preserve_controls(self):
        ui = self.ui
        game = self.dialog(ui.Arena)
        game.rebuild(left=[3437, 4364, 4950, 4766, 4946, 3586],
                     right=[4861, 3432, 3788, 4510, 4422, 4661], experimental=True)
        cfg = self.dialog(ui.Formation, game.match.setup, game)
        editor = self.dialog(ui.Loadout, 3437, cfg, experimental=True)
        for view in (game, cfg, editor):
            view.show()
            view.resize(800, 525)
            self.app.processEvents()
            self.assertLessEqual(view.width(), 800)
            self.assertLessEqual(view.height(), 525)
        self.assertTrue(game.trial_banner.isVisible())
        self.assertGreaterEqual(game.events.height(), 52)
        self.assertTrue(all(q.isVisible() and q.width() >= 135 for team in cfg.rows for q in team))
        for pair in cfg.gear:
            for choice in pair.values():
                self.assertTrue(choice.isVisible())
                self.assertGreaterEqual(choice.width(), choice.fontMetrics().horizontalAdvance('星光铸就者')+25)
        self.assertTrue(all(n.isVisible() for n in editor.move_notes if n.text()))
        game.resize(1366, 768)
        self.app.processEvents()
        self.assertEqual(game.move[0].y(), game.move[1].y())
        for button in (game.advance, game.undo, game.save_btn):
            self.assertGreater(button.width(), button.fontMetrics().horizontalAdvance(button.text()))


if __name__ == '__main__':
    unittest.main()
