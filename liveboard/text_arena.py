"""Offline simulator dialog. Does not import capture code or interact with a game window."""
import json
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout,
                               QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit, QSpinBox)
from pvp import equipment, items as supplies, session, text_session
from pvp.catalog import data, loadout, NAMES, profile, skill
from pvp.session import Match, LABELS, describe, outcome, summary
from pvp.state import CURRENT_RULES, Unit
from pvp.trace import details
from .panels import AQUA, DIM, GOLD, ROSE, STYLE, button, label, layout, panel

EXTRA = """
QPlainTextEdit { background:#101823; color:#d3e3f0; border:1px solid #2a384a;
                 padding:10px; border-radius:9px; font-size:14px; }
QComboBox { min-height:22px; }
QLabel { background:transparent; }
QPushButton#backpack { color:#61e6c8; border:1px solid #357369; background:#163737; padding:5px 9px; }
QPushButton#backpack:hover { background:#20504c; }
QLabel#trial { background:#302817; border:1px solid #634e24; border-radius:7px;
               padding:6px 10px; color:#ffd36e; font-weight:700; }
QComboBox#pool { font-size:14px; font-weight:700; color:#edf2fa; }
"""


def member(value):
    return {'uid': value} if isinstance(value, int) else deepcopy(value)


def trial_options(enabled):
    # Keep the original setup shape (including saved JSON) in standard mode.
    return {'experimental': True} if enabled else {}


def warning_line(text):
    notice = label(text, 13, GOLD, True)
    notice.setObjectName('trial')
    return notice


def annotate(combo, index, note, detail=''):
    if note:
        combo.setItemData(index, QColor(GOLD), Qt.ItemDataRole.ForegroundRole)
    text = combo.itemText(index)
    if note and note not in text:
        text += '\n' + (detail or note)
    combo.setItemData(index, text, Qt.ItemDataRole.ToolTipRole)


def spinner(lower, upper, value):
    widget = QSpinBox()
    widget.setRange(lower, upper)
    widget.setValue(value)
    return widget


def controls(dialog, confirm):
    row = QHBoxLayout()
    row.addStretch()
    row.addWidget(button('取消', dialog.reject, 'flat'))
    row.addWidget(button(confirm, dialog.accept, 'primary'))
    return row


