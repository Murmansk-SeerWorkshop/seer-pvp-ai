"""ID-based move selection, level-100 stats and elemental matchups.

Data provenance, rounding and scope are documented in pvp/README.md.
"""
from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache
import json
from pathlib import Path
from .terms import combat, references, supplement


# Four regular slots and a separate fifth. No synthetic moves or fallback names.
DEFAULT = {
    4950: (38566, 29466, 29467, 38567, 38568),
    4766: (37909, 29045, 29046, 37910, 37911),
    3788: (32907, 26542, 26543, 32911, 32912),
    3432: (38551, 25652, 29465, 38552, 38553),
    4946: (38536, 29455, 29456, 38537, 38538),
    3586: (31894, 26056, 26057, 38119, 31897),
    3673: (32336, 26274, 26275, 32340, 32341),
    3711: (38317, 26358, 29299, 38318, 38319),
    4930: (38483, 29419, 29420, 38484, 38485),
    4500: (36632, 36633, 36634, 28327, 28328),
    3056: (19366, 24779, 24780, 19368, 19369),
    4797: (38018, 29107, 29108, 38019, 38020),
    4676: (37509, 28808, 28809, 37510, 37511),
    3311: (38633, 29506, 29507, 38634, 38635),
    3524: (38074, 25892, 29142, 38075, 38076),
    4903: (38391, 29351, 29352, 38392, 38393),
    3613: (37193, 28646, 26131, 37194, 37195),
    3414: (30992, 25604, 25605, 30994, 30995),
    4643: (37349, 28722, 28723, 37352, 37353),
    4510: (36613, 36614, 28316, 28317, 28318),
    3291: (30376, 25294, 25295, 30380, 30381),
    4422: (36141, 28090, 28091, 36146, 36147),
    4661: (37458, 28780, 28781, 37459, 37460),
    4354: (35788, 27923, 27924, 38118, 38348),
}
ORIGINAL = {
    4354: (35788, 27923, 27924, 35792, 35793),
    3613: (32042, 26130, 26131, 32044, 32045),
    3524: (31565, 25892, 25893, 31569, 31570),
    3311: (30466, 25338, 25339, 30468, 30469),
    3711: (32516, 26358, 26359, 32518, 32519),
    3432: (31086, 25652, 25653, 31090, 31091),
}
# The local species table lacks the advanced forms listed in SeerAPI pet_advance.
# Only missing IDs, names and fifth-slot roles are supplied here.
ADVANCE_STATS = {3432: (143, 124, 80, 124, 139, 180)}
ADDITIONS = {
    3311: (
        (38633, '盛凌', False),
        (29506, '谳世还生', False),
        (29507, '诸魔挽章', False),
        (38634, '众我的凯歌', False),
        (38635, '神诏之诀别', True),
    ),
    3432: (
        (29465, '丧月之夜', False),
        (38551, '雾影界天', False),
        (38552, '王·融冬诉死', False),
        (38553, '王·冥津哑噤', True),
    ),
}
NAMES = {'atk': '攻击', 'def': '防御', 'spa': '特攻', 'spd': '特防', 'spe': '速度', 'hp': '体力'}
STAGES = ('atk', 'def', 'spa', 'spd', 'spe', 'acc')
# Both the rows and columns of the pinned matrix follow numeric element IDs.
_ELEMENTS = combat()['elements']
_ORDER = sorted(_ELEMENTS, key=int)
_PAIRS = {(_ELEMENTS[a], _ELEMENTS[d]): factor
          for a in _ORDER for d, factor in zip(_ORDER, combat()['relations'][a], strict=True)}
_COMBINATIONS = combat()['combinations'].copy()
for _id, _pair in supplement()['combinations'].items():
    if _id in _COMBINATIONS:
        raise ValueError(f'新增系别编号冲突 {_id}')
    _COMBINATIONS[_id] = _pair
