"""Skill-specific conditions before, during and after the shared cast pipeline."""
from .oracle import draw as draw_statuses
from . import (ancient, armor, blade, captain, constellation, dragon, forest, machines, monica,
               mystic, registry, rong, sand, star, tide, trial_effects, warriors)
from .catalog import effectiveness
from .peak_terms import params, with_effect
from .skill_terms import special_args
from .state import CONTROL, CURRENT_RULES
from .terms import status_name

IF_WEAKENED = with_effect(881)
PIERCE = with_effect(699) | with_effect(2331) | {17589}


def priority_bonus(b, u, mid, *, move=None):
    m = move or u.skills[mid]
    mid = m.id
    value = 0
    if u.charges['曙天']:
        value += constellation.DAWN_PRIORITY
    if m.attack:
        value += (u.lead == '钺')
        if u.uid == 3711:
            value += monica.layers(u)
        if u.uid == 4354:
            value += sand.priority(u, b.enemy(u))
    if u.down and (mid in IF_WEAKENED or
                   (u.trial_only and trial_effects.has(mid, 881, rules_version=b.rules_version))):
        value += 3
    if (mid == 36613 and u.charges['拥君之盾']) or (mid == 36614 and u.charges['绝缘之罩']):
        value += 1
    if u.uid == 3524 and ancient.same(u, m):
        value += ancient.PRIORITY if u.soul == 832 else 1
    if mid == 29351:
        value += blade.pp_gap(u, b.enemy(u))
    if mid == 37194 and u.hp > b.enemy(u).hp:
        value += params(37194, 836)[0]
    if mid == 38484 and b.enemy(u).up:
        value += 1
    if mid == 37911:
        value += 2*bool(b.enemy(u).up) + 2*(not u.up)
    if mid == 28808 and b.enemy(u).down:
        value += 2
    if mid in (37919, 17908) and effectiveness(b.enemy(u).element, u.element) > 1:
        value += 1
    if mid == 32907 and not u.memory['辛']:
        value += 1
    if tide.unboosted(u, mid):
        value += 1
    return value


def opposed_priority(value, action, v, other, *, replacement=None):
    if action == 38633 and (replacement or v.skills[other]).attack:
        value += 1
    if replacement:
        other = replacement.id
    if other == 38552 and not v.charges['已破先制']:
        value = min(0, value)
    if v.value('觉醒') or (other == 38634 and v.element == '神灵'):
        value = 0
    return value


def bound(u, v):
    return v.value('五门') and armor.BIND_STATUS in u.status


