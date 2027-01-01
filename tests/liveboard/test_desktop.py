"""Offscreen tests of the native shell. No real window capture or relocation."""
import importlib.util
import sys
import unittest
from unittest.mock import patch, Mock


@unittest.skipUnless(sys.platform == 'win32' and importlib.util.find_spec('PySide6') and
                     importlib.util.find_spec('PIL'), 'Windows desktop dependencies')
class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from liveboard import desktop
        cls.d = desktop
        cls.app = desktop.QApplication.instance() or desktop.QApplication(['tests', '-platform', 'offscreen'])
        cls.app.setStyleSheet(desktop.STYLE)

    def setUp(self):
        self.choices = [dict(hwnd=52, title='赛尔号', minimized=False)]
        for obj, attr, value in [(self.d.dock, 'candidates', self.choices),
                                 (self.d.windows, 'detect', dict(state='launcher'))]:
            stub = patch.object(obj, attr, return_value=value)
            stub.start()
            self.addCleanup(stub.stop)
        self.view = self.d.Board()
        self.addCleanup(self.view.close)

    def test_no_automatic_capture(self):
        self.assertTrue(self.view.connect_game.isEnabled())
        self.assertIsNone(self.view.target)
        self.assertFalse(self.view.busy)
        self.choices[0]['minimized'] = True
        self.view.check_game()
        self.assertIn('最小化', self.view.title.text())
        self.assertFalse(self.view.connect_game.isEnabled())
        self.choices.clear()
        self.view.check_game()
        self.assertIn('登录器', self.view.hint.text())

    def test_fixed_slots_hp_label_and_clean_rail(self):
        from tests.liveboard.test_session import frame
        v = self.view
        self.assertEqual([len(team.slots) for team in v.teams],[6,6])
        self.assertFalse(v.loss_btn.isEnabled())
        for i in range(2):
            data = frame(3+i,hp=740-30*i,pp=5-i)
            data['enemy']['pct'] = 100-i*25
            v.session.push(data,(None,None),'image')
        v._render()
        self.assertTrue(v.loss_btn.isEnabled())
        self.assertEqual(v.teams[0].health(0),('710','/ 800'))
        self.assertEqual(v.teams[1].health(0),('75.0%',''))
        self.assertEqual(v.teams[1].health(1),('',''))
        self.assertTrue(v.session.set_loss(v.session.last,250))
        v._render()
        self.assertEqual(v.teams[1].health(0),('≈750','/ 1000'))
        self.assertNotIn('PP',v.session.last['summary'])
        self.assertEqual(v.session.last['skills'][0]['pp'],4)
        for i in range(v.log.count()):
            item=v.log.item(i)
            for token in ('PP','技能甲','次数减少','710','75.0%','750'):
                self.assertNotIn(token,item.text()+item.toolTip())
        v.session.push(frame(5,hp=0),(None,None),'image')
        v._render()
        self.assertEqual(v.teams[0].health(0)[0],'KO')
        self.assertEqual(v.teams[0].health(1),('',''))

    def test_pp_changes_export_observations_without_creating_skill_hints(self):
        import io
        import json
        from contextlib import nullcontext
        from tests.liveboard.test_session import frame
        v = self.view
        for pp in (5, 4, 5):
            v.session.push(frame(pp=pp), (None, None), 'image')
        v._render()
        self.assertEqual(v.log.count(), 1)
        item = v.log.item(0)
        for token in ('技能甲', '次数', 'PP', '出手'):
            self.assertNotIn(token, item.toolTip())
        self.assertIsNone(item.data(self.d.Events.SKILL_ROLE))
        out = io.StringIO()
        with patch.object(self.d.QFileDialog, 'getSaveFileName', return_value=('test.jsonl', '')), \
                patch.object(self.d.Path, 'open', return_value=nullcontext(out)), \
                patch.object(self.d.QMessageBox, 'information'):
            v.export()
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([row['skills'][0]['pp'] for row in rows], [5, 4, 5])
        self.assertFalse(any(row.get('skill_events') for row in rows))

    def test_banners_show_in_observed_order_with_repeats_and_uncertain_original(self):
        from concurrent.futures import Future
        from liveboard.reader import read_pet
        from tests.liveboard.test_session import frame
        v = self.view
        ours = dict(side='me', owner='帝皇之戎', name='钺·破夜黎明', raw_name='钺·破夜黎明', source='ocr')
        theirs = dict(side='enemy', owner='镇世神岳·玄武', name='帕诺·七星阵列', raw_name='帕诺·七星阵例',
                      source='matched')
        v.session.push(frame(2), (None, None), 'image')

        def pair(hp, banners, hits=()):
            data = dict(frame(3, hp=hp), banners=banners, popups=hits)
            data['me'].update(read_pet(ours['owner']))
            data['enemy'].update(read_pet(theirs['owner']))
            result = Future()
            result.set_result((data, (None, None), 8, 2, False))
            for _ in range(2):
                v._finish(result, v.generation, 'live')

        pair(375, [theirs])
        pair(375, [theirs, ours])
        self.assertEqual(v.log.item(0).data(self.d.Events.SKILL_ROLE), [theirs, ours])
        pair(375, [])
        v.session.mark_state('enemy', 'immune')
        pair(330, [ours], [dict(side='me', kind='true', amount=45)])
        recent = v.log.item(0)
        tip = recent.toolTip()
        self.assertIn('免控', tip)
        self.assertIn(f'color:{self.d.WHITE}">-45<', tip)
        self.assertIn('对方  镇世神岳·玄武  帕诺·七星阵列', tip)
        self.assertIn('待核', tip)
        self.assertIn('原文「帕诺·七星阵例」', tip)
        self.assertEqual(tip.count('我方  帝皇之戎  钺·破夜黎明'), 2)
        self.assertLess(tip.index(theirs['name']), tip.index(ours['name']))
        self.assertEqual(recent.data(self.d.Events.SKILL_ROLE), [theirs, ours, ours])
        self.assertIsNone(v.log.item(1).data(self.d.Events.SKILL_ROLE))
        self.assertEqual(v.log.sizeHintForRow(0), v.log.sizeHintForRow(1))

    def test_narrow_rail_keeps_skill_side_full_name_and_review_marker_visible(self):
        from PySide6.QtGui import QImage, QPainter
        width = 243
        image = QImage(width, 26, QImage.Format.Format_RGB32)
        painter = QPainter(image)
        event = dict(side='enemy', name='帕诺·七星阵列', source='matched')
        try:
            with patch.object(painter, 'drawText') as draw:
                self.view.log.itemDelegate()._side_line(painter, width, 0, 'enemy','',[event],{}, {})
                self.assertEqual([call.args[-1] for call in draw.call_args_list],
                                 ['对方', '帕诺·七星阵列', '待核'])
                for call in draw.call_args_list:
                    self.assertLessEqual(call.args[0].right(), width)
        finally:
            painter.end()

    def test_turn_damage_by_recipient_keeps_repeated_hits_and_manual_events(self):
        from concurrent.futures import Future
        from tests.liveboard.test_session import frame
        v = self.view
        v.session.push(frame(2), (None, None), 'image')

        def pair(hp, hits):
            result = Future()
            result.set_result((dict(frame(3, hp=hp), popups=hits), (None, None), 8, 2, False))
            for _ in range(2):
                v._finish(result, v.generation, 'live')

        pair(350, [
            dict(side='me', kind='red', amount=125),
            dict(side='enemy', kind='pink', amount=125),
            dict(side='enemy', kind='pink', amount=125),
        ])
        pair(350, [])  # Two clear frames before a second identical red hit.
        pair(300, [
            dict(side='me', kind='red', amount=125),
            dict(side='me', kind='pink', amount=131),
            dict(side='me', kind='true', amount=83),
        ])
        v.session.mark_state('enemy', 'immune')
        # A late popup updates the log without a change to the HP or skill readings.
        pair(300, [dict(side='enemy', kind='true', amount=99)])
        self.assertEqual(v.log.count(), 2)
        recent = v.log.item(0)
        self.assertIn('免控', recent.toolTip())
        self.assertNotIn('受伤', recent.data(self.d.Qt.ItemDataRole.UserRole)[1])
        self.assertNotRegex(recent.toolTip(),'受伤|粉伤|红伤|真实伤害')
        self.assertEqual(recent.toolTip().count('-125  -125 = -250'), 2)
        for kind,amount in [('pink',131),('true',83),('true',99)]:
            self.assertIn(f'color:{self.d.Events.DAMAGE[kind]}">-{amount}<',recent.toolTip())
        self.assertNotIn('-50<',recent.toolTip())
        self.assertIn('净扣血', recent.toolTip())
        self.assertFalse(v.loss_btn.isEnabled())
        role = self.d.Events.DAMAGE_ROLE
        self.assertEqual(recent.data(role), {'me': {'red':250, 'pink':131, 'true':83},
                                            'enemy': {'pink':250, 'true':99}})
        self.assertIsNone(v.log.item(1).data(role))
        v.show()
        for width, height in [(900, 570), (1920, 1080)]:
            v.resize(width, height)
            self.app.processEvents()
            self.assertEqual(v.log.sizeHintForRow(0), v.log.sizeHintForRow(1))
            self.assertEqual(v.log.horizontalScrollBar().maximum(), 0)

    def test_narrow_rail_keeps_four_signed_amounts_on_one_line_with_skill(self):
        from PySide6.QtGui import QImage, QPainter
        width = 243  # 276 px rail minus padding and scrollbar
        image = QImage(width, 25, QImage.Format.Format_RGB32)
        painter = QPainter(image)
        labels = []

        def capture(rect, flags, label):
            labels.append((label,painter.pen().color().name()))
            bounds = painter.worldTransform().mapRect(rect)
            self.assertGreaterEqual(bounds.left(), 0)
            self.assertLessEqual(bounds.right(), width)
            self.assertEqual(bounds.top(),0)
            if label.startswith(('-','+')):
                self.assertGreaterEqual(rect.width(), painter.fontMetrics().horizontalAdvance(label))

        try:
            with patch.object(painter, 'drawText', side_effect=capture):
                self.view.log.itemDelegate()._side_line(painter,width,0,'me','',
                    [dict(name='静默',source='ocr')],{'red':99777,'pink':99999,'true':112344},
                    {'gain':'+1200'})
        finally:
            painter.end()
        self.assertEqual(labels[0][0],'我方')
        self.assertEqual(labels[-4:],[('-99777','#ff6b70'),('-99999','#ff9cde'),
                                      ('-112344',self.d.WHITE),('+1200',self.d.Events.GREEN)])

    def test_signed_totals_and_recovery_share_two_rows_with_banners(self):
        from tests.liveboard.test_health import shot
        v = self.view
        def pair(turn,hp,pct,**observations):
            data = shot(pct,turn)
            data['me'].update(hp=hp,pct=hp/8)
            data.update(observations)
            for _ in range(2):
                v.session.push(data,(None,None))

        pair(1,800,100)
        pair(2,200,75,popups=[dict(side='me',kind='red',amount=600)])
        self.assertTrue(v.session.set_loss(v.session.last,250))
        pair(2,275,80,banners=[dict(side='enemy',name='静默',owner='天奔流·东辉',
                                   raw_name='静默',source='ocr')])
        self.assertIn('estimate',v.session.last['enemy'])
        pair(2,300,80)
        v._render()
        item = v.log.item(0)
        self.assertEqual(item.data(self.d.Events.CHANGE_ROLE),
                         {'me':{'gain':'+100'},'enemy':{'loss':'-250','gain':'回复'}})
        self.assertIn('>+75  +25 = +100<',item.toolTip())
        self.assertIn(f'color:{self.d.Events.GREEN}">回复<',item.toolTip())
        self.assertIn('>-600<',item.toolTip())
        self.assertIn('静默',item.toolTip())
        self.assertEqual(v.log.sizeHintForRow(0),v.log.sizeHintForRow(1))

        # A delayed green number supersedes the percentage cue. Do not add
        # measured gains to the corresponding popup a second time.
        pair(2,300,80,heals=[dict(side='enemy',amount=50),dict(side='me',amount=100)])
        v._render()
        item = v.log.item(0)
        self.assertEqual(item.data(self.d.Events.CHANGE_ROLE),
                         {'me':{'gain':'+100'},'enemy':{'loss':'-250','gain':'+50'}})
        self.assertNotIn('回复',item.toolTip())
        self.assertNotIn('+200',item.toolTip())

    def test_turn_paints_one_baseline_per_side_and_keeps_unknown_recovery_green(self):
        from PySide6.QtGui import QImage, QPainter
        from PySide6.QtWidgets import QStyleOptionViewItem
        from tests.liveboard.test_health import shot
        v = self.view
        v.session.push(shot(75,1),(None,None),'image')
        move = dict(side='me',name='钺·破夜黎明',owner='帝皇之戎',source='ocr',raw_name='钺·破夜黎明')
        row = dict(shot(80,2),banners=[move],popups=[dict(side='me',kind='red',amount=600)],
                   heals=[dict(side='me',amount=120)])
        v.session.push(row,(None,None),'image')
        v.session.mark_state('enemy','immune')
        v._render()
        canvas = QImage(312,58,QImage.Format.Format_RGB32)
        option = QStyleOptionViewItem()
        option.rect = canvas.rect()
        painter = QPainter(canvas)
        painted = {}
        def capture(rect, flags, label):
            bounds = painter.worldTransform().mapRect(rect)
            painted[label] = (bounds.center().y(),painter.pen().color().name())
        try:
            with patch.object(painter,'drawText',side_effect=capture):
                v.log.itemDelegate().paint(painter,option,v.log.model().index(0,0))
        finally:
            painter.end()
        self.assertEqual(len({y for y,_ in painted.values()}),2)
        ours,enemy = painted['我方'][0],painted['对方'][0]
        self.assertLess(ours,enemy)
        self.assertEqual(painted['钺·破夜黎明'][0],ours)
        self.assertEqual(painted['-600'],(ours,self.d.Events.DAMAGE['red']))
        self.assertEqual(painted['+120'],(ours,self.d.Events.GREEN))
        self.assertEqual(painted['免控'][0],enemy)
        self.assertEqual(painted['回复'],(enemy,self.d.Events.GREEN))
        self.assertNotRegex(' '.join(painted),'受伤|红伤|粉伤|真实伤害')

    def test_percent_conflict_and_weak_drop_do_not_claim_an_estimate(self):
        from concurrent.futures import Future
        from tests.liveboard.test_health import shot
        v = self.view
        conflict = shot(100)
        conflict['enemy'].update(pct=None, digits=None, percent_conflict=True)
        result = Future()
        result.set_result((conflict, (None, None), 8, 14, False))
        v._finish(result, v.generation, 'image')
        self.assertIn('百分比', v.message.text())
        self.assertEqual(v.teams[1].health(0), ('—', ''))
        for data in (shot(100), shot(99.9, loss=1)):
            for _ in range(2):
                result = Future()
                result.set_result((data, (None, None), 8, 14, False))
                v._finish(result, v.generation, 'live')
        self.assertEqual(v.session.last['enemy_drop']['state'], 'weak')
        self.assertIn('未用于估血', v.message.text())
        self.assertEqual(v.teams[1].health(0), ('99.9%', ''))
        dialog = self.d.LossDialog(v, v.session.rows)
        self.addCleanup(dialog.close)
        self.assertIn('未用于估血', dialog.choice.currentText())

    def test_noisy_names_show_pending_instead_of_full_and_do_not_inflate_counts(self):
        from concurrent.futures import Future
        from tests.liveboard.test_session import hud
        v = self.view
        for raw in ('无极圣武','L100无圣武','fr无圣武','羌圣武','无'):
            result = Future()
            result.set_result((hud(2,raw),(None,None),25,10,False))
            for _ in range(2):
                v._finish(result,v.generation,'live')
            self.assertEqual(v.seen.counts,(1,1))
        self.assertIn('校对我方名称',v.message.text())
        self.assertNotIn('阵容已满',v.message.text())
        self.assertTrue(v.correct_me.isEnabled())
        self.assertNotIn('换上',v.log.item(0).toolTip())
        self.assertEqual(v.teams[0].health(0),('1425','/ 1425'))
        self.assertEqual(v.teams[1].health(0),('73.9%',''))
        result = Future()
        result.set_result((hud(19,'圣光莫妮卡',522,1078),(None,None),25,10,False))
        v._finish(result,v.generation,'image')
        self.assertEqual(v.seen.counts,(2,1))
        self.assertEqual(v.teams[0].health(1),('522','/ 1078'))
        self.assertIn('换上 圣光莫妮卡',v.log.item(0).toolTip())

    def test_pending_enemy_offers_the_correct_menu_even_at_six(self):
        from concurrent.futures import Future
        from tests.liveboard.test_session import hud
        from liveboard.reader import read_pet
        v = self.view
        for i,raw in enumerate(('无极圣武','帝皇之戎','迹','帝皇之御','帝皇铠甲','圣光莫妮卡','帝皇之'),1):
            data = hud(i,'无极圣武')
            data['enemy'].update(read_pet(raw))
            result = Future()
            result.set_result((data,(None,None),25,10,False))
            v._finish(result,v.generation,'image')
        self.assertEqual(v.seen.counts,(1,6))
        self.assertIn('校对对方名称',v.message.text())
        self.assertNotIn('阵容已满',v.message.text())
        self.assertTrue(v.correct_enemy.isEnabled())
        self.assertIsNone(v.teams[1].active)
        self.assertNotIn('换上',v.log.item(0).toolTip())
        with patch.object(self.d.QInputDialog,'getItem',return_value=('天启帝君', True)):
            v.correct('enemy')
        self.assertIn('已满',v.message.text())
        self.assertEqual(v.seen.counts,(1,6))
        with patch.object(self.d.QInputDialog,'getItem',return_value=('帝皇之御', True)):
            v.correct('enemy')
        self.assertEqual(v.teams[1].active,4)
        self.assertIn('已校对',v.message.text())

    def test_manual_status_dialog_current_observation_and_undo(self):
        from tests.liveboard.test_session import frame
        from liveboard.desktop import StateDialog
        v = self.view
        self.assertFalse(v.state_btn.isEnabled())
        v.session.push(frame(),(None,None),'image')
        v._render()
        self.assertTrue(v.state_btn.isEnabled())
        dialog = StateDialog(v,v.session.last)
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.values(), {'me':'unknown','enemy':'unknown'})
        for key,flag in [('me','controlled'),('enemy','immune')]:
            field = dialog.fields[key]
            field.setCurrentIndex(field.findData(flag))
        with patch.object(self.d, 'StateDialog', return_value=dialog), \
                patch.object(dialog,'exec',return_value=self.d.QDialog.DialogCode.Accepted):
            v.mark_state()
        self.assertEqual(v.session.last['me']['condition'],'controlled')
        self.assertIn('免控',v.log.item(0).toolTip())
        self.assertEqual(v.score.checks,(False,True,False))
        v.session.clear()
        v._render()
        self.assertFalse(v.state_btn.isEnabled())

    def test_small_and_full_size_layouts_do_not_hide_rosters_or_controls(self):
        v=self.view
        v.show()
        for width,height in [(900,570),(1066,600),(1366,768),(1920,1080)]:
            v.resize(width,height)
            self.app.processEvents()
            self.assertEqual((v.width(),v.height()),(width,height))
            self.assertGreater(v.stage.width(),width*.65)
            self.assertGreaterEqual(v.stage.height(),height*.61)
            self.assertTrue(all(t.isVisible() and t.height()>=85 for t in v.teams))
            self.assertGreaterEqual(v.log.height(),55)
            self.assertGreaterEqual(v.rail.width(),260)

    def test_correction_dialog_references_only_observed_drops(self):
        from tests.liveboard.test_health import shot
        from liveboard.desktop import LossDialog
        v = self.view
        for data in (shot(100),shot(75),shot(22,name='备用')):
            v.session.push(data,(None,None),'image')
        v._render()
        d = LossDialog(v,v.session.rows)
        self.addCleanup(d.close)
        self.assertEqual(d.choice.count(),1)
        self.assertFalse(d.apply.isEnabled())
        self.assertIn('天奔流·东辉',d.choice.currentText())
        d.loss.setValue(250)
        self.assertTrue(d.apply.isEnabled())
        self.assertIs(d.selected(),v.session.rows[1])

    def test_draft_is_modeless_offline_and_preserves_choices(self):
        self.view.open_draft()
        panel = self.view.draft_view
        self.addCleanup(panel.close)
        self.assertTrue(panel.isWindow())
        self.assertTrue(panel.isVisible())
        panel.fields['ours'].setText('4950')
        panel.analyze.click()
        panel.close()
        self.view.open_draft()
        self.assertIs(panel, self.view.draft_view)
        self.assertEqual(panel.result.team[0], 4950)
        self.assertIsNone(self.view.target)

    def test_text_arena_is_offline_and_playable(self):
        self.view.open_pvp()
        game = self.view.arena_view
        self.addCleanup(game.close)
        self.assertIn('帝皇之戎', game.names[0].text())
        self.assertIn('柯尔霍德', game.names[1].text())
        native = getattr(game.match.battle, 'backend', None) == 'cpp'
        self.assertEqual(game.move[0].count(), 8 if native else 7)
        self.assertEqual(game.move[0].findData('wait') >= 0, native)
        for side, combo in enumerate(game.move):
            self.assertEqual([combo.itemData(i) for i in range(combo.count())],
                             list(game.match.battle.actions(side)))
            self.assertNotIn('★', combo.currentText())
        self.assertIsNone(self.view.target)
        game.advance.click()
        self.assertEqual(len(game.match.steps), 1)
        self.assertIn('第 1 回合', game.events.toPlainText())
        game.undo.click()
        self.assertEqual(len(game.match.steps), 0)
        game.rebuild(left=[4950], right=[4946], seed=8, limit=1)
        game.move[0].setCurrentIndex(game.move[0].findData(38568))
        game.advance.click()
        self.assertEqual(game.match.steps[0]['commands'][0], 38568)
        self.assertFalse(game.advance.isEnabled())
        self.assertTrue(game.undo.isEnabled())

    def test_battle_formation_keeps_unselected_members_separate(self):
        from liveboard.text_arena import Formation
        from pvp.session import Match
        body = Match(experimental=True,standby=[[3022,3378],[]])
        form = Formation(body.setup,self.view)
        self.addCleanup(form.close)
        self.assertEqual(form.settings()['standby'],[[3022,3378],[]])
        form.standby[1].setText('神流、圣光格劳瑞')
        self.assertEqual(form.settings()['standby'][1],[4982,4004])
        self.assertEqual([m['uid'] for m in form.settings()['right']],body.setup['right'])
        form.mode.setCurrentIndex(0)
        self.assertNotIn('standby',form.settings())

    def test_native_arena_replacement_undo_and_history(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from pvp import session, text_session
        from liveboard import text_arena
        if not text_session.resolve_binary():
            self.skipTest('需要 C++ 文字裁判')
        game = text_arena.Arena()
        self.addCleanup(game.close)
        self.assertIn('C++',game.windowTitle())
        game.rebuild(left=[2724,4982],right=[2724],experimental=True)
        for side,action in enumerate((23976, 'wait')):
            game.move[side].setCurrentIndex(game.move[side].findData(action))
        game.advance.click()
        self.assertEqual(game.advance.text(),'锁定对方行动')
        self.assertFalse(game.move[0].isEnabled())
        self.assertIsNone(game.move[0].currentData())
        self.assertTrue(game.move[1].isEnabled())
        before=game.match.battle.snapshot()
        game.advance.click()
        self.assertEqual(game.advance.text(),'确认补位')
        self.assertTrue(game.move[0].isEnabled())
        self.assertFalse(game.move[1].isEnabled())
        self.assertEqual(game.move[1].currentText(),'已锁定行动')
        self.assertFalse(game.save_btn.isEnabled())
        self.assertEqual(game.match.battle.snapshot(),before)
        self.assertEqual(len(game.match.steps),1)
        game.undo.click()
        self.assertTrue(game.move[1].isEnabled())
        self.assertEqual(len(game.match.steps),1)
        game.advance.click()
        game.advance.click()
        self.assertTrue(game.match.battle.committed(1))
        self.assertFalse(game.move[1].isEnabled())
        game.undo.click()
        self.assertIn('C++',game.windowTitle())
        self.assertEqual(game.match.battle.snapshot(),before)
        self.assertTrue(game.move[1].isEnabled())
        with TemporaryDirectory() as tmp:
            native=Path(tmp)/'原生.json'
            old=Path(tmp)/'旧版.json'
            game.match.save(native)
            first=session.Match()
            first.play(38566,38551)
            first.save(old)
            for path, engine in ((old,'Python'),(native,'C++')):
                with patch.object(text_arena.QFileDialog,'getOpenFileName',return_value=(str(path),'')), \
                     patch.object(text_arena.QMessageBox,'warning') as error:
                    game.load()
                    error.assert_not_called()
                self.assertIn(engine,game.windowTitle())
                self.assertEqual(session.canonical(game.match.steps),json.loads(path.read_text('utf8'))['steps'])
                game.restart()
                self.assertIn(engine,game.windowTitle())
                self.assertFalse(game.match.steps)

    def test_text_arena_replacement_undo_and_damage_trace(self):
        from liveboard.text_arena import Arena
        game = Arena()
        self.addCleanup(game.close)
        game.rebuild(left=[4950], right=[dict(uid=4510, panel={'hp':1600}),3432,3586],seed=42)
        for q, command in zip(game.move, [38567,28318]):
            q.setCurrentIndex(q.findData(command))
        game.advance.click()
        self.assertEqual(game.advance.text(),'锁定我方行动')
        self.assertTrue(game.move[0].isEnabled())
        self.assertFalse(game.move[1].isEnabled())
        self.assertIsNone(game.move[1].currentData())
        chosen=game.move[0].currentData()
        game.advance.click()
        self.assertIn('补位', game.advance.text())
        self.assertFalse(game.move[0].isEnabled())
        self.assertTrue(game.move[1].isEnabled())
        self.assertEqual(game.move[1].count(), 2)
        game.details.click()
        self.assertIn('净扣血', game.events.toPlainText())
        game.move[1].setCurrentIndex(game.move[1].findData('switch:2'))
        game.advance.click()
        self.assertEqual(game.match.battle.turn, 2)
        self.assertEqual(game.match.steps[-1]['commands'],[chosen,'switch:2'])
        self.assertFalse(game.move[0].isEnabled())
        game.undo.click()
        self.assertEqual(game.advance.text(),'锁定我方行动')
        self.assertIsNone(game.move[1].currentData())
        self.assertIsNotNone(chosen)

    def test_offline_terms_default_to_current_move_and_can_find_soul(self):
        from liveboard.text_arena import Arena
        game = Arena()
        self.addCleanup(game.close)
        game.move[0].setCurrentIndex(game.move[0].findData(38567))
        self.assertTrue(hasattr(game, 'open_terms'))
        game.open_terms()
        lookup = game.term_view
        self.assertIn('钺·破夜黎明', lookup.content.toPlainText())
        self.assertIn('[200, 1, 25, 100]', lookup.content.toPlainText())
        lookup.kind.setCurrentIndex(lookup.kind.findData('soul'))
        lookup.code.setValue(2149)
        self.assertIn('2552', lookup.content.toPlainText())
        self.assertFalse(game.match.steps)

    def test_formation_outfits_are_side_specific_and_reset_exactly_once(self):
        from liveboard.text_arena import Formation, Arena
        from pvp.equipment import SUITS, TITLES
        game = Arena()
        self.addCleanup(game.close)
        game.rebuild(left=[dict(uid=4950, panel={'hp': 890})], right=[4422])
        other = game.match.battle.front(1).maxhp
        cfg = Formation(game.match.setup, game)
        self.addCleanup(cfg.close)
        self.assertNotIn('equipment', cfg.settings())
        for side in (0, 1):
            for k, ids in (('suit', SUITS), ('title', TITLES)):
                choice = cfg.gear[side][k]
                self.assertEqual({choice.itemData(j) for j in range(choice.count())}, {0, *ids})
        for k, n in (('suit', 447), ('title', 494)):
            choice = cfg.gear[0][k]
            choice.setCurrentIndex(choice.findData(n))
        settings = cfg.settings()
        self.assertEqual(settings['equipment'], [dict(suit=447, title=494), dict(suit=0, title=0)])
        game.rebuild(**settings)
        game.restart()
        self.assertEqual([game.match.battle.front(i).maxhp for i in (0, 1)], [990, other])
        self.assertIn('晨曦之星', game.names[0].toolTip())
        self.assertIn('星光之旅', game.names[0].toolTip())
        again = Formation(game.match.setup, game)
        self.addCleanup(again.close)
        self.assertEqual(again.settings()['equipment'], settings['equipment'])
        self.assertEqual(again.settings()['left'][0]['panel'], {'hp': 890})

    def test_custom_moves_advanced_stats_and_import_are_preserved(self):
        from liveboard.text_arena import Formation, Arena
        game = Arena()
        self.addCleanup(game.close)
        game.rebuild(left=[dict(uid=4950, moves=[38569, 38566, 29467, 38567],
                                panel={'hp': 890})], right=[3432])
        self.assertIn('890', game.names[0].text())
        self.assertGreaterEqual(game.move[0].findData(38569), 0)
        cfg = Formation(game.match.setup, game)
        self.addCleanup(cfg.close)
        cfg.tie_break.setCurrentIndex(cfg.tie_break.findData('random'))
        cfg.turn_end_order.setCurrentIndex(cfg.turn_end_order.findData('host'))
        result = cfg.settings()
        self.assertEqual((result['tie_break'], result['turn_end_order']), ('random', 'host'))
        self.assertEqual(result['left'][0]['panel'], {'hp': 890})
        self.assertEqual(result['left'][0]['moves'][:2], [38569,38566])
        game.rebuild(**result)
        self.assertIn('890', game.names[0].text())
        self.assertEqual(game.match.battle.tie_break, 'random')
        self.assertEqual(game.match.battle.turn_end_order, 'host')

    def test_reference_without_capture_and_untrusted_ocr(self):
        from liveboard.reference import current
        self.view.open_reference()
        dialog = self.view.ref_view
        self.addCleanup(dialog.close)
        self.assertIsNone(self.view.target)
        self.assertEqual(dialog.actor.currentData(),4950)
        self.assertEqual(dialog.table.rowCount(),5)
        self.assertIn('实机局部核对',dialog.report.toPlainText())
        dialog.all_rows.setChecked(True)
        self.assertEqual(dialog.table.rowCount(),17)
        row = dict(turn=6,me=dict(id=4950,source='ocr',pct=73.04),
                   enemy=dict(id=4422,source='manual',pct=100))
        self.assertEqual(current(row).foe,4422)
        dialog.all_rows.setChecked(False)
        dialog.refresh(current(row))
        self.assertEqual(dialog.table.item(0,0).text(),'00:01:09')
        self.assertIn('钺·破夜黎明',dialog.table.item(0,4).text())
        self.assertIn('t=69',dialog.link.text())
        row['enemy']['source']='unverified'
        self.assertIsNone(current(row).foe)
        row['me']['source']='candidate'
        self.assertIsNone(current(row))
        row['me'].update(source='manual',pct=0)
        self.assertIsNone(current(row))
        dialog.refresh(None)
        self.assertIn('浏览',dialog.context.text())

    def test_reference_cannot_change_arena_commands_or_turn(self):
        self.view.open_pvp()
        game = self.view.arena_view
        self.addCleanup(game.close)
        before = game.match.battle.snapshot()
        actions = [m.currentData() for m in game.move]
        game.open_reference()
        dialog = game.ref_view
        self.addCleanup(dialog.close)
        dialog.actor.setCurrentIndex(dialog.actor.findData(4661))
        self.assertEqual(dialog.table.rowCount(), 2)
        self.assertEqual([dialog.table.item(i, 0).text() for i in (0, 1)], ['02:39:32', '02:40:20'])
        with patch.object(dialog.archive, 'pairs', ()):
            dialog.populate()
            self.assertEqual(dialog.table.rowCount(), 0)
            self.assertFalse(dialog.copy.isEnabled())
            self.assertEqual(dialog.link.text(), '')
        dialog.all_rows.setChecked(True)
        self.assertEqual(dialog.table.rowCount(), 8)
        self.assertEqual(before,game.match.battle.snapshot())
        self.assertEqual(actions,[m.currentData() for m in game.move])

    def test_scaled_placement_and_size_rejection(self):
        area = self.d.QRect(20, 30, 1050, 640)
        dock = Mock()
        dock.place.side_effect = lambda *args: args
        cutout, physical = self.d.placement(dock, area, (-2560, 0), 1.25)
        self.assertEqual(physical, (-2535, 38, 1312, 800))
        self.assertTrue(cutout.contains(area.center()))
        dock.place.side_effect = None
        dock.place.return_value = (0, 0, 1900, 1000)
        with self.assertRaises(OSError):
            self.d.placement(dock, area, (0, 0), 1)

    def _attach(self):
        target = Mock()
        target.place.return_value = (20, 30, 976, 579)
        target.geometry.return_value = target.place.return_value, (960, 540)
        stage = patch.object(self.view, '_stage_geometry',
                             return_value=(self.d.QRect(20, 30, 1000, 600), (0, 0), 1))
        stage.start()
        self.addCleanup(stage.stop)
        with patch.object(self.d.dock, 'Dock', return_value=target):
            self.view.attach()
        self.view._arrange()
        self.assertTrue(self.view.bounds)
        self.assertEqual(self.view.discovery.interval(), 200)
        return target

    def test_tracks_real_client_size_and_updates_cutout_without_moving_game(self):
        target = self._attach()
        self.assertIn('960 × 540', self.view.badge.text())
        previous = self.view.generation
        target.geometry.return_value = (20, 30, 816, 489), (800, 450)
        self.view.check_game()
        self.assertEqual(self.view.bounds, (20, 30, 816, 489))
        self.assertIn('800 × 450', self.view.badge.text())
        self.assertFalse(self.view.mask().contains(self.d.QPoint(400, 300)))
        self.assertTrue(self.view.mask().contains(self.d.QPoint(870, 300)))
        self.assertFalse(self.view.paused)
        self.assertGreater(self.view.generation, previous)
        stable = self.view.generation
        self.view.check_game()
        self.assertEqual(self.view.generation, stable)
        target.place.assert_called_once()
        target.geometry.return_value = (20, 30, 816, 489), (798, 448)
        self.view.check_game()
        self.assertIn('798 × 448', self.view.badge.text())

    def test_cached_frames_repaint_only_changed_portraits(self):
        from concurrent.futures import Future
        from PIL import Image
        from tests.liveboard.test_session import hud
        v = self.view
        frame = hud(3, '无极圣武')

        def finish(color):
            # The OCR cache ignores portraits. Each capture still produces new crops.
            pics = (Image.new('RGB', (127, 127), color), Image.new('RGB', (127, 127), 'red'))
            result = Future()
            result.set_result((frame, pics, 8, 2, True))
            v._finish(result, v.generation, 'live')

        finish('blue')
        finish('blue')
        self.assertEqual(v.seen.counts, (1, 1))
        with patch.object(v.teams[0], 'refresh', wraps=v.teams[0].refresh) as ours, \
                patch.object(v.teams[1], 'refresh', wraps=v.teams[1].refresh) as theirs, \
                patch.object(v.seen, 'update') as count, \
                patch.object(v.message, 'setStyleSheet') as restyle:
            finish('blue')
            ours.assert_not_called()
            finish('green')
            finish('green')
            ours.assert_called_once()
            theirs.assert_not_called()
            count.assert_not_called()
            restyle.assert_not_called()
        self.assertEqual(len(v.session.rows), 1)
        self.assertEqual(v.teams[0]._images[0].toImage().pixelColor(0, 0).name(), '#008000')

    def test_slow_pending_read_coalesces_missed_ticks_into_one_fresh_confirmation(self):
        from concurrent.futures import Future
        from tests.liveboard.test_session import hud
        v = self.view
        self._attach()
        v.tick.setInterval(60000)  # Trigger ticks explicitly, including on slow test hosts.
        frame = hud(3, '无极圣武')
        pending, confirmation = Future(), Future()
        with patch.object(v.worker, 'submit', side_effect=[pending, confirmation]) as submit:
            for _ in range(4):
                v._sample()
            submit.assert_called_once()
            pending.set_result((frame, (None, None), 12, 310, False))
            self.app.processEvents()
            self.assertEqual(submit.call_count, 2)
            self.assertTrue(v.busy)
            self.assertIsNone(v.session.last)
            confirmation.set_result((frame, (None, None), 8, 3, True))
            self.app.processEvents()
            self.assertFalse(v.busy)
            self.assertEqual(len(v.session.rows), 1)
            self.assertEqual(submit.call_count, 2)

    def test_pause_cancels_missed_tick_and_ignores_late_result(self):
        from concurrent.futures import Future
        from tests.liveboard.test_session import hud
        v = self.view
        self._attach()
        v.tick.setInterval(60000)
        pending = Future()
        with patch.object(v.worker, 'submit', return_value=pending) as submit:
            v._sample()
            v._sample()
            v.toggle_pause()
            pending.set_result((hud(3, '无极圣武'), (None, None), 15, 118, False))
            self.app.processEvents()
            submit.assert_called_once()
            self.assertIsNone(v.session.last)
            self.assertFalse(v.busy)
            self.assertIn('已暂停', v.message.text())

    def test_cover_follows_attach_pause_suspend_and_windowed_mode(self):
        v = self.view
        v.cover = Mock()
        target = self._attach()
        v.cover.sync.assert_not_called()
        with patch.object(v, 'isFullScreen', return_value=True), patch.object(v, 'isVisible', return_value=True):
            v._sync_cover()
            v.cover.sync.assert_called_with(int(v.winId()),target.hwnd)
            self.assertTrue(v.cover_timer.isActive())
            v.toggle_pause()
            v._sync_cover()
            self.assertTrue(v.cover_timer.isActive())
            v._suspend_window('等待')
            self.assertFalse(v.cover_timer.isActive())
            v.cover.release.assert_called()
            v._arrange()
            self.assertTrue(v.cover_timer.isActive())
        v.cover.reset_mock()
        v._sync_cover()
        self.assertFalse(v.cover_timer.isActive())
        v.cover.release.assert_called_once()

    def test_realigns_outside_change_after_drag_settles(self):
        target = self._attach()
        target.geometry.return_value = (400, 100, 816, 489), (800, 450)
        self.view.check_game()
        target.geometry.return_value = (540, 150, 816, 489), (800, 450)
        self.view.check_game()
        self.assertIsNone(self.view.bounds)
        target.place.assert_called_once()
        target.place.return_value = (20, 30, 816, 489)
        target.geometry.side_effect = [target.geometry.return_value, (target.place.return_value, (800, 450))]
        self.view.check_game()
        target.place.assert_called_with(20, 30, 1000, 600, preserve_size=True)
        self.assertEqual(self.view.bounds, target.place.return_value)
        self.assertFalse(self.view.paused)

    def test_restore_after_minimize_respects_manual_pause_and_drops_old_read(self):
        target = self._attach()
        for paused in (False, True):
            self.view.paused = paused
            before = self.view.generation
            target.geometry.side_effect = self.d.dock.WindowUnavailable('请还原游戏窗口。')
            self.view.check_game()
            self.assertIs(self.view.target, target)
            self.assertIsNone(self.view.bounds)
            self.assertTrue(self.view.mask().isEmpty())
            late = Mock()
            self.view._finish(late, before, 'live')
            late.result.assert_not_called()
            target.geometry.side_effect = None
            self.view.check_game()
            self.assertEqual(self.view.bounds, target.place.return_value)
            self.assertEqual(self.view.paused, paused)
            with patch.object(self.view, '_submit') as submit:
                self.view._sample()
                self.assertEqual(submit.called, not paused)
        target.alive.return_value = False
        target.geometry.side_effect = OSError()
        self.view.check_game()
        self.assertIsNone(self.view.target)
        self.assertEqual(self.view.discovery.interval(), 1200)
        target.restore.assert_called_once()

    def test_in_flight_reading_ignored_after_detach(self):
        self.view.target = target = Mock()
        prior = self.view.generation
        self.view.disconnect_game()
        target.restore.assert_called_once()
        late = Mock()
        self.view._finish(late, prior, 'live')
        late.result.assert_not_called()
        self.assertFalse(self.view.session.rows)
        self.assertFalse(self.view.busy)


if __name__ == '__main__':
    unittest.main()
