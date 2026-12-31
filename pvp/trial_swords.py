"""Rule 11. Resource transfer, judgment and layered shields."""

from .oracle import draw
from .soul_covenants import add_sword, judgment
from .state import CONTROL, RESTRICT, WEAK, attached_names, is_control
from .terms import status_name
from .trial_extra_i_common import active, applied, key
from .trial_glyphs import _empty
from .trial_spans import _window

RULES = {
    1320: ('iconHit', ('hit', 'opponent_used', 'turn_end'), {37475: (3, 3)}),
    1324: ('iconHit', 'hit', {31775: ()}),
    1325: ('iconInherent', 'prepare', {31791: ()}),
    1328: ('iconHit', 'prepare', {32320: (40, 2, 20, 100)}),
    1329: ('iconHit', ('hit', 'opponent_use'), {26024: (3, 2)}),
    1330: ('iconHit', 'hit', {31834: (2,), 32483: (2,)}),
    1331: ('iconHit', 'verdict', {31835: (6, 2)}),
    1333: ('iconHit', 'hit', {28111: (100, 28)}),
    1360: ('iconHit', 'prepare', {35619: (100,), 36606: (50,), 37525: (80,)}),
    1361: ('iconHit', 'hit', {32297: (2,)}),
    1387: ('iconHit', ('hit', 'shield_broken'), {32546: (250, 250), 28146: (240, 240)}),
    1460: ('iconHit', 'hit', {37524: (1, 4, 30)}),
    1583: ('iconHit', 'hit', {37878: (20,)}),
    1662: ('iconHit', 'hit', {36879: ()}),
    1757: ('iconHit', ('hit', 'turn_end'), {27840: (2, 150)}),
    1758: ('iconHit', ('hit', 'opponent_use'), {27840: (4, 2, 1)}),
    1759: ('iconHit', ('hit', 'opponent_use'), {27840: (4, 1)}),
    1760: ('iconHit', 'hit', {27841: (1,)}),
    1763: ('iconHit', 'hit', {35620: ()}),
    1764: ('iconHit', 'hit', {35620: (2,)}),
    1765: ('iconHit', 'hit', {35620: (25,)}),
    1777: ('iconHit', 'hit', {36257: (100, 27), 37315: (100, 30)}),
    1814: ('iconHit', ('hit', 'used'), {28146: (4, 100, 1, 4)}),
    1864: ('iconHit', 'hit', {29338: (100, 26, 100, 14)}),
    1908: ('iconHit', 'hit', {28164: (0, 2, 100, 2), 36309: (50, 2, 50, 2)}),
    1938: ('iconHit', 'hit', {28455: (300,)}),
    2040: ('iconHit', ('hit', 'enemy_entry'), {37039: (2, 100, 2), 29014: (3, 100, 1), 29530: (3, 100, 28)}),
    2080: ('iconHit', 'prepare', {36878: (100,)}),
    2288: ('iconInherent', 'invalid', {29015: (), 37876: ()}),
    2312: ('iconHit', ('hit', 'used'), {29093: (1, 3, 100, 2)}),
    2332: ('iconHit', 'hit', {38357: (1,)}),
    2460: ('iconHit', 'prepare', {38357: ()}),
    2462: ('iconHit', 'hit', {29338: ()}),
    2542: ('iconHit', ('hit', 'shield_broken'), {29399: (300, 3, 37)}),
    2543: ('iconHit', ('hit', 'leave'), {29399: (10175,)}),
    2546: ('iconHit', 'hit', {29409: (1,)}),
    2547: ('iconHit', 'hit', {38466: (100, 8)}),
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


SCALES = ('蓝色龙鳞', '金色龙鳞', '玄色龙鳞')


def _bite(u, n):
    u.charges['邪龙之噬'] = min(2, u.charges['邪龙之噬'] + n)
    return True


def prepare(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 1325 and not v.down:
        c.crit = True
    elif eid == 1328 and b.chance(min(a[3], a[0] + a[2] * max(0, u.uses[c.id] - 1)) / 100):
        c.multiplier *= a[1]
    elif eid == 1360 and c.user_hp_at_use > c.target_hp_at_use:
        c.multiplier *= 1 + a[0] / 100
    elif eid == 2080 and b.effective_shield(u):
        c.power = c.power * (100 + a[0]) // 100
    elif eid == 2460:
        statuses = tuple(v.status.items())
        b.cleanse(v)
        for name, stop in statuses:
            b.inflict(v, u, name, max(1, stop - v.turn))
        attached = set(u.status) & attached_names(b)
        if attached or any(is_control(b, name) for name in u.status):
            v.give('技能命中失效', 1)
        if attached or WEAK.intersection(u.status):
            c.multiplier *= 2
    else:
        return False
    return True


def _remove(b, u, v, a):
    if b.clear_stages(v) and applied(b, u, v, status_name(a[1]), a[0]):
        return True
    return b.inflict(u, u, status_name(a[3]), chance=a[2] / 100)


def _rounds(v):
    return any(e.removable and e.start <= v.turn < e.stop for e in v.effects.values())


def hit(b, c, eid, a):
    u, v, sid = c.user, c.target, c.id
    if eid in (1320, 1329, 1758, 1759, 1814, 2040):
        return _window(b, u, sid, eid, a[0])
    if eid == 1324:
        b.damage(u, v, u.maxhp, '百分比')
        v.give('禁疗', 3)
        b.sacrifice(u)
        return True
    if eid == 1330:
        return _bite(u, a[0])
    if eid == 1333:
        return u.up and applied(b, u, v, status_name(a[1]), a[0])
    if eid == 1361:
        if not v.up:
            v.give('禁疗', a[0])
            return True
        if b.clear_stages(v):
            b.heal(u, u.maxhp)
            return True
    if eid == 1387:
        u.shield += a[0]
        u.charges[key(sid, eid)] = a[1]
        return True
    if eid == 1460:
        return bool(b.damage(u, v, v.stat('spe') * a[2] * (1 + int(c.first)) // 100, '百分比'))
    if eid == 1583:
        return not c.first and bool(b.damage(u, v, b.turn * a[0], '固定'))
    if eid == 1662 and u.shield:
        old = v.hp
        amount = b.consume_shield(u)
        b.damage(u, v, amount, '固定')
        if v.hp >= old:
            b.heal(u, amount)
        return True
    if eid == 1757:
        u.charges['圣华免疫'] = a[0]
        return True
    if eid == 1760:
        return b.change(u, a[0] * (1 + int(bool(v.memory['处决印记']))))
    if eid in (1763, 1764):
        p = judgment(b, v.side)
        if eid == 1763 and p and p.hp * 2 > p.maxhp:
            add_sword(b, u.side)
            return True
        if eid == 1764 and (not p or p.hp * a[0] < p.maxhp):
            b.party[u.side]['再裁决'] = b.turn + 1
            return True
    if eid == 1765:
        n = u.maxhp * a[0] // 100
        lost = b.damage(u, v, n, '真实' if v.memory['处决印记'] else '百分比')
        b.heal(u, lost)
        return bool(lost)
    if eid == 1777:
        had = _rounds(v)
        purged = b.purge(v)
        return purged if had else applied(b, u, v, status_name(a[1]), a[0])
    if eid == 1864:
        return _remove(b, u, v, a)
    if eid == 1908:
        self_hit = b.chance(a[0] / 100)
        return bool(b.damage(u, u if self_hit else v, u.maxhp // (a[1] if self_hit else a[3]), '百分比'))
    if eid == 1938:
        v.shield += a[0]
        return True
    if eid == 2312:
        recovered = b.heal(u, u.maxhp // a[0])
        if recovered:
            u.give(key(sid, eid), a[1], recovered * a[2] // 100)
        return bool(recovered)
    if eid == 2332 and b.cleanse(u):
        v.give('禁换', a[0], later=True)
        return True
    if eid == 2462:
        remaining = u.charges.pop('邪龙之噬', 0)
        for name in SCALES:
            if remaining and not u.memory[name]:
                u.memory[name] = 1
                remaining -= 1
        u.charges['龙鳞穿伤'] = 25 * sum(bool(u.memory[name]) for name in SCALES)
        return bool(u.charges['龙鳞穿伤'])
    if eid == 2542:
        u.shield += a[0]
        u.charges['砥砺盾'] = a[0]
        return True
    if eid == 2543:
        u.charges['转移砥砺'] = 1
        return True
    if eid == 2546:
        u.charges['米罗遗愿'] = a[0]
        b.sacrifice(u)
        return True
    if eid == 2547 and not _rounds(u) and not u.up:
        return applied(b, u, v, status_name(a[1]), a[0])
    return False


def verdict(b, c, eid, a, ko):
    if ko:
        b.party[c.target.side]['冥妖害怕'] = 1
        return _bite(c.user, a[1])
    return False


def invalid(b, c, eid, a):
    c.target.give('琼花仙荼', 3, removable=False)
    return True


def shield_broken(b, u, v, sid, eid, a, kind):
    if kind != '盾' or u.shield:
        return False
    if eid == 2542:
        return bool(u.charges.pop('砥砺盾', 0))
    if n := u.charges.pop(key(sid, eid), 0):
        return not b.shield_disabled(u) and bool(b.damage(u, v, n, '固定'))
    return False


def leave(b, u, v, sid, eid, a, reason):
    if u.spend('转移砥砺') and u.shield:
        n = min(u.shield, u.charges.pop('砥砺盾', 0))
        b.party[u.side]['砥砺盾'] = n
        return bool(n)
    return False


def milo(b, u):
    n = u.charges.pop('米罗遗愿', 0)
    if not n:
        return
    u.memory['消逝'] = 1
    for p in b.teams[u.side]:
        if p is not u and p.out and not p.hp and not p.memory['消逝']:
            b.set_hp(p, min(n, p.maxhp), '复活', src=u, reason='米罗遗愿')
            p.out = False
            break


def opponent_use(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 1329 and c.move.attack:
        return _bite(u, a[1])
    if eid == 1758 and c.move.attack:
        _empty(b, v, a[1])
        add_sword(b, u.side)
        return True
    if eid == 1759 and not c.move.attack and (p := judgment(b, v.side)):
        return bool(b.pp(p, -a[1]))
    return False


def opponent_used(b, u, v, sid, eid, a, c):
    if c.move.attack and c.missed and active(b, u, sid, eid):
        u.temp[key(sid, eid)] = 1
        return True


def turn_end(b, u, v, sid, eid, a):
    if eid == 1757:
        count = u.temp.pop('圣华免疫次数', 0)
        for _ in range(count):
            b.damage(u, v, a[1], '真实')
        return bool(count)
    if u.temp.pop(key(sid, eid), 0) and active(b, u, sid, eid):
        return bool(b.drain(u, v, v.maxhp // a[1]))
    return False


def used(b, u, v, sid, eid, a, c):
    if eid == 1814 and active(b, u, sid, eid):
        return applied(b, u, v, status_name(a[2]), a[1]) or bool(b.drain(u, v, v.maxhp // a[3]))
    if eid == 2312 and (amount := u.value(key(sid, eid))):
        if b.pink_result(u, v, amount)[1]:
            for name in draw(b, u, sorted((set(CONTROL) | WEAK) - RESTRICT), a[3]):
                b.inflict(u, v, name)
        return True
    return False


def enemy_entry(b, u, v, sid, eid, a):
    if v.temp['已切换'] and active(b, u, sid, eid):
        return applied(b, u, v, status_name(a[2]), a[1])
    return False
