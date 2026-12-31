"""Species-specific reactions invoked at the corresponding shared effect boundaries.

The engine owns the order of damage, status and immunity checks. Keep passive
queries side-effect free and charge consumption at the actual trigger point.
"""
from . import (ancient, armor, chaos, constellation, dragon, guardian, ice, machines,
               monica, radiance, sand, serpent, thunder, tide, warriors)
from .catalog import STAGES
from .peak_terms import params
from .state import RESTRICT
from .terms import status_name


def protects_bench(b, u):
    return monica.protects(b, u) or any(p.uid == 4500 for side in (0, 1) for p in b.members(side))


def prevents_bench_loss(b, u, action):
    if b.experimental:
        from .soul_group_b_special import protects_bench
        if protects_bench(b, u):
            b.note(u, '神照阻止场下体力' + action)
            return True
    if u is not b.front(u.side) and not b.legacy_replay and monica.protects(b, u):
        b.note(u, '宁界之律阻止场下体力' + action)
        return True
    return False


def on_pp_clear(b, u, sid):
    armor.mark(b, u.side, armor.GOLD)
    if armor.active(b, u.side, armor.GOLD):
        return min(5, u.pp[sid])
    if u.memory['琼华之庇']:
        u.memory['琼华之庇'] -= 1
        b.enemy(u).give('失先', 2, removable=False)
        return 1
    return 0


def on_purge(b, u, keys):
    if '大雨' in keys:
        tide.rain_purged(b, u)
    if '沙尘反制' in keys:
        b.enemy(u).charges['命中失效'] = params(27923, 1786)[1]


def limit_stage(b, u, key, value):
    rival = b.enemy(u)
    if rival.uid == 3414 and rival.hp:
        return min(rival.stages[key], value)
    return value


def on_stage_change(b, u):
    if u.uid == 3414:
        chaos.equalize(b, u)


