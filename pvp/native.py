"""Only data crosses the local text referee's JSONL interface."""

from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread
from weakref import finalize

from . import catalog, equipment, items, terms
from .session import LEFT, RIGHT, check_setup, canonical
from .state import CONTROL, CURRENT_RULES, Unit, WEAK

# new_se records used by the existing text lineup editor, ordered by stars.
TRAITS = {
    '顽强': (1026, 1410, 1411, 1412, 2119, 2120),
    '瞬杀': (1027, 1413, 1414, 1415, 2121, 2122),
    '回神': (1028, 1416, 1417, 1418, 2123, 2124),
}
PANEL_KEYS = ('iv', 'effort', 'nature', 'extra')
EXE = 'astra_sbs.exe' if os.name == 'nt' else 'astra_sbs'


def resolve_binary():
    """The caller configures an installation. A lineup or replay never can."""
    override = os.environ.get('ASTRASEER_SBS_BUILD')
    if override:
        root = Path(override).expanduser()
        if not root.is_absolute() or not (root / EXE).is_file():
            raise ValueError(f'请将 ASTRASEER_SBS_BUILD 指向包含 {EXE} 的 C++ 构建目录（绝对路径）。')
        return (root / EXE).resolve()
    roots = []
    if not getattr(sys, 'frozen', False):
        roots.append(Path(__file__).resolve().parents[1] / 'build' / 'sbs')
    if os.name == 'nt':
        install = Path('AstraSeer') / 'engines' / 'arena-r17'
        if os.environ.get('LOCALAPPDATA'):
            roots.append(Path(os.environ['LOCALAPPDATA']) / install)
        # Packaged Windows hosts may virtualize LOCALAPPDATA. Never search
        # the working directory or read paths from an imported battle file.
        roots.append(Path.home() / 'AppData' / 'Local' / install)
    for root in roots:
        if root.is_absolute() and (root / EXE).is_file() and (root / 'choices.json').is_file():
            return (root / EXE).resolve()
    return None


def _resist(u):
    damage = ('暴击', '固定', '百分比')
    ids = {name: int(code) for code, name in terms.combat()['statuses'].items()}
    by_kind = {'control': set(CONTROL) | {'狂信'}, 'weak': set(WEAK)}
    if set(u.resist) - set(damage) - by_kind['control'] - by_kind['weak']:
        raise ValueError(f'{u.name} 含无法对应到 C++ 抗性槽的异常名称。')
    result = {'damage': [u.resist[k] for k in damage]}
    for group, names in by_kind.items():
        selected = [k for k in u.resist if k in names and u.resist[k]]
        if len(selected) > 3:
            raise ValueError(f'{u.name} 每类最多支持三个单项抗性。')
        slots = [[0, 0] for _ in range(3)]
        occupied = set()
        for k in selected:
            if k in u.resist_slots:
                index = u.resist_slots[k] - 1
                slots[index] = [ids[k], u.resist[k]]
                occupied.add(index)
        free = iter(i for i in range(3) if i not in occupied)
        for k in selected:
            if k not in u.resist_slots:
                slots[next(free)] = [ids[k], u.resist[k]]
        while slots and not slots[-1][1]:
            slots.pop()
        result[group] = slots
    return result


def _spec(entry, side, slot, experimental, eye=0):
    cfg = dict(uid=entry) if type(entry) is int else entry
    if not isinstance(cfg, dict) or type(cfg.get('uid')) is not int or 'equipment' in cfg:
        raise ValueError('队员需要整数图鉴编号，套装和称号应配置在队伍上。')
    if cfg.get('advanced') is not None and type(cfg['advanced']) is not bool:
        raise ValueError('advanced 须为布尔值。')
    # Unit validates soul ownership, learned moves, stats and slot combinations.
    # Never send u.base, which can include Python-only opening transformations.
    u = Unit(side=side, slot=slot, experimental=experimental, **cfg)
    panel = catalog.stats(
        u.uid,
        advanced=u.advanced,
        experimental=experimental,
        **{k: cfg[k] for k in PANEL_KEYS if k in cfg},
    )
    panel.update(cfg.get('panel') or {})
    if eye:
        # Fixed eye bonuses belong to the external panel. The native referee
        # already handles suit and title; do not send those bonuses twice.
        panel = equipment.panel(panel, 0, 0, eye)
    stats = [panel[k] for k in equipment.STATS]
    if max(stats) > 99999:
        raise ValueError('单项面板不得超过 99999。')
    entry = dict(id=u.uid, stats=stats, moves=list(u.skills), soul=u.soul)
    if u.traits:
        if len(u.traits) != 1:
            raise ValueError('C++ 每只精灵仅支持一项通用特性。多特性机制探针请用 Python 验证。')
        name, stars = next(iter(u.traits.items()))
        entry['trait'] = TRAITS[name][stars]
    if u.resist:
        entry['resist'] = _resist(u)
    return entry