_TYPES = {k: ''.join(_ELEMENTS[str(i)] for i in ids) for k, ids in _COMBINATIONS.items()}
_SINGLE = tuple(_ELEMENTS.values())


@lru_cache(None)
def parts(element):
    name = element.removesuffix('系').replace('·', '')
    if name in _SINGLE:
        return (name,)
    for first in _SINGLE:
        second = name[len(first):]
        if name.startswith(first) and second in _SINGLE and second != first:
            return first, second
    raise ValueError(f'未知系别 {element}')


def same_type(owner, move):
    return set(parts(move)).issubset(parts(owner))


def _combine(a, b):
    if a == b == 2:
        return 4
    return (a+b) / (4 if min(a, b) == 0 else 2)


@lru_cache(None)
def effectiveness(attack, defense):
    a, d = parts(attack), parts(defense)
    def against(target):
        q = _PAIRS[a[0], target]
        return q if len(a) == 1 else _combine(q, _PAIRS[a[1], target])
    x = against(d[0])
    if len(d) == 1:
        return x
    y = against(d[1])
    return _combine(x, y) if len(a) == 1 else (x+y)/2


def best_type(options, defense):
    return max(effectiveness(part, defense) for name in options for part in (name, *parts(name)))


def scaled(value, stage):
    return value * (2+stage) // 2 if stage >= 0 else 2*value // (2-stage)


def base_damage(power, attack, defense, multiplier, roll):
    if power <= 0 or not multiplier:
        return 0
    return int((42*power*attack + 100*defense)*multiplier*roll/(50*defense*255))


