"""Shared text / desktop interface. Save only explicit, reproducible local simulation commands."""
from copy import deepcopy
import json
from pathlib import Path
from .engine import Battle, CURRENT_RULES, trial_notice
from .catalog import data, NAMES, _ArchivedId
from .trace import capture, verify
from .terms import source_versions, status_name
from . import equipment as gear
from . import items

LEGACY = 'seer-pvp-offline/1'
FORMAT = 'seer-pvp-offline/2'
TRIAL_FORMAT = 'seer-pvp-trial/1'
LEFT = (4950, 4766, 4946)
RIGHT = (3432, 3586, 3788)
LABELS = ('我方', '对方')
STATS = {**NAMES, 'acc': '命中'}


def resolve(name, *, experimental=False):
    name = str(name).strip()
    for uid, row in data(experimental=experimental).items():
        if name in (str(uid), row['name']):
            return uid
    raise ValueError(f'尚未收录 {name}，请用 --list 查看可用编号。')


def lineup(value, *, experimental=False):
    return [resolve(s, experimental=experimental) for s in value.replace('，',' ').replace(',',' ').split()]


def summary(u):
    if hasattr(u, 'summary'):
        return u.summary()
    parts = [f'{u.name}  {u.hp}/{u.maxhp}']
    if u.lead:
        parts.append(f'{u.lead}主位')
    if u.reserve:
        parts.append(f'副位{u.reserve.role} {u.reserve.hp}/{u.maxhp}')
    if u.shield:
        parts.append(f'盾 {u.shield}')
    if u.cover:
        parts.append(f'罩 {u.cover}')
    if u.uid == 3788:
        parts.append(f"辛 {u.memory['辛']}/{u.maxhp}")
    if u.uid == 4766 and '武道' in u.marks:
        parts.append(u.marks['武道']+'之道'+('·逆' if u.marks['逆转'] else ''))
    for key in ('雷辰', '弥沦之镜', '神途之熠', '宁界之律', '万相乖离'):
        if u.memory[key]:
            parts.append(f'{key} {u.memory[key]}')
    parts += [f'{key}×{u.marks[key]}' for key in ('讨', '连诛') if u.marks.get(key)]
    parts += [f'{STATS[k]}{n:+d}' for k, n in u.stages.items() if n]
    parts += [f'{k}({u.remaining(stop)})' for k, stop in u.status.items()]
    for key, effect in u.effects.items():
        if key == '例外免异常' and effect.start <= u.turn < effect.stop:
            # 0 is the status ID of 麻痹, not an inactive immunity.
            parts.append(f'免异常·{status_name(effect.value)}除外({u.remaining(effect.stop)})')
        elif u.value(key):
            parts.append(f'{key}({u.remaining(effect.stop)})')
    parts += [f'{k} {n}%' if k == '下次忽略双防' else f'{k}×{n}'
              for k, n in u.charges.items() if n and k != '已破先制']
    return '  '.join(parts)


def describe(b, side, action):
    if getattr(b, 'backend', None) == 'cpp':
        return b.describe(side, action)
    if action in items.COMMANDS:
        return items.describe(b, side, action)
    if action == 'wait':
        if b.committed(side):
            return '已锁定行动，等待补位方选招'
        return '等待对方补位' if b.pending else '跳过本回合'
    if isinstance(action, str):
        p = b.teams[side][int(action[7:])]
        label = '补位' if side in b.pending else '换入'
        text = f'{label} {p.name}  {p.hp}/{p.maxhp}'
        if b.rules_version >= 5:
            party = b.party[side]
            if percent := party.get('后继体力上限削减'):
                text += f'  登场时体力上限 −{percent}%'
            if divisor := party.get('后继削减分母'):
                text += f'  登场时体力上限 −1/{divisor}'
            if divisor := party.get('后继吸取分母'):
                text += f'  登场时对方吸取最大体力的 1/{divisor}'
        if b.experimental:
            from .trial import soul_note
            note = soul_note(p.uid, p.soul, rules_version=b.rules_version)
            if note:
                text += f'  【{note}】'
        return text
    u = b.front(side)
    slot = u.skills[action]
    m = b.effective_move(u, action)
    kind = '属性' if not m.attack else ('特攻' if m.special else '物攻') + str(m.power)
    pp = f'{u.pp[action]}/{slot.pp}'
    if b.free_pp(u,action) or not slot.pp:
        pp += '·可零次使用'
    name = m.name if m.id == action else f'{slot.name} → {m.name}（入魅）'
    text = f'{name}  {kind}  先制{b.priority(side,action):+d}  PP {pp}'
    if b.experimental:
        from .trial import skill_note, soul_note
        from .trial_review import selected
        candidate = selected(b,u,m.id)
        for note in (('待核假设 '+candidate if candidate else skill_note(u.uid, m.id, rules_version=b.rules_version)),
                     soul_note(u.uid, u.soul, rules_version=b.rules_version)):
            if note:
                text += f'  【{note}】'
    return text


