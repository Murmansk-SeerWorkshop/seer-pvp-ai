"""万霆神律·雷伊. 辰律 belongs to a side, lit 雷辰 belong to its current user."""
from . import primitives as fx
from .peak_terms import params
from .terms import status_name

# Soul 2146 / EID 2548 provides only [1, 0]. Its description specifies
# the 雷辰 cycle and 70% effect, but does not identify either argument.
RAGE_TURNS, HEAL_DIVISOR, LOW_DIVISOR = params(29456, 927)
HITS = {
    29455: (fx.give('弹控', *params(29455, 191), start=fx.ON_ACTION),
            fx.give('锁强化', *params(29455, 1683), start=fx.ON_ACTION),
            fx.give('鸣天', params(29455, 1200)[0], start=fx.ON_ACTION),
            fx.give('粉伤上限', *params(29455, 2576), start=fx.ON_ACTION),
            fx.charges('天锻', params(29455, 1834)[0])),
}


def named(u):
    return all(m.name.startswith('雷') for m in u.skills.values())


def gain(b, u):
    side = b.party[u.side]
    if side.get('辰律', 0) < 4:
        side['辰律'] = side.get('辰律', 0)+1
        side['辰律待触发'] = True
        b.note(u, f"辰律 {side['辰律']}/4")


def observe(b, caster, chance):
    for u in b.teams[1-caster.side]:
        if (u.uid == 4946 and u.hp and u is not b.front(u.side) and named(u)
                and chance < u.hp/u.maxhp):
            gain(b, u)


def team_phase(b, side):
    if not b.party[side].pop('辰律待触发', False):
        return
    u = next(p for p in b.teams[side] if p.uid == 4946)
    v = b.enemy(u)
    if v.hp and (u is b.front(side) or b.bench_target(u, v)):
        b.purge(v)
        b.clear_stages(v)
        b.inflict(u, v, '麻痹', later=True)


def pre_start(b, u):
    # Glossary 445. Expire both sides' lights before either side can
    # convert the opposing lights in start(), even in a mirror match.
    if not b.legacy_replay and 0 < u.memory['觉醒截止'] <= b.turn:
        u.memory['雷辰'] = u.memory['觉醒截止'] = 0


def leave(b, u):
    # reset_field() ends awakening. Unawakened progress is unaffected.
    if not b.legacy_replay and u.memory['觉醒截止']:
        u.memory['雷辰'] = u.memory['觉醒截止'] = 0


def start(b, u):
    v = b.enemy(u)
    if v.up:
        u.temp['雷霆'] = 70*v.up
    else:
        u.temp['攻击先制'] += 1
        u.temp['减伤上限'] = 1
    if u.value('觉醒'):
        return
    if b.legacy_replay and 0 < u.memory['觉醒截止'] <= b.turn:
        u.memory['雷辰'] = u.memory['觉醒截止'] = 0
    for party in b.party:
        n = min(4-u.memory['雷辰'], party.get('辰律', 0))
        if n:
            party['辰律'] -= n
            u.memory['雷辰'] += n
            b.note(u, f"转化雷辰 {u.memory['雷辰']}/4")
    if v.uid == 4946 and not v.value('觉醒'):
        n = min(4-u.memory['雷辰'], v.memory['雷辰'])
        u.memory['雷辰'] += n
        v.memory['雷辰'] -= n


def battle_end(b, u, v):
    if u.hp*3 < u.maxhp and not u.memory['涅槃']:
        u.memory['涅槃'] = 1
        b.heal(u, u.maxhp, skill=False)
        b.purge(v)
        b.clear_shield(v)
        u.memory['雷辰'] = 4
        b.note(u, '体力低于三分之一，点亮四颗雷辰')
    if b.legacy_replay:
        _awaken(b, u)


def after_turn(b, u, v):
    # Glossary 444. Filling the lights at battle end and activating the
    # shape after turn-end effects are two different windows.
    if not b.legacy_replay:
        _awaken(b, u)


def _awaken(b, u):
    # All current lighting sources connect in ㄣ order (soulmark 2146).
    if u.hp and u.memory['雷辰'] >= 4 and not u.value('觉醒') and not u.memory['觉醒截止']:
        b.cleanse(u)
        b.clear_stages(u, False)
        u.give('觉醒', 3, later=True, removable=False)
        u.memory['觉醒截止'] = b.turn+4
        b.note(u, '雷辰连成ㄣ，接下来三回合觉醒')


