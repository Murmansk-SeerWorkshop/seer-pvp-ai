"""Rule 11. The six unselected backpack IDs never become battle units."""

from functools import lru_cache

RULES = {
    2553: ('iconHit', 'hit', {38472: ()}),
}
TAGS = {eid: row[0] for eid, row in RULES.items()}


def compile_clause(sid, eid, args):
    if (
        type(eid) is int
        and type(sid) is int
        and type(args) is tuple
        and all(type(n) is int for n in args)
        and eid in RULES
    ):
        _, phases, signed = RULES[eid]
        if signed.get(sid) == args:
            return phases


@lru_cache(None)
def kings():
    """Provisional classifier. Scan the whole learnset, never the equipped bar."""
    from .terms import references
    from .trial import roster

    rows = references()['skills']
    return frozenset(
        uid
        for uid, p in roster().items()
        if any(e == 760 for m in p['skills'] for e, a in rows.get(str(m['id']), ()))
    )


def validate(b, standby):
    if standby is None:
        return (), ()
    from .trial import roster
    from .catalog import _ArchivedId

    if not (
        b.experimental and b.rules_version >= 11 and isinstance(standby, (tuple, list)) and len(standby) == 2
    ):
        raise ValueError('未参战名单仅可用于规则 11 的试验对战，需分别给出双方编号。')
    for rows, team in zip(standby, b.teams):
        if (
            not isinstance(rows, (tuple, list))
            or len(rows) > 6
            or any(m is not _ArchivedId.BIRD and (type(m) is not int or m not in roster()) for m in rows)
            or len(set(rows)) != len(rows)
            or set(rows).intersection(p.uid for p in team)
        ):
            raise ValueError('每方最多提供六个有效且互不重复的未参战编号，不能包含已选精灵。')
    return tuple(map(tuple, standby))


# Do not infer the first mark from display colour or share an alternate soul.
_FIRST = {
    1985: ('封邪之嶂', 4),
    2051: ('旧日之晷', 5),
    2072: ('宁界之律', 5),
    1932: ('永恒之水', 8),
    1825: ('灵茉之芯', 3),
    1834: ('秽黯之根', 5),
    2005: ('逆命之威', 5),
    1971: ('寂杀之魄', 3),
    2150: ('弥沦之镜', 4),
    2176: ('狂怒之雷', 6),
}


def _first(b, p):
    if p.soul in _FIRST:
        key, cap = _FIRST[p.soul]
        p.memory[key] = min(cap, p.memory[key] + 1)
    elif p.soul == 2146:
        from .thunder import gain

        gain(b, p)
    elif p.soul == 2093:
        p.charges['九劫之痕'] = min(3, p.charges['九劫之痕'] + 1)
    elif p.soul == 2121:
        p.charges['神圣之霆'] = min(6, p.charges['神圣之霆'] + 1)


def hit(b, c, eid, a):
    u = c.user
    if u.memory['奉世已用']:
        return False
    u.memory['奉世已用'] = 1
    count = int(u.uid in kings()) + sum(mid in kings() for mid in b.standby[u.side])
    if count > 5:
        b.set_hp(u, 1, '消耗', reason='王·天冕奉世')
    else:
        b.sacrifice(u)
    b.party[1 - u.side]['奉世封招'] = 1
    for p in b.members(u.side):
        if not p.hp or p.uid not in kings():
            continue
        if p is not u:
            b.heal(p, p.maxhp, skill=True)
            b.pp(p, 99)
        if count >= 5:
            _first(b, p)
    return True
