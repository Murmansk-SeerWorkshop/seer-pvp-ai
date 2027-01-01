"""Windows desktop board. The user plays directly in the original game window."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import ctypes
from ctypes import wintypes
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

# Some Conda distributions preload another ICU ABI. Qt uses the Windows one.
if sys.platform == 'win32' and not getattr(sys, 'frozen', False):
    _icu = ctypes.WinDLL('icuuc.dll', winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
from PIL import Image, ImageOps
from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QKeySequence, QRegion, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog, QInputDialog, QLabel, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QScrollArea, QSizePolicy, QSpinBox, QWidget)

from . import dock, reader, windows
from .fastocr import FastOCR
from .panels import (AQUA, CENTER, DIM, GOLD, ROSE, WHITE, STYLE, Events, Score, Stage, Team, TeamCount,
                     button, label, layout, logo, panel, pixels)
from .session import Session, STATES


def _origin(widget):
    """Native screen coordinates, including negative origins and mixed-DPI displays."""
    point = wintypes.POINT()
    if not ctypes.windll.user32.ClientToScreen(wintypes.HWND(int(widget.winId())), ctypes.byref(point)):
        raise OSError('无法定位看板。')
    return point.x, point.y


def _physical_area(area, origin, ratio):
    x, y = origin
    return (x+round(area.x()*ratio), y+round(area.y()*ratio),
            round(area.width()*ratio), round(area.height()*ratio))


def _cutout(bounds, area, origin, ratio):
    a, b, w, h = bounds
    x, y = origin
    left, top = math.floor((a-x)/ratio), math.floor((b-y)/ratio)
    result = QRect(left, top, math.ceil((a+w-x)/ratio)-left, math.ceil((b+h-y)/ratio)-top)
    if not area.adjusted(-3, -3, 3, 3).contains(result):
        raise OSError('游戏拒绝调整到可用区域，请先把游戏设置为窗口模式。')
    return result


def placement(view, area, origin, ratio, *, preserve_size=False):
    """Map the stage to physical pixels, then open the actual returned rectangle."""
    box = _physical_area(area, origin, ratio)
    bounds = view.place(*box, preserve_size=True) if preserve_size else view.place(*box)
    return _cutout(bounds, area, origin, ratio), bounds


def _read(ocr, target, image):
    start = perf_counter()
    frame = image if image is not None else target.capture()
    captured = perf_counter()
    data, pics = ocr.read(frame, force=image is not None)
    return data, pics, round((captured-start)*1000), round(ocr.ms), ocr.cache_hit


class StateDialog(QDialog):
    def __init__(self, parent, row):
        super().__init__(parent)
        self.setWindowTitle('标记状态')
        box = layout(self, margin=18, spacing=12)
        box.addWidget(label(f"第 {row['turn']} 回合  ·  手动确认",17,WHITE,True))
        box.addWidget(label('仅标记当前在场精灵，换人或进入下一回合后重置。',12,DIM))
        self.fields = {}
        for side,title,tone in [('me','我方',GOLD),('enemy','对方',ROSE)]:
            pet = row[side]
            line = layout(horizontal=True)
            box.addLayout(line)
            line.addWidget(label(title,13,tone,True))
            line.addWidget(label(pet.get('name') or '—',14,WHITE,True),1)
            combo = QComboBox()
            for value,name in STATES.items():
                combo.addItem(name,value)
            combo.setCurrentIndex(combo.findData(pet.get('condition','unknown')))
            combo.setEnabled(bool(pet.get('slot')) and pet.get('pct') != 0)
            combo.setMinimumWidth(110)
            line.addWidget(combo)
            self.fields[side] = combo
        actions = layout(horizontal=True)
        box.addLayout(actions)
        actions.addStretch()
        actions.addWidget(button('取消', self.reject))
        actions.addWidget(button('确认', self.accept,'primary'))

    def values(self):
        return {s:q.currentData() for s,q in self.fields.items() if q.isEnabled()}


class LossDialog(QDialog):
    def __init__(self,parent,rows):
        super().__init__(parent)
        self.setWindowTitle('核对对方净扣血')
        self.setMinimumWidth(430)
        self.rows = [r for r in reversed(rows) if r.get('enemy_drop')]
        self.discard = False
        body = layout(self,margin=20,spacing=12)
        body.addWidget(label('选择一次体力下降',16,bold=True))
        self.choice = QComboBox()
        for row in self.rows:
            d = row['enemy_drop']
            source = {'ocr':'自动','manual':'手动'}.get(d['source'],'未核对')
            if d['state'] == 'conflict':
                source = '冲突'
            elif d['state'] == 'weak':
                source += ' · 未用于估血'
            self.choice.addItem(f"第 {row['turn']} 回合   {row['enemy']['name']}   "
                                f"{d['before']}% → {d['after']}%   {source}")
        body.addWidget(self.choice)
        note = label('填入这段时间实际减少的体力。护盾吸收、同时回血或多段伤害不明确时，请先留空。',13,DIM)
        note.setWordWrap(True)
        body.addWidget(note)
        self.loss = QSpinBox()
        self.loss.setRange(0,99999)
        self.loss.setSpecialValueText('未确认')
        self.loss.setPrefix('净扣血   ')
        body.addWidget(self.loss)
        actions = layout(horizontal=True)
        self.remove = button('撤销这笔扣血',self._discard,'flat')
        actions.addWidget(self.remove)
        actions.addStretch()
        actions.addWidget(button('取消',self.reject))
        self.apply = button('确认扣血',self.accept,'primary')
        actions.addWidget(self.apply)
        body.addLayout(actions)
        self.choice.currentIndexChanged.connect(self._reload)
        self.loss.valueChanged.connect(lambda v:self.apply.setEnabled(v>0))
        self._reload()

    def selected(self):
        return self.rows[self.choice.currentIndex()]

    def _reload(self):
        loss = self.selected()['enemy_drop']['loss'] or 0
        self.loss.setValue(loss)
        self.loss.selectAll()
        self.remove.setEnabled(bool(loss))
        self.apply.setEnabled(bool(loss))

    def _discard(self):
        self.discard = True
        self.accept()


class Board(QWidget):
    completed = Signal(object, int, str)

    def __init__(self):
        super().__init__()
        self.setObjectName('board')
        self.setWindowTitle('巅峰看板 · 赛尔号')
        self.setWindowIcon(QIcon(logo(128)))
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.WindowMinimizeButtonHint)
        self.setMinimumSize(900, 570)
        self.resize(1320, 810)
        self.target = self.bounds = self.client_size = self.pending_geometry = None
        self.busy = self.paused = self.closing = False
        self._missed_tick = False
        self._active_photos = {}
        self.generation = 0
        self.cover = dock.FullscreenCover()
        self.cover_timer = QTimer(self, interval=80)
        self.cover_timer.timeout.connect(self._sync_cover)
        self.session = Session()
        self.ocr = FastOCR()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='hud')
        self.completed.connect(self._finish, Qt.ConnectionType.QueuedConnection)
        self._build()
        self.arrange_timer = QTimer(self, singleShot=True, interval=110)
        self.arrange_timer.timeout.connect(self._arrange)
        self.discovery = QTimer(self, interval=1200)
        self.discovery.timeout.connect(self.check_game)
        self.discovery.start()
        self.tick = QTimer(self, interval=100)
        self.tick.setTimerType(Qt.TimerType.PreciseTimer)
        self.tick.timeout.connect(self._sample)
        self.tick.start()
        QShortcut(QKeySequence('F11'), self, activated=self.toggle_fullscreen)
        QShortcut(QKeySequence('Esc'), self, activated=self._escape)
        self.check_game()
        self._render()

    def _build(self):
        root = layout(self, spacing=0)
        header = panel('bar')
        self.header = header
        header.setFixedHeight(45)
        header.installEventFilter(self)
        top = layout(header, True, spacing=7)
        top.setContentsMargins(12, 0, 10, 0)
        mark = QLabel()
        mark.setPixmap(logo(28))
        top.addWidget(mark)
        top.addWidget(label('巅峰看板', 17, bold=True))
        top.addSpacing(15)
        self.badge = label('', 12, AQUA, True)
        self.badge.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        top.addWidget(self.badge,1)
        top.addWidget(button('新一局', self.reset))
        self.save = button('导出记录', self.export)
        top.addWidget(self.save)
        more = button('更多')
        options = QMenu(more)
        self.correct_me = options.addAction('校对我方名称', lambda: self.correct('me'))
        self.correct_enemy = options.addAction('校对对方名称', lambda: self.correct('enemy'))
        options.addSeparator()
        options.addAction('导入对战截图', self.open_image)
        options.addAction('BP 建议', self.open_draft)
        options.addAction('巅峰文字模拟器', self.open_pvp)
        options.addAction('圣皇实战对照', self.open_reference)
        options.addAction('离线核对与工具', lambda: self.launch('--menu'))
        options.addAction('打开网页版 · 录屏与校对', lambda: self.launch('--web'))
        options.addSeparator()
        options.addAction('使用说明', self.help)
        options.addAction('非商业使用许可', self.license_info)
        more.setMenu(options)
        top.addWidget(more)
        top.addSpacing(8)
        self.full = button('全屏  F11', self.toggle_fullscreen, 'flat')
        top.addWidget(self.full)
        top.addWidget(button('最小化', self.showMinimized, 'flat'))
        top.addWidget(button('退出', self.close, 'close'))
        root.addWidget(header)
        body = layout(horizontal=True, margin=0, spacing=0)
        root.addLayout(body, 1)
        left = layout(spacing=0)
        body.addLayout(left, 1)
        self.stage = Stage()
        left.addWidget(self.stage, 1)
        center = layout(self.stage)
        center.addStretch()
        self.welcome = QWidget()
        mid = layout(self.welcome, spacing=11)
        center.addWidget(self.welcome, 0, CENTER)
        center.addStretch()
        sign = QLabel()
        sign.setPixmap(logo(57))
        mid.addWidget(sign, 0, CENTER)
        self.title = label('查找赛尔号窗口', 24, bold=True)
        self.hint = label('', 13, '#b5c8d3')
        mid.addWidget(self.title, 0, CENTER)
        mid.addWidget(self.hint, 0, CENTER)
        self.picker = QComboBox()
        self.picker.setFixedWidth(344)
        self.picker.currentIndexChanged.connect(self._selection)
        mid.addWidget(self.picker, 0, CENTER)
        mid.addSpacing(5)
        self.connect_game = button('接入游戏', self.attach, 'primary')
        self.connect_game.setMinimumWidth(142)
        go = layout(horizontal=True, spacing=10)
        go.addStretch()
        go.addWidget(self.connect_game)
        importer = button('导入截图', self.open_image)
        importer.setMinimumHeight(24)
        go.addWidget(importer)
        go.addStretch()
        mid.addLayout(go)
        toolbar = layout(horizontal=True, spacing=3)
        self.message = label('等待接入', 12, DIM)
        self.message.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.message.setWordWrap(True)
        self.message.setMinimumHeight(24)
        self.delay = label('', 12, AQUA)
        self.delay.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.rate = QComboBox()
        self.rate.setObjectName('compact')
        for name, interval in [('快速', 100), ('均衡', 200), ('省电', 500)]:
            self.rate.addItem(name, interval)
        self.rate.setToolTip('快速 100 ms，均衡 200 ms，省电 500 ms。忙时跳过旧帧。')
        self.rate.currentIndexChanged.connect(lambda: self.tick.setInterval(self.rate.currentData()))
        toolbar.addWidget(self.rate)
        self.pause_btn = button('暂停', self.toggle_pause, 'flat')
        self.align_btn = button('重新贴合', self._arrange, 'flat')
        self.stop_btn = button('断开', self.disconnect_game, 'flat')
        for b in (self.pause_btn, self.align_btn, self.stop_btn):
            b.setObjectName('compact')
            toolbar.addWidget(b)
        self.rosters = panel('teams')
        row = layout(self.rosters, True, margin=7, spacing=4)
        self.teams = [Team(True), Team(False)]
        self.teams[0].edit.connect(lambda i:self.correct('me',i))
        self.teams[1].edit.connect(lambda i:self.correct('enemy',i))
        self.seen = TeamCount()
        self.seen.setFixedWidth(56)
        row.addWidget(self.teams[0], 1)
        row.addWidget(self.seen)
        row.addWidget(self.teams[1], 1)
        self.rosters.setFixedHeight(160)
        left.addWidget(self.rosters)
        self.rail = QScrollArea()
        self.rail.setWidgetResizable(True)
        self.rail.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rail.setFixedWidth(384)
        body.addWidget(self.rail)
        contents = QWidget()
        contents.setObjectName('rail')
        self.rail.setWidget(contents)
        column = layout(contents,margin=14,spacing=7)
        self.score = Score()
        column.addWidget(self.score,5)
        column.addWidget(panel('hairline'))
        buttons = layout(horizontal=True,spacing=6)
        self.loss_btn = button('核对扣血',self.correct_loss,'compact')
        buttons.addWidget(self.loss_btn,1)
        self.state_btn = button('标记状态',self.mark_state,'compact')
        buttons.addWidget(self.state_btn,1)
        buttons.addWidget(button('实战对照',self.open_reference,'compact'),1)
        column.addLayout(buttons)
        column.addWidget(panel('hairline'))
        log_title = layout(horizontal=True)
        log_title.addWidget(label('回合记录', 16, bold=True))
        log_title.addStretch()
        self.count = label('0 条', 12, DIM)
        log_title.addWidget(self.count)
        column.addLayout(log_title)
        self.empty = label('等待首个回合',13,DIM)
        self.empty.setAlignment(CENTER)
        column.addWidget(self.empty,5)
        self.log = QListWidget()
        self.log.setItemDelegate(Events(self.log))
        self.log.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.log.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.log.setMinimumHeight(55)
        self.log.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.log.setStyleSheet('QListWidget{background:transparent;border:0;}')
        self.log.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        column.addWidget(self.log,5)
        column.addWidget(panel('hairline'))
        column.addWidget(self.message)
        column.addWidget(self.delay)
        column.addLayout(toolbar)
        self._controls()

    def _controls(self):
        live = self.target is not None
        active = live or self.stage.picture is not None
        self.pause_btn.setVisible(live)
        self.rate.setVisible(live)
        self.delay.setVisible(live)
        self.align_btn.setVisible(live)
        self.stop_btn.setVisible(active)
        self.pause_btn.setText('继续' if self.paused else '暂停')
        self.stop_btn.setText('断开' if live else '关闭截图')
        self.welcome.setVisible(not active)
        self.stage.occupied = active
        self.stage.update()
        if live:
            state = '已暂停' if self.paused else ('实时对战' if self.bounds else '等待窗口')
            size = '   ·   %d × %d' % self.client_size if self.client_size else ''
            self.badge.setText('●   ' + state + size)
        elif active:
            self.badge.setText('●   截图识别')
        self.score.state = state if live else '截图识别' if active else '保留记录' if self.session.last else '等待接入'
        self.score.update()

    def status(self, message, color=DIM):
        style = f'font-size:12px;color:{color}'
        if self.message.text() != message:
            self.message.setText(message)
            self.message.setToolTip(message)
        if self.message.styleSheet() != style:
            self.message.setStyleSheet(style)

    def check_game(self):
        if self.target:
            if not self.arrange_timer.isActive():
                try:
                    self._track_window()
                except OSError as error:
                    if self.target and not self.target.alive():
                        self.disconnect_game()
                        self.status('游戏窗口已关闭或切换了标签。', GOLD)
                    else:
                        self._suspend_window(str(error))
            return
        if self.stage.picture or self.picker.view().isVisible():
            return
        try:
            choices = dock.candidates()
            state = 'ok' if choices else windows.detect()['state']
        except OSError:
            choices, state = [], 'error'
        previous = self.picker.currentData()
        self.picker.blockSignals(True)
        self.picker.clear()
        for item in choices:
            prefix = '最小化  ·  ' if item['minimized'] else ''
            self.picker.addItem(prefix + item['title'][:58], item['hwnd'])
            if item['minimized']:
                self.picker.model().item(self.picker.count()-1).setEnabled(False)
        enabled = [item['hwnd'] for item in choices if not item['minimized']]
        if enabled:
            self.picker.setCurrentIndex(self.picker.findData(previous if previous in enabled else enabled[0]))
        self.picker.blockSignals(False)
        self.picker.setVisible(len(choices) > 1)
        self.connect_game.setEnabled(bool(enabled))
        if enabled:
            self.title.setText('已找到赛尔号窗口' if len(choices) == 1 else '选择正在对战的窗口')
            self.hint.setText('接入后可在左上角直接操作游戏，断开时恢复原位')
        elif choices:
            self.title.setText('游戏已最小化')
            self.hint.setText('请还原赛尔号窗口，再接入游戏')
        elif state == 'error':
            self.title.setText('窗口检测暂不可用')
            self.hint.setText('正在重试，也可以导入本地截图')
        else:
            self.title.setText('等待进入游戏' if state == 'launcher' else '等待赛尔号窗口')
            self.hint.setText('已检测到登录器，请先进入游戏' if state == 'launcher' else '启动游戏后会自动检测，也可以导入一张对战截图')
        self.badge.setText('●   可以接入' if enabled else '○   等待接入')

    def _selection(self, index):
        if index >= 0:
            self.connect_game.setEnabled(self.picker.model().item(index).isEnabled())

    def eventFilter(self, obj, event):
        if obj is self.header and event.type() == QEvent.Type.MouseButtonPress and not self.isFullScreen():
            self.windowHandle().startSystemMove()
        return super().eventFilter(obj, event)

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.cover.release()
            self.showNormal()
            self.resize(self.screen().availableGeometry().size() * .90)
            self.move(self.screen().availableGeometry().center() - self.rect().center())
        else:
            self.showFullScreen()

    def _escape(self):
        if self.isFullScreen():
            self.toggle_fullscreen()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.rail.setFixedWidth(max(276, round(self.width()*.249)))
        self.rosters.setFixedHeight(max(106, round(self.height()*.185)))
        self.seen.setFixedWidth(min(95,max(40,round(self.width()*.041))))
        self.full.setText('退出全屏  F11' if self.isFullScreen() else '全屏  F11')
        self._defer_layout()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._defer_layout()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized() and self.target:
            self.disconnect_game()
        if event.type() in (QEvent.Type.ActivationChange, QEvent.Type.WindowStateChange) and getattr(self, 'target', None):
            QTimer.singleShot(0, self._sync_cover)

    def _sync_cover(self):
        if (self.target and self.bounds and self.isFullScreen() and self.isVisible()
                and not self.closing and not self.isMinimized()):
            if not self.cover_timer.isActive():
                self.cover_timer.start()
            self.cover.sync(int(self.winId()), self.target.hwnd)
        else:
            self.cover_timer.stop()
            self.cover.release()

    def _invalidate(self):
        self.generation += 1
        self._missed_tick = False
        self.session.interrupt()

    def _defer_layout(self):
        if self.target and not self.closing:
            self._invalidate()
            self.clearMask()
            self.bounds = self.client_size = self.pending_geometry = None
            self._sync_cover()
            self.arrange_timer.start()

    def attach(self):
        handle = self.picker.currentData()
        if not handle or self.target:
            return
        try:
            self.target = dock.Dock(handle)
        except OSError as error:
            self.status(str(error), GOLD)
            self.check_game()
            return
        self.discovery.setInterval(200)
        self._controls()
        self._defer_layout()

    def _stage_geometry(self):
        area = QRect(self.stage.mapTo(self, QPoint(0, 0)), self.stage.size())
        return area, _origin(self), self.devicePixelRatioF()

    def _suspend_window(self, reason):
        # Losing the game temporarily must not change the user's pause setting.
        if self.bounds is None and not self.pending_geometry and self.message.text() == reason:
            return
        if self.bounds:
            self._invalidate()
            self.clearMask()
        self.bounds = self.client_size = self.pending_geometry = None
        self._sync_cover()
        self.delay.clear()
        self._controls()
        self.status(reason, GOLD)

    def _track_window(self):
        bounds, size = self.target.geometry()
        if (bounds, size) == (self.bounds, self.client_size):
            return
        area, origin, ratio = self._stage_geometry()
        x, y, w, h = _physical_area(area, origin, ratio)
        a, b, width, height = bounds
        if abs(a-x) <= 2 and abs(b-y) <= 2 and width <= w+2 and height <= h+2:
            # An in-place resolution change only needs a new cutout. Do not
            # resize or raise the game while the user is adjusting it.
            hole = _cutout(bounds, area, origin, ratio)
            self._apply_window(hole, bounds, size)
        elif self.pending_geometry == (bounds, size):
            self._arrange(preserve_size=True)
        else:
            # Wait for two equal samples before moving a dragged window back.
            self._suspend_window('检测到游戏窗口变化，正在自动贴合…')
            self.pending_geometry = bounds, size

    def _apply_window(self, hole, bounds, size):
        self._invalidate()
        self.pending_geometry = None
        self.bounds, self.client_size = bounds, size
        self.setMask(QRegion(self.rect()).subtracted(QRegion(hole)))
        self._sync_cover()
        self._controls()
        self.status('已接入，等待战斗画面' if not self.paused else '已贴合，点击「继续」恢复识别', AQUA)

    def _arrange(self, *, preserve_size=False):
        if not self.target or self.closing or self.isMinimized():
            return
        self.arrange_timer.stop()
        try:
            area, origin, ratio = self._stage_geometry()
            hole, placed = placement(self.target, area, origin, ratio, preserve_size=preserve_size)
            bounds, size = self.target.geometry()
            if bounds != placed:
                hole = _cutout(bounds, area, origin, ratio)
            self._apply_window(hole, bounds, size)
        except dock.WindowUnavailable as error:
            self._suspend_window(str(error))
        except OSError as error:
            self.disconnect_game()
            self.status(str(error), GOLD)

    def disconnect_game(self):
        self.arrange_timer.stop()
        self.discovery.setInterval(1200)
        self._invalidate()
        self.clearMask()
        target, self.target = self.target, None
        self._sync_cover()
        self.bounds = self.client_size = self.pending_geometry = None
        self.stage.picture = None
        self.paused = False
        self.delay.clear()
        self._controls()
        self.status('已断开，保留本局记录。')
        if target:
            try:
                target.restore()
            except OSError:
                self.status('游戏窗口未能恢复原位，请手动调整。', GOLD)
        if not self.closing:
            self.check_game()

    def toggle_pause(self):
        self._invalidate()
        self.paused = not self.paused
        if not self.paused and not self.bounds:
            self._arrange()
            return
        self._controls()
        self.status('已暂停识别，游戏仍可操作' if self.paused else '正在识别')

    def _sample(self):
        if self.target and self.bounds and not self.paused and not self.isMinimized():
            if self.busy:
                self._missed_tick = True
            else:
                self._submit(None)

    def _submit(self, image):
        if self.busy or self.closing:
            return
        self.busy = True
        token = self.generation
        source = 'image' if image is not None else 'live'
        future = self.worker.submit(_read, self.ocr, self.target, image)
        future.add_done_callback(lambda f: self.completed.emit(f, token, source))

    def _finish(self, future, token, source):
        self.busy = False
        missed_tick, self._missed_tick = self._missed_tick, False
        if token != self.generation or self.closing:
            return
        try:
            data, pics, capture_ms, ocr_ms, cached = future.result()
        except Exception as error:
            self.session.interrupt()
            self.delay.clear()
            self.status(str(error), GOLD)
            if isinstance(error, RuntimeError) and self.target:
                self.paused = True
                self._controls()
            return
        self.delay.setText(f'采集 {capture_ms} ms   ·   ' + ('画面未变' if cached else f'OCR {ocr_ms} ms'))
        state = self.session.push(data, pics, source)
        if state == 'restart':
            self.paused = bool(self.target)
            self.status('回合倒退，请检查是否要开始新一局。', GOLD)
            self._controls()
        elif state == 'invalid':
            self.status('等待战斗画面，请确保名称、血条和回合可见。', GOLD)
        elif state == 'pending':
            self.status('正在核对变化…')
            # A slow first read can span several ticks. Take one fresh frame
            # for confirmation, then count the normal interval from here.
            if missed_tick and source == 'live' and self.tick.isActive():
                self.tick.start()
                self._sample()
        else:
            row = self.session.last
            uncertain = any(item.get('source') not in ('ocr','manual') for item in [row['me'],row['enemy']])
            if row['enemy'].get('estimate_state') == 'conflict':
                self.status('扣血记录有冲突，请核对扣血',GOLD)
            elif row['me'].get('slot_pending') and row['enemy'].get('slot_pending'):
                self.status('双方名称待确认，请在「更多」中分别校对',GOLD)
            elif row['me'].get('slot_pending'):
                self.status('暂未入队，可在「更多 → 校对我方名称」确认',GOLD)
            elif row['enemy'].get('slot_pending'):
                self.status('暂未入队，可在「更多 → 校对对方名称」确认',GOLD)
            elif any(p.get('name') and not p.get('slot') for p in (row['me'],row['enemy'])):
                self.status('阵容已满，请校对名称或开始新一局',GOLD)
            elif row['enemy'].get('percent_conflict'):
                self.status('对方百分比读数冲突，等待清晰画面', GOLD)
            elif row.get('enemy_drop', {}).get('state') == 'weak':
                self.status('百分比变化不足，本笔扣血未用于估血', GOLD)
            elif uncertain:
                self.status('点击头像可校对精灵名称',GOLD)
            else:
                self.status('双方名称已确认，正在记录' if self.target else '双方名称已确认',AQUA)
            if state in ('added','updated'):
                self._render()
            else:
                self._portraits(photos_only=True)

    def _portraits(self, *, photos_only=False):
        for team, side in zip(self.teams, ('me', 'enemy')):
            pet = self.session.last[side] if self.session.last else {}
            current = pet.get('slot')
            photo = self.session.teams[side].get(pet['name']) if current else None
            # OCR excludes portraits. Compare the actual crops, even on a cache hit.
            if photos_only and photo == self._active_photos.get(side):
                continue
            self._active_photos[side] = photo
            team.refresh(self.session.slots[side],self.session.teams[side],current)
        if not photos_only:
            self.seen.counts = tuple(len(t) for t in self.session.teams.values())
            self.seen.update()

    def _render(self):
        last = self.session.last
        if getattr(self, 'ref_view', None) and self.ref_view.isVisible():
            from .reference import current
            self.ref_view.refresh(current(last))
        self.save.setEnabled(bool(last))
        self.correct_me.setEnabled(bool(last and last['me'].get('name')))
        self.correct_enemy.setEnabled(bool(last and last['enemy'].get('name')))
        self.loss_btn.setEnabled(any(r.get('enemy_drop') for r in self.session.rows))
        self.state_btn.setEnabled(bool(last and any(last[s].get('slot') and last[s].get('pct') != 0
                                                    for s in ('me','enemy'))))
        self.score.refresh(self.session)
        self._portraits()
        self.log.clear()
        self.log.setVisible(bool(last))
        self.empty.setVisible(not last)
        turns = self.session.turns()
        self.count.setText(f'{len(turns)} 回合')
        for turn in list(turns)[-100:][::-1]:
            item = QListWidgetItem()
            Events.populate(item, turn, turns[turn])
            self.log.addItem(item)

    def mark_state(self):
        if not self.state_btn.isEnabled():
            return
        self._invalidate()
        paused,self.paused = self.paused,True
        try:
            dialog = StateDialog(self,self.session.last)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                for side,value in dialog.values().items():
                    self.session.mark_state(side,value)
                self._render()
                self.status('本回合状态已更新',AQUA)
            dialog.deleteLater()
        finally:
            self.paused = paused if self.target else False
            self._controls()

    def correct_loss(self):
        if not self.loss_btn.isEnabled():
            return
        self._invalidate()
        paused,self.paused = self.paused,True
        try:
            dialog = LossDialog(self,self.session.rows)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                value = None if dialog.discard else dialog.loss.value()
                row = dialog.selected()
                ok = self.session.set_loss(row,value)
                self._render()
                if row['enemy_drop']['state'] == 'weak':
                    self.status('百分比变化不足，本笔扣血未用于估血', GOLD)
                elif ok:
                    self.status('已更新扣血记录',AQUA)
                else:
                    self.status('扣血记录有冲突，已暂停估算',GOLD)
            dialog.deleteLater()
        finally:
            self.paused = paused if self.target else False
            self._controls()

    def correct(self, side, index=None):
        if not self.session.last:
            return
        pet = self.session.last[side] if index is None else self.session.slots[side][index]
        if not pet or not pet.get('name'):
            return
        original = pet['name']
        choices = [original] + [n for n in reader.roster() if n != original]
        self._invalidate()
        paused, self.paused = self.paused, True
        try:
            scope = '相同的识别原文' if pet.get('source') == 'matched' else '同名记录'
            name, ok = QInputDialog.getItem(self, '校对精灵名称',
                f"识别原文  {pet.get('raw_name') or original}\n只校正本局同一方的{scope}，可直接输入名称。",
                choices, 0, True)
            name = name.strip()
            if ok and 0 < len(name) <= 20:
                if self.session.correct(side, name, index):
                    self._render()
                    self.status(f'已校对为「{name}」',AQUA)
                else:
                    self.status('阵容已满，请选已有成员或先校对重复的格子',GOLD)
        finally:
            self.paused = paused if self.target else False
            self._controls()

    def reset(self):
        if self.session.last and QMessageBox.question(self, '新一局', '清空当前对局记录和已见阵容？') != QMessageBox.StandardButton.Yes:
            return
        self._invalidate()
        self.session.clear()
        self._render()
        if self.stage.picture:
            self.disconnect_game()
        self.paused = False
        self._controls()
        self.status('已开始新一局')

    def open_image(self):
        name, _ = QFileDialog.getOpenFileName(self, '选择游戏截图', '', '游戏截图 (*.jpg *.jpeg *.png *.webp *.bmp)')
        if not name:
            return
        try:
            with Image.open(name) as im:
                if im.width * im.height > 32000000 or min(im.size) < 180:
                    raise ValueError('请使用完整的游戏截图，最大 3200 万像素。')
                image = ImageOps.exif_transpose(im).convert('RGB')
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.status(str(error), GOLD)
            return
        self.disconnect_game()
        self.stage.picture = pixels(image)
        self._controls()
        self.status('正在识别截图…')
        self._queue_image(image, self.generation)

    def _queue_image(self, image, token):
        if token != self.generation:
            return
        if self.busy:
            QTimer.singleShot(50, lambda: self._queue_image(image, token))
        else:
            self._submit(image)

    def export(self):
        name, _ = QFileDialog.getSaveFileName(self, '导出对局',
            datetime.now().strftime('战局-%Y%m%d-%H%M%S.jsonl'), '对局记录 (*.jsonl)')
        if name:
            try:
                with Path(name).open('w', encoding='utf-8') as out:
                    for row in self.session.rows:
                        print(json.dumps(row, ensure_ascii=False, allow_nan=False), file=out)
                QMessageBox.information(self, '已导出', '已保存记录，文件不含截图或头像。')
            except OSError as error:
                QMessageBox.warning(self, '无法保存', str(error))

    def open_reference(self):
        from .reference import current, open_view
        open_view(self, current(self.session.last))

    def open_draft(self):
        from .draft_panel import DraftPanel
        if not getattr(self, 'draft_view', None):
            self.draft_view = DraftPanel(self)
            self.draft_view.setWindowFlag(Qt.WindowType.Window)
        self.draft_view.showNormal()
        self.draft_view.raise_()
        self.draft_view.activateWindow()

    def open_pvp(self):
        from .text_arena import Arena
        if not getattr(self, 'arena_view', None):
            try:
                self.arena_view = Arena(self)
            except (ValueError, TypeError, KeyError, OSError) as exc:
                QMessageBox.warning(self, '无法打开文字模拟器', str(exc))
                return
        self.arena_view.showNormal()
        self.arena_view.raise_()
        self.arena_view.activateWindow()

    def launch(self, mode):
        cmd = [sys.executable]
        if not getattr(sys, 'frozen', False):
            cmd.append(str(Path(__file__).resolve().parents[1]/'windows_app.py'))
        # The console application must outlive the GUI's temporary bundle.
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
        subprocess.Popen([*cmd, mode], env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)

    def license_info(self):
        box = QMessageBox(self)
        box.setWindowTitle('非商业使用许可')
        box.setText('赛尔号文字模拟器与对局助手  ·  仅限非商业使用')
        box.setInformativeText('© 2026 Yozakur4 及相应贡献者。第三方内容依各自授权使用。展开下方详情查看许可全文。')
        box.setDetailedText((Path(__file__).resolve().parents[1] / 'LICENSE').read_text(encoding='utf8'))
        box.exec()

    def help(self):
        QMessageBox.information(self, '使用说明',
            '先把游戏切换到窗口模式，再点击「接入游戏」。左上方为实际游戏窗口，可以直接操作。'
            '接入后自动检测游戏画面尺寸，顶部显示当前分辨率。最小化游戏后，还原即可继续。'
            '在看板内按 F11 切换全屏，断开或退出时恢复原位置。\n\n'
            '按血条上方名字区分精灵，双方各六格。换回同一只会更新原位置，点击头像可校对姓名。'
            '中间是双方已见数量。新对局请点「新一局」。技能栏读数随「导出记录」保存。'
            '右侧三条指示名称、血条和技能次数的读取情况。用「标记状态」手动确认本回合双方受控或免控。\n\n'
            '出手记录只看双方技能横幅，按观察顺序显示。近似匹配标为「待核」，悬停可查看精灵名和识别原文。'
            '技能次数变化不会生成出手记录。\n\n'
            '每回合我方和对方各占一行。红、粉、白色负数分别表示红伤、粉伤和真实伤害。'
            '绿色正数表示回复，只有百分比回升时显示绿色「回复」。灰色负数是未分色的净扣血，↓ 表示仅观察到下降。'
            '悬停可看每段数值。飘字合计可能与实际净扣血不同。\n\n'
            '对方默认显示百分比。单次扣血飘字连续确认后，结合前后百分比估算体力，≈ 表示估值。'
            '悬停头像查看范围。漏读、混合伤害或记录冲突时，点「核对扣血」补录或撤销。'
            '请保持名称、回合、血条和技能栏完整可见。\n\n'
            '「更多」中的「BP 建议」可手动填入禁选和候选，查看首发与补位依据。排序分不代表胜率。'
            '「巅峰文字模拟器」可离线组队、选招、回退或保存回放。'
            '点击「可视化推演」可分阶段观看本局、规则 4 示例或当前阵容的固定动作演示。'
            '「实战对照」可查归山老犬的出招片段和局部核对结果。'
            '也可以导入截图、打开离线工具菜单，或使用网页版导入录屏并校对。')

    def closeEvent(self, event):
        self.closing = True
        self.tick.stop()
        self.discovery.stop()
        self.disconnect_game()
        self.worker.submit(self.ocr.close)
        self.worker.shutdown(wait=True)
        super().closeEvent(event)


def run():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setStyleSheet(STYLE)
    window = Board()
    window.showFullScreen()
    return app.exec()
