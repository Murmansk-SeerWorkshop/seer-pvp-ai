"""Native playback of the offline simulator. The source match stays untouched."""
from datetime import datetime
from html import escape

from PySide6.QtCore import (QEasingCurve, QRectF, QSignalBlocker, Qt, QTimer,
                            QVariantAnimation)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFileDialog,
                               QHeaderView, QMessageBox, QSizePolicy, QSlider,
                               QTableWidget, QTableWidgetItem, QTextBrowser, QWidget)

from pvp.session import LABELS, LEFT, RIGHT as DEFAULT_RIGHT
from .panels import (AQUA, CENTER, DIM, EDGE, GOLD, ROSE, STYLE, WHITE, button,
                     label, layout, text)
from .simulation import Timeline, demo

COLORS = (AQUA, ROSE)
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
EXTRA = """
QLabel { background:transparent; }
QTableWidget, QTextBrowser { background:#101823; alternate-background-color:#131d2a;
    padding:4px; border:1px solid #283749; border-radius:9px; selection-color:#ffffff;
    selection-background-color:#234350; }
QTableWidget::item { padding:3px 4px; border:0; }
QHeaderView::section { color:#9aabc0; background:#182434; border:0; padding:6px; }
QTextBrowser { padding:10px; font-size:14px; }
QSlider::groove:horizontal { border-radius:3px; height:6px; background:#324154; }
QSlider::sub-page:horizontal { border-radius:3px; background:#48ccb2; }
QSlider::handle:horizontal { width:14px; margin:-4px 0; border-radius:7px; background:#afffea; }
"""


class BattleStage(QWidget):
    """Display recorded HP exactly. Only the trail from the previous value fades."""
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(174)
        self.setMaximumHeight(250)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.frame = None
        self.fade = QVariantAnimation(self)
        self.fade.setStartValue(1.)
        self.fade.setEndValue(0.)
        self.fade.setDuration(450)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.valueChanged.connect(self.update)

    def display(self, frame, previous, animate):
        self.fade.stop()
        self.frame, self.previous = frame, previous
        self.setAccessibleName('  '.join(f'{LABELS[s]} {u.name} 体力 {u.hp_label}'
                                         for s in (0, 1) for u in (frame.front(s),)))
        self.setToolTip('\n'.join(f'{LABELS[s]}  {u.name}    {u.hp_label}    ' + '  '.join(u.tags if u.hp else ())
                                  for s in (0, 1) for u in frame.teams[s]))
        if animate:
            self.fade.start()
        self.update()

    def paintEvent(self, event):
        if not self.frame:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        center = 100 if w >= 920 else 76
        width = (w-center)/2
        for side in (0, 1):
            p.save()
            p.translate((width+center)*side, 0)
            self._team(p, side, width, h)
            p.restore()
        middle = (h-50)/2
        text(p, width, middle-35, center, 20, '回 合', 12, DIM, True, CENTER)
        text(p, width, middle-19, center, 49, f'{self.frame.turn:02}', 35, WHITE, True, CENTER, True)
        text(p, width, middle+31, center, 20, self.frame.phase, 12, GOLD, True, CENTER)
        p.end()

    def _team(self, p, side, width, h):
        f = self.frame
        u, color = f.front(side), COLORS[side]
        playing = f.actor == side
        top = h-55
        gradient = QLinearGradient(0, 0, width, top)
        gradient.setColorAt(0, QColor('#14343b' if side == 0 else '#361f32'))
        gradient.setColorAt(1, QColor('#121c2a'))
        p.setPen(QPen(QColor(color if playing else EDGE), 1.5 if playing else 1))
        p.setBrush(gradient)
        p.drawRoundedRect(QRectF(1, 1, width-2, top-2), 12, 12)
        x, inner = 15, width-30
        head = LABELS[side] + '   /   ' + u.element + '系'
        if u.role:
            head += f'   ·   {u.role}主位'
        text(p, x, 7, inner-72, 20, head, 12, color, True)
        if playing:
            text(p, x, 7, inner, 20, '●  出手', 12, color, True, RIGHT)
        text(p, x, 26, inner, 30, u.name, 21 if inner >= 370 else 18, WHITE, True)
        delta = f.change(side, self.previous)
        hp_y = 53 + max(0, top-120)*.35
        text(p, x, hp_y, inner-97, 27, u.hp_label, 18, WHITE, True, numeric=bool(u.maxhp))
        if delta is None:
            change = '主位切换' if self.previous.front(side).uid == u.uid else '新登场'
            text(p, x, hp_y, inner, 26, change, 13, GOLD, True, RIGHT)
        elif delta:
            text(p, x, hp_y, inner, 26, f'{delta:+d}', 21, AQUA if delta > 0 else ROSE,
                 True, RIGHT, True)
        bar_y = hp_y + 30
        p.fillRect(QRectF(x, bar_y, inner, 9), QColor('#354354'))
        value = inner*u.hp_fraction
        p.fillRect(QRectF(x, bar_y, value, 9), QColor(color))
        if delta and self.fade.state() == QVariantAnimation.State.Running:
            old = self.previous.front(side)
            point = inner*old.hp_fraction
            p.setOpacity(self.fade.currentValue())
            p.fillRect(QRectF(x+min(value, point), bar_y, abs(value-point), 9), QColor(WHITE))
            p.setOpacity(1)
        tags = '   ·   '.join(u.tags) if u.hp else '体力归零'
        text(p, x, bar_y+12, inner, top-bar_y-15, tags or '当前无状态', 12, '#c7d6e5')
        team = f.teams[side]
        cell = (width - 4*(len(team)-1))/len(team)
        for i, member in enumerate(team):
            dx, active = i*(cell+4), i == f.active[side]
            ink = color if active else WHITE if member.hp else DIM
            p.setPen(QPen(QColor(color if active else '#243041'), 1))
            p.setBrush(QColor('#1b2a39' if active else '#101824'))
            p.drawRoundedRect(QRectF(dx+1, top+7, cell-2, 46), 6, 6)
            name = member.name
            if len(name)*12 > cell-8:
                name = name.split('·')[-1]
            size = 11 if len(name)*12 > cell-8 else 12
            text(p, dx+3, top+9, cell-6, 20, name, size, ink, active, CENTER)
            value = member.hp or ('KO' if member.maxhp else '消逝')
            if not member.hp and any(s.startswith('副位') for s in member.tags):
                value = '接替'
            text(p, dx+4, top+28, cell-8, 19, value, 13, ink, True, CENTER, bool(member.hp))
            p.fillRect(QRectF(dx+5, top+49, (cell-10)*member.hp_fraction, 2), QColor(ink))