def on_use(b, c):
    if b.experimental and b.rules_version >= 11:
        from .soul_watchers import ember
        ember(b,c)
    u, v, m, mid = c.user, c.target, c.move, c.id
    # Soul 832 describes the opponent using an attack, before the hit and
    # invalidation checks (glossary 476). The granted rate lasts this turn.
    if (b.rules_version >= 5 and v.soul == 832 and b._current_attack(c, u, v)
            and v.spend('减半')):
        v.give('古龙攻击减伤', 1, ancient.REDUCTION/100, removable=False)
    if mid == 38020:
        b.cleanse(u)  # 2322 is inherent, independent of the hit check.
    if v.uid == 4510:
        captain.incoming(b, v, m.attack)
    if v.uid == 4676:
        mystic.respond(b, c)
        if not u.hp:
            c.invalid = True
            return
    if u.uid == 3291:
        c.rage_chance = (star.RAGE_CHANCE/100 + u.value('星怒加成')) * (2 if u.spend('怒概率') else 1)
        c.rage_power = u.spend('怒威力')
    if m.attack:
        u.spend('攻击先制')
    elif v.value('瀚空之门'):
        b.pp(u, -b.rng.randint(1, 3))
    if v.value('虚空桎梏'):
        if m.attack:
            b.drain(v, u, u.maxhp//params(26542, 1269)[1])
            u.give('属性命中失效', params(26542, 1165)[1], later=True)
            if not u.hp:
                c.invalid = True
                return
        else:
            b.pp(u, -params(26542, 861)[1])


def locked(u):
    return u.value('迷梦') or mystic.locked(u)


def dream_blocked(b, c):
    u, v, m = c.user, c.target, c.move
    return (m.attack and v.value('溃梦') and m.power <= mystic.DREAM_POWER
            and not b.inflict(v, u, mystic.DREAM_STATUS, later=True))


def pierces(u, mid, *, rules_version=CURRENT_RULES):
    return (mid in PIERCE or (u.trial_only and trial_effects.has(mid, 699, rules_version=rules_version))
            or (mid == 38697 and u.trial_only and trial_effects.has(mid, 2649, rules_version=rules_version))
            or (rules_version >= 6 and bool(u.value('彻霄穿免攻')))
            or u.spend('穿免攻'))


def has_guard(v):
    return v.value('免攻') or v.charges['免攻'] or v.uid == 4766


def blocks(b, c):
    u, v, m = c.user, c.target, c.move
    # Glossary 487 and effect 2316 are immunity. Effects 613, 1664 and
    # 1999 explicitly invalidate a skill independently of immunity.
    enabled = not b.attack_immunity_disabled(v)
    return ((enabled and monica.blocked(b, c)) or dragon.rejects(c)
            or (v.value('弱攻无效') and m.power < 160) or (enabled and v.value('五圣') and (u.down or v.down)))


def sure_hit(u, mid):
    return tide.unboosted(u, mid)


def suppression(c):
    if c.move.attack and c.user.value('星火抑制'):
        return '星火抑制'
    if c.move.attack and c.user.value('属性后攻击抑制'):
        return '属性后攻击抑制'


def record_suppression(b, c, reason):
    b.ledger.blocked(b, c, reason)
    # Whether 738 also triggers invalidation compensation (1861) needs a live observation.
    if reason in ('星火抑制', '属性后攻击抑制'):
        b.ledger.rule(b, c.user, reason + '与技能无效分开处理（待实战核对）', True, effect_id=738)


def check_evasion(b, c, sure):
    """312, 419, 433. A failed accuracy roll never counts as a successful dodge."""
    m, v = c.move, c.target
    if not sure and (c.soul_evasion or (m.special and v.value('避特攻')) or b.chance(v.temp['闪避'])):
        c.evaded = True
    elif m.attack:
        # A guaranteed hit can still trigger the alternate clause of 1235.
        evade(b, c, sure)
        c.evaded = c.missed or (not sure and b.chance(v.value('闪避攻击')))
    if m.attack and b.rules_version>=11 and v.value('契约闪避') and not c.evaded:
        if not sure and b.chance(v.value('契约闪避')/100):
            c.evaded = True
        else:
            v.give('减伤',1,v.value('契约减伤')/100)
    if m.attack and b.rules_version >= 11 and c.user.spend('被闪避次数'):
        chance = c.user.charges['被闪避概率']
        if not c.user.charges['被闪避次数']:
            del c.user.charges['被闪避概率']
        if not c.evaded and not sure and b.chance(chance/100):
            c.evaded = True
    if c.evaded:
        c.invalid = m.attack
        c.missed = not m.attack


def evade(b, c, sure):
    u, v = c.user, c.target
    if v.value('星霞'):
        if not sure and b.chance(.5):
            c.missed = True
        else:
            constellation.cut_pp(b, u)
    if v.value('虚妄幻境') or v.value('沙尘闪避'):
        _, evade, drain_count = params(27923, 1235) if v.value('沙尘闪避') else params(26274, 1235)
        if not sure and b.chance(evade/100):
            c.missed = True
        else:
            b.pp(u, -99, b.rng.sample(list(u.pp), drain_count))
    if b.rules_version >= 11 and v.value('概率闪避削次'):
        percent, n = divmod(v.value('概率闪避削次'), 10)
        if not sure and b.chance(percent/100):
            c.missed = True
        else:
            b.pp(u,-99,b.rng.sample(list(u.pp),min(n,len(u.pp))))
    if v.value('煞白之影'):
        _, evade, drain_count = params(31086, 1235)
        if not sure and b.chance(evade/100):
            c.missed = True
        else:
            b.pp(u, -99, b.rng.sample(list(u.pp), drain_count))


def before_hit(b, u, v):
    if u.value('青萝'):
        forest.before(b, u, v)


def after_hit(b, c):
    u, v, m, mid = c.user, c.target, c.move, c.id
    if mid == 38567 and u.lead == '钺' and c.damage and c.allows(2589):
        b.heal(u, c.damage)
    if m.attack and v.hp and machines.trait(b, u, '瞬杀'):
        b.ko(u, v, instant=True)


def after_attack(b, c):
    u, v, m = c.user, c.target, c.move
    if c.blocked or (c.raw and not c.damage and not c.missed and c.limited):
        armor.mark(b, u.side, armor.ROCK)
    if not c.invalid and not c.missed:
        if v.hp and v.value('命中反制'):
            b.inflict(v, u, b.rng.choice(captain.COUNTERS), later=True)
        if '易燃' in v.status and '火' in m.element:
            if b.rules_version == 1:
                b.cleanse(v, ['易燃'])
                b.inflict(v, v, '烧伤')
            else:
                b.convert_status(v, '烧伤', ('易燃',))  # Glossaries 19, 310.
        if v.value('命中封属'):
            u.give('封属', params(25338, 1125)[1], later=True)
        if v.value('命中臣服'):
            b.inflict(v, u, status_name(params(29506, 2615)[2]), later=True)
        if u.value('攻击疲惫'):
            b.inflict(u, v, status_name(params(25338, 470)[2]), chance=u.value('攻击疲惫'))


def used(b, c):
    u, v, m = c.user, c.target, c.move
    if u.uid == 4766 and u.hp:
        warriors.gaia_after(b, c)
    if u.value('狂热'):
        b.damage(u, v, (u.maxhp+u.stat('atk'))*params(26056, 1336)[1]//100, '百分比')
    if u.value('用招回复'):
        b.heal(u, u.value('用招回复'))
    if u.uid == 4950 and m.attack:
        rong.after_attack(b, c)
    if u.hp:
        registry.move_hook(b, 'used', c)
    elif b.pending_cast_valid(c):
        # A pending defeat must not activate unrelated on-use effects.
        registry.recover_before_defeat(b, c)


def after_use(b, c):
    u, v, m = c.user, c.target, c.move
    if u.value('沧吟'):
        b.damage(u, v, u.value('沧吟'), '真实')
    if v.hp and not m.attack and v.value('属惫'):
        b.inflict(v, u, '疲惫', chance=v.value('属惫'), later=True)
    if v.hp and not m.attack and v.value('古语'):
        procs = [b.inflict(v, u, key, later=True) for key in draw_statuses(b, v, CONTROL, 2)]
        if not any(procs):
            b.purge(u)
    if u.hp and v.hp and u.value('吸取'):
        drain(b, u, v)
    if u.hp and v.hp and v.value('星火'):
        rong.starfire_trigger(b, v, u, m.attack)
    if v.hp and m.attack and v.value('瀚空之门'):
        b.damage(v, u, u.maxhp//3, '百分比')
    if v.hp and not m.attack and v.value('神灵涤荡'):
        monica.on_attribute(b, u)
    if u.uid == 3291 and (b.rules_version < 6 or b._acting is None):
        star.rage(b, c)
    if b.party[u.side].get('星执者'):
        constellation.spend(b, u)


def attack_end(b, c):
    """437. Only the cast that still belongs to this pair can settle."""
    u, v = c.user, c.target
    if u.uid == 4950:
        rong.attack_end(b, c)
    if b.rules_version>=11 and c.id in (38676,38678) and b._current_attack(c,u,v):
        from .trial_history import end_attack
        end_attack(b,c)
    # 606 follows the marked target across switches and changes of attacker.
    if (v.hp and c.crit and c.damage and v.memory['鸣銮之罚']
            and b._current_attack(c, u, v)):
        v.memory['鸣銮之罚'] -= 1
        b.damage(u, v, c.damage//5, '百分比', reason='鸣銮之罚')


def extra_action(b, c):
    if c.user.uid == 3291:
        star.rage(b, c)


def drain(b, u, v):
    threshold, immune_bonus = 2, 0
    if u.uid in (4950, 4661):
        _, _, threshold, immune_bonus = (special_args(29467, 1647) if u.uid == 4950
                                         else params(28781, 1647))
    elif u.uid == 3788:
        threshold = params(26543, 971)[2]
    elif u.uid == 3673:
        threshold = params(26275, 971)[2]
    elif u.uid == 3432:
        threshold = (params(29465, 971) if 29465 in u.skills else params(25653, 971))[2]
    elif u.uid == 3711:
        threshold = (params(29299, 971) if 29299 in u.skills else params(26359, 971))[2]
    elif u.uid == 4354:
        threshold = params(27924, 971)[2]
    elif u.uid == 4676:
        threshold = mystic.DRAIN_THRESHOLD
    elif u.uid == 4797:
        threshold = machines.DRAIN_THRESHOLD
    double = u.hp*threshold < u.maxhp
    if immune_bonus and b.immune(v, '百分比'):
        b.damage(u, v, immune_bonus, '真实')
    else:
        n = b.drain(u, v, v.maxhp * (2 if double else 1) // u.value('吸取'))
        if u.uid == 4676 and not n:
            for ally in b.teams[u.side]:
                if ally is not u:
                    b.heal(ally, mystic.RESERVE_HEAL)


def verdict(b, c, ko):
    u, v = c.user, c.target
    if c.id == 38553 and c.allows(1040) and v.hp:
        chance, code, boost = params(38553, 1040)
        if not b.inflict(u, v, status_name(code), chance=chance/100, later=True):
            b.change(u, boost)
    if (c.id == 38567 and c.allows(2584) and ko and not b.party[u.side].get('额外星皇')
            and not any(p.uid == 3291 for p in b.members(u.side))):
        b.party[u.side]['额外星皇'] = True
        b.note(u, '击败对手，获得额外星皇的星皇之赐（仅回血）')
