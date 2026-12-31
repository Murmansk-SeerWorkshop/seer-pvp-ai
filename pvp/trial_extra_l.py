"""SeerAPI 4c7b35c4. Complete rule 5 trial clauses from assignment L.

The caller verifies the source slot and dispatches in loadout order. Each
reviewed effect in this group occurs on exactly one trial skill.
"""
from . import (trial_extra_l_early as early, trial_extra_l_middle as middle,
               trial_extra_l_upper as upper, trial_extra_l_late as late)
from .trial_bindings import resolve


# EID -> source skill, exact arguments, phase(s), implementation
_CLAUSES = {
    860: (24640, (2,), 'hit', early),
    862: (19103, (50,), ('prepare', 'hit'), early),
    865: (19102, (2,), 'verdict', early),
    866: (19100, (2, 1), 'hit', early),
    914: (37810, (5, 1, 100), 'hit', early),
    1438: (38662, (2,), 'hit', early),
    1500: (33889, (3, 5, 8), 'prepare', early),
    1738: (27754, (100, 6), 'hit', early),
    1774: (28668, (), 'priority', early),
    1858: (28088, (50,), 'hit', early),
    1859: (36132, (250,), 'hit', early),
    1876: (37354, (1,), 'hit', early),
    1899: (36386, (), 'priority', middle),
    1900: (36386, (7, 1), 'hit', middle),
    1901: (28212, (1, 3), 'hit', middle),
    1902: (28212, (2,), 'hit', middle),
    1903: (28212, (2, 221), 'hit', middle),
    1904: (36391, (), 'priority', middle),
    1905: (36391, (), 'prepare', middle),
    2106: (28583, (1,), 'hit', middle),
    2143: (37810, (), 'priority', upper),
    2149: (37354, (), 'hit', upper),
    2152: (37357, (), ('prepare', 'damage_bonus'), upper),
    2227: (38273, (1,), 'hit', upper),
    2406: (29255, (1, 3), 'hit', upper),
    2407: (38251, (1, 20), 'hit', upper),
    2409: (29269, (), 'hit', late),
    2410: (38275, (), 'hit', late),
    2413: (38273, (39,), 'hit', late),
    2414: (38273, (99, 99), 'hit', late),
    2550: (29412, (1, 2), 'hit', late),
    2551: (38473, (), ('verdict', 'enemy_entry', 'opponent_use', 'used'), late),
    2565: (38515, (), 'hit', late),
    2625: (38662, (2,), 'hit', late),
    2626: (38663, (), ('prepare', 'used'), late),
    2629: (38664, (1,), 'verdict', late),
    2630: (38663, (100, 30, 100), 'hit', late),
}
_INHERENT = (1774, 1899, 1904, 1905, 2143, 2626)
TAGS = {eid: 'iconInherent' if eid in _INHERENT else 'iconHit' for eid in _CLAUSES}


def compile_clause(sid, eid, args: tuple) -> str | tuple[str, ...] | None:
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args)):
        return None
    row = _CLAUSES.get(eid)
    if row and row[0] == sid and row[1] == args:
        return row[2]
    return None


def _provider(b, u, sid, eid, args, phase):
    active_heal = b.rules_version >= 15 and eid == 2630 and phase == 'hit'
    if b.rules_version < 5 or not u.trial_only or not (u.hp or active_heal) or u is not b.front(u.side):
        return None
    stages = resolve(compile_clause, TAGS, b.rules_version, sid, eid, args)
    if (stages == phase or isinstance(stages, tuple) and phase in stages) and sid in u.skills:
        return _CLAUSES[eid][3]
    return None


def _current(b, c, u, v):
    return (c.user is u and c.target is v and u is b.front(u.side) and v is b.enemy(u)
            and u.entries == c.user_entry and v.entries == c.target_entry)


def _cast_provider(b, c, eid, args, phase):
    provider = _provider(b, c.user, c.id, eid, args, phase)
    if not provider or not _current(b, c, c.user, c.target):
        return None
    if (c.invalid or c.missed) and (phase == 'prepare' or not c.bypass):
        return None
    if c.hit_muted and not c.bypass and TAGS[eid] == 'iconHit':
        return None
    return provider


def priority(b, u, mid, eid, args) -> int:
    provider = _provider(b, u, mid, eid, args, 'priority')
    return provider.priority(b, u, mid, eid, args) if provider else 0


def hit(b, c, eid, args) -> bool:
    if eid == 2630 and not c.user.hp and (c.interrupted or not b.pending_cast_valid(c)):
        return False
    provider = _cast_provider(b, c, eid, args, 'hit')
    return provider.hit(b, c, eid, args) if provider else False


def prepare(b, c, eid, args) -> bool:
    provider = _cast_provider(b, c, eid, args, 'prepare')
    return provider.prepare(b, c, eid, args) if provider and c.move.attack else False


def verdict(b, c, eid, args, ko) -> bool:
    provider = _cast_provider(b, c, eid, args, 'verdict')
    return provider.verdict(b, c, eid, args, ko) if provider and c.move.attack else False


def damage_bonus(b, u, v, sid, eid, args, c):
    provider = _provider(b, u, sid, eid, args, 'damage_bonus')
    if provider and _current(b, c, u, v) and c.move.attack and c.id == sid:
        return provider.damage_bonus(b, u, v, sid, eid, args, c)
    return 0


def used(b, u, v, sid, eid, args, c) -> bool:
    provider = _provider(b, u, sid, eid, args, 'used')
    if provider and _current(b, c, u, v) and c.id in u.skills:
        return provider.used(b, u, v, sid, eid, args, c)
    return False


def enemy_entry(b, u, v, sid, eid, args) -> bool:
    provider = _provider(b, u, sid, eid, args, 'enemy_entry')
    if provider and v is b.enemy(u) and v.hp:
        return provider.enemy_entry(b, u, v, sid, eid, args)
    return False


def opponent_use(b, u, v, sid, eid, args, c) -> bool:
    provider = _provider(b, u, sid, eid, args, 'opponent_use')
    if provider and v.hp and _current(b, c, v, u) and c.id in v.skills:
        return provider.opponent_use(b, u, v, sid, eid, args, c)
    return False