def outcome(b):
    if not b.done:
        return '进行中'
    if b.finish_reason == '练习上限':
        return '未决（练习上限）'
    return LABELS[b.winner]+'获胜' if b.winner is not None else '平局'


def canonical(value):
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))


def _versions(experimental):
    if experimental:
        from . import trial
        return trial.source_versions()
    return source_versions()


def _check_nested(value):
    # Teams, custom panels and other nested config cannot opt into a second mode.
    if isinstance(value, dict):
        if 'experimental' in value:
            raise ValueError('不能在精灵或嵌套配置中设置 experimental。')
        for child in value.values():
            _check_nested(child)
    elif isinstance(value, (tuple, list)):
        for child in value:
            _check_nested(child)


def check_setup(setup, *, experimental):
    if type(experimental) is not bool:
        raise ValueError('experimental 必须是布尔值。')
    if experimental:
        if setup.get('experimental') is not True or 'legacy_replay' in setup:
            raise ValueError('试验版配置标记不一致，且不能使用旧版回放规则。')
    elif 'experimental' in setup:
        raise ValueError('试验版配置须显式启用 --experimental。')
    for value in setup.values():
        _check_nested(value)


def _compare_old_reserve_trace(saved, actual):
    # Early rule 13 recorded the retiring reserve's HP entirely in residual.
    # Reproduce that representation only on the comparison copy. All values,
    # including the old residual, still have to match the recomputed result.
    trace = saved.get('trace')
    if not isinstance(trace, dict) or not isinstance(trace.get('net'), list):
        return
    for prior, row in zip(trace['net'], actual['trace']['net']):
        if 'retired_hp' in row and isinstance(prior, dict) and 'retired_hp' not in prior:
            row['residual'] += row.pop('retired_hp')


def _restore_retired(team):
    # Convert only the member ID, never matching unrelated values such as PP or seeds.
    def restore(row):
        if type(row) is int and row == _ArchivedId.BIRD:
            return _ArchivedId.BIRD
        if isinstance(row, dict) and type(row.get('uid')) is int and row['uid'] == _ArchivedId.BIRD:
            return dict(row, uid=_ArchivedId.BIRD)
        return row
    return [restore(row) for row in team]


def _restore_lineups(setup):
    for side in ('left', 'right'):
        if isinstance(setup.get(side), (tuple, list)):
            setup[side] = _restore_retired(setup[side])
    if isinstance(setup.get('standby'), (list, tuple)):
        setup['standby'] = [_restore_retired(team) if isinstance(team, (list, tuple)) else team
                            for team in setup['standby']]


