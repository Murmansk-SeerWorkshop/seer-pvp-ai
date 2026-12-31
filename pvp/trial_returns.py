"""Rule 11. Signed attack, transfer, cancellation and recovery ratios."""

from .catalog import STAGES, effectiveness
from .oracle import draw
from .state import WEAK, control_names
from .terms import status_name
from .trial_classic import vector
from .trial_extra_c_common import male, FEMALE

RULES = {
    1341: ('iconHit', 'hit', {37373: (300, 2)}),
    1349: ('iconInherent', 'prepare', {32102: (), 36607: ()}),
    1390: ('iconHit', 'hit', {29190: (100, 2, 2, 100)}),
    1424: ('iconHit', 'hit', {36710: (50, 28)}),
    1425: ('iconHit', 'hit', {36943: (300, 1, 1, 1, 1, 2, 1)}),
    1436: ('iconHit', 'verdict', {33806: (50, 1)}),
    1445: ('iconHit', 'hit', {37860: (2, 2, 1)}),
    1467: ('iconHit', 'hit', {35673: (3, 1)}),
    1476: ('iconHit', 'hit', {35618: (1, 2)}),
    1480: ('iconHit', 'hit', {35949: (150, 50, 300)}),
    1486: ('iconHit', 'prepare', {37260: (50,)}),
    1488: ('iconHit', 'hit', {35948: (100, 1), 36951: (70, 30), 37211: (100, 22)}),
    1494: ('iconHit', 'hit', {35685: (100, 1)}),
    1497: ('iconHit', 'hit', {35634: ()}),
    1520: ('iconHit', 'hit', {36557: (3, 1)}),
    1521: ('iconHit', 'hit', {36557: (3, 1)}),
    1537: ('iconHit', 'hit', {33902: (250,)}),
    1540: ('iconHit', 'hit', {29435: (2, 300)}),
    1582: ('iconHit', 'hit', {37249: (100, 2, 100, 2, 300)}),
    1586: ('iconHit', 'hit', {36705: (100, 2, 2, 5)}),
    1590: ('iconInherent', 'prepare', {36189: ()}),
    1679: ('iconHit', 'hit', {37661: (200, 100, 1, 3)}),
    1700: ('iconHit', 'hit', {36609: (1,)}),
    1723: ('iconHit', 'hit', {36665: (200, 1, 100)}),
    1737: ('iconHit', 'hit', {36575: (30,)}),
    1744: ('iconHit', 'prepare', {37291: (100,)}),
    1781: ('iconHit', 'hit', {35744: (600, 2)}),
    1783: ('iconHit', 'hit', {27902: (9, 2)}),
    1805: ('iconInherent', 'prepare', {35889: ()}),
    1811: ('iconHit', 'verdict', {35910: (3,), 36302: (3,)}),
    1835: ('iconHit', 'hit', {36543: (1,)}),
    1838: ('iconHit', 'hit', {36953: (2,)}),
    1845: ('iconHit', 'hit', {38667: (1, 1)}),
    1865: ('iconHit', 'hit', {36586: (2,)}),
    1866: ('iconHit', 'hit', {37320: (2, 5, 1, 13, 2), 29481: (16, 36, 31, 14, 2)}),
    1870: ('iconHit', 'prepare', {36547: ()}),
    1871: ('iconHit', 'hit', {28112: ()}),
    1923: ('iconHit', 'hit', {28283: (1,), 29423: (1,)}),
    1949: ('iconHit', 'hit', {37318: (1,), 37435: (1,)}),
    1981: ('iconHit', 'hit', {36579: (16, 2), 36663: (16, 2)}),
    1989: ('iconHit', 'hit', {36779: (), 37038: (), 38129: ()}),
    2001: ('iconHit', 'hit', {36622: (100, 31, 3)}),
    2002: ('iconHit', 'hit', {36622: (31,)}),
    2003: ('iconHit', 'prepare', {36622: (60,)}),
    2024: ('iconHit', 'hit', {36668: (10,)}),
    2052: ('iconHit', 'hit', {38085: (3,)}),
    2061: ('iconHit', 'hit', {38658: (2,)}),
    2137: ('iconHit', 'prepare', {37764: (10, 70)}),
    2156: ('iconHit', 'hit', {37259: (100, 15, 300)}),
    2172: ('iconHit', 'hit', {37316: (100, 27)}),
    2174: ('iconHit', 'hit', {37319: (150,), 37764: (70,)}),
    2181: ('iconHit', 'hit', {28731: ()}),
    2204: ('iconHit', 'prepare', {38084: (50, 50)}),
    2261: ('iconHit', 'hit', {37762: (25,)}),
    2299: ('iconHit', 'hit', {38327: ()}),
    2363: ('iconHit', 'hit', {38149: ()}),
    2366: ('iconHit', 'hit', {38151: (1000, 1, 100)}),
    2369: ('iconHit', 'hit', {29193: (2,)}),
    2370: ('iconHit', ('hit', 'invalid'), {29193: (1,)}),
    2385: ('iconHit', 'hit', {38232: (1,)}),
    2387: ('iconHit', 'prepare', {38232: (2, 1)}),
    2466: ('iconHit', 'hit', {38374: ()}),
    2467: ('iconHit', 'hit', {29339: (2,)}),
    2563: ('iconHit', 'hit', {29448: (2, 34, 2)}),
    2587: ('iconHit', 'hit', {38597: (1, 1)}),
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
        # 36951 has two independent 1488 rows (blind and silence).
        if signed.get(sid) == args or (eid == 1488 and sid == 36951 and args == (70, 20)):
            return phases


def prepare(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 1349 and u.up:
        c.crit |= b.chance(0.8)
    elif eid == 1486 and b.chance(min(1, a[0] * (2 if u.shield else 1) / 100)):
        c.multiplier *= 2
    elif eid == 1590 and u.hp < v.hp:
        c.crit = True
    elif eid == 1744 and not any('技能石' in m.name for m in v.skills.values()):
        c.multiplier *= 1 + a[0] / 100
    elif (eid == 1805 and not v.status) or (eid == 1870 and u.cover):
        c.multiplier *= 2
    elif eid == 2003 and v.up:
        c.multiplier *= 1 + a[0] * (2 if c.first else 1) / 100
    elif eid == 2137:
        c.multiplier *= 1 + min(a[1], a[0] * sum(u.remaining(n) for n in u.status.values())) / 100
    elif eid == 2204:
        c.power = c.power * (100 + (a[1] if v.status else -a[0])) // 100
    elif eid == 2387:
        c.power = c.power * (100 + v.hp * 100 // v.maxhp // a[0] * a[1]) // 100


def verdict(b, c, eid, a, ko):
    if not ko:
        return False
    u = c.user
    if eid == 1436:
        if b.chance(a[0] / 100):
            b.heal(u, u.maxhp)
        else:
            b.change(u, a[1])
    elif eid == 1811:
        u.give('锁回合', a[0], missed_window=True)
    return True


def invalid(b, c, eid, a):
    b.heal(c.user, c.user.maxhp // 3)
    b.inflict(c.user, c.target, '石化')


def pp_lost(p):
    return sum(max(0, p.skills[mid].pp - n) for mid, n in p.pp.items())


def _random_status(b, u, v, pool, count):
    for key in draw(b, u, tuple(pool), count):
        b.inflict(u, v, key)


def _purge_both(b, u, v):
    left, right = b.purge(u), b.purge(v)
    return bool(left or right)


def hit(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 1341 and c.damage > a[0]:
        return b.heal(u, u.maxhp // a[1])
    if eid == 1390 and not b.inflict(u, v, status_name(a[1]), chance=a[0] / 100):
        u.give('闪避攻击', a[2], a[3] / 100)
    if eid == 1424:
        return b.inflict(u, v, status_name(a[1]), chance=min(1, a[0] * (2 if u.up else 1) / 100))
    if eid == 1425 and c.damage < a[0]:
        return vector(b, u, a[1:])
    if eid in (1445, 2385):
        if not v.up:
            if eid == 1445:
                u.give('先制', a[1], a[2], later=True)
            else:
                b.purge(v)
        elif b.steal(u, v):
            if eid == 1445:
                v.give('封属', a[0])
            else:
                u.charges['免异常'] += a[0]
    if eid == 1467:
        return b.change(u, a[1] * (2 if c.first else 1), b.rng.sample(STAGES, a[0]))
    if eid == 1476:
        return b.change(v, -a[0] * (a[1] if u.low else 1))
    if eid == 1480:
        return b.damage(u, v, min(a[2], a[0] + a[1] * max(0, u.uses[c.id] - 1)), '固定')
    if eid == 1488 and effectiveness(v.element, u.element) > 1:
        return b.inflict(u, v, status_name(a[1]), chance=a[0] / 100)
    if eid == 1494 and u.hp == u.maxhp and b.chance(a[0] / 100):
        return b.pp(v, -99, b.rng.sample(list(v.pp), min(len(v.pp), a[1])))
    if eid == 1497:
        return b.heal(u, u.shield + v.shield)
    if eid == 1520 and male(b, v):
        b.damage(u, v, u.maxhp // a[0], '百分比')
        u.give('攻击先制', 1, a[1], later=True)
    if eid == 1521 and v.uid in FEMALE:
        b.heal(u, u.maxhp // a[0])
        u.give('缔姻属性先制', 1, a[1], later=True)
    if eid == 1537:
        n = b.clear_cover(u)
        return b.damage(u, v, n * (2 if n < a[0] else 1), '固定')
    if eid == 1540 and u.hp * a[0] > u.maxhp:
        return b.drain(u, v, a[1])
    if eid == 1582:
        one = b.inflict(u, v, status_name(a[1]), chance=a[0] / 100)
        two = b.inflict(u, u, status_name(a[3]), chance=a[2] / 100)
        if not (one or two):
            u.shield += a[4]
    if eid == 1586:
        key = status_name(a[1])
        if key in v.status:
            v.status[key] = v.turn + a[3]
        else:
            b.inflict(u, v, key, a[2], a[0] / 100)
    if eid == 1679 and c.damage > a[0] and not b.inflict(u, v, status_name(a[2]), chance=a[1] / 100):
        return b.drain(u, v, v.maxhp // a[3])
    if eid == 1700 and b.clear_stages(u, False):
        u.charges['免异常'] += a[0]
    if eid == 1723:
        return b.drain(u, v, a[0] + (a[2] if list(v.pp.values()).count(0) >= a[1] else 0))
    if eid in (1737, 2024, 2261):
        n = a[0] * sum(pp_lost(p) for p in ((u, v) if eid == 2024 else (v,) if eid == 2261 else (u,)))
        immune = b.immune(v, '固定')
        b.damage(u, v, n, '固定')
        if eid == 1737 and immune:
            b.damage(u, v, n, '真实')
    if eid == 1781 and u.shield > a[0]:
        u.give('锁回合', a[1], later=True)
    if eid == 1783:
        locked = any(p.value('锁回合') for p in (u, v))
        if _purge_both(b, u, v):
            for p in (u, v):
                b.inflict(u, p, status_name(a[0]))
        if locked:
            v.give('禁换', a[1], later=True)
    if eid == 1835:
        return b.change(v, a[0])
    if eid == 1838 and v.status:
        v.give('属性命中失效', a[0])
    if eid == 1845:
        return b.damage(u, v, (v.maxhp - v.hp) // a[0] * a[1], '固定')
    if eid == 1865:
        _random_status(b, u, u, tuple(control_names(b)) + tuple(sorted(WEAK)), a[0])
    if eid == 1866:
        _random_status(b, u, u, tuple(status_name(n) for n in a[:-1]), a[-1])
    if eid == 1871 and u.hp < v.hp:
        u.shield += abs(u.maxhp - v.maxhp)
    if eid == 1923:
        v.give('封攻', a[0])
    if eid == 1949:
        copied = False
        for k, n in v.stages.items():
            if n > 0:
                copied |= bool(b.change(u, n, (k,)))
        if copied:
            u.charges['免异常'] += a[0]
    if eid == 1981 and status_name(a[0]) in v.status:
        v.give('攻击失效', a[1])
    if eid == 1989:
        b.clear_shield(v)
        b.clear_cover(v)
    if eid == 2001 and v.up:
        b.purge(v)
        b.inflict(u, v, status_name(a[1]), a[2], a[0] / 100)
    if eid == 2002 and not v.up and b.purge(v):
        b.inflict(u, v, status_name(a[0]))
    if eid == 2052:
        v.give('必暴', a[0])
    if eid == 2061:
        _random_status(b, u, v, sorted(WEAK), a[0])
    if eid == 2156:
        if not (b.clear_shield(v) and b.inflict(u, v, status_name(a[1]), chance=a[0] / 100)):
            u.shield += a[2]
    if eid == 2172 and u.hp < u.maxhp:
        b.inflict(u, v, status_name(a[1]), chance=a[0] / 100)
    if eid == 2174:
        n = a[0] * sum(x == 0 for p in (u, v) for x in p.pp.values())
        if n and b.pink_result(u, v, n, '固定', drain=True)[1]:
            b.damage(u, v, n, '真实')
    if eid == 2181:
        return b.cleanse(u)
    if eid == 2299 and b.purge(v):
        return b.pp(v, -99, [mid for mid in v.pp if v.skills[mid].attack])
    if eid == 2363:
        return b.clear_stages(v) if v.up else b.purge(v)
    if eid == 2366 and c.damage > a[0]:
        v.give('受疗降低', a[1], a[2])
    if eid == 2369 and not c.first and _purge_both(b, u, v):
        v.give('封属', a[0], later=True)
    if eid == 2370:
        return b.heal(u, u.maxhp // a[0])
    if eid == 2466 and c.crit:
        b.purge(v)
        b.clear_stages(v)
    if eid == 2467 and not v.status:
        v.give('封属', a[0])
    if eid == 2563 and not b.inflict(u, u, status_name(a[1]), a[0]):
        v.give('属性命中失效', a[2])
    if eid == 2587:
        if count := b.cleanse(v):
            v.give('停动', count // a[0] * a[1], missed_window=v.acted)
