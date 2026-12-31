"""柯尔霍德. Keep mirror bonuses virtual so clearing and stealing never grant real stages."""
from .state import attached_names
from .soul_terms import _verified
from .peak_terms import params
from .terms import status_name

(_HIT_DIVISOR, _REDUCTION, _, _LOW_PRIORITY, _LOW_DAMAGE, _LIFESTEAL,
 _REFLECT_TURNS, _) = _verified(748, 1031, (2, 50, 2, 1, 100, 50, 2, 1))


def start(b, u):
    if u.low:
        u.temp['增伤'] += _LOW_DAMAGE//100 if u.soul == 748 else 1
        u.temp['先制'] += _LOW_PRIORITY if u.soul == 748 else 1
        u.temp['残血'] = 1
    elif u.hp*2 > u.maxhp:
        u.temp['高血'] = 1


def credit(b, u, n):
    if n <= 0 or u.memory['弥沦之镜'] >= 4:
        return
    gained, u.memory['镜计量'] = divmod(u.memory['镜计量'] + n, 500)
    if gained:
        u.memory['弥沦之镜'] = min(4, u.memory['弥沦之镜'] + gained)
        b.note(u, f"弥沦之镜 {u.memory['弥沦之镜']} 面")


def ratio(u, damage):
    return min(50, damage*100//u.maxhp)


def reduce(b, u, amount, ignore, ceiling):
    if u.soul == 748:
        rate = _REDUCTION if _HIT_DIVISOR*amount > u.hp else 0
    else:
        rate = ratio(u, amount)
    new = int(amount*(100-min(ceiling*100, rate)*(1-ignore))//100)
    if u.soul == 2150:
        credit(b, u, amount-new)
    return new


def lifesteal(b, u, damage):
    if u.soul == 2150:
        credit(b, u, b.heal(u, damage * ratio(u, damage)//100, skill=False))
    elif u.temp['残血']:
        b.heal(u, damage*_LIFESTEAL//100, skill=False)


def battle_end(b, u, v):
    if u.soul != 2150:
        return
    attached = attached_names(b)
    keys = [k for k in v.status if k in attached]
    b.rng.shuffle(keys)
    for i, k in enumerate(keys):
        stop = v.status.pop(k)
        if i < u.memory['弥沦之镜']:
            u.status[k] = max(u.status.get(k, 0), stop)
            b.status_removed(v, k, '转移')
            b.note(u, '转移' + k)
            b.heal(u, u.maxhp*3//10, skill=False)
            b.pp(u, 1)
        else:
            b.status_removed(v, k, '解除')
            b.note(v, '解除' + k)


def _extend_moon(b, side, turns):
    party = b.party[side]
    until = max(party.get('没夜之月', 0), b.turn) + turns
    party['没夜之月'] = min(b.turn + 5, until) if b.rules_version >= 15 else until


def end(b, u, v):
    if u.soul == 748:
        if u.hp*2 > u.maxhp:
            u.give('弹控', _REFLECT_TURNS, later=True, removable=False)
        return
    if not u.temp['高血'] or not v.hp:
        return
    for status, turns in tuple(v.attempts):
        b.inflict(u, v, status, turns, later=True)
    if len(u.status) != len(v.status):
        n = b.cleanse(u)
        if n:
            _extend_moon(b, v.side, n * 2)
            b.note(v, f"没夜之月剩余 {b.party[v.side]['没夜之月'] - b.turn} 回合"
                   if b.rules_version >= 15 else f'没夜之月延长 {n*2} 回合')


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid in (31086, 38551):
        if b.purge(v):
            count = params(38551, 928)[0] if sid == 38551 else params(31086, 928)[0]
            b.party[u.side]['免异常次数'] = count
        if sid == 31086:
            u.give('煞白之影', params(31086, 1235)[0], later=v.acted)
        else:
            turns, chance = params(38551, 426)
            u.give('闪避攻击', turns, chance/100, missed_window=v.acted)
            _, freeze_chance, freeze, fear_chance, fear = params(38551, 2579)
            a, d = b.shorten(u), b.shorten(v)
            if a:
                b.inflict(u, v, status_name(freeze), chance=freeze_chance/100)
            if d:
                b.inflict(u, v, status_name(fear), chance=fear_chance/100)
            if not (a or d):
                _extend_moon(b, v.side, 1 + u.memory['弥沦之镜'])
                b.note(v, '被附加没夜之月')
    elif sid == 25652:
        u.give('弹控', params(25652, 191)[0], missed_window=v.acted)
        chance, code, divisor = params(25652, 1231)
        if not b.inflict(u, v, status_name(code), chance=chance/100):
            b.damage(u, v, v.maxhp//divisor, '百分比')
        turns, bonus = params(25652, 693)
        u.give('额外增伤', turns, bonus/100, later=True)
    elif sid == 31089:
        if c.first:
            b.change(u, 1)
    elif sid in (25653, 29465):
        if sid == 29465:
            stage, = params(29465, 1001)
            drain = params(29465, 971)[:2]
            haste = params(29465, 843)
        else:
            stage, = params(25653, 1001)
            drain = params(25653, 971)[:2]
            haste = params(25653, 843)
        b.change(u, stage*(2 if v.status else 1))
        u.give('吸取', *drain)
        u.give('先制', *haste, later=True)
        if sid == 29465:
            u.give('最低伤害', *params(29465, 871), later=True)
            for key in ('没夜之月', '寒月', '血月'):
                if key in b.party[v.side]:
                    until = b.party[v.side].pop(key)
                    b.party[u.side][key] = max(b.party[u.side].get(key, 0), until)
                    if key == '没夜之月':
                        b.cleanse(v, ['魇昧'])
    elif sid in (31090, 38552):
        if sid == 38552:
            u.charges['已破先制'] = 1
            if v.up:
                b.purge(v)
                chance, code, turns = params(38552, 2001)
                b.inflict(u, v, status_name(code), turns, chance/100)
            if status_name(params(38552, 2577)[0]) in v.status:
                for party in b.party:
                    party['融冬'] = b.turn+4
        for k, n in b.reverse_down(u).items():
            b.change(v, -n, (k,))
    elif sid in (31091, 38553):
        taken = b.reverse_up(v)
        if not taken:
            b.clear_stages(v)
        for k, n in taken.items():
            b.change(u, n, (k,))
        if sid == 38553:
            base, step = params(38553, 2590)
            rate = base + step*u.memory['弥沦之镜']
        else:
            base, step, cap = params(31091, 1233)
            rate = min(cap, base+step*max(0, u.uses[sid]-1))
        b.drain(u, v, v.maxhp*rate//100)
    else:
        return False
    return True