def prepare(settings):
    """Validate without starting either engine. Retain human-editable input."""
    setup = dict(
        left=list(LEFT),
        right=list(RIGHT),
        seed=1,
        host=0,
        limit=50,
        tie_break='random',
        turn_end_order='host',
    )
    allowed = set(setup) | {
        'equipment',
        'inventory',
        'experimental',
        'blind_replacement',
        'rules_version',
        'standby',
    }
    if not isinstance(settings, dict) or not settings.keys() <= allowed:
        raise ValueError('不支持的 C++ 对战设置。旧版规则或验证专用配置请用 --engine python。')
    setup.update(deepcopy(settings))
    # Match accepts an explicit False, standard archive files omit this flag.
    if setup.get('experimental') is False:
        del setup['experimental']
    experimental = setup.get('experimental', False)
    check_setup(setup, experimental=experimental)
    if (
        setup.pop('blind_replacement', True) is not True
        or setup.pop('rules_version', CURRENT_RULES) != CURRENT_RULES
    ):
        raise ValueError('C++ 仅支持当前规则和盲选补位，历史规则请用 --engine python。')
    seed, host, limit = setup['seed'], setup['host'], setup['limit']
    if type(seed) is not int or not -(2**31) <= seed < 2**32:
        raise ValueError('随机种子需要在 32 位整数范围内。')
    if type(host) is not int or host not in (0, 1) or type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('请选择房主方 0 或 1，回合上限为 1 至 1000。')
    if setup['tie_break'] not in ('host', 'random') or setup['turn_end_order'] not in (
        'host',
        'initiative',
    ):
        raise ValueError('不支持的同速判定或回合结束顺序。')
    req = dict(
        op='text',
        seed=seed & 0xFFFFFFFF,
        host=host,
        limit=limit,
        teams=[],
        tie_break=setup['tie_break'],
        turn_end_order=setup['turn_end_order'],
    )
    for key, module in (('equipment', equipment), ('inventory', items)):
        if setup.get(key) is not None:
            setup[key] = module.normalize(setup[key])
            req[key] = deepcopy(setup[key])
    for side, key in enumerate(('left', 'right')):
        team = setup[key]
        if not isinstance(team, (list, tuple)) or not 1 <= len(team) <= 6:
            raise ValueError('每方需要 1 至 6 只精灵。')
        eye = req['equipment'][side].pop('eye', 0) if 'equipment' in req else 0
        members = [_spec(entry, side, i, experimental, eye) for i, entry in enumerate(team)]
        if len(set(m['id'] for m in members)) != len(team):
            raise ValueError('同队精灵不能重复。')
        req['teams'].append(members)
    if setup.get('standby') is not None:
        standby = setup['standby']
        if not experimental or type(standby) not in (list, tuple) or len(standby) != 2:
            raise ValueError('试验池可提供双方的待命名单。')
        for ids, lineup in zip(standby, req['teams']):
            if (
                type(ids) not in (list, tuple)
                or len(ids) > 6
                or any(type(i) is not int or i not in catalog.data(experimental=True) for i in ids)
                or len(set(ids)) != len(ids)
                or set(ids).intersection(u['id'] for u in lineup)
            ):
                raise ValueError('待命名单每方最多六只，不能重复或包含已出战的精灵。')
        req['standby'] = standby
    return canonical(setup), req


def _reader(stream, answers):
    try:
        for row in stream:
            answers.put(row)
    except OSError:
        pass
    finally:
        answers.put(None)


def _close(process, reader):
    try:
        process.stdin.close()
    except OSError:
        pass
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    reader.join(timeout=1)
    process.stdout.close()


class Worker:
    """One process per live match, never one process per turn."""

    def __init__(self, path):
        self._proc = subprocess.Popen(
            [str(path)],
            cwd=path.parent,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        self._answers = Queue()
        reader = Thread(target=_reader, args=(self._proc.stdout, self._answers), daemon=True)
        reader.start()
        self.close = finalize(self, _close, self._proc, reader)

    def ask(self, request):
        if not self.close.alive:
            raise ValueError('本局的 C++ 裁判已关闭。')
        line = json.dumps(request, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
        try:
            self._proc.stdin.write(line.encode('utf8') + b'\n')
            self._proc.stdin.flush()
            row = self._answers.get(timeout=20)
            if row is None:
                raise ValueError('C++ 裁判已退出，请核对数据库、插件与运行库。')
            data = json.loads(row)
            if not isinstance(data, dict) or data.get('ok') is not True:
                reason = data.get('error', '') if isinstance(data, dict) else ''
                raise ValueError(f'C++ 裁判拒绝了请求。{reason}')
            if not isinstance(data.get('text'), dict) or data.get('phase') not in (
                'turn',
                'replace',
                'done',
            ):
                raise ValueError('C++ 文字接口不兼容，请使用本版源码重新构建。')
            return data
        except (OSError, Empty) as exc:
            self.close()
            raise ValueError('C++ 裁判无响应，请检查本地安装并重新开局。') from exc
        except ValueError:
            self.close()
            raise
