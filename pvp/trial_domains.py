"""Rule 11. Domains, turn expiry, one-use tickets and replacement grants."""

from .soul_arrivals import carries
from .soul_moons import domain, owns
from .terms import status_name
from .trial_extra_i_common import active, acted, applied, key
from .trial_reactions import _next
from .trial_spans import _window

RULES = {
    1319: (
        'iconHit',
        ('hit', 'defeated'),
        {37325: (1, 1, 1, 1, 1, 1), 36577: (2, 2, 0, 0, 0, 0), 37294: (2, 0, 2, 0, 2, 0)},
    ),
    1459: ('iconHit', 'hit', {37660: (100, 1, 2)}),
    1631: ('iconHit', ('hit', 'after_turn', 'defeated'), {27920: (3, 3), 27999: (3, 3)}),
    1635: ('iconHit', ('hit', 'after_turn'), {29019: (500, 3)}),
    1664: ('iconHit', ('hit', 'verdict', 'opponent_use'), {38426: (120,)}),
    1666: ('iconHit', 'prepare', {34890: (5, 10, 15), 38461: (8, 10, 16)}),
    1667: ('iconHit', 'hit', {34895: ()}),
    1675: ('iconHit', 'hit', {38426: (2,)}),
    1720: ('iconHit', 'hit', {35615: (40,), 36628: (60,)}),
    1734: ('iconHit', ('before_damage', 'hit'), {35653: (100, 6, 100), 36846: (100, 20, 75)}),
    1846: ('iconHit', 'hit', {36706: (2, 2)}),
    1906: ('iconHit', ('hit', 'after_ko', 'after_turn'), {36392: ()}),
    2004: ('iconHit', 'hit', {37880: (100, 28), 28319: (100, 32)}),
    2005: ('iconHit', 'hit', {28319: (100, 6, 600)}),
    2007: ('iconHit', ('hit', 'use', 'after_turn'), {28320: (4, 1, 300)}),
    2008: ('iconHit', ('hit', 'boosts_cleared'), {28320: (4, 1)}),
    2009: ('iconHit', 'hit', {36627: (2,), 36776: (2,), 29004: (2,), 29006: (2,)}),
    2010: ('iconHit', 'prepare', {36628: (60, 6)}),
    2129: ('iconHit', 'hit', {37025: (120, 120)}),
    2196: ('iconHit', 'hit', {28928: (100, 14), 29143: (100, 16)}),
    2205: ('iconInherent', 'prepare', {38079: ()}),
    2229: ('iconHit', ('hit', 'use', 'boosts_cleared', 'purged'), {29019: (3,)}),
    2239: ('iconHit', 'hit', {28896: (1, 3)}),
    2248: ('iconHit', 'hit', {29372: (170,)}),
    2297: ('iconHit', 'hit', {38425: (1,)}),
    2331: ('iconInherent', 'hit', {38424: ()}),
    2338: ('iconHit', 'hit', {38078: (120,)}),
    2340: ('iconHit', 'hit', {38210: (), 38078: (), 38085: ()}),
    2504: ('iconInherent', 'hit', {38426: ()}),
    2507: ('iconHit', 'hit', {38437: ()}),
    2524: ('iconInherent', 'prepare', {38451: ()}),
    2539: ('iconInherent', 'allow_zero_pp', {38461: ()}),
    2540: ('iconHit', 'hit', {38461: (0, 1, 1)}),
    2555: ('iconHit', 'verdict', {38494: (3,)}),
    2575: ('iconHit', 'hit', {38540: (2, 2)}),
    2601: ('iconHit', 'hit', {38592: (0, 100, 6)}),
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


def allow_zero_pp(b, u, v, sid, eid, a, mid):
    return bool(domain(u))


def blocks_pp(b, u):
    v = b.enemy(u)
    return (
        u is b.front(u.side)
        and domain(v)
        and carries(v, 38461, 2539, ())
        and b._acting == (u.side, u.slot, u.entries)
    )


def prepare(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 1666:
        c.hits = b.rng.randint(a[0], a[2] if domain(u) else a[1])
    elif eid == 2010:
        # 2010 literally specifies multiples, unlike 2114's six percent.
        count = b.effective_shield(v) // a[0]
        if not count:
            return False
        c.multiplier *= count * a[1]
    elif eid == 2205 and u.status:
        c.reverse_matchup = True
    elif eid == 2524 and v.up:
        c.borrow_attack = max(v.stat('atk'), v.stat('spa'))
    else:
        return False
    return True


def before_damage(b, u, v, sid, eid, a, c):
    if (
        c.id == sid
        and c.allows(eid)
        and not any(e.removable and e.start <= v.turn < e.stop for e in v.effects.values())
    ):
        c.multiplier *= 1 + a[2] / 100
        return True
    return False


def _crown(b, u):
    if not u.due_effect('玺不耗'):
        return False
    u.consume_due('玺不耗')
    b.pp(u, -99)
    if u.hp:
        b.set_hp(u, 1, '减少', reason='八方无人来朝')
        u.give('禁换', 1, later=True, removable=False)
    return True


def _martial(b, u, v, a):
    from .soul_group_d_late import _martial as martial

    if martial(b, u):
        v.marks.pop('武道', None)
        v.charges.pop('胜之道', None)
        b.party[v.side].pop('不武', None)
        if b.inflict(u, v, '衰弱', a[0]):
            return True
    v.give('停动', a[1], missed_window=acted(v))
    return True


def hit(b, c, eid, a):
    u, v, sid = c.user, c.target, c.id
    if eid == 1319:
        u.marks['遗赠配招'] = sid
        return True
    if eid == 1459:
        if not (c.first and applied(b, u, v, status_name(a[1]), a[0])):
            v.give('封属', a[2], missed_window=acted(v))
        return True
    if eid in (1631, 2007, 2008, 2229):
        return _window(b, u, sid, eid, a[0])
    if eid == 1635:
        b.heal(u, a[0])
        return _window(b, u, sid, eid, a[1])
    if eid == 1664 and c.first:
        u.give('弱攻判定', 1, a[0])
        return True
    if eid == 1667:
        b.inflict(u, v, '束缚')
        v.give('禁换', 2, later=True)
        return True
    if eid == 1675 and b.reverse_up(v):
        v.give('禁疗', a[0], missed_window=acted(v))
        return True
    if eid == 1720:
        return bool(b.damage(u, v, b.effective_shield(v) * a[0] // 100, '真实'))
    if eid == 1734 and b.purge(v):
        b.inflict(u, v, status_name(a[1]), chance=a[0] / 100)
        return True
    if eid == 1846 and not c.crit:
        return _next(u, a[0], a[1])
    if eid == 1906 and not u.memory['已用八方']:
        u.memory['已用八方'] = 1
        b.purge(v)
        b.clear_shield(v)
        b.clear_cover(v)
        b.heal(u, u.maxhp)
        b.pp(u, 99)
        u.charges['永昌玺'] = 6
        u.give('玺不耗', 7, removable=False)
        return True
    if eid == 2004:
        return not v.up and applied(b, u, v, status_name(a[1]), a[0])
    if eid == 2005:
        if not applied(b, u, v, status_name(a[1]), a[0]):
            v.shield += a[2]
        return True
    if eid == 2009 and v.status:
        v.give('封属', a[0], missed_window=acted(v))
        return True
    if eid == 2129 and c.damage:
        amount = c.damage * a[0] * (100 + (a[1] if c.first else 0)) // 10000
        old = v.hp
        b.damage(u, v, amount, '百分比')
        if v.hp >= old:
            b.damage(u, v, amount, '真实')
        return True
    if eid == 2196:
        return b.inflict(u, u, status_name(a[1]), chance=a[0] / 100)
    if eid == 2239:
        u.charges['孢子守护'] += a[0]
        return True
    if eid == 2248:
        return bool(b.pp(u, u.pp[c.pp_slot] * a[0] // 100, [m for m in u.pp if m != c.pp_slot]))
    if eid == 2297 and b.reverse_down(u):
        return b.change(u, a[0])
    if eid == 2331 and c.broke_guard:
        return b.purge(v)
    if eid == 2338 and not c.first:
        return bool(b.damage(u, v, (u.temp['技能承伤'] + u.temp['属性承伤']) * a[0] // 100, '百分比'))
    if eid == 2340:
        for status, stop in tuple(u.status.items()):
            b.inflict(u, v, status, max(1, stop - u.turn))
        return bool(b.cleanse(u))
    if eid == 2504:
        u.charges['告天已中'] = 1
        return True
    if eid == 2507 and owns(b, v.side, '血月') and owns(b, v.side, '寒月'):
        b.party[0]['双月锁定'] = 1
        return True
    if eid == 2540:
        count = sum(p.temp['精灵先制'] == a[0] for p in (u, v))
        if count:
            v.give('降先制', a[1], count * a[2], later=True)
        return bool(count)
    if eid == 2575:
        return _martial(b, u, v, a)
    if eid == 2601:
        other = v.skills.get(v.temp['选择编号'])
        if other and other.power > c.move.power:
            return applied(b, u, v, status_name(a[2]), a[1])
    return False


def opponent_use(b, u, v, sid, eid, a, c):
    if eid == 2239:
        # Unlike 28896, 29552 has no accompanying soul to cancel the charge.
        if c.move.attack and '火' in c.move.element:
            return bool(u.charges.pop('孢子守护', 0))
        return False
    if c.move.attack and c.move.power < u.value('弱攻判定'):
        c.invalid = True
        return True


def use(b, u, v, sid, eid, a, c):
    if active(b, u, sid, eid):
        if eid == 2229:
            return b.change(u, 1)
        return bool(b.heal(u, u.maxhp // a[1]))


def purged(b, u, v, sid, eid, a, removed):
    if key(sid, eid) in removed:
        b.trigger('enter', u)
        return True


def boosts_cleared(b, u, v, sid, eid, a, removed):
    if active(b, u, sid, eid):
        if eid == 2008:
            u.charges['免异常'] += a[1]
        else:
            b.trigger('enter', u)
        return True


def _retaliate(b, u, v, sid, eid, a):
    if u.due_value(key(sid, eid)) and not u.temp['实受攻击伤害'] and not u.temp['未受攻结算']:
        u.temp['未受攻结算'] = 1
        return bool(b.damage(u, v, v.maxhp // a[1], '百分比'))
    return False


def defeated(b, u, v, sid, eid, a):
    if eid == 1631:
        return _retaliate(b, u, v, sid, eid, a)
    if sid == u.marks.get('遗赠配招') and not u.temp['主动退场']:
        u.marks.pop('遗赠配招')
        b.party[u.side]['遗赠等级'] = a
        return True


def verdict(b, c, eid, a, ko):
    if not ko:
        return False
    if eid == 1664 and c.first:
        c.user.give('弱攻判定', 1, a[0], later=True)
        return True
    if eid == 2555:
        c.user.give('法念不减', a[0], removable=False)
        return True
    return False


def after_ko(b, u, v, sid, eid, a, c):
    return u.value('玺不耗') and _crown(b, u)


def after_turn(b, u, v, sid, eid, a):
    marker = key(sid, eid)
    if eid == 1631:
        return _retaliate(b, u, v, sid, eid, a)
    if eid == 1635 and marker in u._expired:
        return bool(b.heal(u, u.maxhp))
    if eid == 1906 and '玺不耗' in u._expired:
        return _crown(b, u)
    if eid == 2007 and u.due_value(marker) and v.up:
        loss = b.drain(u, v, a[2])
        v.shield += loss
        return bool(loss)
    return False
