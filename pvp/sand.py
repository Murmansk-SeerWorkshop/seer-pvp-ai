"""狂沙之主·萨特. The two souls attach different effects at different times."""
from .catalog import STAGES, effectiveness
from .soul_terms import _verified
from .peak_terms import params
from .terms import status_name

_, _HIGH_DIVISOR, _CAP_DIVISOR, _, _PRIORITY, _, _ = _verified(1578, 1938, (1, 2, 2, 2, 2, 1, 1))


def dust(b,u):
    u.charges['黯穹之尘']=1
    if u.low:
        b.purge(b.enemy(u))
    b.note(u,'获得黯穹之尘')


def enter(b,u):
    if u.soul == 2079:
        dust(b,u)


def fifth_factor(u,v):
    fifth = next((m for m in u.skills.values() if m.fifth), None)
    return effectiveness(fifth.element,v.element) if fifth and fifth.attack else None


def start(b,u):
    if (_HIGH_DIVISOR if u.soul == 1578 else 2)*u.hp > u.maxhp:
        u.temp['沙限'] = 1
    if u.low and u.soul == 2079:
        u.temp['先制'] += 2
        if effectiveness(u.element,b.enemy(u).element) > fifth_factor(u,u):
            b.cleanse(u)


def _stronger(src, u, factor, move_id=None):
    # Reference 127 and replies 38-40. The transformed fifth counts as
    # an attack for this comparison only while that fifth is being used.
    if src.uid in (4677, 4706):
        return move_id not in (28810, 28886) and factor > 0
    return factor > (fifth_factor(src, u) or 0)


def attribute_cap(u, src, amount, factor):
    """2079 limits direct skill damage. Recover after this packet lands."""
    if u.soul != 2079 or not u.temp['沙限']:
        return amount, 0
    tighter = _stronger(src, u, factor)
    limit = u.maxhp // (4 if tighter else 2)
    return min(amount, limit), u.maxhp // 2 if tighter and amount > limit else 0


