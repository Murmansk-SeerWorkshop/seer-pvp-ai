"""Manual, offline BP suggestions. No match, replay, or capture state is read."""
from html import escape
import re

from PySide6.QtCore import QStringListModel, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QCompleter,
                               QGridLayout, QLineEdit, QPlainTextEdit, QSpinBox,
                               QTabBar, QTableWidget, QTableWidgetItem, QTextBrowser, QWidget)

from pvp.catalog import data
from pvp.draft import DraftState, SEASON, parse_ids, recommend
from .panels import AQUA, DIM, GOLD, STYLE, button, label, layout

EXTRA = """
QWidget#draft { background:#0c111a; }
QTabBar::tab { padding:9px 10px; color:#a3b8cd; border-bottom:2px solid #293544; }
QTabBar::tab:selected { color:#53e1bf; border-color:#53e1bf; }
QHeaderView::section { border:0; color:#a3b8cd; background:#202d3d; padding:7px; }
QHeaderView { background:#101823; }
QTableWidget, QPlainTextEdit, QTextBrowser, QListView {
    background:#101823; alternate-background-color:#151f2c;
    selection-background-color:#21423f; selection-color:#edfcfa;
    border:1px solid #293647; border-radius:7px; padding:6px; }
QPlainTextEdit { padding:9px; font-size:14px; }
"""
FIELDS = {
    'ours': ('我方已选', '如 4950 混元天尊'),
    'theirs': ('对方已选', '仅填写已锁定的精灵'),
    'banned': ('全局已禁', '双方均不可用'),
    'available': ('我方可选', '留空按全池考虑'),
    'revealed': ('对方展示', '留空仅列禁用关注榜'),
}


class _Names(QCompleter):
    """Complete only the entry at the cursor, preserving its neighbors."""
    # Qt can query a completion before the user has entered a prefix.
    before = after = ''

    def splitPath(self, path):
        cursor = self.widget().cursorPosition()
        left = re.search(r'[^\s,，、]*\Z', path[:cursor])
        right = re.match(r'[^\s,，、]*', path[cursor:])
        self.before = path[:left.start()]
        self.after = path[cursor + right.end():]
        return [left[0] + right[0]]

    def pathFromIndex(self, index):
        return self.before + index.data().split('  ')[0] + self.after


class DraftPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('离线 BP 建议')
        self.setObjectName('draft')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(STYLE + EXTRA)
        self.resize(860, 580)
        self.saved = {}
        self.names = QStringListModel(self)
        box = layout(self, margin=16, spacing=12)
        top = layout(horizontal=True)
        box.addLayout(top)
        top.addWidget(label('离线 BP 建议', 19, bold=True))
        hint = label('本地双榜与配招评分不代表胜率。参考阵容未执行禁用建议。', 13, DIM)
        hint.setWordWrap(True)
        top.addWidget(hint, 1)
        self.pool = QComboBox()
        self.pool.addItem('标准池 · 24 只', False)
        self.pool.addItem('试验池 · 242 只', True)
        self.pool.setToolTip('两个池分别保留输入的名单')
        top.addWidget(self.pool)

        body = layout(horizontal=True, spacing=16)
        box.addLayout(body, 1)
        left, right = layout(), layout()
        body.addLayout(left, 3)
        body.addLayout(right, 5)
        left.addWidget(label('填编号或全名，用空格或逗号分隔。', 13, DIM))
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.setSpacing(7)
        left.addLayout(grid)
        self.fields = {}
        for i, (key, (title, hint)) in enumerate(FIELDS.items()):
            field = self.fields[key] = QLineEdit()
            field.setAccessibleName(title)
            field.setPlaceholderText(hint)
            field.setClearButtonEnabled(True)
            completer = _Names(self.names, field)
            completer.setFilterMode(Qt.MatchFlag.MatchContains)
            field.setCompleter(completer)
            grid.addWidget(label(title), i, 0)
            grid.addWidget(field, i, 1)
            field.returnPressed.connect(self.refresh)
            field.textChanged.connect(self.invalidate)
        self.season = QComboBox()
        self.season.setAccessibleName('赛季分组')
        self.season.addItem('不套用赛季分组', None)
        self.season.addItem(f'快照 · {SEASON}', SEASON)
        grid.addWidget(label('赛季分组'), len(FIELDS), 0)
        grid.addWidget(self.season, len(FIELDS), 1)
        options = layout(horizontal=True)
        left.addLayout(options)
        options.addWidget(label('每方人数'))
        self.team_size = QSpinBox()
        self.team_size.setAccessibleName('每方人数')
        self.team_size.setRange(1, 6)
        self.team_size.setValue(6)
        options.addWidget(self.team_size)
        options.addStretch()
        self.mirror = QCheckBox('允许双方同名')
        options.addWidget(self.mirror)
        actions = layout(horizontal=True)
        left.addLayout(actions)
        actions.addWidget(button('清空名单', self.clear_lists, 'flat'))
        self.analyze = button('更新建议', self.refresh, 'primary')
        actions.addWidget(self.analyze, 1)
        left.addWidget(label('规则与局限', 14, bold=True))
        self.notes = QTextBrowser()
        self.notes.setAccessibleName('规则与局限')
        left.addWidget(self.notes, 1)

        self.status = label('', 14, GOLD, True)
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        right.addWidget(self.status)
        self.tabs = QTabBar()
        for title in ('禁用关注', '首发排名', '选人排名', '补齐顺序'):
            self.tabs.addTab(title)
        right.addWidget(self.tabs)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(('精灵与编号', '排序分', '依据摘要'))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 184)
        self.table.setColumnWidth(1, 70)
        right.addWidget(self.table, 3)
        right.addWidget(label('推荐依据   ·   选择上方精灵查看详情', 13, DIM))
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setAccessibleName('推荐依据')
        right.addWidget(self.details, 2)

        self.pool.currentIndexChanged.connect(self.switch_pool)
        self.team_size.valueChanged.connect(self.invalidate)
        self.season.currentIndexChanged.connect(self.invalidate)
        self.mirror.toggled.connect(self.invalidate)
        self.tabs.currentChanged.connect(self.render_table)
        self.table.currentCellChanged.connect(self.explain)
        self.switch_pool()

    def switch_pool(self):
        trial = self.pool.currentData()
        self.saved[not trial] = {k: q.text() for k, q in self.fields.items()}
        self.names.setStringList([])
        for key, field in self.fields.items():
            field.setText(self.saved.get(trial, {}).get(key, ''))
        self.refresh()

    def clear_lists(self):
        for field in self.fields.values():
            field.clear()
        self.refresh()

    def state(self):
        trial = self.pool.currentData()
        ids = {}
        for key, field in self.fields.items():
            text = field.text().strip()
            if not text and key in ('available', 'revealed'):
                ids[key] = None
                continue
            try:
                ids[key] = parse_ids(text, experimental=trial)
            except ValueError as exc:
                raise ValueError(f'{FIELDS[key][0]} · {exc}') from exc
        return DraftState(**ids, experimental=trial, team_size=self.team_size.value(),
                          season=self.season.currentData(), allow_mirror=self.mirror.isChecked())

    def invalidate(self):
        self.result = None
        self.items = ()
        self.table.setRowCount(0)
        self.details.clear()
        self.notes.clear()
        self.status.setText('输入已变更，按回车或点击「更新建议」。')

    def refresh(self):
        self.invalidate()
        try:
            rows = data(experimental=self.pool.currentData())
            if not self.names.rowCount():
                self.names.setStringList([f"{r['name']}  {uid}" for uid, r in rows.items()])
            state = self.state()
            report = recommend(state)
        except (ValueError, OSError) as exc:
            self.status.setText('请核对输入或数据')
            self.notes.setPlainText(f'{exc}\n\n输入编号或部分名称后，可在补全列表中选择精灵。')
            return
        self.result = report
        self.tabs.setTabText(0, '禁用关注' if state.revealed is None else '禁用排名')
        team = [rows[uid]['name'] for uid in report.team]
        title = '参考阵容' if report.complete else '阵容不足'
        names = '、'.join(team[:3])
        if len(team) > 3:
            names += '\n' + '、'.join(team[3:])
        self.status.setText(f'{title}  {len(team)}/{state.team_size}   {names}')
        self.notes.setHtml('<br>'.join(
            f'<span style="color:{GOLD}">{escape(w)}</span>'
            if any(term in w for term in ('试验', '赛季', '不足', '无可禁')) else escape(w)
            for w in report.warnings))
        self.render_table()

    def render_table(self):
        r = self.result
        if r is None:
            return
        self.table.setRowCount(0)
        tab = self.tabs.currentIndex()
        self.table.horizontalHeaderItem(1).setText('当步分' if tab == 3 else '排序分')
        self.items = (r.bans, r.leads, r.picks, r.completion)[tab]
        self.table.setRowCount(len(self.items))
        for i, item in enumerate(self.items):
            for j, value in enumerate((f'{item.name}  {item.uid}', f'{item.score:.2f}', item.reasons[0])):
                cell = QTableWidgetItem(value)
                cell.setToolTip(value)
                if j == 1:
                    cell.setForeground(QColor(AQUA))
                self.table.setItem(i, j, cell)
        if self.items:
            self.table.setCurrentCell(0, 0)
        else:
            self.details.setPlainText('当前条件下没有可推荐的精灵。')

    def explain(self, index):
        if index >= 0:
            item = self.items[index]
            self.details.setPlainText('\n'.join([f'{item.name}  ·  {item.element}', *item.reasons]))


if __name__ == '__main__':
    import sys
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    panel = DraftPanel()
    panel.show()
    sys.exit(app.exec())
