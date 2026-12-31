"""Rule 11 skill programs with individually checked SeerAPI parameters.

Each declaration includes all activation clocks. A carry-only row can listen
before the first use. Hit listeners must be armed by the corresponding hit.
"""

from .terms import status_name
from . import star_dial, soul_arrivals
from .catalog import effectiveness
from .trial_extra_i_common import acted, active, applied, arm, key, random_pair

RULES = {
    2111: ('iconInherent', 'used', {37110: ()}),
    2112: ('iconInherent', 'used', {28598: ()}),
    2113: ('iconInherent', 'used', {28599: ()}),
    2114: ('iconInherent', 'used', {37113: ()}),
    2115: ('iconInherent', 'used', {37114: ()}),
    2236: ('iconHit', 'hit', {28886: (3,)}),
    179: ('iconHit', 'prepare', {38271: (160,)}),
    2029: ('iconHit', 'hit', {29265: ()}),
    2334: ('iconHit', 'hit', {38271: (2,)}),
    2295: ('iconHit', ('prepare', 'hit'), {37914: ()}),
    1470: ('iconHit', 'prepare', {33463: (), 33653: (), 33903: (), 37964: ()}),
    2208: ('iconHit', 'prepare', {37512: (15,)}),
    2209: ('iconHit', 'hit', {37515: (30,)}),
    731: ('iconHit', 'hit', {32395: (1,), 31238: (1,), 31834: (1,)}),
    839: ('iconHit', 'hit', {31390: (25,), 33373: (25,)}),
    933: (
        'iconHit',
        'verdict',
        {
            37089: (2,),
            37812: (1,),
            36745: (2,),
            37382: (2,),
            30820: (2,),
            31236: (1,),
            19939: (2,),
            32300: (2,),
            35653: (1,),
            31294: (1,),
            36761: (2,),
            37879: (2,),
            38134: (1,),
        },
    ),
    1308: ('iconHit', 'verdict', {31582: ()}),
    1725: ('iconHit', 'hit', {36857: (100, 50)}),
    2319: ('iconHit', 'hit', {38009: (20, 5)}),
    2496: ('iconHit', 'hit', {38526: (100,)}),
    2552: ('iconHit', ('verdict', 'use'), {38473: (30,)}),
    1143: ('iconHit', ('hit', 'use'), {37430: (300, 1, 2)}),
    1272: ('iconHit', 'hit', {35827: (), 28765: ()}),
    1422: (
        'iconHit',
        ('hit', 'shield_broken'),
        {
            32789: (300, 300),
            28146: (240, 240),
            28765: (300, 350),
        },
    ),
    1661: (
        'iconHit',
        ('hit', 'shield_broken'),
        {
            28455: (300, 100, 9),
            28766: (300, 100, 2),
            28768: (400, 100, 23),
        },
    ),
    1910: ('iconHit', 'hit', {28407: (1,), 28766: (1,)}),
    2197: ('iconInherent', 'sure_hit', {37431: ()}),
    2198: ('iconHit', 'hit', {37431: (100, 22), 37861: (100, 8), 29276: (100, 2)}),
    2199: ('iconHit', 'hit', {37431: (100, 15), 29276: (100, 22)}),
    2424: ('iconInherent', 'start', {38296: ()}),
}
TAGS = {eid: spec[0] for eid, spec in RULES.items()}


def locked(b, u, mid):
    if b.rules_version < 11 or not u.trial_only:
        return False
    if u.soul == 1809 and u.memory[f'技能崩溃{mid}']:
        return True
    if mid == 36392:
        return bool(u.memory['已用八方'])
    if mid == 37914:
        return bool(u.memory['绝灭已废除'])
    if mid == 38272:
        return u.element != '龙' and soul_arrivals.carries(u, mid, 2417, ())
    return mid in soul_arrivals.PASSIVE and soul_arrivals.passive(u, mid)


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


