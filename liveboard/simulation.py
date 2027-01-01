"""Read-only phase views of a verified Match. No capture or game-window input."""
from dataclasses import dataclass, replace

from pvp.session import LABELS, STATS, Match, outcome
from pvp.trace import verify


def demo():
    """Use actual commands, including replacement decisions, under pinned rules."""
    def team(*uids):
        return [dict(uid=uid, panel=dict(hp=hp)) for uid, hp in zip(uids, (1020, 1010, 975))]

    m = Match(team(4950, 4853, 4358), team(4648, 3541, 3711), seed=17,
              experimental=True, rules_version=4)
    for commands in ((38567, 37383), (29467, 28737), ('wait', 'switch:1'), (38567, 29016),
                     (38567, 38317), (38568, 29299), (38566, 38319), (38568, 38319),
                     ('switch:1', 'wait'), (38173, 38319), (35809, 38319), (35809, 38318)):
        m.play(*commands)
    return m


@dataclass(frozen=True)
class Member:
    uid: int
    name: str
    element: str
    role: str
    hp: int
    maxhp: int
    tags: tuple

    @property
    def hp_fraction(self):
        # 消逝 removes the entire maximum. Keep the real 0/0 in the snapshot.
        return self.hp / self.maxhp if self.maxhp else 0.

    @property
    def hp_label(self):
        return f'{self.hp} / {self.maxhp}' if self.maxhp else '消逝'


def _member(u):
    if hasattr(u, 'tags'):
        return Member(u.uid,u.name,u.element,u.lead,u.hp,u.maxhp,u.tags)
    tags = []
    if u.reserve:
        tags.append(f'副位{u.reserve.role} {u.reserve.hp}')
    if u.shield:
        tags.append(f'盾 {u.shield}')
    if u.cover:
        tags.append(f'罩 {u.cover}')
    for key in ('讨', '连诛'):
        if u.marks.get(key):
            tags.append(f'{key} ×{u.marks[key]}')
    if u.marks.get('武道'):
        tags.append(str(u.marks['武道'])+'之道')
    for key in ('辛', '雷辰', '弥沦之镜', '神途之熠', '宁界之律', '万相乖离'):
        if u.memory.get(key):
            tags.append(f'{key} ×{u.memory[key]}')
    tags.extend(f'{k} {u.remaining(end)}回合' for k, end in u.status.items() if end > u.turn)
    tags.extend(f'{STATS[k]}{v:+}' for k, v in u.stages.items() if v)
    for name, effect in u.effects.items():
        if effect.stop <= u.turn:
            continue
        if effect.start > u.turn:
            tags.append(f'{name} 待生效')
        elif effect.value:
            tags.append(f'{name} {u.remaining(effect.stop)}回合')
    tags.extend((f'{k} {v}%' if k == '下次忽略双防' else f'{k} ×{v}')
                for k, v in u.charges.items() if v and k != '已破先制')
    return Member(u.uid, u.name, u.element, u.lead, u.hp, u.maxhp, tuple(tags))


@dataclass(frozen=True)
class Frame:
    turn: int
    phase: str
    title: str
    actor: int | None
    teams: tuple
    active: tuple
    lines: tuple

    def front(self, side):
        return self.teams[side][self.active[side]]

    def change(self, side, previous):
        # A new slot or a different half of a paired pet has a different HP pool.
        u, old = self.front(side), previous.front(side)
        return u.hp - old.hp if (u.uid, u.role) == (old.uid, old.role) else None


def _teams(b):
    return tuple(tuple(_member(u) for u in side) for side in b.teams)