def on_boosts_cleared(b, u):
    if u.value('失强封属'):
        b.enemy(u).give('封属', 1, later=b.enemy(u).acted)
    if u.value('失强吸取'):
        divisor = params(26131, 1109)[1] if u.uid == 3613 else 3
        b.drain(u, b.enemy(u), b.enemy(u).maxhp//divisor)


def star_aid(b, u):
    party = b.party[u.side]
    if not party.get('额外星皇') and not any(
            p.uid == 3291 and not p.memory['消逝'] for p in b.teams[u.side]):
        return False
    if party.get('隔绝', 0) >= b.turn and u.uid != 3291:
        return False
    if b.rules_version >= 13 and not u.reserve:
        # 2149. A paired ally in reserve still restricts the recipient.
        return not b.enemy(u).reserve and not any(p.reserve for p in b.members(u.side))
    return bool(u.reserve) or not any(b.front(s).reserve for s in (0, 1))


def grants_immunity(b, u, kind):
    if (kind in ('异常', '弱化') and u.temp['芳馨免疫']) or (kind == '异常' and u.memory['芳馨截止'] > b.turn):
        return True
    if dragon.available(u, kind):
        return True
    if kind in ('固定', '百分比') and (u.value('弹粉') or armor.active(b, u.side, '五行免粉')):
        return True
    if kind in ('固定', '百分比', '弱化', '异常'):
        if guardian.protected(b, u, kind):
            return True
    if u.uid == 3586 and kind == '异常':
        return True
    if u.uid == 3291 and kind in ('百分比', '固定', '弱化'):
        return True
    if kind in ('异常', '弱化') and b.star_aid(u) and u.slot == 0 and b.party[u.side].get('星皇之佑', 0):
        return True
    return False


def absorb(b, u, kind):
    """Unlike grants_immunity, this may consume a scale and trigger a reaction."""
    if b.rules_version >= 11 and u.soul == 875 and kind == '弱化':
        from .soul_scales import absorb as royal_scale
        return royal_scale(b, u, kind)
    return dragon.absorb(b, u, kind)


def blocks_status_attempt(b, src, chance):
    thunder.observe(b, src, chance)
    if chance <= .5:
        armor.mark(b, src.side, armor.WOOD)
        return armor.active(b, src.side, armor.WOOD)
    return False


def blocks_incoming_status(b, src, dst, status, chance=None):
    # 551/574. An existing ban prevents the attempt itself, unlike immunity.
    if chance is not None and chance <= .5 and armor.active(b, src.side, armor.WOOD):
        return True
    if (dst.uid == 3432 and status not in RESTRICT
            and b.party[src.side].get('没夜之月', 0) >= b.turn):
        b.note(src, '没夜之月阻止附加' + status)
        return True
    return False


def status_protection(b, dst, status, blocked):
    if (status == '臣服' and dst.charges['拥君之盾']) or (status == '麻痹' and dst.charges['绝缘之罩']):
        blocked = True
    if not blocked and dst.memory.pop('重生免异常', 0):
        if b.rules_version>=11 and dst.soul==2098 and dst.spend('白皑入口'):
            dst.marks['白皑免疫']=status
        blocked = True
    if dst.uid == 3711 and b.chance(monica.layers(dst)*.25):
        blocked = True
    return blocked


def status_resistance(b, dst, status):
    if dst.suit == 476:
        from .equipment import status_resistance as suit_resistance
        value = suit_resistance(dst, status)
    else:
        value = armor.resistance(b, dst, status)
    if b.rules_version >= 10 and b.experimental:
        value = min(100, value + dst.charges['红幕抗性·'+status])
    # 307. Evaluate the effective roll without rewriting the build.
    if b.rules_version >= 6 and dst.memory['曝'] and value <= 50:
        return max(0, value - 20)
    return value


def incoming_status(b, dst, status, turns):
    if constellation.replace(b, dst, status):
        return '星赐', 3
    return status, turns


def on_support(b, src, dst):
    armor.mark(b, src.side, armor.WATER)
    if src.side == dst.side and armor.active(b, src.side, armor.WATER):
        return False
    if dst.marks.get('讨') and src.side == dst.side:
        src.marks['连诛'] = 1 if b.rules_version >= 13 else src.marks.get('连诛', 0) + 1
        b.note(src, '受到连诛')
    return True


def heal_block(b, u):
    if u.marks.get('连诛') and b.enemy(u).uid == 4950 and u is b.front(u.side):
        return '连诛'
    released = b.party[1-u.side]
    if min(released.get('继承拥君', 0), released.get('继承绝缘', 0)) >= b.turn:
        return '继承拥君及绝缘'


def adjust_healing(b, u, n):
    rival = b.enemy(u)
    if rival.uid == 4510 and rival.hp:
        n *= .5
    return n


def shield_broken(b, u):
    if b.shield_disabled(u):
        u.charges.pop('血色护盾', None)
        return
    warriors.shield_broken(b, u)


def on_attacked(b, src, dst, n, landed=True):
    # 190, 164, 1322, 1200 require a hit. The other responses require use.
    if landed and dst.hp and dst.value('地岩装甲'):
        b.clear_stages(src)
    if dst.hp and (dst.value('繁荫') or dst.value('生命长河')):
        if dst.value('生命长河'):
            _, code, turns = params(26130, 1077)
            if not b.inflict(dst, src, status_name(code), later=True):
                src.give('封属' if b.legacy_replay else '属性命中失效', turns, later=True)
        else:
            _, chance, code = params(28646, 663)
            b.inflict(dst, src, status_name(code), chance=chance/100, later=True)
    if dst.hp and dst.value('六芒'):
        b.pp(src, -99, b.rng.sample(list(src.pp), 2))
    if landed and dst.hp and dst.value('受击疲惫'):
        b.inflict(dst, src, '疲惫', chance=dst.value('受击疲惫'), later=True)
    if dst.hp and dst.value('霸威'):
        b.change(dst, dst.value('霸威'))
    if landed and dst.hp and dst.value('虚妄幻境'):
        _, chance, code, drop = params(26274, 1322)
        if not b.inflict(dst, src, status_name(code), chance=chance/100, later=True):
            b.change(src, -drop)
    if landed and dst.hp and dst.value('鸣天'):
        _, chance, code = params(29455, 1200)
        if not b.inflict(dst, src, status_name(code), chance=chance/100, later=True):
            b.purge(src)
    if dst.uid == 3586 and dst.hp:
        if n < warriors.HIT_THRESHOLD:
            b.change(dst, 1, b.rng.sample(STAGES, warriors.STAGE_COUNT))
            b.pp(src, -99, b.rng.sample(list(src.pp), 1))
        elif n > warriors.HIT_THRESHOLD:
            b.change(src, -1, b.rng.sample(STAGES, warriors.STAGE_COUNT))
            dst.give('减伤', 1, warriors.REDUCTION/100, later=True, removable=False)


def blessing(b, u):
    if not u.hp and u.temp.pop('无圣显', 0):
        b.set_hp(u, u.maxhp, '复活', reason='无圣显')
        b.cleanse(u)
        b.clear_stages(u, False)
        b.note(u, '无圣显恢复全部体力')
        return
    if u.uid == 3311:
        radiance.revive(b, u)
        return
    if u.uid != 3586 or u.hp:
        return
    if u.temp['圣战祝福']:
        b.set_hp(u, u.maxhp//warriors.REVIVE_DIVISOR, '保命', reason='圣战祝福')
    elif not u.memory['已祝福']:
        u.temp['圣战祝福'] = u.memory['已祝福'] = 1
        b.set_hp(u, u.maxhp//warriors.REVIVE_DIVISOR, '保命', reason='圣战祝福')
        b.note(u, '圣战祝福，保留半血')
        v = b.enemy(u)
        b.damage(u, v, u.hp, '百分比')
        b.clear_stages(v)
        b.purge(v)


def damage_kind(src, kind, event):
    if src.uid == 3311 and src.element == '神灵' and kind in ('固定', '百分比'):
        if event:
            event.update(kind='真实', reason=f'神灵将{kind}转为真实')
        kind = '真实'
    return kind


def extra_damage(b, src, amount, kind=None, *, direct=False):
    bonus = .25*bool(src.charges['绝缘之罩']) + .5*(b.party[src.side].get('继承绝缘', 0) >= b.turn)
    if b.experimental and src.trial_only:
        from .trial_passives import extra_bonus
        bonus += extra_bonus(b, src, kind, direct)
    return int(amount*(1+bonus+src.value('帝录粉伤')+src.value('千铭粉伤')+.1*src.memory['灵茉之芯']))


def extra_resistance(dst):
    return warriors.RESIST if dst.uid == 3586 else 0


def damage_resistance(b, dst, kind):
    """2379 increases only the critical, fixed and percentage resistances."""
    if b.rules_version >= 6 and kind in ('固定', '百分比') and guardian.protected(b, dst, kind):
        return 100  # 75, 403. This is a resistance override as well as immunity.
    value = dst.resist[kind] + extra_resistance(dst)
    if b.rules_version >= 5 and b.experimental:
        value += dst.charges['后继伤害抗性']
    return value


def cover_broken(b, dst):
    if dst.spend('琼林'):
        b.pp(dst, params(37193, 2122)[1])


def attack_reductions(b, dst, cast):
    """Return the ordinary and independent reduction rates, in that order."""
    ordinary = dst.value('减伤') + dst.temp['魔君减伤']
    if b.rules_version >= 11 and dst.soul == 1859:
        ordinary += dst.temp['霜浮之刃']
    if b.rules_version >= 5:
        ordinary += dst.value('古龙攻击减伤') + (.5 if dst.temp['心盾'] else 0)
    # Glossaries 87, 487 and 488 plus helper 177. Only 琼华之庇
    # says extra reduction, so it gets its own multiplier.
    law = .08*monica.layers(dst) if dst.uid == 3711 else 0
    if not b.legacy_replay:
        ordinary += law
    if dst.uid == 3673 and cast and cast.first:
        ordinary += serpent.REDUCTION/100
    extra = 0
    if dst.uid == 3711 or dst.memory['琼华之庇']:
        extra = (law if b.legacy_replay else 0) + .04*monica.shelter(dst)
    return ordinary, extra


def charged_reductions(b, src, dst, amount, cast):
    """1434/1265/1287/1645 are ordinary. 1096/897/1794 say extra (332)."""
    if b.rules_version < 5:
        return False, None
    if dst.soul == 832:  # Already handled on use, even for invalid attacks.
        return False, False
    if not dst.trial_only and dst.uid not in (3291, 3788):
        return False, None
    if amount <= 0 or (cast and not b._current_attack(cast, src, dst)):
        return False, False
    if cast and cast.half_guards is not None:
        return cast.half_guards
    if dst.uid == 3788:
        guards = dst.spend('减半'), False
    else:
        if b.rules_version >= 11 and dst.trial_only and dst.spend('下次攻击七成'):
            guards = 70, dst.spend('减半')
        else:
            guards = dst.trial_only and dst.spend('下次攻击减伤'), dst.spend('减半')
    if cast:
        cast.half_guards = guards
    return guards


def remaining_reductions(b, dst, amount, ignore, ceiling, extra_half):
    if extra_half is None:
        extra_half = dst.spend('减半')
    if extra_half:
        rate = ancient.REDUCTION/100 if dst.soul == 832 else .5
        amount = int(amount*(1-min(ceiling, rate)*(1-ignore)))
    if b.rules_version >= 5 and dst.value('古龙非真减半'):
        amount = int(amount*(1-min(ceiling, .5)*(1-ignore)))
    if dst.uid == 3432:
        amount = ice.reduce(b, dst, amount, ignore, ceiling)
    return amount


def reduce_extra_damage(b, dst, kind, amount):
    """Fixed and percentage reductions, after resistance but before caps."""
    rate = dst.value('减粉')
    tide_rate = dst.value('奔流减粉')
    if b.rules_version < 5:
        if rate:
            amount = int(amount*(1-rate))
        if tide_rate:
            amount = amount*(100-tide_rate)//100
        return amount//2 if dst.spend('粉减半') else amount
    # 1121, 1475, 1639 and 1878 are ordinary. Add 1810 and 821 where
    # applicable, then apply the separate 2005 multiplier (helper 177).
    percent = round(100*rate) + tide_rate
    if dst.temp['心盾']:
        percent += 50
    if b.experimental:
        percent += dst.value('固定百分比承伤降低')
        if kind == '固定':
            if dst.value('后继攻击固定减伤'):
                percent += 50
            if dst.temp['逆维矩阵减伤']:
                percent += 50
    if amount > 0 and dst.spend('粉减半'):
        percent += 50
    amount = amount*max(0, 100-percent)//100
    return amount//2 if dst.value('古龙非真减半') else amount


def ignores_caps(cast):
    return cast and cast.id in (32340, 17589)


def attack_cap(b, src, dst, amount, cast):
    if dst.uid == 4354:
        return sand.cap(b, dst, src, amount, cast)
    return amount


def reflect_excess(b, src, dst, amount, cast):
    # The ordinary cap bypass on 17589 does not bypass 天锻.
    if not src.value('穿限') and not (cast and cast.id == 32340) and dst.spend('天锻'):
        _, limit, rate = params(29455, 1834)
        if amount > limit:
            excess = (amount-limit)*rate//100
            amount = limit
            b.damage(dst, src, excess, '百分比', reflected=not b.legacy_replay, reason='天锻反伤')
    return amount


def blocks_damage(b, dst, cast):
    return cast.damage_guard or (dst.uid == 3414 and chaos.guard(b, dst, cast))


def share_damage(b, dst, amount, event):
    if dst.uid == 3788:
        if event:
            event['share_before'] = dst.memory['辛']
            unshared = amount
        amount = guardian.share(b, dst, amount)
        if event:
            event.update(shared=unshared-amount, share_after=dst.memory['辛'])
    return amount


def survive_damage(b, dst):
    if not dst.hp and machines.trait(b, dst, '顽强'):
        b.set_hp(dst, 2 if dst.traits['顽强'] >= 3 else 1, '保命', reason='顽强')
    if dst.hp*8 <= dst.maxhp and machines.trait(b, dst, '回神'):
        b.set_hp(dst, dst.maxhp, '保命', reason='回神')
    b.blessing(dst)
    machines.lethal(b, dst)


def after_loss(b, src, dst, loss, kind, silent):
    if kind == '攻击' and src.uid == 3432 and src.hp:
        ice.lifesteal(b, src, loss)
    if kind == '攻击' and src.value('觉醒'):
        b.heal(src, loss, skill=False)
    if src.lead == '御' and src.reserve and src is not dst:
        src.memory['钺蓄势'] += loss
    reflected_by_yu = kind == '攻击' or (b.rules_version >= 13 and kind == '属性')
    if not silent and reflected_by_yu and dst.lead == '御' and dst.hp and src is not dst:
        b.damage(dst, src, loss, '真实', reason='御反伤')
