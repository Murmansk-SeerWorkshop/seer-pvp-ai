"""Entry points shared by text CLI and desktop. Saved formats pin their judge."""

from __future__ import annotations

import json
from pathlib import Path

from . import equipment, items, native_report as report, session
from .native import Worker, prepare, resolve_binary
from .state import CURRENT_RULES
from .trace import verify

CPP_FORMAT = 'astra-sbs-offline/1'


def engine_label(battle):
    if getattr(battle, 'backend', None) == 'cpp':
        return 'C++ · ' + battle.revision[:10]
    return f'Python · 规则 {battle.rules_version}'


def _binary():
    path = resolve_binary()
    if not path:
        raise ValueError('没有找到 C++ 文字裁判，请构建 cpp/sbs 并设置 ASTRASEER_SBS_BUILD。')
    return path


def new_match(settings=None, *, engine='auto'):
    if engine not in ('auto', 'python', 'cpp'):
        raise ValueError('未知裁判。')
    if settings is None:
        settings = {}
    if not isinstance(settings, dict):
        raise ValueError('对战设置须为对象。')
    version = settings.get('rules_version')
    historic = type(version) is int and version < CURRENT_RULES
    if engine == 'python' or (engine == 'auto' and (historic or resolve_binary() is None)):
        return session.Match(**settings)
    return NativeMatch(settings)


def replay(data, *, experimental=False, engine='auto'):
    if not isinstance(data, dict) or engine not in ('auto', 'python', 'cpp'):
        raise ValueError('无法识别对战记录或裁判。')
    if data.get('format') != CPP_FORMAT:
        if engine == 'cpp':
            raise ValueError('C++ 不能复算 Python 旧档，请按原格式读取。')
        return session.Match.replay(data, experimental=experimental)
    if engine == 'python':
        raise ValueError('这是 C++ 记录，不能切换到 Python 重算。')
    if (
        data.get('experimental') is not experimental
        or not isinstance(data.get('setup'), dict)
        or not isinstance(data.get('steps'), list)
    ):
        raise ValueError('回放缺少设置或模式不一致，试验回放需要 --experimental。')
    session.check_setup(data['setup'], experimental=experimental)
    match = NativeMatch(data['setup'])
    try:
        intro = match.record()
        for k in ('steps', 'result'):
            intro.pop(k)
        legacy = 'report_version' not in data
        if legacy:
            intro.pop('report_version')
            intro = report.legacy_entry(intro, opening=True)
        verify({k: v for k, v in data.items() if k not in ('steps', 'result')}, intro, 'C++ 版本或开局')
        for i, step in enumerate(data['steps'], 1):
            where = f'第 {match.battle.turn} 回合（第 {i} 步）'
            if (
                not isinstance(step, dict)
                or not isinstance(step.get('commands'), list)
                or len(step['commands']) != 2
            ):
                raise ValueError(f'{where} 缺少双方指令。')
            match.play(*step['commands'], switch_first=step.get('switch_first'))
            actual = match.steps[-1]
            verify(step, report.legacy_entry(actual) if legacy else actual, where)
        verify(data.get('result'), session.outcome(match.battle), '回放结局')
        return match
    except Exception:
        match.close()
        raise


def _command(packet, member):
    kind, slot = packet['type'], packet['slot']
    if kind == 'skill':
        return tuple(member.skills)[slot]
    if kind == 'switch':
        return f'switch:{slot}'
    if kind == 'item':
        return f'item:{items.ITEM_IDS[slot]}'
    if kind == 'wait':
        return 'wait'
    raise ValueError('裁判返回了不支持的动作。')


