"""Rule 11. Timed sources, marked targets and pre-attack priorities."""

from collections import Counter

from .catalog import effectiveness
from .oracle import draw
from .state import RESTRICT, WEAK
from .soul_closing import ROBOTS
from .soul_lanterns import _quarry, mark

RULES = {
    1699: ('iconHit', 'hit', {35182: (1,)}),
    2030: ('iconInherent', 'priority', {37210: ()}),
    2083: ('iconInherent', 'priority', {37398: (), 28957: ()}),
    2110: ('iconInherent', 'prepare', {37094: ()}),
    2118: ('iconHit', 'hit', {37209: (2, 4)}),
    2119: ('iconHit', 'hit', {28654: (2, 100)}),
    2120: ('iconHit', 'hit', {37211: (1, 50)}),
    2121: ('iconHit', 'verdict', {37211: (30,)}),
    2170: ('iconInherent', ('priority', 'sure_hit'), {37316: (), 37319: ()}),
    2175: ('iconInherent', 'invalid', {29242: (), 28707: (3,)}),
    2182: ('iconHit', ('hit', 'before_damage'), {37373: (1, 1, 10)}),
    2256: ('iconHit', 'hit', {37787: (2,)}),
    2258: ('iconInherent', 'priority', {37762: ()}),
    2259: ('iconInherent', 'priority', {37787: ()}),
    2275: ('iconHit', 'verdict', {37864: ()}),
    2276: ('iconHit', 'hit', {29004: ()}),
    2277: ('iconHit', 'hit', {29006: ()}),
    2278: ('iconHit', 'prepare', {37863: (75, 75, 50)}),
    2279: ('iconHit', 'verdict', {37864: (60,)}),
    2283: ('iconHit', ('hit', 'leave'), {29012: (800, 50, 50)}),
    2339: ('iconComp', ('hit', 'priority', 'prepare'), {38085: ()}),
    2350: ('iconHit', ('prepare', 'hit'), {38489: (30,)}),
    2357: ('iconHit', 'verdict', {38131: ()}),
    2358: ('iconInherent', ('allow_zero_pp', 'prepare'), {38147: ()}),
    2359: ('iconInherent', ('allow_zero_pp', 'use'), {38148: ()}),
    2381: ('iconHit', 'hit', {38186: (30,)}),
    2386: ('iconHit', ('prepare', 'hit'), {38232: (4, 100)}),
    2464: ('iconHit', ('prepare', 'hit'), {38374: (100,)}),
    2465: ('iconHit', 'hit', {38375: (3,)}),
    2474: ('iconInherent', ('use', 'sure_hit'), {38373: (), 29339: (), 29340: (), 38374: (), 38375: ()}),
    2475: ('iconHit', 'hit', {29339: ()}),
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


def _believers(b, v):
    return all(p.memory['信仰对象'] for p in b.members(v.side))


def _only(b, v, faith):
    return all(p is v or not p.hp or bool(p.memory['信仰对象']) != faith for p in b.members(v.side))


def _dragon(u, eid):
    return bool(u.memory['玄源之㡣阵亡' if eid == 2358 else '金祖之龍阵亡'])


def allow_zero_pp(b, u, v, sid, eid, a, mid):
    return sid == mid and _dragon(u, eid)


def sure_hit(b, u, mid, eid, a):
    if eid == 2474:
        return _believers(b, b.enemy(u))
    return not b.enemy(u).status


def priority(b, u, mid, eid, a):
    v = b.enemy(u)
    if eid == 2030:
        return int(effectiveness(u.skills[mid].element, v.element) < 1)
    if eid == 2170:
        return int(not v.status)
    if eid == 2258 and '超频' in u.status:
        return u.skills[mid].priority
    if eid == 2259 and u.cover:
        return 2
    return 0  # 2083 and 2339 are evaluated only with the opponent's actual choice.


def opposed(b, u, mid, other):
    from .trial_effects import has

    v = b.enemy(u)
    if (
        mid in (37398, 28957)
        and other in v.skills
        and v.skills[other].sure
        and has(mid, 2083, rules_version=b.rules_version)
    ):
        return 3
    if mid == 38085 and other in v.skills and not v.skills[other].fifth:
        return -3
    return 0


def use(b, u, v, sid, eid, a, c):
    if c.id != sid:
        return
    if eid == 2474 and _believers(b, v):
        c.bypass = True
        return True
    if eid == 2359 and _dragon(u, eid):
        c.thorn = True
        return True


def _bench(b, u, v, high):
    candidates = [p for p in b.members(v.side) if p.hp and p is not v and not p.memory['狩杀之的']]
    if candidates:
        p = (max if high else min)(candidates, key=lambda p: effectiveness(p.element, u.element))
        mark(b, u, p)


def _share(b, u, v, a):
    before = u.hp
    b.set_hp(u, max(0, before - u.shield - u.cover), '消耗', src=u, reason='昊海垂天')
    spent = before - u.hp
    allies = [p for p in b.members(u.side) if p is not u and p.hp]
    for p in allies:
        b.heal(p, spent // len(allies))
    if spent > a[0]:
        removed = sum(b.clear_shield(p) + b.clear_cover(p) for p in (u, v))
        limit = (u.maxhp - u.charges['昊海上限']) * a[2] // 100 - u.charges['昊海上限']
        gain = max(0, min(removed * a[1] // 100, limit))
        if gain:
            u.charges['昊海上限'] += gain
            b.adjust_hp_stat(u, gain, '昊海临时上限', raise_current=False)
    if not u.hp:
        b.blessing(u)


def leave(b, u, v, sid, eid, a, reason):
    if n := u.charges.pop('昊海上限', 0):
        b.limit_hp(u, u.maxhp - n, src=u, reason='昊海离场撤销')
        return True


def _mode(b, u, v):
    living = [p for p in b.members(v.side) if p.hp]
    for p in living:
        b.heal(p, 404)
        b.damage(u, p, 404, '固定')
    counts = Counter(p.maxhp - p.hp for p in living if p.hp)
    peak = max(counts.values(), default=0)
    if peak > 1:
        for p in living:
            if p.hp and counts[p.maxhp - p.hp] != peak:
                b.ko(u, p, instant=True)


def before_damage(b, u, v, sid, eid, a, c):
    if u.spend('时钟耗气'):
        consumed = max(0, -b.pp(u, -99, [c.pp_slot]))
        c.power = c.power * (100 + consumed // a[1] * a[2]) // 100
        return True


def prepare(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 2110:
        c.link_bonus = (
            sum(
                p.memory['未来链接']
                for p in b.members(u.side)
                if p is not u and p.hp and p.element == v.element
            )
            / 2
        )
    if eid == 2278:
        scale = 100 + (a[2] if u.charges['狩杀之魂'] else 0)
        if v.memory['狩杀之的']:
            c.multiplier *= 1 + a[0] * scale / 10000
        else:
            u.temp['森语禁伤'] = 1
            if target := _quarry(b, u):
                b.damage(u, v, target.hp * a[1] * scale // 10000, '百分比')
    if eid == 2339:
        selected = v.skills.get(v.temp.get('选择编号'))
        if selected and not selected.fifth:
            c.floor = max(c.floor, u.temp['实受攻击伤害'] * 3)
        elif selected:
            c.tide_heal = True
    if eid == 2350:
        c.floor = max(c.floor, (u.maxhp - u.hp) * a[0] * (1 if v.down else 2) // 100)
        c.site_heal = not v.down
    if eid == 2358 and _dragon(u, eid):
        c.ignore_positive_defense = True
    if eid == 2386 and b.immune(v, '百分比'):
        u.temp['增伤'] += a[1] / 100
    if eid == 2464 and not v.memory['信仰对象']:
        if _only(b, v, False):
            c.faith_lethal = True
        else:
            c.power = c.power * (100 + a[0]) // 100


def siphon(b, u, v, n):
    loss = b.siphon_hp(u, v, n)
    if loss:
        b.heal(u, loss)
        if b.rules_version < 15 and not v.hp:
            b.blessing(v)
    return loss


def hit(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 1699:
        u.charges['奔涌之潮'] = a[0]
    elif eid == 2118:
        if u.spend('烛'):
            v.give('封属', a[0])
        else:
            b.drain(u, v, v.maxhp // a[1])
    elif eid == 2119 and b.cleanse(u):
        u.charges['烛'] = 1
        u.give('增伤', a[0], a[1] / 100, later=True)
    elif eid == 2120 and effectiveness(u.element, v.element) > 1:
        u.charges['下次攻击减伤'] += a[0]
    elif eid == 2182:
        u.charges['时钟耗气'] = a[0]
    elif eid == 2256 and '超频' in u.status:
        u.give('登神日', a[0] + max(0, u.remaining(u.status['超频']) - 1))
    elif eid in (2276, 2277):
        _bench(b, u, v, eid == 2276)
    elif eid == 2283:
        _share(b, u, v, a)
    elif eid == 2339 and getattr(c, 'tide_heal', False):
        b.heal(u, u.maxhp // 3)
    elif eid == 2350 and getattr(c, 'site_heal', False):
        b.heal(u, c.damage)
    elif eid == 2381:
        n = v.maxhp * a[0] // 100
        if u.shield or u.cover:
            b.clear_shield(u)
            b.clear_cover(u)
            return siphon(b, u, v, n)
        return b.drain(u, v, n)
    elif eid == 2386:
        return b.drain(u, v, v.maxhp // a[0])
    elif eid == 2464 and getattr(c, 'faith_lethal', False):
        b.ko(u, v, instant=True)
    elif eid == 2465 and v.memory['信仰对象']:
        if _only(b, v, True):
            b.ko(u, v, instant=True)
        else:
            b.drain(u, v, v.maxhp // a[0])
    elif eid == 2475 and _believers(b, v):
        _mode(b, u, v)
    else:
        return False
    return True


def invalid(b, c, eid, a):
    for status in draw(b, c.user, tuple(sorted(WEAK - RESTRICT)), 2):
        b.inflict(c.user, c.target, status)
    return True


def verdict(b, c, eid, a, ko):
    u, v = c.user, c.target
    if eid == 2121 and not ko:
        if not b.drain(u, v, v.maxhp * a[0] // 100):
            b.party[u.side]['破命延续'] = (b.turn + 1, a[0])
    elif eid == 2275 and not ko:
        mark(b, u, v)
    elif eid == 2279 and ko and v.memory['狩杀之的']:
        b.party[v.side]['狩杀补位'] = 1
        u.charges['猎物增伤'] = a[0] * u.charges['狩杀之魂']
    elif eid == 2357 and ko:
        b.heal(u, u.maxhp)
        side = b.party[u.side]
        side['和平对抗'] = side.get('和平对抗', 0) + 1 + sum(p.uid in ROBOTS for p in b.members(u.side))
    else:
        return False
    return True


def linked_multiplier(b, c, element):
    """243. Select one contributor per cast, never debit a preview or sibling segment twice."""
    v = c.target
    if hasattr(c, 'link_factor'):
        return c.link_factor
    if c.bonus or not v.memory['未来链接']:
        return c.factor
    if not any(p.hp and p.soul == 1806 for p in b.members(v.side)):
        return c.factor
    candidates = [p for p in b.members(v.side) if p.hp and p.memory['未来链接']]
    if not candidates:
        return c.factor
    donor = min(candidates, key=lambda p: effectiveness(element, p.element))
    c.link_factor = effectiveness(element, donor.element)
    if not c.segment:
        c.link_slot = donor.slot
    return c.link_factor


def debit_link(b, c):
    slot = vars(c).pop('link_slot', None)
    if slot is not None:
        p = b.teams[c.target.side][slot]
        if p.memory['未来链接'] > 0:
            p.memory['未来链接'] -= 1


def continue_segments(c, segment):
    # Keep the activation on the originating cast. In particular, a donor's
    # last link and a skill's penetration belong to all segments of that cast.
    for name in (
        'link_factor',
        'link_bonus',
        'uncapped',
        'thorn',
        'project_attack',
        'reverse_matchup',
        'deity',
        'star_floor',
        'xiang_bonus',
        'foe_offense',
        'review_defense',
    ):
        if name in vars(c):
            setattr(segment, name, vars(c)[name])
