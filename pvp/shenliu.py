"""神流 (4982, 2183/2584). SeerAPI 609–620, trial rules 14 and later.

The party owns rituals and miracles. The element FIFO belongs to the carrier.
See docs/shenliu.md for the deliberately provisional timing decisions.
"""
from .catalog import parts
from .soul_terms import _verified

ROWS = {
    (29559, 144): (3,), (38695, 2640): (), (38695, 2641): (15, 1),
    (29552, 2643): (3, 1), (29553, 2644): (4, 3, 2, 2, 100),
    (29553, 2645): (100, 50), (29553, 2646): (), (38696, 2648): (50, 1),
    (38697, 2650): (), (38697, 2651): (1, 30), (38697, 2652): (),
}
RITES = ('源质', '偏光', '和谐')
MENTIONS = {38695: 1, 38696: 2, 29552: 3, 29553: 3}


def owner(u):
    return (u.uid, u.soul, u.soul_eid) == (4982, 2183, 2584)


def elements(u):
    code = u.memory['神代元素']
    return tuple(map(int, str(code))) if code else ()


def assign(b, u, points):
    """Positive grass changes both HP values. Losing grass only clamps HP."""
    old = elements(u)
    points = points[-3:]
    for index, keys in ((1, ('atk', 'def')), (2, ('spa', 'spd'))):
        delta = 40 * (points.count(index) - old.count(index))
        for key in keys:
            u.base[key] += delta
    delta = 60 * (points.count(3) - old.count(3))
    b.adjust_hp_stat(u, delta, '神代元素·草')
    u.memory['神代元素'] = sum(p * 10**i for i, p in enumerate(reversed(points)))
    b.note(u, '神代元素 ' + (''.join(' 水火草'[i] for i in points) or '耗尽'))


def miracles(b, side):
    return [r for r in RITES if b.party[side].get('神迹·' + r)]


def active(b, side, r):
    return b.party[side].get('仪式·' + r, 0) >= b.turn


def open_rites(b, side, refresh=False):
    party = b.party[side]
    for r in RITES:
        if not party.get('神迹·' + r) and (refresh or not active(b, side, r)):
            party['仪式·' + r] = b.turn + 3


def complete(b, u, r):
    party = b.party[u.side]
    party.pop('仪式·' + r, None)
    party['神迹·' + r] = 1
    b.note(u, '完成仪式·' + r)


def enter(b, u, v):
    open_rites(b, u.side, refresh=True)
    if u.memory['神流救援'] == 1:
        boosted = b.clear_stages(v)
        timed = b.purge(v)
        if boosted or timed:
            u.memory['神流救援'] = 2
            for r in RITES:
                if active(b, u.side, r):
                    complete(b, u, r)
            u.give('免异常', 3)


def leave(b, u, v, reason):
    # Elements follow the current entry. Miracles and rescue credit have longer lifetimes.
    if elements(u):
        assign(b, u, ())


def used(b, c):
    u = c.user
    if not owner(u):
        return
    u.temp['神流已用'] = 1
    factor = 2 if miracles(b, u.side) else 1
    if c.first:
        c.target.give('封属', factor)
    elif c.move.attack:
        c.multiplier *= 1 + .75 * factor
    if c.id == 38697:
        u.charges['神话使用'] += 1


def landed(b, c):
    u = c.user
    from .trial_effects import has
    if (not u.hp or not owner(u) or c.invalid or c.missed or c.interrupted
            or has(c.id, 2650, rules_version=b.rules_version)):
        return
    point = 3 if not c.move.attack else 2 if c.move.special else 1
    assign(b, u, elements(u) + (point,))