def start(b, u, v, sid, eid, args):
    if eid != 2424 or u.uid != 4657 or u.maxhp < 100:
        return False
    before = u.maxhp
    b.adjust_hp_stat(u, -(before // 100), '日月轮·着天')
    size = before - u.maxhp
    if size <= 0:
        return False
    team = b.party[u.side]
    team['暖雪'] = team.get('暖雪', 0) + size
    u.shield += size
    u.cover += size
    return True


def sure_hit(b, u, mid, eid, args):
    return eid == 2197 and bool(u.cover)


def forced_crit(b, u, mid):
    # 731 only applies to a different attack on the following turn.
    source = u.value('其他攻击必暴')
    return bool(source and mid != source and mid in u.skills and u.skills[mid].attack)


def verdict(b, c, eid, args, ko):
    u, v = c.user, c.target
    if not b._current_attack(c, u, v):
        return False
    if eid == 1308 and ko and not v.hp and not v.reserve and not v.temp['主动退场']:
        u.memory['帝君下次登场不削弱'] = 1
        return True
    if eid == 933 and not ko:
        team = b.party[u.side]
        team['己方下次攻击必暴'] = max(team.get('己方下次攻击必暴', 0), args[0])
        return True
    if eid == 2552 and not ko:
        u.charges[key(c.id, eid)] = 1
        return True
    return False


def prepare(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 179:
        if u.element != v.element:
            return False
        c.power += args[0]
        return True
    if eid == 2295 and not c.bonus and not u.memory['绝灭已废除']:
        # Activation is the hit, never a menu query or a failed command.
        # Include the cost of selecting this skill, even when it was the last PP.
        u.memory['绝灭已废除'] = 1
        b.heal(v, v.maxhp)
        remaining = u.pp[c.pp_slot]
        u.pp[c.pp_slot] = 0
        if b.ledger is not None and remaining:
            b.ledger.pp(b, u, c.pp_slot, remaining, 0, '绝灭废除')
        u.memory['魔王咒怨'] += remaining if c.pp_before_use is None else c.pp_before_use
        if u.memory['魔王咒怨'] > 5:
            c.floor = max(c.floor, sum(p.maxhp for p in b.members(v.side) if not p.memory['消逝']))
            c.curse_execute = True
        return True
    if eid == 1470:
        c.power = star_dial.talent_power(c.user.iv)
        return True
    if eid == 2208:
        marks = c.user.memory
        c.power += args[0] * marks['星盘'] * (2 if marks['星盘回返'] else 1)
        return bool(marks['星盘'])
    return False


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 2295 and getattr(c, 'curse_execute', False) and v.hp and b.enemy(u) is v:
        return b.ko(u, v, instant=True)
    if eid == 2334 and c.crit:
        u.give('免攻', args[0], later=True)
        return True
    if eid == 2029 and effectiveness(u.element, v.element) > 1:
        v.charges['天敌攻击落空'] = 1
        return True
    if eid == 2236 and u.soul in (1901, 1940):
        u.memory['赫星黎明翻倍'] = args[0]
        return True
    if eid == 2209:
        return star_dial.dial_drain(b, c, args[0])
    if eid == 731 and c.crit:
        u.give('其他攻击必暴', args[0], c.id, later=True)
        return True
    if eid == 839:
        amount = u.maxhp * args[0] // 100
        dealt = b.damage(u, v, amount, '百分比')
        return bool(b.heal(u, amount) or dealt)
    if eid == 1725:
        percent = args[0] + (0 if c.first else args[1])
        amount = v.temp['上回合攻击伤害'] * percent // 100
        return bool(amount and b.damage(u, v, amount, '百分比'))
    if eid == 2319 and v.hp:
        # 469/470. Test receipt after cover and before retention.
        percent = args[0] + args[1] * min(4, v.memory['留魂之蛊'])
        amount = (u.stat('def') + u.stat('spd')) * percent // 100
        if b.pink_result(u, v, amount)[1] and u.hp and v.hp:
            u.memory['封邪之嶂'] = min(4, u.memory['封邪之嶂'] + 1)
            v.memory['留魂之蛊'] = min(4, v.memory['留魂之蛊'] + u.memory['封邪之嶂'])
        return True
    if eid == 2496 and not c.damage and 0 < u.hp < v.hp:
        mine = u.hp
        b.set_hp(u, v.hp, '交换体力')
        b.set_hp(v, mine, '交换体力', src=u)
        return True
    if eid == 1143:
        if v.status:
            return bool(b.damage(u, v, args[0], '固定'))
        return arm(b, u, c.id, eid, args[1], later=True)
    if eid == 1272:
        amount = b.effective_shield(u)
        return bool(amount and b.damage(u, v, amount, '固定'))
    if eid in (1422, 1661):
        if eid == 1422:
            u.cover += args[0]
        else:
            u.shield += args[0]
        u.charges[key(c.id, eid)] = 1
        return True
    if eid == 1910:
        return b.change(u, args[0] * (2 if u.cover else 1))
    if eid in (2198, 2199):
        has = (b.effective_shield(u) or b.effective_shield(v)) if eid == 2198 else (u.cover or v.cover)
        return bool(has and applied(b, u, v, status_name(args[1]), args[0], later=acted(v)))
    return False


def use(b, u, v, sid, eid, args, c):
    if eid == 2552 and not c.move.attack and u.spend(key(sid, eid)):
        if v.hp and v.memory['荣光之裁']:
            v.memory['荣光之裁'] -= 1
            b.element_damage(u, v, u.stat('spe') * args[0] // 100, '圣灵电', reason='王·圣鸣净界')
            return True
    if eid == 1143 and active(b, u, sid, eid):
        return random_pair(b, u, v, ('烧伤', '冻伤', '冰封', '焚烬'), args[2], later=acted(v))
    return False


def used(b, u, v, sid, eid, args, c):
    if (
        u.soul == 1809
        and sid == c.id
        and 2111 <= eid <= 2115
        and c.bypass
        and (c.invalid or c.hit_muted)
        and not c.interrupted
    ):
        from .soul_orders import collapse

        collapse(b, u, v, sid, eid)


def shield_broken(b, u, v, sid, eid, args, kind):
    # Consume before healing or applying status. Recursion and later barriers
    # without a new hit must not replay the old payload.
    if eid == 1422:
        if kind == '罩' and not u.cover and u.spend(key(sid, eid)):
            return bool(b.heal(u, args[1]))
    elif eid == 1661 and kind == '盾' and not u.shield and u.spend(key(sid, eid)):
        if not b.shield_disabled(u):
            return applied(b, u, v, status_name(args[2]), args[1], later=acted(v) or bool(v.temp['行动开始']))
    return False