def cap(b,u,src,amount,cast):
    if not u.temp['沙限']:
        return amount
    if b.rules_version >= 15 and u.soul == 2079 and cast:
        tighter = _stronger(src, u, cast.factor, cast.id)
    else:
        threshold = fifth_factor(src,u) if u.soul == 2079 and cast else None
        tighter = threshold is not None and cast.factor > threshold
    divisor = _CAP_DIVISOR if u.soul == 1578 else (4 if tighter else 2)
    limit = u.maxhp//divisor
    if tighter and amount > limit:
        b.heal(u,u.maxhp//2,skill=False)
    return min(amount,limit)


def opponent_used(b,u,c):
    key = '攻击' if c.move.attack else '属性'
    past = u.marks.get('上次对手招式')
    u.marks['上次对手招式'] = key
    if not past:
        return
    if key == past:
        u.charges['免异常'] = 1
    else:
        u.temp['对手变招'] = 1
        if u.soul == 1578:
            u.give('黯天之尘',1,later=True,removable=False)


def battle_end(b,u,v):
    if u.soul == 1578 and u.low:
        u.give('先制',1,_PRIORITY,later=True,removable=False)
        if u.temp['对手变招']:
            b.purge(v)
    if u.soul == 2079 and u.temp['对手变招']:
        dust(b,u)


def priority(u,v):
    n = int(bool(u.charges['黯天之尘'] or u.value('黯天之尘')))
    if u.charges['黯穹之尘']:
        # Working approximation of 克制系数的级数, explicitly flagged in the notes.
        n += int(effectiveness(u.element,v.element))
    return n


def spent(b,u,m):
    if not m.attack:
        return
    u.temp['旧尘'] = u.spend('黯天之尘') or u.value('黯天之尘')
    u.temp['新尘'] = bool(u.charges['黯穹之尘'])
    if u.temp['旧尘'] or u.temp['新尘']:
        b.pp(u,2)


def power(b,c):
    u,v = c.user,c.target
    if u.temp['新尘'] or u.temp['黯穹增伤'] or (b.legacy_replay and u.temp['旧尘']):
        c.multiplier *= 1.8
    if c.id == 35790 or (c.id == 38118 and c.allows(1568)):
        c.ignore_shield = True
    if c.id == 35790 and not v.status:
        c.multiplier *= 1.5
    if c.id == 35792 and v.status and c.allows(1048):
        c.multiplier *= 1 + params(35792, 1048)[0]/100


def consume_dust(c):
    # Glossary 497. Resolve the old charge before the fifth grants a new one.
    u = c.user
    if c.move.attack and u.temp.pop('新尘', 0):
        u.spend('黯穹之尘')
        u.temp['黯穹增伤'] = 1


def used(b,c):
    if c.hit_muted and not c.invalid and not c.missed and not b.legacy_replay:
        consume_dust(c)
    if c.id == 22410 and c.missed:
        b.heal(c.user,c.user.maxhp//4)


def hit(b,c):
    u,v,sid = c.user,c.target,c.id
    consume_dust(c)
    if sid == 22409:
        b.change(v,-1,('spe',))
        b.change(v,-2,('acc',))
    elif sid == 22410:
        b.inflict(u,v,'害怕')
    elif sid == 24930:
        for key in ('免弱化','免异常','地岩装甲'):
            u.give(key,3,missed_window=v.acted)
    elif sid == 27922:
        u.give('反暴', params(27922, 692)[0], missed_window=v.acted)
        count, stage = params(27922, 626)
        b.change(u, stage, b.rng.sample(STAGES, count))
    elif sid == 35788:
        if b.reverse_up(v):
            v.charges['封属'] = params(35788, 1110)[0]
        else:
            b.clear_stages(v)
        divisor, threshold = params(35788, 977)
        b.drain(u, v, v.maxhp*(2 if u.hp*threshold < u.maxhp else 1)//divisor)
    elif sid == 35790:
        b.drain(u,v,400 if u.hp<v.hp else 200,'固定')
    elif sid == 27923:
        u.give('弹控', params(27923, 191)[0], missed_window=v.acted)
        turns, chance, _ = params(27923, 1235)
        u.give('沙尘闪避', turns, chance/100, missed_window=v.acted)
        turns, reduction = params(27923, 1475)
        u.give('减粉', turns, reduction/100, missed_window=v.acted)
        u.give('沙尘反制', params(27923, 1786)[0], missed_window=v.acted)
    elif sid == 27924:
        stage, threshold = params(27924, 1014)
        b.change(u, stage*(2 if u.hp*threshold > u.maxhp else 1))
        u.give('吸取', *params(27924, 971)[:2])
        u.give('无视强化', params(27924, 486)[0], later=True)
        u.give('先制', *params(27924, 843), later=True)
    elif sid in (35792,38118):
        if b.reverse_down(u):
            turns = params(38118, 1056)[0] if sid == 38118 else params(35792, 1056)[0]
            v.give('封属', turns, missed_window=v.acted)
        if sid == 35792 and not v.status:
            b.damage(u, v, params(35792, 1680)[0], '真实')
        elif sid == 38118:
            amount = params(38118, 2354)[0]
            if v.status:
                b.drain(u,v,amount,'固定')
            else:
                n = b.siphon_hp(u, v, amount)
                b.heal(u,n,skill=False)
                b.note(u,f'汲取 {n} 点体力')
                if b.rules_version < 15:
                    b.blessing(v)
    elif sid in (35793,38348):
        if sid == 35793:
            u.charges['黯天之尘'] = params(35793, 1787)[0]
            if b.purge(v):
                b.inflict(u, v, status_name(params(35793, 889)[0]))
            chance, code, percent = params(35793, 1788)
        else:
            dust(b,u)
            first, petrify, second, submit, threshold = params(38348, 2438)
            if b.purge(v) or u.hp*100 < u.maxhp*threshold:
                b.inflict(u, v, status_name(petrify), chance=first/100)
                b.inflict(u, v, status_name(submit), chance=second/100)
            chance, code, percent = params(38348, 1788)
        if not b.inflict(u, v, status_name(code), chance=chance/100):
            b.damage(u, v, u.maxhp*percent//100, '真实' if b.immune(v,'百分比') else '百分比')
    elif sid not in (35789,35791,10121,13577):
        return False


def verdict(b,c,ko):
    u,v = c.user,c.target
    if c.id == 35793 and ko and c.allows(1128):
        b.party[v.side]['下一攻击无效'] = params(35793, 1128)[0]
    elif c.id == 38348 and ko and c.allows(1128):
        b.party[v.side]['下一攻击无效'] = params(38348, 1128)[0]
    elif c.id == 38348 and not ko and c.allows(2440):
        percent, turns = params(38348, 2440)
        if c.damage:
            b.heal(u, c.damage*percent//100)
        else:
            v.give('禁换', turns, later=True)
    elif c.id == 35789 and not ko:
        u.give('先制',1,1,later=True)
    elif c.id == 35791 and not ko:
        u.give('必暴',2,later=True)