class NativeBattle:
    """Displays the last confirmed decision boundary. Only the worker resolves it."""

    backend = 'cpp'
    rules_version = CURRENT_RULES  # catalog annotations, not a replay identity
    blind_replacement = True
    archived = replay_only = False
    describe = report.describe

    def __init__(self, setup, request, row):
        self._request = request
        self.experimental = setup.get('experimental', False)
        self.seed, self.limit = setup['seed'], setup['limit']
        self.tie_break, self.turn_end_order = setup['tie_break'], setup['turn_end_order']
        self.order = (setup['host'], 1 - setup['host'])
        self.equipment = equipment.normalize(setup.get('equipment'))
        self.teams = None
        self.revision = row['text']['revision']
        if len(self.revision) != 64 or row['text']['host'] != setup['host']:
            raise ValueError('C++ 裁判版本或房主不匹配。')
        self.opening = [f'本地 C++ 裁判 · {self.revision[:10]}']
        if self.experimental:
            self.opening.append('242 只试验池，部分效果及交互待实战核实。')
        self.opening.extend(self.accept(row))

    def front(self, side):
        return self.teams[side][self.index[side]]

    def actions(self, side):
        return list(self._menus[side])

    def committed(self, side):
        return self._row['text']['sealed'][side]

    def snapshot(self):
        # Subsequent replies replace the entire row. Keep the event tape
        # exclusively in trace so replay files do not duplicate it.
        state = dict(self._row)
        state['text'] = {k: v for k, v in state['text'].items() if k != 'tape'}
        return session.canonical(state)

    def accept(self, row):
        specs = self._request['teams']
        view = row['text']
        teams = []
        for side, members in enumerate(specs):
            size = len(members)
            if (
                not 0 <= row['active'][side] < size
                or len(view['members'][side]) != size
                or any(row['hp'][side][size:])
            ):
                raise ValueError('C++ 裁判返回了无效的队伍槽位。')
            teams.append(
                [
                    report.project(row, cfg, self.equipment[side], side, i)
                    for i, cfg in enumerate(members)
                ]
            )
        lines, self.trace = report.report(view['tape'], self.teams, teams)
        bags = row.get('inventory', [{}, {}])
        if self.teams:
            for s in (0, 1):
                for key, n in bags[s].items():
                    if n < self.party[s].get('item:' + key, 0):
                        lines.append(f'{session.LABELS[s]}使用{items.ITEMS[int(key)].name}，剩余 {n}')
        self.party = [{'item:' + key: n for key, n in bag.items()} for bag in bags]
        self._row = row
        self.turn, self.index, self.teams = row['turn'], row['active'], teams
        self.pending = (
            tuple(s for s in self.order if self.front(s).hp <= 0) if row['phase'] == 'replace' else ()
        )
        self.done, self.winner = row['phase'] == 'done', row['winner']
        self.finish_reason = (
            '练习上限'
            if view['capped'] and self.limit != 50
            else '回合上限' if view['capped'] else '阵亡' if self.done else None
        )
        self._menus = [
            {_command(packet, self.front(s)): packet for packet in actions}
            for s, actions in enumerate(row['legal'])
        ]
        if self.done:
            lines.append(session.outcome(self))
        return lines

    def packet(self, commands, switch_first):
        if self.done:
            raise ValueError('对战已结束。')
        actions = []
        for side, cmd in enumerate(commands):
            if type(cmd) not in (str, int) or cmd not in self._menus[side]:
                raise ValueError(f'{session.LABELS[side]}当前不能执行所选行动。')
            actions.append(self._menus[side][cmd])
        request = dict(op='step', actions=actions)
        if switch_first is not None:
            if (
                type(switch_first) is not int
                or switch_first not in (0, 1)
                or len(self.pending) == 1
                or not all(a['type'] == 'switch' for a in actions)
            ):
                raise ValueError('仅双换时可指定先换的一方。')
            request['switch_first'] = switch_first
        return request


class NativeMatch:
    def __init__(self, setup):
        self.setup, request = prepare(setup)
        self._worker = Worker(_binary())
        try:
            self.battle = NativeBattle(self.setup, request, self._worker.ask(request))
            self.initial = self.battle.snapshot()
            self.opening_trace = self.battle.trace
            self.steps = []
        except Exception:
            self.close()
            raise

    def close(self):
        self._worker.close()

    def _playback_copy(self):
        copy = NativeMatch(self.setup)
        try:
            verify(self.initial, copy.initial, 'C++ 版本或开局')
            verify(self.opening_trace, copy.opening_trace, '开局事件')
            return copy
        except Exception:
            copy.close()
            raise

    def _finish_playback(self):
        pass

    def play(self, left, right, *, switch_first=None):
        b = self.battle
        commands = [left, right]
        request = b.packet(commands, switch_first)
        actions = [b.describe(i, a) for i, a in enumerate(commands)]
        if len(b.pending) == 1:
            actions[1 - b.pending[0]] = '已锁定行动'
        step = dict(
            turn=b.turn, decision='补位' if b.pending else '出招', commands=commands, actions=actions
        )
        if switch_first is not None:
            step['switch_first'] = switch_first
        try:
            events = b.accept(self._worker.ask(request))
        except Exception:
            self.close()
            raise
        step.update(trace=b.trace, events=events, state=b.snapshot())
        self.steps.append(step)
        return events

    def record(self):
        b = self.battle
        return dict(
            format=CPP_FORMAT,
            report_version=2,
            revision=b.revision,
            experimental=b.experimental,
            setup=self.setup,
            initial=self.initial,
            opening=b.opening,
            opening_trace=self.opening_trace,
            steps=self.steps,
            result=session.outcome(b),
        )

    def save(self, path):
        content = json.dumps(self.record(), ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        with Path(path).open('x', encoding='utf8') as f:
            f.write(content + '\n')