class Loadout(QDialog):
    def __init__(self, item, parent, *, experimental=False):
        super().__init__(parent)
        self.item = member(item)
        self.uid = self.item['uid']
        self.options = trial_options(experimental)
        self.row = row = profile(self.uid, **self.options)
        u = Unit(side=0, slot=0, **self.options, **self.item)
        self.active_soul = u.soul
        self.soul_moves = {}
        self.setWindowTitle('调整配招与面板' + (' · 试验' if experimental else ''))
        box = layout(self, margin=16, spacing=9)
        box.addWidget(label(row['name']+'  ·  '+row['element'], 19, AQUA, True))
        if experimental:
            from pvp.trial import skill_detail, skill_note, soul_note
            self.resize(736, 488)
            box.addWidget(warning_line('试验配招   ·   模拟时会跳过金色标记的效果。悬停在技能上可查看缺失项。'))
        if len(u.pp) == 4:
            box.addWidget(label('这只精灵没有第五技能。', 13, DIM))
        grid = QGridLayout()
        grid.setSpacing(7)
        grid.setColumnStretch(1, 4)
        if experimental:
            grid.setColumnStretch(2, 3)
        box.addLayout(grid)
        self.soul = QComboBox()
        for entry in row['souls']:
            self.soul.addItem(f"{entry['name']}    {entry['id']}", entry['id'])
            if experimental:
                annotate(self.soul, self.soul.count()-1, soul_note(self.uid, entry['id']))
        if row['souls']:
            self.soul.setCurrentIndex(self.soul.findData(u.soul))
        else:
            self.soul.addItem('无魂印', None)
            self.soul.setEnabled(False)
        self.soul_note = self.add_row(grid, 0, '魂印', self.soul)
        self.slots, self.move_notes = [], []
        skills = [skill(self.uid, raw['id'], **self.options) for raw in row['skills']]
        notes = {m.id: (skill_note(self.uid, m.id), skill_detail(self.uid, m.id))
                 for m in skills} if experimental else {}
        for i, mid in enumerate(u.pp):
            select = QComboBox()
            for m in skills:
                if m.fifth == (i == 4):
                    kind = ('特攻' if m.special else '物攻') if m.attack else '属性'
                    select.addItem(f'{m.name}   ·   {kind} {m.power}    先制 {m.priority:+d}    PP {m.pp}', m.id)
                    if experimental:
                        annotate(select, select.count()-1, *notes[m.id])
            select.setCurrentIndex(select.findData(mid))
            self.slots.append(select)
            title = '第五技能' if i == 4 else f'技能 {i+1}'
            self.move_notes.append(self.add_row(grid, i+1, title, select))
        box.addWidget(label('基础面板   ·   不含全队装备，0 表示按当前配置计算', 13, DIM))
        stats = QGridLayout()
        self.stats = {}
        for i, (key, text) in enumerate(NAMES.items()):
            control = spinner(0, 99999, self.item.get('panel', {}).get(key, 0))
            self.stats[key] = control
            stats.addWidget(label(text), i//3, i%3*2)
            stats.addWidget(control, i//3, i%3*2+1)
        box.addLayout(stats)
        self.soul.currentIndexChanged.connect(self.defaults)
        if experimental:
            self.refresh_notes()
            for select in self.slots:
                select.currentIndexChanged.connect(self.refresh_notes)
        box.addLayout(controls(self, '应用配招'))

    def add_row(self, grid, n, title, select):
        grid.addWidget(label(title), n, 0)
        grid.addWidget(select, n, 1)
        if self.options:
            select.setMinimumContentsLength(15)
            select.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            note = label('', 12, GOLD)
            note.setWordWrap(True)
            grid.addWidget(note, n, 2)
            return note

    def refresh_notes(self):
        from pvp.trial import skill_note, soul_note
        self.soul_note.setText(soul_note(self.uid, self.soul.currentData()))
        self.soul.setToolTip(self.soul.currentData(Qt.ItemDataRole.ToolTipRole) or '无魂印')
        for select, note in zip(self.slots, self.move_notes):
            note.setText(skill_note(self.uid, select.currentData()))
            select.setToolTip(select.currentData(Qt.ItemDataRole.ToolTipRole))
            note.setToolTip(select.toolTip())

    def defaults(self):
        self.soul_moves[self.active_soul] = [q.currentData() for q in self.slots]
        self.active_soul = self.soul.currentData()
        moves = self.soul_moves.get(self.active_soul)
        if moves is None:
            advanced = self.active_soul is not None and self.active_soul == self.row['souls'][-1]['id']
            moves = [m.id for m in loadout(self.uid, advanced=advanced, **self.options)]
        for select, mid in zip(self.slots, moves):
            with QSignalBlocker(select):
                select.setCurrentIndex(select.findData(mid))
        if self.options:
            self.refresh_notes()

    def settings(self):
        item = {**self.item, 'moves': [q.currentData() for q in self.slots], 'soul': self.soul.currentData()}
        item['panel'] = {key: q.value() for key, q in self.stats.items() if q.value()}
        return item

    def accept(self):
        try:
            Unit(side=0, slot=0, **self.options, **self.settings())
        except ValueError as exc:
            QMessageBox.warning(self, '请检查配招', str(exc))
            return
        super().accept()


class Supplies(QDialog):
    """Edit both bags independently, without changing the current match."""
    def __init__(self, inventory, parent):
        super().__init__(parent)
        self.setWindowTitle('对战药剂')
        box = layout(self, margin=16, spacing=12)
        box.addWidget(label('每次用药占一回合，换人后沿用本队库存。', 14, bold=True))
        grid = QGridLayout()
        box.addLayout(grid)
        for col, title in enumerate(('药剂', '效果', *LABELS)):
            grid.addWidget(label(title, 13, DIM), 0, col)
        self.counts = [{}, {}]
        for row, (key, item) in enumerate(supplies.ITEMS.items(), 1):
            grid.addWidget(label(item.name, 14), row, 0)
            grid.addWidget(label(item.describe(), 13, DIM), row, 1)
            for side in (0, 1):
                q = spinner(0, item.maximum, inventory[side].get(str(key), 0))
                q.setAccessibleName(LABELS[side] + item.name)
                self.counts[side][key] = q
                grid.addWidget(q, row, side+2)
        row = QHBoxLayout()
        box.addLayout(row)
        for title, n in [('不带药', 0), ('双方各一份', 1)]:
            row.addWidget(button(title, lambda checked=False, value=n: self.set_all(value)))
        row.addStretch()
        row.addLayout(controls(self, '确定'))
        box.addWidget(label('练习数量可调。使用顺序和单局次数限制仍待实战核对。', 12, DIM))

    def set_all(self, count):
        for bag in self.counts:
            for q in bag.values():
                q.setValue(count)

    def settings(self):
        return [{str(i): q.value() for i, q in bag.items() if q.value()} for bag in self.counts]


SUIT_NAMES = {0: '无套装', 365: '银翼骑士', 387: '腐蚀者', 429: '皇御神临', 446: '天光云影',
              447: '晨曦之星', 462: '影翼裁决', 476: '圣芒佑界'}
TITLE_NAMES = {0: '无称号', 494: '星光之旅', 572: '岁业祓除', 300: '神话', 591: '星光铸就者',
               236: '齐天小圣', 272: '吉光凤羽', 493: '洛林卡之星', 564: '敌月神'}


def outfit_selector(side, title, names, bonuses, selected):
    choice = QComboBox()
    choice.setAccessibleName(f'{LABELS[side]}全队{title}')
    for code, name in names.items():
        choice.addItem(name, code)
        if code:
            flat = '  '.join(f'{NAMES[k]} +{n}' for k, n in zip(equipment.STATS, bonuses[code]) if n)
            if code == 387:
                flat = '双攻 +10%'
            desc = f'{name} · {title} {code} · ' + (flat or '无固定面板加成')
            choice.setItemData(choice.count()-1, desc, Qt.ItemDataRole.ToolTipRole)
    choice.setCurrentIndex(choice.findData(selected))
    choice.setMinimumContentsLength(2)
    choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    choice.setToolTip(f'全队共用{title}。请填写未计套装、称号和目镜的面板。')
    return choice


def backpack_button(parent):
    from .bag_store import default_path
    widget = button('我的背包', parent.edit_backpack, 'backpack')
    widget.setToolTip('管理精灵的学习力、刻印和全队装备。仅保存在本机。\n' + str(default_path()))
    return widget


def edit_backpack(parent):
    from .bag_editor import BagEditor
    from .bag_store import Backpack

    storage = Backpack()
    try:
        try:
            doc = storage.read()
        except ValueError as exc:
            saved = storage.recovery()
            if saved is None:
                raise
            choice = QMessageBox.question(
                parent, '背包文件无法读取',
                f'{exc}\n{storage.path}\n\n打开上次有效的备份吗？只有确认保存时才替换原文件，并另存损坏的原件。',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if choice != QMessageBox.StandardButton.Yes:
                return None
            doc = saved
        editor = BagEditor(doc, parent)
        try:
            if not editor.exec():
                return None
            result, side = editor.document(), editor.apply_side
            if side is not None and not result['team']:
                raise ValueError('请先选择至少一只出战精灵。')
            team = storage.save(result)
            if side is not None:
                return side, team, result['gear']
            from PySide6.QtWidgets import QToolTip
            trigger = parent.bag_button
            QToolTip.showText(trigger.mapToGlobal(trigger.rect().bottomLeft()),
                              f'已保存 {len(result["pets"])} 套方案 · 出战 {len(team)} 只', trigger)
        finally:
            editor.deleteLater()
    except (OSError, ValueError, TypeError, KeyError) as exc:
        QMessageBox.warning(parent, '背包未保存', f'{exc}\n{storage.path}')
    return None


def eye_choices():
    from pvp.bag_catalog import eyes
    rows = eyes()
    names = {0: '无目镜', **{code: row['name'] for code, row in rows.items()}}
    bonuses = {code: tuple(row['stats'].get(stat, 0) for stat in equipment.STATS)
               for code, row in rows.items()}
    return names, bonuses


class Formation(QDialog):
    def __init__(self, setup, parent):
        super().__init__(parent)
        self.setWindowTitle('新对战 · 阵容与配招')
        self.resize(800, 562)
        self.gear = []
        self.standby = []
        equipped = equipment.normalize(setup.get('equipment'))
        self.rows, self.edits = [], {}
        self.items, self.parked = {}, {}
        box = layout(self, margin=8, spacing=4)
        tools = layout(horizontal=True)
        box.addLayout(tools)
        tools.addWidget(label('对战模式', 14, bold=True))
        self.mode = QComboBox()
        self.mode.setObjectName('pool')
        self.mode.addItem('标准版 · 24 只', False)
        self.mode.addItem('试验版 · 242 只', True)
        self.mode.setCurrentIndex(int(bool(setup.get('experimental'))))
        tools.addWidget(self.mode)
        self.referee = QComboBox()
        self.referee.setAccessibleName('新局裁判')
        self.referee.addItem('自动 · 优先 C++', 'auto')
        self.referee.addItem('C++ 裁判', 'cpp')
        self.referee.addItem('Python 验证', 'python')
        self.referee.setToolTip('只用于新局。回放、撤销和重开均保留原裁判。')
        tools.addWidget(self.referee)
        self.search = QLineEdit()
        self.search.setPlaceholderText('按名称或编号筛选双方候选，保留已选精灵')
        self.search.setClearButtonEnabled(True)
        tools.addWidget(self.search, 1)
        self.count = label('', 13, DIM)
        tools.addWidget(self.count)
        self.hint = label('', 13)
        self.hint.setWordWrap(True)
        box.addWidget(self.hint)
        line = QHBoxLayout()
        box.addLayout(line, 1)
        for side, key in enumerate(('left', 'right')):
            board = panel()
            grid = QGridLayout(board)
            grid.setHorizontalSpacing(6)
            grid.setVerticalSpacing(2)
            grid.setColumnStretch(1, 1)
            line.addWidget(board, 1)
            grid.addWidget(label(LABELS[side], 16, (AQUA,ROSE)[side], True), 0, 0, 1, 3)
            slots = []
            self.rows.append(slots)
            for i in range(6):
                q = QComboBox()
                q.setMinimumContentsLength(10)
                q.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                q.setAccessibleName(f'{LABELS[side]}第{i+1}只精灵')
                slots.append(q)
                if i < len(setup[key]):
                    x = member(setup[key][i])
                    if x['uid'] in data(experimental=True):
                        self.items[side, i, x['uid']] = x
                        q.addItem('', x['uid'])
                edit = button('配招', lambda checked=False, s=side, j=i: self.edit(s, j))
                self.edits[side, i] = edit
                q.currentIndexChanged.connect(lambda index, s=side, j=i: self.select(s, j))
                grid.addWidget(label(str(i+1), color=DIM), i+1, 0)
                grid.addWidget(q, i+1, 1)
                grid.addWidget(edit, i+1, 2)
            row = QHBoxLayout()
            row.setSpacing(3)
            grid.addLayout(row, 7, 0, 1, 3)
            self.gear.append({})
            for kind, title, names, bonuses in (
                    ('suit', '套装', SUIT_NAMES, equipment.SUITS),
                    ('title', '称号', TITLE_NAMES, equipment.TITLES),
                    ('eye', '目镜', *eye_choices())):
                choice = outfit_selector(side, title, names, bonuses, equipped[side].get(kind, 0))
                self.gear[side][kind] = choice
                choice.setObjectName('compact')
                row.addWidget(label(title, 12, DIM))
                row.addWidget(choice, 1)
            unused = QLineEdit()
            unused.setAccessibleName(LABELS[side]+'待命名单')
            unused.setPlaceholderText('待命名单（可选） · 最多六只，名称或编号用逗号隔开')
            unused.setToolTip('仅计入待命背包相关的技能条件，不能换上场。')
            unused.setClearButtonEnabled(True)
            ids = (setup.get('standby') or [[],[]])[side]
            unused.setText('，'.join(str(i) for i in ids if i in data(experimental=True)))
            self.standby.append(unused)
            grid.addWidget(unused,8,0,1,3)
        config = QHBoxLayout()
        box.addLayout(config)
        self.seed = spinner(-2147483647, 2147483647, setup['seed'])
        self.limit = spinner(1, 1000, setup['limit'])
        self.host = QComboBox()
        self.host.addItems(LABELS)
        self.host.setCurrentIndex(setup['host'])
        for title, control in [('随机种子', self.seed), ('回合上限', self.limit), ('房主方', self.host)]:
            config.addWidget(label(title, color=DIM))
            config.addWidget(control, 1)
        self.inventory = supplies.normalize(setup.get('inventory', [{}, {}]))
        self.supply_button = button('', self.edit_supplies)
        self.update_supplies()
        config.addWidget(self.supply_button)
        order = QHBoxLayout()
        box.addLayout(order)
        self.tie_break, self.turn_end_order = QComboBox(), QComboBox()
        for title, control, key, choices in [
                ('同先制同速', self.tie_break, 'tie_break', [('随机先手', 'random'), ('房主先手', 'host')]),
                ('回合结束时', self.turn_end_order, 'turn_end_order', [('房主优先', 'host'), ('先手方优先', 'initiative')])]:
            for name, code in choices:
                control.addItem(name, code)
            control.setCurrentIndex(control.findData(setup.get(key, choices[0][1])))
            control.setToolTip('默认按客户端帮助 82 和术语 330，将房主视为被挑战方。可切换对照，选择随回放保存。')
            order.addWidget(label(title, color=DIM))
            order.addWidget(control, 1)
        actions = controls(self, '开始新对战')
        self.bag_button = backpack_button(self)
        actions.insertWidget(0, self.bag_button)
        note = label('全队共用装备。手填面板若已含加成，请卸下对应装备。', 12, DIM)
        note.setWordWrap(True)
        actions.insertWidget(1, note, 3)
        box.addLayout(actions)
        self.mode.currentIndexChanged.connect(self.change_pool)
        self.search.textChanged.connect(self.filter_choices)
        self.change_pool()

    def edit_backpack(self):
        selected = edit_backpack(self)
        if selected:
            self.apply_bag(*selected)

    def apply_bag(self, side, team, gear):
        """Replace one draft only. The current battle continues until the player confirms."""
        ids = {row['uid'] for row in team}
        if not ids <= self.pool.keys():
            self.mode.setCurrentIndex(self.mode.findData(True))
        self.search.clear()
        for index, choice in enumerate(self.rows[side]):
            self.parked.pop((side, index), None)
            uid = None
            if index < len(team):
                uid = team[index]['uid']
                self.items[side, index, uid] = deepcopy(team[index])
            with QSignalBlocker(choice):
                choice.setCurrentIndex(max(0, choice.findData(uid)))
            self.edits[side, index].setEnabled(uid is not None)
        for kind, choice in self.gear[side].items():
            choice.setCurrentIndex(choice.findData(gear.get(kind, 0)))
        standby = self.standby[side]
        try:
            pending = session.lineup(standby.text().replace('、', ','), experimental=True)
        except ValueError:
            pending = []  # Preserve unparsed text for correction in the form.
        if ids.intersection(pending):
            standby.setText('，'.join(str(uid) for uid in pending if uid not in ids))
        self.update_hint()
        self.hint.setText(f'已载入{LABELS[side]} {len(team)} 只精灵，第一只首发。'
                          + ('当前为 242 只试验版。' if self.options else '当前为标准版。')
                          + '确认阵容后再开始新对战。')

    def update_supplies(self):
        left, right = (sum(bag.values()) for bag in self.inventory)
        self.supply_button.setText(f'药剂 · {left} / {right}' if left or right else '药剂 · 未携带')
        self.supply_button.setToolTip('设置我方和对方库存，可用药回血、恢复 PP、解控或解除能力下降')

    def edit_supplies(self):
        dialog = Supplies(self.inventory, self)
        if dialog.exec():
            self.inventory = dialog.settings()
            self.update_supplies()

    def change_pool(self):
        self.options = trial_options(self.mode.currentData())
        self.pool = data(**self.options)
        for field in self.standby:
            field.setVisible(bool(self.options))
        with QSignalBlocker(self.search):
            self.search.clear()
        self.filter_choices()

    def filter_choices(self):
        query = self.search.text().strip().casefold()
        matches = [uid for uid, row in self.pool.items()
                   if query in row['name'].casefold() or query in str(uid)]
        if query:
            # 艾欧丽娅 and 星光·艾欧丽娅 both match. Put the exact name first.
            matches.sort(key=lambda uid: query not in (self.pool[uid]['name'].casefold(), str(uid)))
        self.count.setText(f'{len(matches)} / {len(self.pool)} 只')
        for side, team in enumerate(self.rows):
            for index, q in enumerate(team):
                slot = side, index
                uid = q.currentData()
                # Keep trial-only members while editing a standard team. A user
                # explicitly choosing a replacement in that slot takes priority.
                if uid and uid not in self.pool:
                    self.parked[slot] = uid
                    uid = None
                if self.options and not uid:
                    uid = self.parked.pop(slot, None)
                with QSignalBlocker(q):
                    q.clear()
                    q.addItem('空位', None)
                    choices = [*matches, uid] if uid and uid not in matches else matches
                    for candidate in choices:
                        q.addItem(f"{self.pool[candidate]['name']}   ·   {candidate}", candidate)
                    q.setCurrentIndex(max(0, q.findData(uid)))
                self.edits[slot].setEnabled(bool(q.currentData()))
        self.update_hint()

    def select(self, side, index):
        self.parked.pop((side, index), None)
        self.edits[side, index].setEnabled(bool(self.rows[side][index].currentData()))
        self.update_hint()

    def update_hint(self):
        if self.options:
            text = '试验版   ·   每队 1 至 6 只。配招页列出 Python 覆盖情况，结果不可用于正式评测。'
        elif self.parked:
            text = f'已临时移除 {len(self.parked)} 只试验精灵。切回试验版可恢复未被替换的空位。'
        else:
            text = '双方各选 1 至 6 只，第一只出战。帝皇之戎首发为钺，后备为御。'
        self.hint.setText(text)
        self.hint.setStyleSheet(f'color:{GOLD if self.options or self.parked else DIM}; font-size:13px;')

    def edit(self, side, index):
        uid = self.rows[side][index].currentData()
        if uid:
            key = side, index, uid
            dialog = Loadout(self.items.get(key, uid), self, **self.options)
            if dialog.exec():
                self.items[key] = dialog.settings()

    def settings(self):
        teams = [[self.items.get((s, i, q.currentData()), q.currentData())
                  for i, q in enumerate(slots) if q.currentData()] for s, slots in enumerate(self.rows)]
        extra = dict(inventory=deepcopy(self.inventory)) if any(self.inventory) else {}
        if self.options and any(f.text().strip() for f in self.standby):
            extra['standby'] = [session.lineup(f.text().replace('、',','),experimental=True)
                                for f in self.standby]
        selected = [{k: q.currentData() for k, q in pair.items()} for pair in self.gear]
        if any(any(pair.values()) for pair in selected):
            extra['equipment'] = equipment.normalize(selected)
        return dict(left=teams[0], right=teams[1], seed=self.seed.value(), **extra,
                    tie_break=self.tie_break.currentData(), turn_end_order=self.turn_end_order.currentData(),
                    host=self.host.currentIndex(), limit=self.limit.value(), **self.options)

    def current_engine(self):
        return self.referee.currentData()

    def accept(self):
        try:
            engine = self.current_engine()
            if engine != 'python' and text_session.resolve_binary():
                text_session.prepare(self.settings())
            elif engine == 'cpp':
                raise ValueError('请安装 C++ 裁判，或选择 Python 验证。')
            else:
                Match(**self.settings())
        except (OSError, TypeError, ValueError) as exc:
            QMessageBox.warning(self, '请检查队伍', str(exc))
            return
        super().accept()


class TermView(QDialog):
    """Look up numeric references without reading or changing a game window."""

    def __init__(self, parent):
        super().__init__(parent)
        self.rules_version = None
        self.resize(760, 384)
        box = layout(self, margin=18, spacing=12)
        row = layout(horizontal=True)
        box.addLayout(row)
        self.kind = QComboBox()
        for title, key in [('技能编号','skill'), ('技能效果编号','effect'), ('魂印编号','soul'),
                           ('魂印效果 EID','eid'), ('术语链接','glossary')]:
            self.kind.addItem(title, key)
        row.addWidget(self.kind)
        self.code = spinner(1, 999999, 1)
        self.code.setKeyboardTracking(False)
        row.addWidget(self.code)
        for side in (0,1):
            row.addWidget(button(LABELS[side]+'当前招式', lambda checked=False, s=side: self.select(s)))
        self.content = QPlainTextEdit()
        self.content.setReadOnly(True)
        box.addWidget(self.content, 1)
        box.addWidget(label('技能和魂印分别编号。选择效果编号可反查引用者，链接可复制。', 12, DIM))
        self.kind.currentIndexChanged.connect(self.refresh)
        self.code.valueChanged.connect(self.refresh)

    def select(self, side):
        arena = self.parent()
        uid = arena.move[side].currentData()
        if not isinstance(uid, int):
            self.kind.setCurrentIndex(self.kind.findData('soul'))
            uid = arena.match.battle.front(side).soul
            if uid is None:
                self.content.setPlainText(f'{arena.match.battle.front(side).name} 没有魂印。')
                return
        else:
            self.kind.setCurrentIndex(self.kind.findData('skill'))
        self.code.setValue(uid)
        self.refresh()

    def refresh(self):
        from pvp.terms import explain
        self.rules_version = self.parent().match.battle.rules_version
        self.setWindowTitle(f'技能和魂印词条 · 离线查表 · 规则 {self.rules_version}')
        try:
            text = explain(self.kind.currentData(), self.code.value(), rules_version=self.rules_version)
        except ValueError as exc:
            text = str(exc)
        self.content.setPlainText(text)


class Arena(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('巅峰文字模拟器 · 离线练习')
        self.setStyleSheet(STYLE+EXTRA)
        self.resize(984, 688)
        self.setMinimumSize(800, 525)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        box = layout(self, margin=16, spacing=9)
        bar = layout(horizontal=True)
        box.addLayout(bar)
        bar.addWidget(label('巅峰文字模拟器', 20, bold=True))
        self.turn = label('', 15, GOLD, True)
        bar.addWidget(self.turn)
        bar.addStretch()
        self.bag_button = backpack_button(self)
        bar.addWidget(self.bag_button)
        bar.addWidget(button('实战对照', self.open_reference))
        bar.addWidget(button('阵容与配招', self.configure))
        bar.addWidget(button('打开回放', self.load))
        self.save_btn = button('保存回放', self.save)
        bar.addWidget(self.save_btn)
        self.trial_banner = warning_line('试验版 · 242 只    未实现的技能效果和魂印会跳过。对战结果不可用于正式评测。')
        box.addWidget(self.trial_banner)
        teams = layout(horizontal=True, spacing=12)
        box.addLayout(teams)
        self.names, self.state, self.bench, self.move = [], [], [], []
        self.soul_notes, self.move_notes = [], []
        for side, color in enumerate((AQUA, ROSE)):
            card = panel()
            teams.addWidget(card, 1)
            stack = layout(card, margin=12, spacing=5)
            name = label('', 16, color, True)
            self.names.append(name)
            stack.addWidget(name)
            soul = label('', 12, GOLD)
            soul.setWordWrap(True)
            soul.setMinimumHeight(17)
            self.soul_notes.append(soul)
            stack.addWidget(soul)
            state = label()
            state.setWordWrap(True)
            state.setMinimumHeight(37)
            self.state.append(state)
            stack.addWidget(state)
            others = label('', 12, DIM)
            others.setWordWrap(True)
            self.bench.append(others)
            stack.addWidget(others)
            stack.addStretch()
            picker = QComboBox()
            picker.setMinimumContentsLength(12)
            picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.move.append(picker)
            stack.addWidget(picker)
            note = label('', 12, GOLD)
            note.setWordWrap(True)
            note.setMinimumHeight(17)
            self.move_notes.append(note)
            stack.addWidget(note)
            picker.currentIndexChanged.connect(lambda index, s=side: self.update_move_note(s))
        strip = layout(horizontal=True)
        box.addLayout(strip)
        strip.addWidget(label('回合记录', 15, bold=True))
        self.details = QCheckBox('逐击明细')
        self.details.setToolTip('查看每次扣血、护盾、回血、分担及效果判定。正值为扣血，负值为回血。')
        self.details.toggled.connect(self.show_log)
        strip.addWidget(self.details)
        self.visual = button('可视化推演', self.open_playback, 'compact')
        self.visual.setToolTip('分阶段回放本局，或在副本中按合法动作列表首项演示')
        strip.addWidget(self.visual)
        strip.addWidget(button('查词条', self.open_terms, 'flat'))
        self.action_hint = label('', 12, DIM)
        strip.addWidget(self.action_hint)
        strip.addStretch()
        self.seed = label('', 12, DIM)
        strip.addWidget(self.seed)
        self.events = QPlainTextEdit()
        self.events.setReadOnly(True)
        self.events.setMinimumHeight(54)
        box.addWidget(self.events, 1)
        controls_row = layout(horizontal=True)
        box.addLayout(controls_row)
        controls_row.addWidget(label('离线推演  ·  可在「阵容与配招」设置药剂', 12, DIM))
        self.switch_order = QComboBox()
        self.switch_order.setAccessibleName('双换登场顺序')
        self.switch_order.addItem('双换顺序未知', None)
        self.switch_order.addItem('我方先切换', 0)
        self.switch_order.addItem('对方先切换', 1)
        self.switch_order.setToolTip('按战报中实际切换顺序选择。双方都就位后，先切换的一方先触发登场效果。')
        controls_row.addWidget(self.switch_order)
        controls_row.addStretch()
        self.restart_btn = button('重开', self.restart)
        controls_row.addWidget(self.restart_btn)
        self.undo = button('退回上一步', self.back)
        self.advance = button('结算本回合', self.step, 'primary')
        controls_row.addWidget(self.undo)
        controls_row.addWidget(self.advance)
        self.rebuild(experimental=True)

    def edit_backpack(self):
        selected = edit_backpack(self)
        if selected:
            self._review(selected)

    def configure(self):
        self._review()

    def _review(self, selected=None):
        dialog = Formation(self.match.setup, self)
        if selected:
            dialog.apply_bag(*selected)
        if dialog.exec():
            try:
                self.rebuild(engine=dialog.current_engine(), **dialog.settings())
            except (ValueError, TypeError, KeyError, OSError) as exc:
                QMessageBox.warning(self, '无法开局', str(exc))

    def restart(self):
        try:
            self._install(self.match._playback_copy())
        except (ValueError, TypeError, KeyError, OSError) as exc:
            QMessageBox.warning(self, '无法重新开局', str(exc))

    def rebuild(self, *, engine='auto', **settings):
        self._install(text_session.new_match(settings, engine=engine))

    def _install(self, match):
        previous = getattr(self, 'match', None)
        self.match = match
        self._blind_choice = None
        self.show_log()
        self.update_match()
        if hasattr(previous, 'close'):
            previous.close()

    def open_reference(self):
        from .reference import offline, open_view
        open_view(self, offline(self.match.battle))

    def open_playback(self):
        from .simulation_view import Playback
        try:
            view = Playback(self.match, self)
            view.setWindowModality(Qt.WindowModality.WindowModal)
            view.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            view.show()
        except (KeyError, ValueError, TypeError) as exc:
            QMessageBox.warning(self, '无法推演', str(exc))

    def open_terms(self):
        if not hasattr(self, 'term_view'):
            self.term_view = TermView(self)
        self.term_view.select(0)
        self.term_view.show()
        self.term_view.raise_()

    def update_match(self):
        b = self.match.battle
        experimental = b.experimental
        title = '巅峰文字模拟器 · ' + ('试验版 242 只' if experimental else '离线练习')
        if b.archived:
            title = '巅峰文字模拟器 · 历史回放'
        native = getattr(b, 'backend', None) == 'cpp'
        if b.rules_version < CURRENT_RULES:
            title += f' · 旧版规则 {b.rules_version}'
        self.setWindowTitle(title + ' · ' + (text_session.engine_label(b)
                            if native or b.rules_version == CURRENT_RULES else 'Python'))
        self.trial_banner.setText('试验版 · 242 只    部分效果待实战核实。配招页的覆盖说明来自 Python 验证器。'
                                  if native else '试验版 · 242 只    未实现的技能效果和魂印会跳过。对战结果不可用于正式评测。')
        if hasattr(self, 'term_view') and self.term_view.rules_version != b.rules_version:
            self.term_view.refresh()
        self.trial_banner.setVisible(experimental)
        self.action_hint.setText('由 C++ 结算' if native else
                                 '手动选招，悬停查看缺失项。' if experimental else '请手动选择双方动作。')
        if b.archived:
            self.action_hint.setText('历史回放只读。重新配队时已移除的精灵会留空。')
        if experimental:
            from pvp.trial import skill_detail, skill_note, soul_note
        if getattr(self, 'ref_view', None) and self.ref_view.isVisible():
            from .reference import offline
            self.ref_view.refresh(offline(b))
        self.turn.setText(outcome(b) if b.done else
                          f'第 {b.turn} 回合' + (' · 补位' if b.pending else ''))
        blind = b.blind_replacement and len(b.pending) == 1
        choosing_lock = blind and self._blind_choice is None
        survivor = 1 - b.pending[0] if blind else None
        hidden = (b.pending[0] if choosing_lock else survivor) if blind else None
        self.advance.setText(f'锁定{LABELS[survivor]}行动' if choosing_lock else
                             '确认补位' if b.pending else '结算本回合')
        if blind and not b.archived:
            self.action_hint.setText('先锁招，再补位' if choosing_lock else '已锁招，请选替补')
        self.advance.setToolTip('存活方先锁定行动。补位精灵登场后选招，双方正常判先后手。'
                                if blind else '补位不消耗出招机会。' if b.pending else '')
        self.seed.setText(f'{LABELS[b.order[0]]}房主 · 种子 {b.seed} · {b.limit} 回合')
        self.seed.setToolTip('同先制同速' + ('房主先手' if b.tie_break == 'host' else '随机先手') +
                             '，回合结束时' + ('先手方优先' if b.turn_end_order == 'initiative' else '房主优先'))
        for side in (0, 1):
            u = b.front(side)
            self.names[side].setText(f'{LABELS[side]}    {u.name}     {u.hp} / {u.maxhp}')
            eye = b.equipment[side].get('eye', 0)
            optic = eye_choices()[0][eye] if eye else '无目镜'
            self.names[side].setToolTip(f'全队套装 · {SUIT_NAMES[u.suit]}    称号 · {TITLE_NAMES[u.title]}'
                                        f'    目镜 · {optic}')
            soul = soul_note(u.uid, u.soul, rules_version=b.rules_version) if experimental and not native else ''
            self.soul_notes[side].setText(soul or f'魂印 {u.soul}')
            self.soul_notes[side].setStyleSheet(f'font-size:12px; color:{GOLD if soul else DIM};')
            self.soul_notes[side].setVisible(experimental)
            detail = summary(u).split('  ')[2:]
            idle = f'{u.element}系  ·  ' + ('' if experimental else f'魂印 {u.soul}  ·  ') + '当前无状态'
            self.state[side].setText('  '.join(detail) or idle)
            self.state[side].setToolTip(('基础面板  ' if native else '') + '   '.join(f'{name} {u.stat(k)}' for k, name in NAMES.items() if k != 'hp'))
            bench = [f'{p.name} {p.hp}' for p in b.teams[side] if p is not u]
            self.bench[side].setText('后备   '+('  /  '.join(bench) or '无'))
            q = self.move[side]
            with QSignalBlocker(q):
                q.clear()
                if hidden == side:
                    q.addItem('等待对方锁招' if choosing_lock else '已锁定行动')
                for action in (() if hidden == side else b.actions(side)):
                    text, note, detail = describe(b, side, action), '', ''
                    if native and isinstance(action, int):
                        note = '基础先制未含战斗中的动态修正'
                        detail = f'技能 #{action} · 选择后由 C++ 结算'
                    elif experimental and isinstance(action, int):
                        note = skill_note(u.uid, action, rules_version=b.rules_version)
                        detail = skill_detail(u.uid, action, rules_version=b.rules_version)
                        if soul:
                            text = text.removesuffix(f'  【{soul}】')
                    elif experimental and not native and action.startswith('switch:'):
                        other = b.teams[side][int(action[7:])]
                        note = soul_note(other.uid, other.soul, rules_version=b.rules_version)
                    # Keep the selected line compact. The full note remains
                    # visible below it, and in the tooltip for each candidate.
                    if note:
                        text = text.removesuffix(f'  【{note}】')
                    q.addItem(text, action)
                    annotate(q, q.count()-1, note, detail)
                    q.setItemData(q.count()-1, note, Qt.ItemDataRole.UserRole+1)
                if not q.count():
                    q.addItem('本局结束')
            self.update_move_note(side)
            q.setEnabled(side != hidden and not b.archived and not b.done and not b.committed(side)
                         and (not b.pending or side in b.pending or b.blind_replacement))
        fallback = b.pending[0] if b.pending else b.order[1]
        self.switch_order.setItemText(0, '未知 · 暂按' + ('我方' if fallback == 0 else '对方') + '先换')
        self.switch_order.setCurrentIndex(0)
        self.restart_btn.setEnabled(not b.archived)
        self.undo.setText('取消锁定' if self._blind_choice is not None else '退回上一步')
        self.undo.setEnabled((bool(self.match.steps) or self._blind_choice is not None) and not b.archived)
        self.save_btn.setEnabled(bool(self.match.steps) and self._blind_choice is None)
        self.advance.setEnabled(not b.done and not b.archived)

    def update_move_note(self, side):
        q = self.move[side]
        note = q.currentData(Qt.ItemDataRole.UserRole+1) or ''
        self.move_notes[side].setText(note)
        self.move_notes[side].setVisible(self.match.battle.experimental)
        q.setToolTip(q.currentData(Qt.ItemDataRole.ToolTipRole) or '')
        self.move_notes[side].setToolTip(q.toolTip())
        both = self.match.battle.rules_version >= 6 and len(self.match.battle.pending) != 1 and all(
            str(p.currentData()).startswith('switch:') for p in self.move)
        self.switch_order.setVisible(both)
        if not both:
            self.switch_order.setCurrentIndex(0)

    def step(self):
        b = self.match.battle
        commands = [q.currentData() for q in self.move]
        if b.blind_replacement and len(b.pending) == 1:
            survivor = 1 - b.pending[0]
            if self._blind_choice is None:
                # No replacement has been offered yet. Submit only the complete pair.
                self._blind_choice = commands[survivor]
                self.update_match()
                return
            commands[survivor] = self._blind_choice
        try:
            self.match.play(*commands, switch_first=self.switch_order.currentData())
        except (ValueError, TypeError, KeyError, OSError) as exc:
            QMessageBox.warning(self, '未能结算', str(exc))
            return
        self._blind_choice = None
        self.show_step(self.match.steps[-1])
        self.update_match()

    def show_step(self, step):
        lines = [f"\n—— 第 {step['turn']} 回合 · {step['decision']} ——", *step['events']]
        if self.details.isChecked():
            lines.extend(details(step['trace']))
        self.events.appendPlainText('\n'.join(lines))

    def show_log(self):
        self.events.setPlainText('\n'.join(self.match.battle.opening))
        if self.details.isChecked():
            for line in details(self.match.opening_trace):
                self.events.appendPlainText(line)
        for step in self.match.steps:
            self.show_step(step)

    def back(self):
        if self._blind_choice is not None:
            self._blind_choice = None
            self.update_match()
            return
        from pvp.trace import verify
        try:
            m = self.match._playback_copy()
            verify(self.match.opening_trace, m.opening_trace, '开局')
            for i,step in enumerate(self.match.steps[:-1],1):
                m.play(*step['commands'], switch_first=step.get('switch_first'))
                verify(step, m.steps[-1], f'第 {i} 步')
            self._install(m)
        except (ValueError, TypeError, KeyError, OSError) as exc:
            QMessageBox.warning(self, '无法撤销', str(exc))

    def save(self):
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        prefix = '试验推演' if self.match.battle.experimental else '巅峰推演'
        path, _ = QFileDialog.getSaveFileName(self, '保存文字回放', f'{prefix}-{stamp}.json',
                                               '对战记录 (*.json)')
        if path:
            try:
                self.match.save(path)
                self.events.appendPlainText('已保存回放   '+path)
            except FileExistsError:
                QMessageBox.information(self, '文件已存在', '为保留旧回放，请选择新的文件名。')
            except OSError as exc:
                QMessageBox.warning(self, '无法保存', str(exc))

    def load(self):
        path, _ = QFileDialog.getOpenFileName(self, '选择回放或阵容', '', '对战记录 (*.json)')
        if path:
            try:
                x = json.loads(Path(path).read_text(encoding='utf-8-sig'))
                if not isinstance(x, dict):
                    raise ValueError('请选择模拟器保存的 JSON 回放或阵容。')
                if 'format' not in x:
                    self._install(text_session.new_match(x))
                    return
                trial = x['format']==session.TRIAL_FORMAT or (
                    x['format']==text_session.CPP_FORMAT and x.get('experimental') is True)
                self._install(text_session.replay(x,experimental=trial))
                suffix = '历史阵容仅供查看。' if self.match.battle.archived else '可退回任意回合重新选招。'
                self.events.appendPlainText('模拟回放一致性校验通过，未与实机比对。' + suffix)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                QMessageBox.warning(self, '回放校验失败', str(exc))