class Timeline:
    """Keep one independent match, even while the user is scrubbing the view."""
    def __init__(self, source):
        self.match = source._playback_copy()
        b = self.match.battle
        verify(source.battle.opening, b.opening, '开局')
        verify(source.opening_trace, self.match.opening_trace, '开局')
        self.frames = [Frame(b.turn, '开局', '双方登场', None, _teams(b), tuple(b.index), tuple(b.opening))]
        for i, step in enumerate(source.steps, 1):
            self._play(step['commands'], step.get('switch_first'))
            verify(step, self.match.steps[-1], f'第 {i} 步')
        self.match._finish_playback()
        verify(source.battle.snapshot(), b.snapshot(), '当前局面')

    def advance(self):
        """Play one more legal decision on our copy, only in automatic mode."""
        b = self.match.battle
        if not b.done and not b.replay_only:
            self._play([b.actions(s)[0] for s in (0, 1)])

    def _play(self, commands, switch_first=None):
        b = self.match.battle
        if getattr(b,'backend',None) == 'cpp':
            self.match.play(*commands,switch_first=switch_first)
            self._native_frames(b, self.match.steps[-1])
            return
        self._phase = None
        self._log = self._rules = self._pp = 0
        start = len(self.frames)
        b.phase_observer = self._boundary
        try:
            self.match.play(*commands, switch_first=switch_first)
            self._flush(b, force=len(self.frames) == start)
        finally:
            b.phase_observer = None

    def _native_frames(self, b, step):
        """Use recorded phase-end HP, never reconstruct damage from messages."""
        from pvp.native_report import level_tags
        for x in step['trace']['native']:
            last = self.frames[-1]
            active = tuple(x['active'])
            if any(slot<0 or slot>=len(last.teams[s]) for s,slot in enumerate(active)):
                continue
            teams = [list(t) for t in last.teams]
            for side,slot in enumerate(active):
                prior = teams[side][slot]
                role = prior.role if prior.role == b.teams[side][slot].lead else ''
                teams[side][slot] = replace(prior,hp=x['hp'][side],maxhp=x['max_hp'][side],
                                            role=role,tags=tuple(level_tags(x['levels'][side])))
            if not x['events'] and active==last.active and all(
                    last.front(s).hp == x['hp'][s] and last.front(s).maxhp == x['max_hp'][s]
                    for s in (0,1)):
                continue
            cast = next((e for e in x['events'] if e['kind']=='cast'), None)
            lines = tuple(x['lines']) or ('场上状态更新',)
            title = (cast.get('name') if cast else None) or lines[0]
            self.frames.append(Frame(x['turn'],x['phase'],title,cast['actor'] if cast else None,
                                     tuple(map(tuple,teams)), active, lines))
        phase = '终局' if b.done else '等待补位' if b.pending else '等待选招'
        title = outcome(b) if b.done else phase
        self.frames.append(Frame(b.turn,phase,title,None,_teams(b),tuple(b.index),
                                 tuple(step['trace']['net']) or (title,)))

    def _boundary(self, b, name):
        if self._phase:
            self._flush(b)
        self._turn, self._phase = b.turn, name

    def _flush(self, b, force=False):
        # Read actual phase-end HP. Summing displayed damage double counts nested
        # effects, and a KO may change the active body before the next decision.
        trace = b.ledger.report(b)
        lines = b.log[self._log:]
        rules = trace['rules'][self._rules:]
        spent = trace['pp'][self._pp:]
        self._log, self._rules, self._pp = len(b.log), len(trace['rules']), len(trace['pp'])
        for rule in rules:
            if rule['triggered']:
                who = LABELS[rule['source']['side']]
                ids = [str(r['effect_id']) for r in rule.get('seerapi', ()) if 'effect_id' in r]
                lines.append(f"{who} 触发 · {rule['name']}" + ('  #' + '/'.join(ids) if ids else ''))
        teams, active = _teams(b), tuple(b.index)
        phase = self._phase
        last = self.frames[-1]
        if not (force or lines or teams != last.teams or active != last.active
                or phase in ('终局', '等待补位')):
            return
        actor, title = None, phase
        used = next((row for row in spent if row['reason'] == '出招'), None)
        if used:
            actor = used['target']['side']
            unit = b.teams[actor][used['target']['slot']]
            title = unit.skills[used['move']].name
        elif phase == '终局':
            title = outcome(b)
            lines.append(title)
        elif phase == '等待补位':
            title = '、'.join(LABELS[i] for i in b.pending) + '等待补位'
        elif active != last.active:
            title = '、'.join(teams[s][slot].name for s, slot in enumerate(active)
                              if slot != last.active[s]) + '登场'
        elif phase in ('先手行动', '后手行动'):
            actor = b.initiative[int(phase == '后手行动')]
            title = '未出招'
        elif phase == '阵亡判定':
            title = '副位接替' if any('副位接替' in line for line in lines) else '精灵退场'
        if not lines:
            for side in (0, 1):
                old = last.front(side)
                now = teams[side][active[side]]
                if old.tags != now.tags:
                    lines.append(f'{LABELS[side]} {now.name} 状态变化')
                    lines.append('  ·  '.join(old.tags or ('无',)) + '  →  ' + '  ·  '.join(now.tags or ('无',)))
            if not lines:
                lines = [title if phase == '等待补位' else '场上状态更新']
        if title == phase:
            title = lines[0]
        self.frames.append(Frame(self._turn, phase, title, actor, teams, active, tuple(lines)))