def combo_damage(power, attack, defense, multiplier, roll, hits, crit_resist=None):
    """Ordinary one-turn combo. See MECHANICS_REFERENCES 137, 139 and 140."""
    if power <= 0 or not multiplier:
        return 0
    typed = int((42*power*attack + 100*defense)*multiplier / (50*defense))
    per_hit = typed * roll // 255
    if crit_resist is not None:
        per_hit = 2 * int(per_hit * max(0, 100-crit_resist) // 100)
    return per_hit * hits


@lru_cache(None)
def data(*, experimental=False):
    if experimental:
        from .trial import roster
        return roster()
    path = Path(__file__).resolve().parents[1] / 'data/roster' / 'ranked120' / 'facts.json'
    rows = {r['id']: r for r in json.loads(path.read_text(encoding='utf8')) if r['id'] in DEFAULT}
    # The chart has no slot labels for 3056. The fifth is explicit in pet/3056.
    for entry in rows[3056]['skills']:
        if entry['id'] == 19369:
            entry['role'] = '第五'
    for uid, additions in ADDITIONS.items():
        row = rows[uid]
        known = {m['id'] for m in row['skills']}
        for sid, name, fifth in additions:
            if sid not in known:
                row['skills'].append(dict(id=sid, name=name, role='追加第五' if fifth else '追加'))
    # Local facts select learnsets, names and slot roles. Never mix a local
    # power/PP value with a different SeerAPI effect revision.
    table = combat()['skills']
    for row in rows.values():
        apply_panels(row, table)
    return rows


def apply_panels(row, table):
    for entry in row['skills']:
        key = str(entry['id'])
        if key not in table:
            raise ValueError(f'技能 {key} 缺失 SeerAPI 战斗数据')
        category, tid, power, pp, accuracy, priority, sure, crit = table[key]
        kind = {1: '物理攻击', 2: '特殊攻击', 4: '属性攻击'}[category]
        if (category != 4 and crit is None) or type(sure) is not bool:
            raise ValueError(f'技能 {key} 的暴击或必中字段不完整')
        entry.update(kind=kind, element=_TYPES[str(tid)], power=power, pp=pp, accuracy=accuracy,
                     priority=priority, sure=sure, crit=(crit or 0)/100,
                     effect_ids=[k for k, _ in references()['skills'][key]])


class _ArchivedId(IntEnum):
    """Only assigned when restoring a trial recorded before this pet left the pool."""
    BIRD = 12


def profile(uid, *, experimental=False):
    if experimental and uid is _ArchivedId.BIRD:
        from .trial import _archived_bird
        return _archived_bird()
    rows = data(experimental=True) if experimental else data()
    if uid not in rows:
        raise ValueError(f'当前规则还未收录编号 {uid}。')
    return rows[uid]


def stats(uid, *, iv=31, effort=None, nature=None, extra=None, advanced=True, experimental=False):
    """Level 100. Equipment is an explicit flat modifier, never guessed from species."""
    r = profile(uid, experimental=experimental)
    effort, extra = effort or {}, extra or {}
    if type(iv) is not int or not 0 <= iv <= 31:
        raise ValueError('个体应为 0 至 31 的整数。')
    if (not isinstance(effort, dict) or not effort.keys() <= NAMES.keys()
            or any(type(n) is not int or not 0 <= n <= 255 for n in effort.values())
            or sum(effort.values()) > 510):
        raise ValueError('学习力单项最多 255，合计最多 510。')
    if (not isinstance(extra, dict) or not extra.keys() <= NAMES.keys()
            or any(type(n) is not int for n in extra.values())):
        raise ValueError('面板加成需要六项能力的整数值。')
    if nature and (len(nature) != 2 or nature[0] == nature[1] or not set(nature) <= set(STAGES[:5])):
        raise ValueError('性格需要一项加成和一项削减。')
    values = {}
    for i, (key, cn) in enumerate(NAMES.items()):
        base = r['stats'][cn]
        if advanced:
            base = ADVANCE_STATS[uid][i] if uid in ADVANCE_STATS else base + (r['bonus'][cn] or 0)
        raw = base*2 + iv + effort.get(key, 0)//4 + (110 if key == 'hp' else 5)
        if nature and key in nature:
            raw = raw * (110 if nature[0] == key else 90) // 100
        values[key] = raw + extra.get(key, 0)
        if values[key] <= 0:
            raise ValueError('面板数值必须大于零。')
    return values


@dataclass(frozen=True)
class Skill:
    id: int
    name: str
    element: str
    attack: bool
    special: bool
    pp: int
    power: int
    priority: int
    accuracy: float
    sure: bool
    crit: float
    fifth: bool


# Keep a historical ID out of the cache for normal integer lookups.
@lru_cache(None, typed=True)
def skill(uid, sid, *, experimental=False):
    owner = profile(uid, experimental=experimental)
    for row in owner['skills']:
        if row['id'] != sid:
            continue
        atk = row['kind'] != '属性攻击'
        element = row['element'].removesuffix('系')
        if atk:
            parts(element)
        return Skill(sid, row['name'], element, atk, row['kind'] == '特殊攻击',
                     row['pp'], row['power'], row['priority'], row['accuracy']/100,
                     row['sure'], row['crit'], '第五' in (row['role'] or ''))
    raise ValueError(f'{owner["name"]} 不会技能 {sid}。')


def loadout(uid, ids=None, *, advanced=True, experimental=False):
    owner = profile(uid, experimental=experimental)
    if uid in DEFAULT:
        preset = DEFAULT[uid] if advanced else ORIGINAL.get(uid, DEFAULT[uid])
    else:
        preset = owner['trial_presets'][bool(advanced)]
    if ids is None:
        ids = preset
    if len(ids) == 4 and len(preset) == 5:
        ids = (*ids, preset[-1])
    if len(preset) == 4 and (len(ids) != 4 or len(set(ids)) != 4):
        raise ValueError('该精灵没有独立第五技能，请选择四个不同的普通技能。')
    if len(ids) != len(preset) or len(set(ids)) != len(preset):
        raise ValueError('请选择四个不同的普通技能和一个独立第五技能。')
    skills = tuple(skill(uid, sid, experimental=experimental) for sid in ids)
    if any(s.fifth != (i == 4) for i, s in enumerate(skills)):
        raise ValueError('第五技能只能放在第五格。')
    return skills