def hit(b, c):
    if fx.hit(b, c, HITS):
        return True
    u, v, sid = c.user, c.target, c.id
    if sid in (30944, 38536):
        if b.purge(v):
            turns = params(38536, 781)[0] if sid == 38536 else 2
            v.give('封属', turns, missed_window=v.acted)
        if b.clear_stages(v):
            turns = params(38536, 794)[0] if sid == 38536 else 2
            u.give('免攻击', turns, missed_window=v.acted)
    elif sid == 25581:
        u.give('弹控', 5, missed_window=v.acted)
        u.charges['粉减半'] = 1
        b.inflict(u, v, '麻痹', chance=.5+.08*u.up)
    elif sid == 30947:
        n = sum(sum(b.clear_stages(x, sign).values()) for x in (u, v) for sign in (True, False))
        b.damage(u, v, n*50, '固定')
        u.give('免弱化', 2, missed_window=v.acted)
    elif sid == 25582:
        b.change(u, 2 if u.hp*2 > u.maxhp else 1)
        u.give('用招回复', 2, u.maxhp)
        u.give('锁回合', 2+int(not c.first))
    elif sid == 30948:
        v.give('概率封属', 3, .7, missed_window=v.acted)
        b.damage(u, v, min(350, 50+100*u.streak), '固定')
    elif sid == 29456:
        boost, threshold = params(29456, 1014)
        b.change(u, boost * (2 if u.hp*threshold > u.maxhp else 1))
        u.give('雷怒', RAGE_TURNS)
        u.give('锁回合', params(29456, 821)[0]+int(not c.first))
        u.give('免弱化', *params(29456, 47), missed_window=v.acted)
        u.give('先制', *params(29456, 843), later=True)
    elif sid == 38537:
        if b.clear_stages(u, False):
            u.charges['免异常'] = params(38537, 1700)[0]
        if not c.damage:
            b.purge(v)
            b.inflict(u, v, status_name(*params(38537, 2430)))
        v.give('封属', *params(38537, 478), missed_window=v.acted)
    elif sid == 38538:
        divisor, chance, code = params(38538, 1885)
        if b.immune(v, '百分比'):
            b.inflict(u, v, status_name(code), chance=chance/100)
        else:
            b.drain(u, v, v.maxhp//divisor)
        duration, = params(38538, 2574)
        for party in b.party:
            party['隔绝'] = b.turn+duration-1
    else:
        return False
    return True


def used(b, c):
    u, v = c.user, c.target
    if c.id == 38536 and c.invalid and c.allows(2570):
        b.purge(v)
        b.heal(u, u.maxhp)
    if c.move.attack:
        if u.marks.get('秒杀对象') == v.slot:
            del u.marks['秒杀对象']
            b.ko(u, v, instant=True)
        b.damage(u, v, u.temp['雷霆'], '固定')
        if u.hp and v.hp and named(u) and not b.inflict(u, v, '麻痹', chance=u.hp/u.maxhp):
            n = v.hp*7//10
            if b.immune(v, '百分比'):
                n = b.siphon_hp(u, v, n)
                b.note(u, f'汲取 {n} 点体力')
                b.heal(u, n, skill=False)
            else:
                b.drain(u, v, n, skill=False)
    if u.value('雷怒'):
        amount = u.maxhp//HEAL_DIVISOR
        low = u.hp*LOW_DIVISOR < u.maxhp
        if b.rules_version >= 12:
            b.heal_with_damage(u, v, amount, attach=low)
        else:
            if low:
                b.damage(u, v, amount, '百分比')
            b.heal(u, amount)


def verdict(b, c, ko):
    u, v = c.user, c.target
    if c.id == 38537:
        if ko and c.allows(2572):
            b.inflict(u, u, '雷解', later=True)
            gain(b, u)
        elif not ko and c.allows(2571) and u.memory['雷辰']:
            u.memory['雷辰'] -= 1
            u.marks['秒杀对象'] = v.slot
            b.note(u, '指定秒杀对象 ' + v.name)
    elif c.id == 38538:
        if ko and c.allows(2017):
            b.party[v.side]['后继失先'] = True
        elif not ko and c.allows(2591):
            refill, boost = params(38538, 2591)
            b.pp(u, refill)
            u.give('增伤', 1, boost/100, later=True)