def finish(b, u, v):
    if u.value('神话吸取') and v.hp:
        b.drain(u, v, min(u.value('神话吸取'), u.maxhp * 30 // 100), '固定')
    point = MENTIONS.get(u.temp['选择编号'])
    if point and not u.temp['神流已用'] and u.hp:
        assign(b, u, elements(u) + (point,))
        b.heal(u, u.maxhp // 3, skill=False)
        if len(elements(u)) == 3:
            b.cleanse(u)


def end_round(b, side):
    u, v = b.front(side), b.front(1-side)
    if u.hp and v.hp and u.value('神式吸取'):
        turns, divisor, threshold, dodge, pct = ROWS[29553, 2644]
        if b.immune(v, '百分比'):
            u.give('闪避攻击', dodge, pct/100, later=True)
        else:
            b.drain(u, v, v.maxhp * (2 if u.hp * threshold < u.maxhp else 1) // divisor)
    for p in b.members(side):
        if not owner(p) or (b.rules_version >= 15 and (p is not u or not p.hp)):
            continue
        points = elements(p)
        if len(points) == 3 and active(b, side, r := RITES[len(set(points))-1]):
            assign(b, p, ())
            complete(b, p, r)
    for r in RITES:
        if b.party[side].get('仪式·' + r) == b.turn:
            b.party[side].pop('仪式·' + r)


def survive(b, dst):
    """An actual lethal HP loss, never sacrifice or a bench tick."""
    if dst.hp or dst.out or dst is not b.front(dst.side):
        return
    if dst.spend('神话续命'):
        b._recover(dst, 1, skill=True, lethal=True)
        return
    if owner(dst):
        available = miracles(b, dst.side)
        if available:
            r = b.rng.choice(available)
            del b.party[dst.side]['神迹·' + r]
            b._recover(dst, 1, skill=False, lethal=True)
            b.inflict(dst, b.enemy(dst), '睡眠', 1)
        return
    from .soul_group_b_special import blocks_bench_target
    for p in b.members(dst.side):
        if not owner(p) or not p.hp or p.memory['神流已救']:
            continue
        # The rescue targets an ally from the bench (552). The later entry
        # effect has a different source and is deliberately not gated here.
        allowed = (b.bench_target(p, dst) if b.rules_version >= 15
                   else not blocks_bench_target(b, p, dst))
        if allowed:
            _verified(2183, 2584, (1, 0))
            p.memory['神流已救'] = 1
            if b._recover(dst, 1, skill=False, lethal=True) and dst.hp:
                p.memory['神流救援'] = 1
                b.party[dst.side]['神流驱逐'] = p.slot + 1
            return


def harmony(b, dst, cast):
    if (cast and b.party[dst.side].get('神迹·和谐') and dst is b.front(dst.side)
            and not set(parts(cast.move.element)).intersection(('水', '火', '草'))):
        return .3 if owner(dst) else .1
    return 0


def polarize(b, src, loss):
    if src.hp and src is b.front(src.side) and b.party[src.side].get('神迹·偏光'):
        b.heal(src, loss * (45 if owner(src) else 15) // 100, skill=False)


def allow_zero_pp(b, u, v, mid):
    return bool(u.value('神木免气') or b.party[u.side].get('神迹·源质'))


def victory(b, c, eid, a):
    # Glossary 414. The registry has checked the final opponent and excluded sacrifice.
    u = c.user
    u.charges['神话续命'] += 1 + int(any(active(b, u.side, r) for r in RITES))
    return True


def hit(b, c, eid, a):
    u, v = c.user, c.target
    points = elements(u)
    if eid == 144:
        b.party[u.side]['祈祷免异常'] = a[0]
        b.sacrifice(u)
    elif eid == 2640:
        total = v.shield + v.cover
        equal = v.shield == v.cover
        if total:
            b.heal(u, total)
            if equal:
                b.clear_shield(v)
                b.clear_cover(v)
                b.damage(u, v, total // 2, '固定')
        return bool(total)
    elif eid == 2641:
        count = points.count(1)
        if count:
            u.give('神海减伤', count * a[1])
            b.damage(u, v, v.maxhp * count * a[0] // 100, '百分比')
        return bool(count)
    elif eid == 2643:
        count = points.count(3)
        if count:
            b.heal(u, u.maxhp * count // a[0])
            u.give('神木免气', count * a[1], missed_window=True)
        return bool(count)
    elif eid == 2644:
        u.give('神式吸取', a[0])
    elif eid == 2645:
        if not b.cleanse(u):
            return False
        for p in b.members(u.side):
            if p is not u and p.hp:
                b.heal(p, a[0] + points.count(3)*a[1])
    elif eid == 2646:
        open_rites(b, u.side)
    elif eid == 2648:
        count = points.count(2)
        if count:
            u.give('神烬减伤', count * a[1])
        return bool(count)
    elif eid == 2651:
        if not points:
            return False
        b.purge(v)
        b.clear_stages(v)
        b.cleanse(v)
        if u.charges['神话使用'] == 1 and c.damage:
            u.give('神话吸取', len(set(points))*a[0], c.damage)
    else:
        raise ValueError(eid)
    return True


HOOKS = {'enter': enter, 'finish': finish, 'allow_zero_pp': allow_zero_pp}
HOOKS_V15 = {**HOOKS, 'leave': leave}