class Playback(QDialog):
    """Watch existing steps, or lazily extend a copy one decision at a time."""
    def __init__(self, match, parent=None):
        super().__init__(parent)
        self.original = match
        self.setWindowTitle('可视化推演 · 离线对战')
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.setStyleSheet(STYLE + EXTRA)
        self.resize(1016, 704)
        self.setMinimumSize(780, 510)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        box = layout(self, margin=14, spacing=10)
        top = layout(horizontal=True)
        box.addLayout(top)
        top.addWidget(label('可视化推演', 20, WHITE, True))
        self.source = QComboBox()
        if match.steps:
            self.source.addItem('本局回放', 'record')
        self.source.addItem('示例 · 规则 4', 'demo')
        if not match.battle.done and not match.battle.archived:
            self.source.addItem('本局固定演示', 'auto')
            if not match.steps and (match.battle.experimental or match.setup['left'] != list(LEFT)
                                    or match.setup['right'] != list(DEFAULT_RIGHT)):
                self.source.setCurrentIndex(self.source.findData('auto'))
        top.addWidget(self.source)
        self.notice = label('', 12, GOLD)
        top.addWidget(self.notice)
        top.addStretch()
        self.save_btn = button('另存回放', self.save)
        self.save_btn.setToolTip('保存当前模式已完整结算的所有步骤，包含当前进度之后的已生成步骤')
        top.addWidget(self.save_btn)
        self.stage = BattleStage()
        box.addWidget(self.stage, 4)

        middle = layout(horizontal=True, spacing=10)
        box.addLayout(middle, 5)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(['回合', '阶段', '行动'])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 50)
        self.table.setColumnWidth(1, 96)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(90)
        self.table.currentCellChanged.connect(self.skip_to)
        middle.addWidget(self.table, 4)
        self.detail = QTextBrowser()
        self.detail.setMinimumHeight(90)
        self.detail.setOpenExternalLinks(False)
        middle.addWidget(self.detail, 5)

        track = layout(horizontal=True)
        box.addLayout(track)
        self.position = label('', 12, DIM)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName('按结算阶段定位')
        self.slider.sliderPressed.connect(self.pause)
        self.slider.valueChanged.connect(self.skip_to)
        track.addWidget(self.slider, 1)
        track.addWidget(self.position)
        controls = layout(horizontal=True)
        box.addLayout(controls)
        self.prev_btn = button('上一步', lambda: self.skip_to(self.index-1))
        self.play_btn = button('播放', self.toggle, 'primary')
        self.next_btn = button('下一步', self.next)
        self.speed = QComboBox()
        self.speed.setAccessibleName('播放速度')
        for rate in (.5, 1, 2, 4):
            self.speed.addItem(f'{rate:g} ×', rate)
        self.speed.setCurrentIndex(1)
        self.speed.currentIndexChanged.connect(self._speed)
        self._speed()
        for control in (self.prev_btn, self.play_btn, self.next_btn, self.speed):
            controls.addWidget(control)
        controls.addStretch()
        self.hint = label('', 12, DIM)
        controls.addWidget(self.hint)
        self.source.currentIndexChanged.connect(self._load)
        self._load()

    def _load(self):
        self.pause()
        mode = self.source.currentData()
        self.timeline = Timeline(demo() if mode == 'demo' else self.original)
        self.auto = mode == 'auto'
        b = self.timeline.match.battle
        from pvp.text_session import engine_label
        notice = '试验池  ·  部分效果待核' if b.experimental else '标准池'
        self.notice.setText(f'{engine_label(b)}   /   {notice}')
        self.hint.setText('每次取双方合法动作首项，原局不变' if self.auto else
                          '示例面板，非实战数据' if mode == 'demo' else '仅回放已结算步骤，原局不变')
        self.index = -1
        with QSignalBlocker(self.table):
            self.table.setRowCount(0)
        self._append_rows()
        self._show(len(self.timeline.frames)-1 if self.auto else 0)

    def _speed(self):
        self.timer.setInterval(round(1450 / self.speed.currentData()))

    def _append_rows(self):
        frames = self.timeline.frames
        with QSignalBlocker(self.table), QSignalBlocker(self.slider):
            first = self.table.rowCount()
            self.table.setRowCount(len(frames))
            for i in range(first, len(frames)):
                f = frames[i]
                title = (_side(f.actor) + f.title) if f.actor is not None else f.title
                for col, value in enumerate((str(f.turn), f.phase, title)):
                    item = QTableWidgetItem(value)
                    item.setToolTip(value)
                    if col == 0:
                        item.setTextAlignment(CENTER)
                    ink = COLORS[f.actor] if col == 2 and f.actor is not None else DIM if col < 2 else WHITE
                    item.setForeground(QColor(ink))
                    self.table.setItem(i, col, item)
            self.slider.setRange(0, len(frames)-1)
        self.save_btn.setEnabled(bool(self.timeline.match.steps))

    def _complete(self):
        return self.index == self.slider.maximum() and (not self.auto or self.timeline.match.battle.done)

    def _show(self, index):
        frames = self.timeline.frames
        frame = frames[index]
        self.stage.display(frame, frames[max(0, index-1)], self.index >= 0 and index == self.index+1)
        self.index = index
        with QSignalBlocker(self.slider), QSignalBlocker(self.table):
            self.slider.setValue(index)
            self.table.setCurrentCell(index, 2)
            self.table.scrollToItem(self.table.item(index, 2))
        self.detail.setHtml(_details(frame))
        self.position.setText(f'{index+1} / {len(frames)}')
        self.prev_btn.setEnabled(index > 0)
        self.next_btn.setEnabled(not self._complete())
        if self._complete():
            self.pause()
        else:
            self.play_btn.setText('暂停' if self.timer.isActive() else '播放')

    def skip_to(self, index):
        if 0 <= index <= self.slider.maximum():
            self.pause()
            self._show(index)

    def next(self):
        self.pause()
        self.tick()

    def tick(self):
        if self._complete():
            self.pause()
            return
        if self.index == self.slider.maximum():
            try:
                self.timeline.advance()
                self._append_rows()
            except (ValueError, KeyError, TypeError) as exc:
                self.pause()
                QMessageBox.warning(self, '无法继续推演', str(exc))
                return
        self._show(self.index+1)

    def toggle(self):
        if self.timer.isActive():
            self.pause()
            return
        if self._complete():
            self._show(0)
        self.timer.start()
        self.play_btn.setText('暂停')

    def pause(self):
        self.timer.stop()
        self.play_btn.setText('重播' if hasattr(self, 'index') and self._complete() else '播放')

    def hideEvent(self, event):
        self.pause()
        super().hideEvent(event)

    def save(self):
        self.pause()
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        path, _ = QFileDialog.getSaveFileName(self, '另存完整推演', f'离线推演-{stamp}.json', '对战记录 (*.json)')
        if path:
            try:
                self.timeline.match.save(path)
            except FileExistsError:
                QMessageBox.information(self, '文件已存在', '请另选文件名，原回放已保留。')
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, '无法保存推演', str(exc))


def _side(actor):
    return LABELS[actor] + '  ·  '


def _details(frame):
    actor = frame.actor
    head = (_side(actor) + frame.title if actor is not None else
            frame.phase if frame.title == frame.lines[0] else frame.title)
    ink = COLORS[actor] if actor is not None else GOLD
    body = [f'<div style="font-size:18px;color:{ink};font-weight:700">{escape(head)}</div>']
    for line in frame.lines:
        color = GOLD if '未实现' in line else '#b9cede' if '触发 ·' in line else WHITE
        body.append(f'<p style="margin:6px 0;color:{color}">{escape(line)}</p>')
    for s in (0, 1):
        u = frame.front(s)
        if u.hp and u.tags:
            tags = escape('  ·  '.join(u.tags))
            body.append(f'<p style="margin:7px 0;color:{DIM}">{LABELS[s]}状态　{tags}</p>')
    return ''.join(body)