class Match:
    def __init__(self, left=LEFT, right=RIGHT, seed=1, host=0, limit=50,
                 tie_break='random', turn_end_order='host', legacy_replay=False, *, experimental=False,
                 rules_version=CURRENT_RULES, inventory=None, standby=None, review_terms=None,
                 equipment=None, blind_replacement=None):
        if type(seed) is not int:
            raise ValueError('种子需要整数。')
        self.setup = deepcopy(dict(left=list(left), right=list(right), seed=seed, host=host, limit=limit,
                                   tie_break=tie_break, turn_end_order=turn_end_order))
        if legacy_replay:
            self.setup['legacy_replay'] = True
        if review_terms is not None:
            self.setup['review_terms'] = deepcopy(review_terms)
        if standby is not None:
            self.setup['standby'] = deepcopy(standby)
        if equipment is not None:
            self.setup['equipment'] = gear.normalize(equipment)
        if inventory is not None:
            self.setup['inventory'] = items.normalize(inventory)
        if experimental:
            self.setup['experimental'] = True
        check_setup(self.setup, experimental=experimental)
        self.battle = Battle(**self.setup, audit=True, rules_version=rules_version,
                             blind_replacement=blind_replacement)
        self.setup['blind_replacement'] = self.battle.blind_replacement
        self.setup['rules_version'] = self.battle.rules_version
        self.opening_trace = capture(self.battle)
        self.steps = []

    def _playback_copy(self):
        setup = self.setup.copy()
        if self.battle.archived:
            _restore_lineups(setup)
        return Match(**setup)

    def _finish_playback(self):
        if self.battle.archived:
            # A replay may be viewed and saved, never reused as a fresh lineup.
            self.battle.replay_only = True
            self.setup = canonical(self.setup)

    def play(self, left, right, *, switch_first=None):
        b = self.battle
        commands = [left, right]
        actions = [describe(b, i, a) for i, a in enumerate(commands) if a in b.actions(i)]
        if b.blind_replacement and len(b.pending) == 1 and len(actions) == 2:
            actions[1-b.pending[0]] = '已锁定行动'
        turn = b.turn
        decision = '补位' if b.pending else '出招'
        events = b.step(*commands, switch_first=switch_first)
        item = dict(turn=turn, decision=decision, commands=commands, actions=actions,
                    trace=capture(b), events=events, state=b.snapshot())
        if switch_first is not None:
            item['switch_first'] = switch_first
        self.steps.append(item)
        return events

    def save(self, path):
        experimental = self.battle.experimental
        check_setup(self.setup, experimental=experimental)
        record = dict(format=TRIAL_FORMAT if experimental else FORMAT, seerapi=_versions(experimental),
                      setup=self.setup, opening=self.battle.opening, opening_trace=self.opening_trace,
                      steps=self.steps, result=outcome(self.battle))
        if experimental:
            record['experimental'] = True
        content = json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        with Path(path).open('x', encoding='utf8') as f:
            f.write(content+'\n')

    @classmethod
    def replay(cls, data, *, experimental=False):
        if not isinstance(data, dict) or data.get('format') not in (FORMAT, LEGACY, TRIAL_FORMAT):
            raise ValueError('回放格式不匹配，请选择由本模拟器保存的 JSON 文件。')
        if not isinstance(data.get('steps'), list) or not isinstance(data.get('setup'), dict):
            raise ValueError('回放缺少有效阵容或动作记录。')
        trial = data['format'] == TRIAL_FORMAT
        if trial is not experimental:
            raise ValueError('试验版回放需要 --experimental，正式版回放请关闭该选项。')
        if (trial and data.get('experimental') is not True) or (not trial and 'experimental' in data):
            raise ValueError('回放格式与 experimental 标记不一致。')
        setup = data['setup'].copy()
        check_setup(setup, experimental=experimental)
        legacy = data['format'] == LEGACY
        # Saves without explicit modes predate the client-help defaults.
        if not trial:
            setup.setdefault('tie_break', 'host')
            setup.setdefault('turn_end_order', 'initiative')
        if legacy:
            setup['legacy_replay'] = True
        # Select the original resolver before opening hooks and all random draws.
        # Never retry a failed verification under another rule version.
        setup.setdefault('rules_version', 1)
        setup.setdefault('blind_replacement', False)
        opening = data.get('opening')
        size = None
        if trial and isinstance(opening, list) and opening:
            for n in (120, 165, 241, 242):
                if opening[0] == trial_notice(n):
                    size = n
                    break
        if trial or 'seerapi' in data:
            versions = _versions(experimental)
            if size is not None and isinstance(data.get('seerapi'), dict) and 'supplement' not in data['seerapi']:
                versions.pop('supplement')
            verify(data.get('seerapi'), versions, 'SeerAPI 数据版本', 'seerapi')
        if size in (165, 242):
            _restore_lineups(setup)
        m = cls(**setup)
        if size is not None:
            from .terms import expansion, supplement
            newer = set(map(int, supplement()['pets']))
            if size == 120:
                newer.update(map(int, expansion()['pets']))
            elif size == 165:
                newer.update(expansion()['added'])
            if (any(u.uid in newer for team in m.battle.teams for u in team)
                    or any(uid in newer for team in m.battle.standby for uid in team)):
                raise ValueError(f'旧 {size} 只试验回放包含扩展精灵。')
            opening = [m.battle.opening[0], *opening[1:]]
        verify(opening, m.battle.opening, '初始状态', 'opening')
        if not legacy:
            verify(canonical(data.get('opening_trace')), canonical(m.opening_trace), '开局', 'opening_trace')
        for i, step in enumerate(data['steps'], start=1):
            where = f'第 {m.battle.turn} 回合（第 {i} 步）'
            if not isinstance(step, dict) or not isinstance(step.get('commands'), list) or len(step['commands']) != 2:
                raise ValueError(f'{where} 缺少双方出招。')
            try:
                m.play(*step['commands'], switch_first=step.get('switch_first'))
            except ValueError as exc:
                raise ValueError(f'{where} commands 无法复算，{exc}') from exc
            actual = canonical(m.steps[-1])
            if legacy:
                del actual['trace'], actual['decision']
            elif (not trial or size == 242) and m.battle.rules_version == 13:
                _compare_old_reserve_trace(step, actual)
            verify(canonical(step), actual, where)
        result = outcome(m.battle)
        if legacy and m.battle.done and m.battle.winner is None:
            result = '未分胜负'
        verify(data.get('result'), result, '回放结局', 'result')
        m._finish_playback()
        return m
