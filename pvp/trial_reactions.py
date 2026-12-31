"""Signed skill outcomes. Charges live on the beneficiary, grants on the party."""

from .catalog import STAGES
from .oracle import draw
from .terms import status_name
from .trial_classic import _enemy
from .trial_extra_i_common import active, acted, applied, key, attack_charge
from .trial_spans import _window


RULES = {
    79: ('iconHit', 'hit', {28437: ()}),
    100: ('iconHit', 'prepare', {35070: (), 35008: ()}),
    441: ('iconHit', 'hit', {35612: (10, 30)}),
    461: ('iconHit', 'hit', {35191: (3,)}),
    468: ('iconHit', ('prepare', 'start'), {31928: (), 34250: (), 17998: ()}),
    755: ('iconHit', 'hit', {17227: (250, 350, 300, 400, 6, 1)}),
    1006: ('iconHit', 'hit', {19815: (300, 1)}),
    1007: ('iconHit', ('hit', 'used'), {25017: (3, 70, 6, 1)}),
    1008: ('iconHit', 'hit', {37372: (300, 300)}),
    1013: ('iconHit', 'hit', {33173: (1, 50)}),
    1016: ('iconHit', 'hit', {38622: (300, 1, 100)}),
    1022: ('iconHit', 'hit', {32995: (300,)}),
    1024: (
        'iconHit',
        ('hit', 'incoming_damage', 'turn_end'),
        {25053: (3, 50, 100), 26072: (3, 70, 100), 38467: (3, 50, 100)},
    ),
    1025: ('iconHit', 'hit', {30066: (3,), 30071: (3,)}),
    1030: ('iconHit', 'hit', {31835: (6,), 37298: (23,), 35895: (2,)}),
    1037: ('iconHit', 'hit', {35036: (1, 50), 38673: (1, 100)}),
    1041: ('iconHit', 'hit', {38151: (60, 1), 38374: (1, 1)}),
    1045: ('iconHit', 'verdict', {38645: (3,)}),
    1047: ('iconHit', 'hit', {36595: (100, 10, 3), 36844: (80, 8, 3)}),
    1049: ('iconHit', 'verdict', {31777: (1,), 35783: (1,), 36184: (1,)}),
    1051: ('iconHit', 'hit', {30016: (350, 350)}),
    1053: ('iconHit', ('hit', 'opponent_used'), {25353: (3, 7, 3), 27190: (3, 8, 3)}),
    1057: ('iconHit', ('hit', 'boosts_cleared'), {27920: (3,)}),
    1059: ('iconHit', 'hit', {27972: (100, 1, 2, 50, 1), 29301: (100, 1, 2, 50, 1)}),
    1062: ('iconHit', 'hit', {31724: (3,), 35007: (3,)}),
    1063: ('iconHit', 'prepare', {30126: (50,), 30127: (50,)}),
    1069: ('iconHit', 'hit', {32803: (3,)}),
    1073: ('iconHit', ('hit', 'after_damage'), {26051: (4, 300), 25201: (3, 300)}),
    1074: (
        'iconHit',
        ('hit', 'used'),
        {30192: (280, 80, 6, 2, 50, 6), 32405: (280, 100, 6, 2, 80, 7), 38370: (280, 100, 24, 2, 100, 26)},
    ),
    1075: ('iconHit', 'hit', {27903: (2, 2)}),
    1081: ('iconInherent', 'priority', {37290: ()}),
    1091: ('iconHit', 'verdict', {35747: (3,), 37320: (2,)}),
    1100: ('iconHit', ('hit', 'opponent_used'), {28831: (3, 1, 100)}),
    1118: ('iconHit', ('hit', 'opponent_used'), {25907: (3, 100, 8, 1), 28496: (3, 100, 0, 1, 1)}),
    1121: ('iconHit', ('hit', 'incoming_damage'), {27840: (1, 100)}),
    1127: ('iconHit', 'hit', {38644: (1,)}),
    1130: ('iconHit', 'hit', {35218: (1,)}),
    1133: ('iconHit', 'hit', {38507: (1, 60)}),
    1141: ('iconHit', ('prepare', 'segment_hit'), {34484: (2, 6, 20, 23, 4, 40, 23)}),
    1142: ('iconHit', ('hit', 'turn_end'), {28928: (1, 50)}),
    1144: ('iconHit', 'hit', {32403: (150, 250), 36260: (60, 360)}),
    1145: ('iconHit', 'hit', {35894: (1,), 28320: (2,), 37293: (1,)}),
    1153: ('iconHit', ('hit', 'incoming_damage'), {31727: (1, 300)}),
    1156: ('iconHit', 'verdict', {38541: (3,)}),
    1157: ('iconHit', 'hit', {38674: (1,)}),
    1158: ('iconHit', 'hit', {35009: (1, 50)}),
    1173: ('iconHit', 'verdict', {36599: (3,)}),
    1177: ('iconHit', 'hit', {28111: (), 38151: ()}),
    1182: ('iconHit', 'hit', {30819: (1, 3)}),
    1183: ('iconHit', 'hit', {25517: (3, 150)}),
    1184: ('iconHit', 'hit', {30821: (3,)}),
    1191: ('iconHit', 'hit', {36598: (1,)}),
    1196: ('iconHit', ('hit', 'start'), {25553: (3, 50, 1), 28814: (3, 50, 1)}),
    1203: ('iconHit', 'hit', {37433: (300, 2, 2)}),
    1205: ('iconHit', 'hit', {31310: (1,)}),
    1212: ('iconHit', 'hit', {37741: (1, 2, 50), 37750: (1, 2, 100)}),
    1216: ('iconHit', 'hit', {35744: ()}),
    1220: ('iconHit', 'hit', {35182: (2,), 35183: (2,)}),
    1223: ('iconHit', 'hit', {36779: (300, 2, 2), 37038: (300, 2, 3), 38130: (300, 1, 3)}),
    1230: ('iconHit', 'hit', {31084: (1, 2), 28112: (1, 2), 36606: (1, 2)}),
    1244: ('iconHit', 'hit', {32803: (150, 250, 200, 300), 33980: (200, 300, 300, 400)}),
    1247: ('iconHit', 'hit', {35613: (), 38327: ()}),
    1251: ('iconInherent', 'priority', {31790: ()}),
    1253: ('iconHit', 'verdict', {32128: ()}),
    1259: ('iconHit', ('hit', 'incoming_damage'), {27995: (3, 50, 0, 0, 0, -2, -2, 0)}),
    1260: ('iconHit', 'hit', {32298: (3,), 27567: (4,)}),
    1270: ('iconHit', 'hit', {25803: (80, 6, 1)}),
    1274: ('iconHit', 'hit', {31786: (35, 8), 32441: (40, 6)}),
    1275: ('iconHit', 'hit', {31505: (2,)}),
    1277: ('iconHit', 'hit', {31507: ()}),
    1278: ('iconHit', ('hit', 'incoming_damage'), {29524: (100, 8, 1)}),
    1288: ('iconHit', 'hit', {28360: (1, 100, 22)}),
    1290: ('iconHit', 'hit', {27026: (1, 2), 27568: (2, 2)}),
    1292: ('iconInherent', 'priority', {36257: (2,)}),
    1293: ('iconHit', 'hit', {25908: (1, 1), 29005: (1, 1)}),
    412: ('iconHit', 'hit', {32106: (2,)}),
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


def _double(b, u):
    changed = False
    for stat, amount in tuple(u.stages.items()):
        if amount > 0:
            changed |= b.change(u, amount, (stat,))
    return changed


def _transfer(b, u, v, times=1):
    changed = False
    for stat, n in b.clear_stages(u, False).items():
        changed |= b.change(v, -times * n, (stat,))
    return changed


def _next(u, n, priority):
    u.charges['后续先制次数'] = n
    u.charges['后续先制值'] = priority
    return True


def _suicide(b, c, eid):
    # 755 and 1277 have two strict branches. Ties do not trigger either.
    u, v = c.user, c.target
    prior = u.hp
    if not prior or prior == v.hp:
        return False
    low = prior < v.hp
    if low:
        b.sacrifice(u)
        loss = b.rng.randint(300, 400) if eid == 755 else prior
    else:
        b.set_hp(u, 1, '消耗')
        loss = b.rng.randint(250, 350) if eid == 755 else b.rng.randint(350, 550)
    b.damage(u, v, min(loss, max(0, v.hp - 1)) if low else loss, '固定')
    if low:
        b.inflict(u, v, '害怕' if eid == 755 else '瘫痪', 2)
    return True


def _restore(b, u):
    gain = b.heal(u, u.maxhp)
    return bool(b.pp(u, 99) or gain)


def priority(b, u, mid, eid, a):
    v = b.enemy(u)
    if eid == 1081:
        return int(bool(v.up))
    if eid == 1292:
        return a[0] if u.hp < v.hp else 0
    return 0


def prepare(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 100:
        c.power += (c.power or 100) * (u.maxhp - u.hp) // u.maxhp
    elif eid == 468 and u.temp['回合初下降']:
        c.power *= 2
        b.clear_stages(u, False)
    elif eid == 1063 and v.uid in (3142, 3170, 3190, 3205, 3242):
        c.multiplier *= 1 + a[0] / 100
    elif eid == 1141:
        c.hits = b.rng.randint(a[0], a[1])
    else:
        return False
    return True


def segment_hit(b, u, v, sid, eid, a, c, index):
    if sid == c.id and not c.hit_muted:
        if c.combo_control_triggered:
            return False
        hits = c.hits
        if b.rules_version < 15:  # Historical segments used separate Cast objects.
            if not index:
                u.temp['多段诅咒'] = hits
            hits = u.temp['多段诅咒']
        chance, code = a[5:7] if hits < a[4] else a[2:4]

        def stop():
            c.combo_control_triggered = True

        return applied(b, u, v, status_name(code), chance,
                       on_trigger=stop if b.rules_version >= 15 else None)


def start(b, u, v, sid, eid, a):
    if eid == 468:
        u.temp['回合初下降'] = bool(u.down)
        return False
    if eid == 1196 and active(b, u, sid, eid):
        return _attempt_block(b, u, v, a)
    return False


def _attempt_block(b, u, v, a):
    if b.chance(a[1] / 100):
        v.give('封攻', 1)
    else:
        v.charges['封属'] = max(a[2], v.charges['封属'])
    return True


def hit(b, c, eid, a):
    u, v, sid = c.user, c.target, c.id
    if eid in (755, 1277):
        return _suicide(b, c, eid)
    if eid == 79:
        b.set_hp(u, u.hp - u.hp // 2, '消耗')
        b.change(u, 2, ('spa',))
        b.change(u, 1, ('spe', 'acc'))
        return True
    if eid == 412 and c.user_hp_at_use * a[0] < c.user_maxhp_at_use:
        paid = max(0, c.pp_before_use - u.pp[c.pp_slot])
        return bool(paid and b.pp(u, paid, [c.pp_slot]))
    if eid == 441:
        u.give('暴击率', 1, min(u.uses[sid] * a[0], a[1]) / 100, later=True)
        return True
    if eid == 461 and u.hp * a[0] < u.maxhp:
        u.give('必暴', 50, later=True, removable=False)
        return True
    if eid == 1006 and c.damage > a[0]:
        u.give('免异常', a[1], later=True)
        return True
    if eid in (1008, 1013):
        amount = (int(c.damage > a[0]) if eid == 1008 else u.up) * a[1]
        u.shield += amount
        return bool(amount)
    if eid == 1016:
        return c.damage < a[0] and b._grant_attack_charge(u, '下次攻击增伤', a[2])
    if eid in (1022, 1025, 1062) and b.steal(u, v):
        if eid == 1025:
            return bool(b.heal(u, u.maxhp // a[0]))
        return bool(b.drain(u, v, a[0] if eid == 1022 else v.maxhp // a[0]))
    if eid == 1030 and _transfer(b, u, v):
        return applied(b, u, v, status_name(a[0]))
    if eid == 1037 and b.clear_stages(v):
        u.charges['清强额外提升'] = a[1]
        return True
    if eid == 1041 and c.damage < a[0]:
        v.charges['封攻'] = a[1]
        return True
    if eid == 1047:
        return applied(b, u, v, status_name(a[1]), a[0]) or bool(b.drain(u, v, v.maxhp // a[2]))
    if eid == 1051 and v.hp > a[0]:
        b.set_hp(v, a[1], '体力调整', src=u)
        return True
    if eid in (1059, 1182, 1212, 1275):
        if eid == 1059:
            names = ('麻痹', '害怕', '睡眠', '疲惫', '冰封', '焚烬', '瘫痪')
            for name in draw(b, u, names, a[1]):
                applied(b, u, v, name, a[0])
            b.party[u.side]['奉献强化'] = a[2:]
        if eid == 1182:
            b.set_hp(v, a[0], '体力调整', src=u)
            b.party[u.side]['奇迹次数'] = a[1]
        if eid == 1212:
            b.party[u.side]['后继免攻增伤'] = a
        if eid == 1275:
            b.party[u.side]['后继必先必暴'] = a[0]
        b.sacrifice(u)
        return True
    if eid == 1069 and b.reverse_down(u):
        u.give('闪避攻击', a[0], missed_window=acted(v))
        return True
    if eid == 1074:
        if c.damage > a[0] and applied(b, u, v, status_name(a[2]), a[1]):
            return True
        return _window(b, u, sid, eid, a[3], later=True)
    if eid == 1075:
        return bool(b.heal(u, u.maxhp if u.hp * a[1] < u.maxhp else u.maxhp // a[0]))
    if eid in (1007, 1024, 1053, 1057, 1073, 1100, 1118, 1259):
        return _window(b, u, sid, eid, a[0], missed=eid != 1007 and acted(v))
    if eid == 1121:
        u.charges['抵挡粉伤'] = a[0]
        return True
    if eid == 1127:
        return b.steal(u, v) if v.up else b.change(v, -a[0])
    if eid == 1130:
        return b.change(v, -a[0] * (1 + (u.hp < v.hp)))
    if eid == 1133:
        count = sum(u.stages[s] == v.stages[s] for s in STAGES)
        return bool(b.damage(u, v, count * a[1], '固定'))
    if eid == 1142:
        return _window(b, u, sid, eid, 1)
    if eid == 1144:
        n = b.rng.randint(*a)
        loss = b.damage(u, v, n, '固定')
        return bool(b.heal(u, n) or loss)
    if eid == 1145:
        return b.change(u, a[0]) | b.change(v, a[0])
    if eid == 1153 and b.clear_stages(u, False):
        return _window(b, u, sid, eid, a[0], later=True)
    if eid == 1157:
        changed = False
        for target in (u, v):
            for positive in (True, False):
                changed |= bool(b.clear_stages(target, positive))
        if changed:
            v.charges['技能无效'] = a[0]
        return changed
    if eid == 1158:
        return bool(b.damage(u, v, u.up * a[1] * (1 + int(_enemy(u, v))), '固定'))
    if eid == 1177:
        return _double(b, u)
    if eid == 1183 and b.clear_stages(u, False):
        u.give('增伤', a[0], a[1] / 100)
        return True
    if eid == 1184:
        u.give('奇迹之力', a[0], later=True)
        return True
    if eid == 1191:
        return b.change(u, -a[0])
    if eid == 1196:
        if c.first:
            _attempt_block(b, u, v, a)
        return _window(b, u, sid, eid, a[0] - int(c.first), later=True)
    if eid == 1203 and c.damage < a[0]:
        return _next(u, a[1], a[2])
    if eid == 1205 and not c.first:
        return b.change(u, a[0])
    if eid == 1216 and b.reverse_up(v):
        return _restore(b, u)
    if eid == 1220 and b.clear_stages(v):
        u.give('必暴', a[0], later=True)
        return True
    if eid == 1223 and c.damage > a[0]:
        u.give('先制', a[1], a[2], later=True)
        return True
    if eid == 1230 and u.hp < v.hp:
        return _next(u, a[0], a[1])
    if eid == 1244:
        return bool(b.damage(u, v, b.rng.randint(*(a[2:] if v.down else a[:2])), '固定'))
    if eid == 1247 and c.first:
        v.give('禁疗', 1)
        return True
    if eid == 1260 and _transfer(b, u, v, 2):
        u.give('免弱化', a[0], missed_window=acted(v))
        return True
    if eid == 1270:
        if not applied(b, u, v, status_name(a[1]), a[0]):
            v.charges['技能无效'] = a[2]
        return True
    if eid == 1274:
        return applied(b, u, v, status_name(a[1]), a[0] * (1 + int(bool(v.down))))
    if eid == 1278:
        if not applied(b, u, v, status_name(a[1]), a[0]):
            u.charges[key(sid, eid)] = a[2]
        return True
    if eid in (1288, 1293):
        u.charges['免攻'] = a[0]
        u.charges['免攻强化'] = int(eid == 1293)
        if eid == 1288:
            u.charges['免攻补偿'] = sid
        return True
    if eid == 1290:
        low = u.hp * a[1] < u.maxhp
        gain = b.heal(u, u.maxhp // a[0])
        if low and gain:
            b.damage(u, v, gain, '固定')
        return bool(gain)
    return False


def verdict(b, c, eid, a, ko):
    u, v = c.user, c.target
    if not ko:
        if eid == 1045:
            return bool(b.damage(u, v, u.maxhp // a[0], '百分比'))
        if eid == 1091:
            u.give('弹控', a[0], later=True)
            return True
        if eid == 1173:
            b.party[u.side]['余烬追伤'] = (b.turn, u.slot, v.slot, v.entries, a[0])
            return True
    if ko:
        if eid == 1049:
            return b.change(u, a[0])
        if eid == 1156:
            return _restore(b, u)
        if eid == 1253:
            return _double(b, u)
    return False


def used(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid) or not b._current_attack(c, u, v):
        return False
    if eid == 1074:
        return applied(b, u, v, status_name(a[5]), a[4])
    return applied(b, u, v, status_name(a[2]), a[1]) or b.change(v, -a[3])


def opponent_used(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 1053 and c.move.attack:
        return applied(b, u, v, status_name(a[1])) or bool(b.heal(u, u.maxhp // a[2]))
    if eid == 1100 and not c.move.attack:
        pool = ('烧伤', '冻伤', '中毒', '麻痹', '害怕', '睡眠')
        if not applied(b, u, v, draw(b, u, pool, 1)[0]):
            u.give('增伤', a[1], a[2] / 100, later=True)
        return True
    if eid == 1118:
        return applied(b, u, v, status_name(a[2]), a[1]) if c.move.attack else b.change(v, -a[3])


def boosts_cleared(b, u, v, sid, eid, a, removed):
    return active(b, u, sid, eid) and b.purge(v)


def after_damage(b, u, v, sid, eid, a, kind, loss, c, reflected):
    if loss > a[1] and active(b, u, sid, eid):
        gain = b.heal(u, u.maxhp)
        return bool(gain and b.damage(u, v, gain, '固定'))


def incoming_damage(b, u, v, sid, eid, a, kind, amount, c):
    if eid == 1121:
        return 0 if kind in ('固定', '百分比') and u.spend('抵挡粉伤') else amount
    if eid == 1278:
        if kind == '攻击' and b._current_attack(c, v, u) and attack_charge(u, v, key(sid, eid), c):
            b.damage(u, v, amount, '固定', reflected=True)
            return 0
        return amount
    if not active(b, u, sid, eid):
        return amount
    if eid == 1153:
        return max(0, amount - a[1])
    if kind != '攻击' or not b._current_attack(c, v, u):
        return amount
    marker = key(sid, eid)
    if not c.segment or marker not in u.temp:
        u.temp[marker] = b.chance(a[1] / 100)
        if eid == 1259 and not u.temp[marker]:
            for s, n in zip(STAGES, a[2:]):
                if n:
                    b.change(v, n, (s,))
    if u.temp[marker]:
        return 0
    if eid == 1024:
        u.temp[marker + '回敬'] += amount
    return amount


def turn_end(b, u, v, sid, eid, a):
    if eid == 1024:
        amount = u.temp.pop(key(sid, eid) + '回敬', 0)
        return bool(amount and b.damage(u, v, amount * a[2] // 100, '百分比'))
    if active(b, u, sid, eid) and u.hp > a[0]:
        diff = u.hp - a[0]
        b.set_hp(u, a[0], '消耗')
        b.damage(u, v, diff * a[1] // 100, '百分比')
        return True


def grants(b, u, side):
    if grant := side.pop('奉献强化', None):
        turns, bonus, add = grant
        u.give('增伤', turns, bonus / 100)
        u.give('先制', turns, add)
    if grant := side.pop('后继免攻增伤', None):
        times, turns, bonus = grant
        b.enemy(u).charges['封攻'] = times
        u.give('额外增伤', turns, bonus / 100)
    if times := side.pop('后继必先必暴', 0):
        u.charges['必先必暴次数'] = times
    if times := side.pop('奇迹次数', 0):
        u.charges['奇迹次数'] = times


def after_round(b, side):
    pending = b.party[side].get('破命延续')
    if pending and pending[0] <= b.turn:
        del b.party[side]['破命延续']
        u, v = b.front(side), b.front(1 - side)
        if u.hp and v.hp:
            b.drain(u, v, v.maxhp * pending[1] // 100)
    grant = b.party[side].pop('余烬追伤', None)
    if grant is None:
        return
    turn, slot, target, entry, part = grant
    u, v = b.front(side), b.front(1 - side)
    if (turn, slot, target, entry) == (b.turn, u.slot, v.slot, v.entries) and v.hp:
        b.damage(u, v, v.maxhp // part, '百分比')


def first_move(b, u, mid):
    from .trial_effects import has

    return bool(
        u.charges['必先必暴次数']
        or (
            u.trial_only
            and mid in u.skills
            and any(
                u.hp < hp and has(mid, eid, rules_version=b.rules_version)
                for eid, hp in ((1251, 200), (1412, 300), (1634, 250))
            )
        )
    )


def miracle(u):
    return u.value('奇迹之力') or u.charges['奇迹次数']


def cast_bonus(b, u, m):
    if u.spend('后续先制次数') and not u.charges['后续先制次数']:
        u.charges.pop('后续先制值', None)
    if u.spend('必先必暴次数') and m.attack:
        u.temp['后继必暴'] = 1
    if not m.attack:
        return 1
    if u.value('奇迹之力') or u.spend('奇迹次数'):
        u.temp['奇迹攻击'] = u.temp['使用技能']
        if b.chance(0.5):
            return 2
    return 1


def restore_on_immunity(b, v, u, success):
    if success and v.spend('免攻强化'):
        b.change(v, 1)
    source = v.charges.pop('免攻补偿', 0)
    if source and not success:
        _, p, code = RULES[1288][2][source]
        applied(b, v, u, status_name(code), p)
