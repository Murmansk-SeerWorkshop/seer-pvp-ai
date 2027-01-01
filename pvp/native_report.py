"""Read-only projections of the C++ judge. No damage or priority calculation."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from types import SimpleNamespace

from . import catalog, equipment, items, terms
from .session import LABELS, STATS

LEVELS = ('atk', 'spa', 'def', 'spd', 'spe', 'acc')
RITES = ('源质', '偏光', '和谐')


def status(code):
    return terms.combat()['statuses'].get(str(code), f'状态 #{code}')


def level_tags(values):
    return [f'{STATS[k]}{v:+d}' for k, v in zip(LEVELS, values) if v]


@dataclass
class Member:
    uid: int
    slot: int
    side: int
    soul: int
    suit: int
    title: int
    name: str
    element: str
    hp: int
    maxhp: int
    base: dict
    skills: dict
    pp: dict
    caps: dict
    lead: str
    reserve: object
    tags: tuple

    def stat(self, key):
        return self.base[key]

    def summary(self):
        return '  '.join([f'{self.name}  {self.hp}/{self.maxhp}', *self.tags])


def project(row, cfg, gear, side, slot):
    text = row['text']
    m = text['members'][side][slot]
    uid = m['uid']
    profile = catalog.profile(uid, experimental=True)
    maximum = row['max_hp'][side][slot]
    lead = {1: '钺', 2: '御'}.get(m.get('lead'), '')
    reserve = None
    tags = []
    if lead:
        tags.append(lead + '主位')
        if m['reserve'] > 0:
            reserve = SimpleNamespace(role='御' if lead == '钺' else '钺', hp=m['reserve'])
            tags.append(f'副位{reserve.role} {reserve.hp}/{maximum}')
    if m['shield']:
        tags.append(f"盾 {m['shield']}")
    if m['hood']:
        tags.append(f"罩 {m['hood']}")
    if m.get('elements'):
        tags.append('元素 ' + ''.join('·水火草'[int(i)] for i in str(m['elements'])))
    if row['active'][side] == slot:
        tags.extend(level_tags(text['levels'][side]))
        tags.extend(f'{status(code)}({n})' for code, n in text['status'][side])
        tags.extend(
            f'神迹·{k}' if n < 0 else f'仪式·{k}({n})' for k, n in zip(RITES, text['rites'][side]) if n
        )
    skills = {mid: catalog.skill(uid, mid, experimental=True) for mid in m['skills']}
    return Member(
        uid,
        slot,
        side,
        cfg['soul'],
        gear['suit'],
        gear['title'],
        profile['name'],
        profile['element'],
        row['hp'][side][slot],
        maximum,
        dict(zip(equipment.STATS, m['stats'])),
        skills,
        dict(zip(skills, m['pp'])),
        dict(zip(skills, m['caps'])),
        lead,
        reserve,
        tuple(tags),
    )


def describe(b, side, action):
    if action in items.COMMANDS:
        item = items.ITEMS[items.COMMANDS[action]]
        return f'用药 {item.name} ×{b.party[side][action]}  {item.describe()}'
    if action == 'wait':
        return '已锁定行动，等待补位方选招' if b.committed(side) else '跳过本回合'
    if isinstance(action, str):
        member = b.teams[side][int(action[7:])]
        verb = '补位' if side in b.pending else '换入'
        return f'{verb} {member.name}  {member.hp}/{member.maxhp}'
    unit = b.front(side)
    move = unit.skills[action]
    kind = '属性' if not move.attack else ('特攻' if move.special else '物攻') + str(move.power)
    return (
        f'{move.name}  {kind}  基础先制{move.priority:+d}  ' f'PP {unit.pp[action]}/{unit.caps[action]}'
    )


def _label(side):
    return LABELS[side] if side in (0, 1) else '场上'


def _event(e):
    kind, amount = e['kind'], e['amount']
    target, actor = _label(e['target']), _label(e['actor'])
    if kind == 'cast':
        return f"{actor}使用{e.get('name') or ('技能 #'+str(e['skill']))}"
    if kind == 'enter':
        return f'{actor}精灵登场'
    if kind == 'invalid':
        return f'{actor}技能无效或未命中'
    if kind == 'stat' and 0 <= e['index'] < len(LEVELS):
        key = STATS[LEVELS[e['index']]]
        return f"{target}{key}等级 {e['delta']:+}，当前 {e['level']:+}"
    if kind == 'pp':
        return f"{target}第 {e['slot']+1} 格 PP 减少 {amount}"
    if kind == 'convert':
        return f"{target}{status(amount)}转为{status(e['into'])}"
    desc = {
        'death': '精灵阵亡',
        'vanish': '精灵消逝',
        'purge': '回合效果被清除',
        'block': '攻击伤害被挡下',
        'broken': '护盾被击破',
        'immunity': '免疫伤害',
        'damage': f'受到伤害 {amount}',
        'extra': f'受到额外伤害 {amount}',
        'heal': f'恢复体力 {amount}',
        'heal_block': '恢复被阻止',
        'status': f'获得{status(amount)}',
        'expired': f'{status(amount)}结束',
        'resist': f'抵抗{status(amount)}',
        'immune': f'免疫{status(amount)}',
    }
    return target + desc.get(kind, kind)


def _labels(events):
    # deal_pink_damage emits a typed notification and a general damage event
    # for one HP loss. Keep both raw observations and only collapse that pair
    # inside this sample. Equal consecutive hits are distinct.
    pending = Counter()
    for ev in events:
        key = (ev['actor'], ev['target'], ev['amount'], ev.get('skill'))
        if ev['kind'] == 'extra':
            pending[key] += 1
        elif ev['kind'] == 'damage' and ev.get('damage_kind') in (1, 2, 3) and pending[key]:
            pending[key] -= 1
            continue
        yield _event(ev)


def legacy_entry(entry, *, opening=False):
    """Derive the first release's exact labels from the freshly resolved tape."""
    events, trace = ('opening', 'opening_trace') if opening else ('events', 'trace')
    current = entry[trace]['native']
    phases = [dict(x, lines=[_event(ev) for ev in x['events']]) for x in current]
    # Preserve the engine notice and any experimental warning, as well as
    # lead changes and terminal results appended outside the event tape.
    start = 1 + int(entry['experimental']) if opening else 0
    end = start + sum(len(x['lines']) for x in current)
    labels = [line for x in phases for line in x['lines']]
    return {**entry, trace: dict(entry[trace], native=phases),
            events: entry[events][:start] + labels + entry[events][end:]}


def report(tape, before, after):
    lines, phases, net = [], [], []
    for sample in tape:
        labels = list(_labels(sample['events']))
        lines.extend(labels)
        phases.append(dict(sample, lines=labels))
    if before:
        for side in (0, 1):
            for old, new in zip(before[side], after[side]):
                if old.lead != new.lead:
                    lines.append(f'{LABELS[side]}{new.name}由{old.lead}切换为{new.lead}主位')
                elif old.hp != new.hp or old.maxhp != new.maxhp:
                    # Include the actual boundary values. Events alone miss
                    # passive/direct writes, and damage can land on a shield.
                    net.append(
                        f'{LABELS[side]}{new.name} 净扣血 {old.hp-new.hp:+d}  '
                        f'{old.hp}/{old.maxhp} → {new.hp}/{new.maxhp}'
                    )
    return lines, dict(native=phases, net=net)


def details(trace):
    for sample in trace['native']:
        hp = ' / '.join(str(x) for x in sample['hp'])
        yield f"  {sample['phase']}   体力 {hp}" + (
            '  ·  ' + '，'.join(sample['lines']) if sample['lines'] else ''
        )
    yield from trace['net']
