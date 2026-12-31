"""Offline BP widget checks. The source-only simulator can run without Qt."""
from importlib.util import find_spec
import unittest
from unittest.mock import patch


@unittest.skipUnless(find_spec('PySide6'), 'PySide6 is optional')
class DraftPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(['bp-tests', '-platform', 'offscreen'])

    def setUp(self):
        from liveboard.draft_panel import DraftPanel
        self.panel = DraftPanel()
        self.addCleanup(self.panel.close)

    def test_manual_input_ranks_and_reasons_match_the_offline_report(self):
        from pvp.draft import DraftState, recommend
        panel = self.panel
        panel.team_size.setValue(3)
        for key, text in dict(ours='帝皇之戎', theirs='4422', banned='4766',
                              available='3788，3432 4946', revealed='3673 3711').items():
            panel.fields[key].setText(text)
        panel.analyze.click()
        expected = DraftState(ours=(4950,), theirs=(4422,), banned=(4766,),
                              available=(3788, 3432, 4946), revealed=(3673, 3711), team_size=3)
        self.assertEqual(panel.state(), expected)
        report = recommend(expected)
        for index, rows in enumerate((report.bans, report.leads, report.picks, report.completion)):
            panel.tabs.setCurrentIndex(index)
            self.assertEqual(panel.table.rowCount(), len(rows))
            for row, item in enumerate(rows):
                panel.table.setCurrentCell(row, 0)
                self.assertIn(item.name, panel.table.item(row, 0).text())
                self.assertIn(str(item.uid), panel.table.item(row, 0).text())
                self.assertIn(item.reasons[0], panel.table.item(row, 2).text())
                for reason in item.reasons:
                    self.assertIn(reason, panel.details.toPlainText())
        for warning in report.warnings:
            self.assertIn(warning, panel.notes.toPlainText())

    def test_edit_or_error_clears_obsolete_recommendations(self):
        panel = self.panel
        self.assertGreater(panel.table.rowCount(), 0)
        for bad in ('4950 帝皇之戎', '3437', '无此精灵'):
            panel.fields['ours'].setText(bad)
            self.assertEqual(panel.table.rowCount(), 0)
            panel.analyze.click()
            self.assertIsNone(panel.result)
            self.assertFalse(panel.details.toPlainText())
            self.assertTrue(panel.status.text())
        panel.fields['ours'].setText('4950')
        panel.fields['ours'].returnPressed.emit()
        self.assertTrue(panel.result.complete)
        panel.fields['available'].setText('3788')
        panel.analyze.click()
        self.assertFalse(panel.result.complete)
        self.assertIn('不足', panel.status.text())

    def test_pool_switch_parks_disjoint_list_inputs_and_name_completions(self):
        panel = self.panel
        field = panel.fields['ours']
        self.assertEqual(field.completer().model().rowCount(), 24)
        field.setText('4950')
        panel.pool.setCurrentIndex(1)
        self.assertEqual(field.text(), '')
        self.assertEqual(field.completer().model().rowCount(), 242)
        field.setText('3437')
        panel.analyze.click()
        self.assertIn(3437, panel.result.team)
        self.assertIn('试验', panel.notes.toPlainText())
        panel.pool.setCurrentIndex(0)
        self.assertEqual(field.text(), '4950')
        self.assertEqual(field.completer().model().rowCount(), 24)
        self.assertNotIn(3437, panel.result.team)
        panel.pool.setCurrentIndex(1)
        self.assertEqual(field.text(), '3437')

    def test_season_and_mirror_are_opt_in_and_invalidate_the_previous_report(self):
        from pvp.draft import SEASON
        panel = self.panel
        self.assertIsNone(panel.state().season)
        self.assertFalse(panel.state().allow_mirror)
        panel.season.setCurrentIndex(1)
        self.assertIsNone(panel.result)
        panel.mirror.setChecked(True)
        panel.fields['ours'].setText('4950')
        panel.fields['theirs'].setText('4950')
        self.assertEqual(panel.state().season, SEASON)
        self.assertTrue(panel.state().allow_mirror)
        panel.analyze.click()
        self.assertIn('赛季', panel.notes.toPlainText())

    def test_completion_can_open_before_the_first_keystroke(self):
        completer = self.panel.fields['ours'].completer()
        self.assertTrue(completer.currentCompletion())

    def test_completion_when_editing_a_middle_entry_preserves_both_neighbors(self):
        field = self.panel.fields['available']
        field.setText('4950，343 3788')
        field.setCursorPosition(len('4950，343'))
        completer = field.completer()
        completer.setCompletionPrefix(field.text())
        self.assertEqual(completer.currentCompletion(), '4950，柯尔霍德 3788')

    def test_unreadable_trial_catalog_never_leaves_standard_advice_visible(self):
        panel = self.panel
        with patch('liveboard.draft_panel.data', side_effect=OSError('试验数据缺失')):
            panel.pool.setCurrentIndex(1)
        self.assertIsNone(panel.result)
        self.assertEqual(panel.table.rowCount(), 0)
        self.assertEqual(panel.names.rowCount(), 0)
        self.assertIn('试验数据缺失', panel.notes.toPlainText())
        panel.analyze.click()
        self.assertTrue(panel.result.experimental)
        self.assertEqual(panel.names.rowCount(), 242)
