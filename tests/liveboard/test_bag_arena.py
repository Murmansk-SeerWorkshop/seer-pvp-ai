"""Use a redirected user data directory. No real backpack, screenshots or live window."""
import importlib.util
import os
import tempfile
import unittest
from unittest.mock import patch

from tests.pvp.test_bag_setup import saved_game


@unittest.skipUnless(importlib.util.find_spec('PySide6') and importlib.util.find_spec('PIL'),
                     'Desktop dependencies')
class BagArena(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from liveboard import bag_store, text_arena
        cls.ui = text_arena
        cls.bag = bag_store
        cls.app = QApplication.instance() or QApplication(['backpack-test', '-platform', 'offscreen'])
        cls.app.setStyleSheet(text_arena.STYLE)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        redirect = patch.dict(os.environ, LOCALAPPDATA=folder.name)
        redirect.start()
        self.addCleanup(redirect.stop)

    def example(self):
        rows = [dict(key='a', uid=3711, effort={'spa': 252, 'hp': 254, 'spe': 4}, marks=[42632]),
                dict(key='b', uid=4982, effort={'atk': 255}, marks=[42720, 42582, 42630])]
        return dict(version=1, pets=rows, team=['b', 'a'], gear=dict(suit=447, title=236, eye=1301041))

    def dialog(self, cls, *args):
        win = cls(*args)
        self.addCleanup(win.close)
        return win

    def test_editor_entry_is_exposed_in_both_views(self):
        game = self.dialog(self.ui.Arena)
        form = self.dialog(self.ui.Formation, game.match.setup, game)
        for win in (game, form):
            self.assertEqual(win.bag_button.text(), '我的背包')
            self.assertIn('backpack.json', win.bag_button.toolTip())
            self.assertEqual(len([b for b in win.findChildren(type(win.bag_button), 'backpack')
                                  if b.window() is win]), 1)
        self.assertFalse(self.bag.default_path().exists())

    def test_order_mode_empty_slots_and_other_team_are_preserved(self):
        cfg = self.ui.Match().setup
        win = self.dialog(self.ui.Formation, cfg, None)
        win.gear[1]['title'].setCurrentIndex(win.gear[1]['title'].findData(494))
        win.search.setText('帝皇之戎')
        previous = win.settings()
        doc = self.example()
        win.apply_bag(0, self.bag.lineup(doc), doc['gear'])
        setup = win.settings()
        self.assertTrue(setup['experimental'])
        self.assertEqual(setup['right'], previous['right'])
        self.assertEqual(setup['equipment'][1], previous['equipment'][1])
        self.assertEqual(setup['equipment'][0], doc['gear'])
        self.assertEqual([q.currentData() for q in win.rows[0]], [4982, 3711, None, None, None, None])
        self.assertEqual([m['uid'] for m in setup['left']], [4982, 3711])
        self.assertNotIn('key', setup['left'][0])
        self.assertNotIn('marks', setup['left'][0])
        regenerated = self.dialog(self.ui.Formation, setup, None)
        self.assertEqual(regenerated.settings(), setup)

    def test_standby_and_pool_switches_do_not_resurrect_overwritten_drafts(self):
        cfg = self.ui.Match([4982, 2987, 3512], [4866], experimental=True).setup
        win = self.dialog(self.ui.Formation, cfg, None)
        win.mode.setCurrentIndex(0)
        doc = self.example()
        doc['team'] = ['a']
        win.standby[0].setText('3711，4982')
        win.apply_bag(0, self.bag.lineup(doc), doc['gear'])
        self.assertFalse(win.mode.currentData())
        win.mode.setCurrentIndex(1)
        self.assertEqual(win.settings()['standby'][0], [4982])
        self.assertEqual([q.currentData() for q in win.rows[0]], [3711] + [None]*5)
        self.assertEqual(win.rows[1][0].currentData(), 4866)

    def test_saving_only_and_cancel_never_replace_an_active_match(self):
        from liveboard import bag_editor
        game = self.dialog(self.ui.Arena)
        game.step()
        record = saved_game(game.match)
        with patch.object(bag_editor, 'BagEditor') as editor, patch.object(self.ui.QMessageBox, 'warning') as warn:
            popup = editor.return_value
            popup.exec.return_value = 0
            game.bag_button.click()
            self.assertFalse(self.bag.default_path().exists())
            popup.exec.return_value = 1
            popup.document.return_value = self.example()
            popup.apply_side = None
            game.bag_button.click()
            self.assertEqual(self.bag.Backpack().read(), self.example())
            warn.assert_not_called()
        self.assertEqual(saved_game(game.match), record)

    def test_apply_opens_review_without_erasing_match_or_local_builds(self):
        from liveboard import bag_editor
        game = self.dialog(self.ui.Arena)
        game.step()
        prior = saved_game(game.match)
        with patch.object(bag_editor, 'BagEditor') as editor, patch.object(self.ui, 'Formation') as form:
            editor.return_value.exec.return_value = 1
            editor.return_value.document.return_value = self.example()
            editor.return_value.apply_side = 1
            form.return_value.exec.return_value = 0
            game.bag_button.click()
            form.return_value.apply_bag.assert_called_once_with(
                1, self.bag.lineup(self.example()), self.example()['gear'])
        self.assertEqual(saved_game(game.match), prior)
        self.assertEqual(self.bag.Backpack().read(), self.example())

    def test_bad_file_and_cancelled_recovery_do_not_mutate_user_data(self):
        game = self.dialog(self.ui.Arena)
        db = self.bag.Backpack()
        db.read()
        db.save(self.example())
        db.save(self.bag.empty())
        db.path.write_bytes(b'{')
        with patch.object(self.ui.QMessageBox, 'question',
                          return_value=self.ui.QMessageBox.StandardButton.No) as ask:
            game.bag_button.click()
            ask.assert_called_once()
        self.assertEqual(db.path.read_bytes(), b'{')
        self.assertEqual(self.bag.Backpack(db.backup).read(), self.example())

    def test_actual_four_sets_filter_by_total_and_show_correct_hp_total(self):
        from liveboard.bag_editor import BagEditor, _Picker, ROLE
        from pvp.bag_catalog import marks
        doc = self.example()
        win = self.dialog(BagEditor, doc)
        win.library.setCurrentRow(1)
        self.assertIn('265', win.marks[1].text())
        self.assertNotIn('255', win.marks[1].text())
        picker = _Picker('选择刻印', marks(), win, marks=True)
        self.addCleanup(picker.close)
        for value, count in [(280, 8), (255, 6), (265, 2), (240, 6), (235, 4)]:
            with self.subTest(total=value):
                picker.search.setText(str(value))
                self.assertEqual(picker.options.count(), count)
                for i in range(count):
                    selected = picker.options.item(i).data(ROLE)
                    self.assertEqual(sum(marks()[selected]['stats'].values()), value)

    def test_real_editor_saved_then_applied_to_left_and_reloaded(self):
        from liveboard import bag_editor
        from PySide6.QtCore import QTimer
        game = self.dialog(self.ui.Arena)
        db = self.bag.Backpack()
        db.read()
        db.save(self.example())
        view = self.dialog(self.ui.Formation, game.match.setup, game)
        visits = []

        def change_and_apply():
            editor = self.app.activeModalWidget()
            if not isinstance(editor, bag_editor.BagEditor):
                if editor:
                    editor.reject()
                return
            editor.library.setCurrentRow(1)
            editor.effort['hp'].setValue(251)
            editor._submit(0)
            visits.append(editor.result())
            if not editor.result():
                editor.reject()

        QTimer.singleShot(0, change_and_apply)
        with patch.object(self.ui.QMessageBox, 'warning') as warn:
            view.bag_button.click()
            warn.assert_not_called()
        self.assertEqual(visits, [1])
        self.assertEqual(view.settings()['left'][0]['uid'], 4982)
        self.assertEqual(view.settings()['left'][0]['effort']['hp'], 251)
        self.assertEqual(self.bag.Backpack().read()['pets'][1]['effort']['hp'], 251)
        self.assertEqual(self.bag.Backpack(db.backup).read(), self.example())

    def test_all_six_enter_and_replay_with_the_selected_builds(self):
        from pvp import native, text_session
        from pvp.bag_build import preview
        doc = self.example()
        doc['team'].reverse()
        for uid in (3788, 3432, 3673, 3512):
            key = str(uid)
            doc['pets'].append(dict(key=key, uid=uid, effort={'hp': 252}, marks=[42583, 42723]))
            doc['team'].append(key)
        win = self.dialog(self.ui.Formation, self.ui.Match().setup, None)
        win.apply_bag(1, self.bag.lineup(doc), doc['gear'])
        settings = win.settings()
        request = native.prepare(settings)[1]
        from pvp.equipment import STATS, panel
        for row, outgoing in zip(doc['pets'], request['teams'][1], strict=True):
            self.assertEqual(outgoing['id'], row['uid'])
            stats = dict(zip(STATS, outgoing['stats']))
            self.assertEqual(panel(stats, 447, 236), preview(row, doc['gear']))
        for engine in (['python', 'cpp'] if native.resolve_binary() else ['python']):
            with self.subTest(engine=engine):
                game = text_session.new_match(settings, engine=engine)
                if hasattr(game, 'close'):
                    self.addCleanup(game.close)
                self.assertEqual(len(game.battle.teams[1]), 6)
                game.play(*(game.battle.actions(s)[0] for s in (0, 1)))
                replay = text_session.replay(saved_game(game), experimental=True)
                if hasattr(replay, 'close'):
                    self.addCleanup(replay.close)
                self.assertEqual(saved_game(replay), saved_game(game))
