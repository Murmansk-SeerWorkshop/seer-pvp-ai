"""Held grants, conditional hits and one-use effects under rules version 11."""

from .terms import status_name
from .trial_extra_a_common import inflict
from .trial_extra_e_common import feedback
from .trial_extra_i_common import active, acted, arm, key

RULES = {
    1817: ('iconHit', 'hit', {35940: ()}),
    1818: ('iconHit', 'hit', {27996: (2,), 38424: (1,)}),
    1819: ('iconHit', 'hit', {35944: (100, 15, 1)}),
    1820: ('iconHit', 'hit', {35945: (300, 200), 38284: (100, 200)}),
    531: ('iconHit', 'hit', {36786: ()}),
    607: ('iconHit', ('hit', 'opponent_use'), {38707: (2, 0, 1, 0, 0, 1, 0, 1, 0)}),
    2642: ('iconHit', ('hit', 'opponent_used'), {29552: (4, 100, 27, 1)}),
    2675: ('iconHit', ('hit', 'opponent_used'), {29552: ()}),
    2647: ('iconHit', 'hit', {38696: (100, 2, 22)}),
    2674: ('iconHit', 'hit', {38696: (100, 22, 2)}),
    602: ('iconHit', ('hit', 'use'), {28407: (3, 1, 0, 0, 0, 0, -1, -1, 0)}),
    157: ('iconHit', ('hit', 'on_attack'), {27024: (3,), 28406: (3,)}),
    951: ('iconHit', 'hit', {30190: (1,), 36791: (1,)}),
    793: ('iconHit', ('hit', 'finish'), {30071: (200, 2, 150), 36791: (300, 3, 300)}),
    909: ('iconHit', 'hit', {19895: (70, 0, 250), 38283: (100, 2, 280)}),
    919: ('iconHit', 'hit', {31726: (1,), 34252: (1,), 37437: (1,), 38283: (2,), 33251: (1,)}),
    1268: ('iconHit', ('verdict', 'start'), {36821: (2,), 37875: (3,), 38283: (3,)}),
    2418: ('iconInherent', 'invalid', {38282: ()}),
    1676: ('iconHit', ('hit', 'use'), {29275: (3, 100, 36, 1)}),
    1832: ('iconHit', 'hit', {37113: (1, 100, 300, 2)}),
    1868: ('iconHit', 'hit', {37114: (100, 32, 100, 5)}),
    2479: ('iconHit', 'hit', {29361: (3, 30)}),
    63: (
        'iconHit',
        'hit',
        {
            12223: (),
            20658: (),
            19795: (),
            30108: (),
            11128: (),
            23813: (),
            19814: (),
            18326: (),
            18327: (),
            17477: (),
            19917: (),
        },
    ),
    720: ('iconHit', 'hit', {35651: (), 36185: (), 36627: (), 37339: (), 38325: ()}),
    828: ('iconInherent', 'priority', {30073: (), 35713: (), 28111: (), 36598: ()}),
    853: (
        'iconHit',
        'hit',
        {31085: (20, 10, 40), 32128: (25, 10, 45), 35012: (20, 10, 40), 35909: (20, 5, 30)},
    ),
    854: ('iconHit', 'hit', {24560: (120,), 26170: (120,), 26765: (120,), 27839: (120,), 27979: (120,)}),
    948: ('iconHit', 'hit', {30892: (6,), 19690: (19,), 37418: (15,), 34890: (0,), 36055: (28,), 38373: (41,)}),
    970: ('iconHit', 'hit', {32801: (1,), 28305: (3,), 38466: (3,)}),
    1200: (
        'iconHit',
        ('hit', 'on_attack'),
        {26553: (4, 100, 6), 26613: (4, 100, 6), 26671: (4, 100, 19), 25713: (4, 70, 22), 28786: (4, 100, 22)},
    ),
    1286: ('iconHit', 'verdict', {35747: (), 36954: (), 38134: ()}),
    1344: ('iconHit', 'hit', {26171: (1,), 26766: (1,), 28052: (1,), 29148: (1,)}),
    1449: (
        'iconHit',
        'hit',
        {
            27437: (3, 3),
            33470: (3, 3),
            37683: (3, 3),
            37202: (2, 3),
            34480: (3, 3),
            37989: (3, 3),
            35007: (3, 3),
        },
    ),
    1606: ('iconHit', 'hit', {37963: (3,), 37374: (3,), 38282: (3,)}),
    1660: (
        'iconHit',
        'hit',
        {27873: (100, 6, 1), 35890: (100, 28, 2), 28340: (100, 16, 2), 28598: (100, 15, 2), 29179: (100, 0, 2)},
    ),
    1775: ('iconHit', 'hit', {36997: (1,), 35687: (1,), 37398: (1,), 36578: (1,), 37373: (1,)}),
    1779: (
        'iconHit',
        'hit',
        {
            28583: (2, 3),
            28341: (1, 3),
            35892: (1, 3),
            36703: (1, 3),
            36708: (1, 3),
            28436: (1, 3),
            28504: (1, 3),
        },
    ),
    1782: ('iconInherent', 'priority', {27902: (), 36547: (), 37787: ()}),
    1786: ('iconHit', ('hit', 'purged'), {28350: (4, 1), 28435: (4, 1), 37439: (2, 1)}),
    1809: (
        'iconHit',
        ('hit', 'shield_broken'),
        {
            35896: (200, 100, 6),
            37360: (200, 100, 6),
            36791: (200, 100, 6),
            37553: (300, 100, 20),
            28957: (350, 100, 0),
        },
    ),
    1828: ('iconHit', 'hit', {36628: (60,), 36708: (50,), 37374: (100,)}),
    1862: ('iconHit', 'hit', {28299: (100, 16, 5), 28340: (100, 2, 2), 29021: (50, 0, 5)}),
    1875: ('iconHit', ('hit', 'use'), {28339: (3, 2, 2), 28698: (4, 3, 2), 29436: (4, 3, 2)}),
    1885: ('iconHit', 'hit', {37167: (3, 100, 23), 38437: (3, 100, 15), 37252: (3, 100, 7)}),
    1927: (
        'iconHit',
        ('hit', 'use'),
        {28310: (4, 250, 2), 28422: (4, 300, 2), 28819: (4, 300, 2), 29177: (4, 400, 2), 29340: (4, 404, 2)},
    ),
    1933: ('iconHit', 'verdict', {36628: (100, 32), 37039: (100, 2), 37665: (100, 7), 38675: (100, 35)}),
    2033: ('iconHit', 'verdict', {36689: (2,), 38131: (2,), 38666: (2,)}),
    2232: (
        'iconHit',
        ('hit', 'allow_zero_pp'),
        {29017: (3,), 37762: (1,), 28957: (1,), 28958: (1,), 37764: (1,), 37787: (1,), 38622: (3,)},
    ),
    2307: ('iconHit', 'hit', {37965: (300, 300), 38370: (280, 280), 38078: (300, 300)}),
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


def priority(b, u, mid, eid, args):
    if eid == 828:
        return int(bool(u.up))
    if eid == 1782:
        return 2 if b.effective_shield(u) else 0
    return 0


def _barriers(b, v):
    size = b.clear_shield(v)
    return size + b.clear_cover(v)


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 531 and c.damage < 280:
        return inflict(b, u, v, '害怕', chance=min(1, ((280 - c.damage) // 2) / 100), later=acted(v))
    if eid in (2642, 2675):
        # 2675 has no arguments. Its four-turn duration is explicit in the client text.
        return arm(b, u, c.id, eid, args[0] if eid == 2642 else 4)
    if eid in (2647, 2674):
        if c.first != (eid == 2647):
            return False
        return (inflict(b, u, v, status_name(args[1]), chance=args[0] / 100)
                or inflict(b, u, v, status_name(args[2])))
    if eid in (602, 607, 1676):
        return arm(b, u, c.id, eid, args[0])
    if eid == 157:
        u.give(key(c.id, eid), args[0], c.id, missed_window=acted(v))
        return True
    if eid == 793 and c.damage < args[0]:
        return arm(b, u, c.id, eid, args[1], later=True)
    if eid == 909 and c.first:
        return inflict(b, u, v, status_name(args[1]), chance=args[0] / 100) or bool(
            b.damage(u, v, args[2], '固定')
        )
    if eid == 919 and not c.first:
        v.give('封属', args[0], later=True)
        return True
    if eid == 951 and b.reverse_up(v):
        team = b.party[u.side]
        team['免异常次数'] = max(team.get('免异常次数', 0), args[0])
        return True
    if eid == 1817 and b.purge(v):
        u.give('必先', 1, later=True)
        return True
    if eid == 1818:
        u.give('弹粉', args[0], missed_window=acted(v))
        return True
    if eid == 1819:
        if not inflict(b, u, v, status_name(args[1]), chance=args[0] / 100, later=acted(v)):
            u.charges['免异常'] = max(u.charges['免异常'], args[2])
        return True
    if eid == 1820 and c.damage < args[0]:
        return bool(b.damage(u, v, args[1], '真实'))
    if eid == 1832:
        u.give(
            '闪避攻击', args[0] + (args[3] if c.damage > args[2] else 0), args[1] / 100, missed_window=acted(v)
        )
        return True
    if eid == 1868:
        if v.temp['已切换'] and inflict(b, u, v, status_name(args[1]), chance=args[0] / 100):
            return True
        return inflict(b, u, v, status_name(args[3]), chance=args[2] / 100)
    if eid == 2479:
        v.give('低血先制失效', args[0], args[1], missed_window=True)
        return True
    if eid == 63:
        return any(feedback(b, u, v))
    if eid == 720 and c.first:
        u.give('闪避攻击', 1)
        return True
    if eid == 853:
        pct = min(args[2], args[0] + max(0, u.uses[c.pp_slot] - 1) * args[1])
        return bool(b.damage(u, v, (u.maxhp + u.stat('spe')) * pct // 100, '百分比'))
    if eid == 854:
        v.charges['高威力无效'] = args[0]
        return True
    if eid == 948 and b.steal(u, v):
        inflict(b, u, v, status_name(args[0]), later=acted(v))
        return True
    if eid == 970:
        if not b.reverse_up(v, 2):
            return bool(b.clear_stages(v))
        u.give('先制', 1, args[0], later=True)
        return True
    if eid == 1344:
        return b.change(u, args[0] * (1 if c.first else 2))
    if eid == 1449:
        v.give('恢复转伤', args[0], args[1], missed_window=acted(v))
        return True
    if eid == 1606 and b.reverse_down(u):
        b.drain(u, v, v.maxhp // args[0])
        return True
    if eid in (1660, 1862):
        if inflict(b, u, v, status_name(args[1]), chance=args[0] / 100, later=acted(v)):
            return True
        return bool(b.pp(v if eid == 1660 else u, -args[2]))
    if eid == 1775:
        v.charges['使用后清气'] = args[0]
        return True
    if eid == 1779:
        b.party[v.side]['后继切换吸取'] = args
        return True
    if eid == 1809:
        u.cover += args[0]
        u.charges[key(c.id, eid)] = 1
        return True
    if eid == 1828:
        size = _barriers(b, v)
        if size:
            b.damage(u, v, size * args[0] // 100, '百分比')
        return bool(size)
    if eid == 1885:
        immune = b.immune(v, '百分比')
        loss = b.drain(u, v, v.maxhp // args[0])
        if immune and v.hp:
            return inflict(b, u, v, status_name(args[2]), chance=args[1] / 100, later=acted(v)) or bool(loss)
        return bool(loss)
    if eid in (1875, 1927, 1786, 2232):
        return arm(b, u, c.id, eid, args[0], later=eid == 2232)
    if eid == 1200:
        u.give(key(c.id, eid), args[0], c.id, missed_window=acted(v))
        return True
    if eid == 2307 and c.damage < args[0]:
        amount = int(args[1] / c.factor) if 0 < c.factor < 1 else args[1]
        return bool(b.damage(u, v, amount, '固定'))
    return False


def verdict(b, c, eid, args, ko):
    u, v = c.user, c.target
    if eid == 1268 and ko:
        u.charges[key(c.id, eid)] = b.turn + 1
        return True
    if eid == 1933 and ko:
        return b.inflict(u, u, status_name(args[1]), chance=args[0] / 100)
    if eid == 1286 and ko:
        return bool(b.pp(u, 99))
    if eid == 2033 and not ko and v.hp and b.enemy(u) is v and v.entries == c.target_entry:
        return bool(b.pp(v, -args[0]))
    return False


def purged(b, u, v, sid, eid, args, removed):
    if eid == 1786 and removed.get(key(sid, eid)) == sid and v.hp:
        v.charges['命中失效'] = max(args[1], v.charges['命中失效'])
        return True
    return False


def shield_broken(b, u, v, sid, eid, args, kind):
    if eid == 1809 and kind == '罩' and not u.cover and u.spend(key(sid, eid)):
        return inflict(
            b, u, v, status_name(args[2]), chance=args[1] / 100, later=acted(v) or bool(v.temp['行动开始'])
        )
    return False


def used(b, u, v, sid, eid, args, c):
    if eid in (1875, 1927):
        return use(b, u, v, sid, eid, args, c)
    return False


def opponent_used(b, u, v, sid, eid, args, c):
    if not active(b, u, sid, eid) or not v.hp:
        return False
    if eid == 2642 and c.move.attack:
        return (inflict(b, u, v, status_name(args[2]), chance=args[1] / 100, later=True)
                or inflict(b, u, v, status_name(args[3]), later=True))
    if eid == 2675 and not c.move.attack:
        return inflict(b, u, v, '中毒', later=True) or inflict(b, u, v, '感染', later=True)
    return False


def opponent_use(b, u, v, sid, eid, args, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 602 and c.move.attack:
        return b.change(v, -1, ('spd', 'spe'))
    if eid == 607 and not c.move.attack:
        return b.change(u, 1, ('spa', 'spe'))
    return False


def use(b, u, v, sid, eid, args, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 602 and c.move.attack:
        return b.change(v, -1, ('spd', 'spe'))
    if eid == 1676:
        return inflict(b, u, v, status_name(args[2]), chance=args[1] / 100) or b.change(u, args[3])
    if eid == 1927:
        return bool(b.drain(u, v, args[1] * (2 if u.hp * args[2] < u.maxhp else 1), '固定'))
    if eid == 1875:
        amount = (u.maxhp // args[1]) * (2 if u.hp * args[2] < u.maxhp else 1)
        return bool(b.heal_with_damage(u, v, amount))
    return False


def on_attack(b, u, v, sid, eid, args, c):
    if eid == 157 and active(b, u, sid, eid):
        return b.change(v, -1, ('def', 'spd', 'acc'))
    if eid == 1200 and active(b, u, sid, eid):
        return inflict(b, u, v, status_name(args[2]), chance=args[1] / 100, later=True) or b.purge(v)
    return False


def allow_zero_pp(b, u, v, sid, eid, args, mid):
    return (
        eid == 2232 and type(mid) is int and mid in u.skills and u.skills[mid].pp > 0 and active(b, u, sid, eid)
    )


def switch_effect(b, u, entering):
    # 1779 excludes expulsions. Both active slots have been committed here.
    side = b.party[u.side]
    if entering or not side.get('后继切换吸取'):
        return
    n, divisor = side.pop('后继切换吸取')
    if n > 1:
        side['后继切换吸取'] = (n - 1, divisor)
    v = b.enemy(u)
    if u.hp and v.hp:
        b.drain(v, u, u.maxhp // divisor)


def invalid(b, c, eid, args):
    if eid == 2418 and c.invalid:
        n = c.target.maxhp // 3
        c.user.shield += n
        c.user.cover += n
        return bool(n)
    return False


def finish(b, u, v, sid, eid, args):
    if eid == 793 and active(b, u, sid, eid):
        return bool(b.damage(u, v, args[2], '固定'))
    return False


def start(b, u, v, sid, eid, args):
    if eid == 1268 and u.charges.pop(key(sid, eid), None) == b.turn and v.hp:
        for name in b.rng.sample(('烧伤', '冻伤', '中毒'), args[0]):
            b.inflict(u, v, name)
        return True
    return False
