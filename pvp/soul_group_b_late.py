"""Trial soulmarks of owners 4125–4219, verified against SeerAPI 4c7b35c4."""
from .oracle import draw as draw_statuses
from .catalog import STAGES, effectiveness, parts
from .soul_group_b_roster import members
from .soul_terms import _verified
from .state import CONTROL, RESTRICT


MARKS = {
    1356: (4125, 1715, (3, 1, 1, 3, 100, 1, 3, 1),
           '场上异常时加盾清一格 PP，同类先制与增伤，异类回血附伤，随机异常失败战阶末吸取',
           '技能分类、随机异常池、异类结算时点与等量口径待核'),
    2051: (4125, 2470, (1, 0),
           '首招旧日之晷，同类先制与增伤，异类按实回附伤，随机异常失败吸取。旧日之晷无效末点 PP 同类技，耗损达标回复并加次数。异常加盾、无异常按盾回血，衰弱判定和宙变之殢锁异常及减伤',
           '宙变离场、来源不明的伤害，扣费干扰、技能分类、技能联动、随机异常池与衰弱时序待核'),
    1357: (4126, 1716, (3, 1, 3, 2, 70, 1, 70, 2),
           '回合初对手麻痹则攻击命中后附伤，战阶末对手未麻痹则下回合先制 +1，主动切入首回合神王血盾减攻伤，下场按原因传递后继血契及血盾',
           '后继同名效果冲突、未命中、血盾多段及叠加顺序待核'),
    1389: (4163, 1753, (100, 3, 25, 30, 50, 1, 1),
           '强化被消除或吸取时石化，失败消回合并加盾。攻击命中按强化段数附加固伤，有盾时提高系数并尝试石化，失败全属性 +1',
           '技能无效、落空时是否附伤，附伤与消强反制时点待核'),
    1409: (4186, 1778, (250, 100, 25, 50, 150, 300, 1, 2),
           '登场按存活队友加盾，其他队友全阵亡减粉，回合初异常则标记克制上限 2 并战阶末回血，否则受击后固伤或扣 PP',
           '克制上限与其他同类上限的交互、减粉持续期及叠加、受击反制顺序待核'),
    2028: (4186, 2447, (1, 0),
           '计两只额外龙，登场加盾和攻击增伤。观察新增异常决定回血或反击，吸取 PP 和封攻。致死应扣超过登场可得盾值时金祖保命，之后非真实减伤。非致死伤害达阈值时玄源消耗体力并提升自身上限',
           '低血保留、双龙与其他生存效果的顺序、技能联动、异常观测、混槽吸取与额外精灵计数待核'),
    1410: (4187, 1781, (2, 50, 300, 1),
           '回合初异常则吸强或随机两种异常，否则减伤 50% 且受攻击伤害大于 300 时令对手失明',
           '随机异常池、多段承伤与失明时点待核'),
    1438: (4219, 1814, (100, 1, 1, 3, 1),
           '失强令对手焚烬，失败下回合攻击先制、必暴和命中随机两项强化。战阶末对手烧伤则全属性 -1 并获下回合先制，否则消回合，失败回复并附伤',
           '灼心之焰额外行动、必暴同名续期与等量口径待核'),
    1992: (4219, 2418, (1, 0),
           '灼阳之焰的天敌用招强化、攻击先制、必暴和命中强化，失强反制烧伤及焚烬，全失败续焰。战阶末烧伤降能力及先制，否则消回合，失败按实回附伤且未满减 PP',
           '反制部分失败、必暴同名续期、命中与第五扣 PP 顺序待核'),
}

# Same provisional pool as dragon.random_status. No hash-set iteration in RNG input.
_POOL = CONTROL + ('中毒', '烧伤', '流血', '失明', '混乱', '冻伤', '束缚', '寄生')
_NON_RESTRICT = tuple(name for name in _POOL if name not in RESTRICT)


def _record(b, u, label, triggered=True):
    if triggered:
        b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + label, bool(triggered), soul=u.soul, eid=eid, args=list(args))


def _applied(b, u, v, name, chance=1):
    # Glossary 319. A conversion to 星赐 is a failure of the requested status.
    before = v.status.get(name)
    return b.inflict(u, v, name, chance=chance, later=v.acted) and v.status.get(name) != before


def _landed(b, c, src, dst):
    # Muting hit effects alone can leave a real damage roll, including one
    # entirely absorbed by a shield. Full suppression never rolls that hit.
    return (b._current_attack(c, src, dst)
            and (not c.hit_muted or c.bypass or bool(c.raw or c.damage)))


def _alive(p):
    return bool(p.hp or (p.reserve and p.reserve.hp))


def _effective_shield(b, u):
    # 111. Read the shared total without breaking or using any part of it.
    query = getattr(b, 'effective_shield', None)
    return query(u) if query else u.shield


def _dragon_count(b, u, living):
    # 427/428. The two extra dragons meet the elemental OR condition even
    # after sacrifice. No extra playable slots or survivors are created.
    return 2 + sum(1 for p in members(b, u.side) if _alive(p) == living or '龙' in parts(p.element))


def _clear_bonus(u):
    # A departure can skip used() without resetting temp until the next turn.
    if u.soul in (1356, 2051, 2028) and '本招魂印加成前值' in u.temp:
        u.temp['增伤'] = u.temp.pop('本招魂印加成前值')
    if u.soul in (1438, 1992) and u.temp.pop('安卡本招必暴', None) == u.entries:
        effect = u.effects.get('必暴')
        if (effect and not effect.removable and effect.value == 1
                and effect.start == u.turn and effect.stop == u.turn + 1):
            del u.effects['必暴']


def _tether(b, u, v, count):
    # Glossary 454. Skill 38249 / 2397 explicitly identifies the opponent
    # as the bearer. No off-field persistence is asserted for these layers.
    old = v.charges['宙变之殢']
    v.charges['宙变之殢'] = min(5, old + count)
    if u.uid==4125 and u.soul in MARKS:
        _record(b, u, f"对手宙变之殢 {v.charges['宙变之殢']} 层", old < 5)


def tether_damage(b, src, dst, kind, amount, c):
    """454. Extra packets and team targets need the actual damage source."""
    if (src is None or kind not in ('攻击', '百分比', '固定', '属性') or amount <= 0
            or b.rules_version < 5 or not b.experimental or not dst.hp
            or src is not b.front(src.side) or dst is not b.enemy(src)
            or src.memory['消逝'] or dst.memory['消逝']
            or max(1, src.stay) > src.charges['宙变之殢']):
        return
    if c is not None:
        if (c.bonus or c.user is not src or c.target is not dst or c.user_entry != src.entries
                or c.target_entry != dst.entries or c.invalid or c.missed):
            return
        direct = b._current_attack(c, src, dst)
        if (kind == '攻击' and not direct) or (direct and dst.soul == 2051):
            return  # Ordinary incoming_damage handles this pair exactly once.
    uid, eid, args = MARKS[2051][:3]
    for owner in members(b, dst.side):
        if (owner.uid, owner.soul, owner.soul_eid) == (uid, 2051, eid) and owner.trial_only:
            _verified(2051, eid, args)
            _record(b, owner, '宙变之殢非真实伤害减半')
            return amount//2


def enter(b, u, v):
    _clear_bonus(u)
    if u.soul == 1409:
        base, step, reduction = MARKS[1409][2][:3]
        allies = [p for p in members(b, u.side) if p is not u]
        count = sum(map(_alive, allies))
        amount = base + step*count
        u.shield += amount
        _record(b, u, f'登场护盾 +{amount}')
        # Formatted clause explicitly requires a defeated teammate.
        if allies and not count and all(p.out for p in allies):
            u.give('减粉', b.limit, reduction/100, removable=False)
            _record(b, u, f'固定和百分比伤害减少 {reduction}%')
    elif u.soul == 2028:
        _status_baseline(u)
        amount = 100*_dragon_count(b, u, True)
        u.shield += amount
        _record(b, u, f'登场护盾 +{amount}')
    elif u.soul == 1992:
        u.charges['灼阳之焰'] = 1
        _record(b, u, '获得灼阳之焰')


def start(b, u, v):
    if u.soul in (1356, 2051):
        if u.status or (v.hp and v.status):
            amount = u.maxhp//(MARKS[1356][2][0] if u.soul == 1356 else 3)
            u.shield += amount
            _record(b, u, f'异常护盾 +{amount}')
            if u.soul == 1356 and v.hp:
                b.pp(v, -99, b.rng.sample(list(v.pp), MARKS[1356][2][1]))
            elif u.soul == 2051 and v.hp:
                _tether(b, u, v, 1)
        elif u.soul == 2051:
            u.give('洪荒护盾回复', 1, removable=False)
        if u.soul == 2051:
            if not u.charges['本次获得旧日之晷']:
                u.give('洪荒衰弱', 1, removable=False)
            threshold = 12
            if b.rules_version >= 11 and 38248 in u.skills:
                from .trial_oaths import vanished
                threshold = max(0, threshold-vanished(b))
            if u.memory['旧日之晷'] and sum(m.pp-u.pp[i] for i, m in u.skills.items()) >= threshold:
                b.heal(u, u.maxhp, skill=False)
                b.pp(u, 99)
                u.charges['旧日之晷额外次数'] += 1
                _record(b, u, '旧日之晷回复体力和 PP，无效次数 +1')
    elif u.soul == 1357 and v.hp and '麻痹' in v.status:
        u.give('神王附伤', 1, removable=False)
    elif u.soul == 1409:
        u.give('镇世回复' if u.status else '镇世反击', 1, removable=False)
        if u.status:
            u.give('镇世克制上限', 1, 2, removable=False)
    elif u.soul == 2028:
        _status_baseline(u)
    elif u.soul == 1410:
        count, reduction, _, _ = MARKS[1410][2]
        if not u.status:
            u.give('减伤', 1, reduction/100, removable=False)
            u.give('迪斯伯德失明', 1, removable=False)
            _record(b, u, f'攻击减伤 {reduction}%')
        elif v.hp and v.up:
            _record(b, u, '吸取能力提升', b.steal(u, v))
        elif v.hp:
            for name in draw_statuses(b, u, _POOL, count):
                _record(b, u, '随机异常·' + name, _applied(b, u, v, name))


def _same_type(u, move):
    # Engine.last_move already points to the current cast at prepare/used.
    # Retain the previous use in field-local charges. As in ancient.same,
    # compare attacks (both categories) with status moves.
    previous = u.skills.get(u.charges['洪荒上次技能'])
    return previous is not None and previous.attack == move.attack


def _flame(u):
    if u.soul == 1438 and u.value('灼心之焰') and not u.temp['灼心已选']:
        return '灼心之焰'
    if u.soul == 1992 and u.charges['灼阳之焰']:
        return '灼阳之焰'


def boosts_cleared(b, u, v, removed):
    # One event per successful clearing/steal, regardless of the stat count.
    if (u.soul not in (1389, 1438, 1992) or not u.hp or not v.hp or v is not b.enemy(u)
            or not any(removed.get(k, 0) > 0 for k in STAGES)):
        return
    if u.soul == 1992:
        # The combined instruction has one failure branch. Try both statuses.
        burn = _applied(b, u, v, '烧伤')
        ember = u.hp and v.hp and _applied(b, u, v, '焚烬')
        if not burn and not ember and u.hp:
            u.charges['灼阳之焰'] = 1
            _record(b, u, '失强反制未触发，重获灼阳之焰')
        else:
            _record(b, u, '失强反制烧伤、焚烬', burn or ember)
        return
    name = '石化' if u.soul == 1389 else '焚烬'
    chance, value = MARKS[u.soul][2][:2]
    if _applied(b, u, v, name, chance/100):
        _record(b, u, '失强反制' + name)
    elif u.soul == 1389 and u.hp:
        if v.hp:
            b.purge(v)
        if u.hp and u is b.front(u.side):
            amount = u.maxhp//value
            u.shield += amount
            _record(b, u, f'失强石化未触发，护盾 +{amount}')
    elif u.soul == 1438 and u.hp:
        u.give('灼心之焰', value, later=True, removable=False)
        _record(b, u, '失强焚烬未触发，下回合灼心之焰')


def opponent_use(b, u, v, c):
    # Glossaries 296 and 476 use the attacker's element at use, before accuracy.
    if (not u.hp or not v.hp or c.bonus or c.user is not v or c.target is not u
            or v is not b.enemy(u) or c.user_entry != v.entries or c.target_entry != u.entries):
        return
    if (u.soul == 1992 and u.charges['灼阳之焰'] and c.move.attack and not u.up
            and effectiveness(v.element, u.element) > 1):
        _record(b, u, '灼阳之焰受天敌攻击强化', b.change(u, 1))
    elif u.soul == 2051 and u.memory['旧日之晷'] and not c.invalid:
        available = u.memory['旧日之晷'] + u.charges['旧日之晷额外次数']
        if u.charges['旧日之晷已用'] < available and _one_pp_type(b, u, v, c):
            u.charges['旧日之晷已用'] += 1
            c.invalid = True
            _record(b, u, '旧日之晷令对手技能无效')


def _one_pp_type(b, u, v, c):
    # Glossary 453. Opponent use follows the PP debit. A different slot at
    # one PP is directly visible. Only infer 1 -> 0 on an ordinary paid use.
    if any(mid != c.id and pp == 1 and v.skills[mid].attack == c.move.attack
           for mid, pp in v.pp.items()):
        return True
    if getattr(c, 'pp_before_use', None) is not None:
        return c.pp_before_use == 1
    return (v.pp.get(c.id) == 0 and v.last_move == c.id and not b.free_pp(v, c.id)
            and not v.value('耗竭双倍') and v.value('耗竭') <= 1
            and not u.value('瀚空之门') and not u.value('虚空桎梏')
            and not u.value('对手攻击清PP'))


def _blood_owner(b, p):
    uid, eid, args = MARKS[1357][:3]
    if (b.rules_version >= 5 and b.experimental and p.trial_only and not p.memory['消逝']
            and (p.uid, p.soul, p.soul_eid) == (uid, 1357, eid)):
        _verified(1357, eid, args)
        return True


def leave(b, u, v, reason):
    if u is b.front(u.side):
        _clear_bonus(u)
    if (not _blood_owner(b, u) or u is not b.front(u.side) or v is not b.enemy(u)
            or u.temp['主动退场'] or u.temp['不触发遗愿'] or not b.choices(u.side)):
        return
    death = reason == '阵亡' and not u.hp and u.out and not u.reserve
    if not death and not (reason == '主动' and u.hp and not u.out):
        return
    # Save the source, not a recipient. A manual replacement can choose any
    # surviving ally after the departure, including a standard teammate.
    b.party[u.side]['后继神王血契'] = u.slot + 1
    if death:
        b.party[u.side]['后继神王血盾'] = 1
    _record(b, u, '后继神王血契' + ('和血盾' if death else ''))


def _pact_source(b, u, slot):
    team = b.teams[u.side]
    if (type(slot) is int and 0 < slot <= len(team) and u is b.front(u.side)
            and team[slot-1] is not u and _blood_owner(b, team[slot-1])):
        return team[slot-1]


def pact_immunity(b, u):
    # The first turn remains protected even if a pre-existing skill effect
    # named 免异常 was purged. The pact itself is a named, non-removable grant.
    return bool(u.hp and not u.memory['消逝']
                and _pact_source(b, u, u.value('神王血契'))
                and u.effects['神王血契'].start == u.turn)


def successor_enter(b, u):
    party = b.party[u.side]
    slot = party.get('后继神王血契', 0)
    owner = _pact_source(b, u, slot)
    if not owner or b.previous[u.side] != owner.slot:
        return
    del party['后继神王血契']
    shield = party.pop('后继神王血盾', 0)
    if not u.hp or u.memory['消逝']:
        return
    # Glossaries 118/119. Use the entrant's clock even if b.turn lags
    # behind a KO replacement. Leave existing timed effects untouched.
    turns, priority = MARKS[1357][2][2:4]
    u.give('神王血契', turns, slot, removable=False)
    if shield:
        u.give('神王血盾', 1, removable=False)
    for key, duration, amount in (('免异常', 1, 1), ('攻击先制', turns, priority)):
        old = u.effects.get(key)
        if not old or old.stop <= u.turn:
            u.give(key, duration, amount, removable=False)
    _record(b, owner, u.name + '获得神王血契' + ('和血盾' if shield else ''))


def successor_used(b, c):
    u, v = c.user, c.target
    owner = _pact_source(b, u, u.value('神王血契'))
    if (not owner or not u.hp or c.bonus or c.invalid or c.missed or u.entries != c.user_entry
            or getattr(c, '_blood_pact_used', False)
            or v.entries != c.target_entry or v is not b.enemy(u)):
        return
    c._blood_pact_used = True
    attack, slots, heal = MARKS[1357][2][4:7]
    if c.move.attack:
        if v.hp and _landed(b, c, u, v):
            loss = b.damage(u, v, owner.base['spe']*attack//100, '百分比')
            _record(b, owner, f'神王血契附伤 {loss}', loss)
    else:
        cleared = v.hp and b.pp(v, -99, b.rng.sample(list(v.pp), slots))
        gain = b.heal(u, owner.base['spe']*heal//100, skill=False)
        _record(b, owner, f'神王血契回复 {gain}、对手 PP {cleared:+d}', gain or cleared)


def _blood_shield(b, owner, amount, c):
    if c.ignore_reduction < 1:
        reduction = b.rng.randint(25, 50)
        _record(b, owner, f'神王血盾攻击减伤 {reduction}%')
        return int(amount*(100-reduction*(1-c.ignore_reduction))//100)


def successor_damage(b, u, kind, amount, c):
    if (u.hp and kind == '攻击' and amount > 0 and u.value('神王血盾')
            and b._current_attack(c, b.enemy(u), u)):
        owner = _pact_source(b, u, u.value('神王血契'))
        if owner:
            return _blood_shield(b, owner, amount, c)


def incoming_damage(b, u, v, kind, amount, c):
    if (not u.hp or kind not in ('攻击', '固定', '百分比', '属性') or amount <= 0
            or (c and not b._current_attack(c, v, u))):
        return
    if u.soul == 2028:
        if u.memory['金祖之龍阵亡']:
            _record(b, u, '金祖之龍阵亡后减伤 20%')
            return amount*4//5
        if kind == '攻击' and c is not None:
            # The older rule-5 resolver has no post-barrier hook. Never
            # consume a dragon here if that later hook is available.
            from . import registry
            if 'lethal_damage' not in getattr(registry, 'GROUP_SOUL_PHASES', ()):
                return _gold_guard(b, u, amount, c)
        return
    if c is None:
        return
    if u.soul == 2051 and max(1, v.stay) <= v.charges['宙变之殢']:
        # Require a packet attributable to this opponent. No adjustment
        # for unbound damage, which can include a self-inflicted cost.
        _record(b, u, '宙变之殢减伤一半')
        return amount//2
    if u.soul == 1357 and kind == '攻击' and u.stay == 1 and u.temp['已切换']:
        return _blood_shield(b, u, amount, c)


def _gold_guard(b, u, amount, c):
    # 427. Restrict this pre-shield event to cases with no remaining
    # adjustment between the callback and HP loss. 4186 never shares damage.
    if (amount < u.hp or u.hp*5 <= u.maxhp or _effective_shield(b, u) or u.cover
            or any(u.value(k) or u.charges[k] for k in ('转化', '攻击转化'))):
        return
    from .trial_effects import listeners
    if any(listeners(u, 'incoming_damage', b.rules_version)):
        return
    return lethal_damage(b, u, b.enemy(u), '攻击', amount, c)


def lethal_damage(b, u, v, kind, amount, c):
    # 363, 366, 427. Use the final packet, after caps, conversion, barriers
    # and sharing. Recompute the *available* entry shield, not the remainder.
    if (u.soul != 2028 or u.memory['金祖之龍阵亡'] or u.memory['消逝']
            or b.rules_version < 5 or not b.experimental or not u.trial_only
            or (u.uid, u.soul_eid) != MARKS[2028][:2] or not 0 < u.hp <= amount
            or b.front(u.side) is not u or b.enemy(u) is not v
            or kind not in ('攻击', '固定', '百分比', '属性', '真实')
            or (c and (c.bonus or (kind == '攻击' and not b._current_attack(c, v, u))))
            or amount <= 100*_dragon_count(b, u, True)):
        return
    u.memory['金祖之龍阵亡'] = 1
    keep = min(u.hp, max(1, u.maxhp//5))
    _record(b, u, f'金祖之龍阵亡，保留 {keep} 点体力')
    return u.hp - keep


def _has_loss_event():
    # Earlier rule-5 engines only expose the total after all survival checks.
    from . import effects
    return hasattr(getattr(effects, 'trial', None), 'before_survival')


def dealt_damage(b, u, v, kind, loss, cast):
    # 428. Nonlethal attack events in v15 arrive after defensive recovery.
    if (u.soul != 2028 or (u.uid, u.soul_eid) != MARKS[2028][:2]
            or b.rules_version < 5 or not b.experimental or not u.trial_only
            or u.memory['消逝'] or loss <= 0 or kind not in ('攻击', '固定', '百分比', '属性', '真实')):
        return
    if cast and (cast.user is not u or cast.target is not v
                 or cast.user_entry != u.entries or cast.target_entry != v.entries):
        return
    _xuan(b, u, v)


def _xuan(b, u, v):
    # 428. The extra dragon is consumed only once, not on each entry.
    if (u.memory['玄源之㡣阵亡'] or not u.hp or not 0 < v.hp*5 < u.maxhp
            or v is not b.enemy(u) or u is not b.front(u.side)):
        return
    u.memory['玄源之㡣阵亡'] = 1
    b.limit_hp(u, u.maxhp*6//5, reason='玄源之㡣阵亡')
    b.set_hp(v, 0, '消耗', src=u, reason='玄源之㡣阵亡')
    b.blessing(v)
    _record(b, u, '玄源之㡣阵亡，提升体力上限并消耗对手体力')


def _status_baseline(u):
    u.temp['镇世初始异常'] = tuple(u.status)
    if u.temp.get('镇世受异常') != u.entries:
        u.temp.pop('镇世受异常', None)


def _observe_status(u):
    # A pre-existing ailment does not establish receipt this turn. A
    # replacement may be a conversion (310), so require an observed addition.
    old = u.temp.get('镇世初始异常', ())
    if len(u.status) > len(old) and all(key in u.status for key in old):
        u.temp['镇世受异常'] = u.entries
    return u.temp['镇世受异常'] == u.entries


def _siphon_pp(b, u, v):
    if not (u.hp and v.hp and v is b.enemy(u) and u is b.front(u.side)):
        return
    # As on 1905, pair actual debits by slot. No PP is created when a
    # source slot is empty. An unmatched enemy fifth can still reach zero.
    before = tuple(v.pp.values())
    removed = -b.pp(v, -1)
    for mid, old, new in zip(u.pp, before, v.pp.values()):
        if new < old:
            b.pp(u, old-new, (mid,))
    if any(old and not new for old, new in zip(before, v.pp.values())):
        v.give('封攻', 1, later=True)
        _record(b, u, '吸取 PP 归零，下回合封攻')
    _record(b, u, f'吸取对手技能 PP {removed} 点', removed)


def on_attack(b, u, v, c):
    if (u.soul != 2028 or not u.hp or not v.hp or not _landed(b, c, v, u)
            or getattr(c, '_soul_2028_counter', False) or _observe_status(u)):
        return
    c._soul_2028_counter = True
    before = v.hp
    loss = b.damage(u, v, u.maxhp//5, '百分比')
    _record(b, u, f'镇世受击反击 {loss}', loss)
    if c.target_entry == u.entries and c.user_entry == v.entries:
        if 0 < loss < before and not _has_loss_event():
            _xuan(b, u, v)
        _siphon_pp(b, u, v)


def turn_end(b, u, v):
    if u.soul == 2028:
        _observe_status(u)  # before the shared expiry clock
    elif u.soul == 2051 and v.hp and v.charges['宙变之殢']:
        # Preserve each remaining duration once. 星赎 already extends the
        # other non-restricting ailments in the shared status clock.
        frozen = [name for name in v.status
                  if '星赎' not in v.status or name == '星赎' or name in RESTRICT]
        for name in frozen:
            v.status[name] += 1
        _record(b, u, '宙变之殢维持异常回合数', frozen)


def after_turn(b, u, v):
    if u.soul == 2028 and u.hp and u.temp.pop('镇世受异常', None) == u.entries:
        _record(b, u, '镇世受到异常后回复', b.heal(u, u.maxhp//5, skill=False))
        _siphon_pp(b, u, v)  # 328. Execution counts even with no HP missing.


def priority_bonus(b, u, mid):
    if mid not in u.skills:
        return 0
    if u.soul in (1356, 2051) and _same_type(u, u.skills[mid]):
        return MARKS[1356][2][2] if u.soul == 1356 else 1
    if u.soul in (1357, 1438, 1992):
        flame = u.skills[mid].attack and bool(_flame(u))
        return u.value('魂印先制') + int(flame)
    return 0


def prepare(b, c):
    u = c.user
    if c.invalid or c.missed or c.bonus or not c.move.attack:
        return
    _clear_bonus(u)
    if u.soul in (1356, 2051) and _same_type(u, c.move):
        bonus = b.rng.randint(50, 100) if u.soul == 1356 else 50
    elif u.soul == 2028:
        if not _has_loss_event():
            c._xuan_target_hp = c.target.hp
        bonus = 10*_dragon_count(b, u, False)
    elif flame := _flame(u):
        c.crit = True
        # 35067/1108 creates new Cast objects that do not inherit c.crit.
        # Never overwrite a separate (including next-turn) critical grant.
        if c.move.id == 35067 and (u.up or c.target.down) and '必暴' not in u.effects:
            u.give('必暴', 1, removable=False)
            u.temp['安卡本招必暴'] = u.entries
        _record(b, u, flame + '必暴')
        return
    else:
        return
    # Glossary 325. Ordinary increases add for all direct segments of this
    # cast. Preserve any bonus already present and restore it at used().
    u.temp['本招魂印加成前值'] = u.temp['增伤']
    u.temp['增伤'] += bonus/100
    _record(b, u, f'攻击伤害提升 {bonus}%')


def _target(b, c):
    v = c.target
    return v.hp and v is b.enemy(c.user) and v.entries == c.target_entry


def after_attack(b, c):
    u, v = c.user, c.target
    if not u.hp or not b._current_attack(c, u, v) or c.damage <= 0 or not v.hp:
        return
    if u.soul == 1389:
        _stone(b, c)
    elif u.soul == 2028 and getattr(c, '_xuan_target_hp', None) == v.hp + c.damage:
        # A later survival or revival is not evidence of a nonlethal hit.
        # Skip ambiguous totals after other HP changes within this skill.
        _xuan(b, u, v)


def _stone(b, c):
    u, v = c.user, c.target
    normal, raised, chance, boost = MARKS[1389][2][2:6]
    shielded = _effective_shield(b, u) > 0
    n = sum(max(0, level) for level in u.stages.values()) * (raised if shielded else normal)
    if n:
        _record(b, u, '强化附加固伤', b.damage(u, v, n, '固定'))
    if shielded and u.hp and _target(b, c) and not _applied(b, u, v, '石化', chance/100):
        _record(b, u, '石化未触发强化', b.change(u, boost))


def _leonidas(b, c):
    u, v = c.user, c.target
    previous = u.charges['洪荒上次技能']
    same = _same_type(u, c.move)
    u.charges['洪荒上次技能'] = c.id
    if not previous:
        if u.soul == 2051:  # Glossary 453 keeps the layers across switches.
            u.memory['旧日之晷'] = min(5, u.memory['旧日之晷'] + 1)
            u.charges['本次获得旧日之晷'] = 1
            _record(b, u, f"旧日之晷 {u.memory['旧日之晷']} 层")
        return
    if not same:
        _recover_and_damage(b, u, v if _target(b, c) else None)
    if not u.hp or not _target(b, c):
        return
    statuses = draw_statuses(b, u, _POOL if u.soul == 1356 else _NON_RESTRICT)
    chance = MARKS[1356][2][4]/100 if u.soul == 1356 else 1
    if not any([_applied(b, u, v, status, chance) for status in statuses]):
        if u.soul == 1356:
            u.give('洪荒吸取', 1, removable=False)
        elif u.hp and _target(b, c):
            _record(b, u, '随机异常未触发吸取', b.drain(u, v, v.maxhp//3, skill=False))


def used(b, c):
    u, v = c.user, c.target
    if c.bonus or c.user_entry != u.entries or u is not b.front(u.side):
        return
    _clear_bonus(u)
    if not u.hp:
        return
    if u.soul in (1356, 2051):
        _leonidas(b, c)
        return
    # Glossaries 431/433. Even full shield absorption can be a hit.
    landed = _landed(b, c, u, v)
    if u.soul == 1438 and _flame(u) and c.move.attack:
        # Keep any renewal already scheduled for the next turn.
        u.temp['灼心已选'] = 1
        if landed:
            _record(b, u, '灼心之焰命中强化', b.change(u, 1, b.rng.sample(STAGES, 2)))
    elif not landed:
        return
    elif u.soul == 1357 and u.value('神王附伤') and v.hp:
        _record(b, u, '神王附伤', b.damage(u, v, v.maxhp//MARKS[1357][2][0], '百分比'))
    elif u.soul == 1389 and not c.damage and v.hp:
        # Positive damage already ran through after_attack. React once per skill.
        _stone(b, c)
    elif u.soul == 1992 and u.spend('灼阳之焰'):
        b.change(u, 1)
        _record(b, u, '命中消耗灼阳之焰')


def opponent_used(b, u, c):
    v = c.user
    if not u.hp or not v.hp or not _landed(b, c, v, u):
        return
    if u.soul == 1409 and u.value('镇世反击'):  # Glossary 466
        chance, low, high, minimum, maximum = MARKS[1409][2][3:]
        if b.chance(chance/100) and b.damage(u, v, b.rng.randint(low, high), '固定'):
            _record(b, u, '镇世固伤反击')
        elif u.hp and _target(b, c) and v.hp:
            _record(b, u, '反击未触发扣 PP', b.pp(v, -b.rng.randint(minimum, maximum)))
    elif u.soul == 1410 and u.value('迪斯伯德失明') and c.damage > MARKS[1410][2][2]:
        _record(b, u, '承伤令对手失明', b.inflict(u, v, '失明', later=True))


def _recover_and_damage(b, u, v):
    # Original texts say 等量. Advanced texts specify 恢复量. The distinction
    # at overheal remains provisional. Advanced [1, 0] gives no numeric ratio.
    actual = u.soul in (2051, 1992)
    amount = u.maxhp//(3 if actual else MARKS[u.soul][2][3])
    gain = b.heal(u, amount, skill=False)
    extra = gain if actual else amount
    loss = b.damage(u, v, extra, '百分比') if v and extra else 0
    _record(b, u, f'回复 {gain} 并附伤 {loss}', gain or loss)


def _anka(b, u, v):
    if '烧伤' in v.status:
        # A single all-stage decrease must not bypass one-use immunity by
        # retrying on individual stats. Only deepen remaining positive stages.
        if b.change(v, -1) and u.soul == 1992:
            for key, level in tuple(v.stages.items()):
                if level >= 0:
                    b.change(v, -1-level, (key,))
        u.give('魂印先制', 1, later=True, removable=False)
        _record(b, u, '烧伤判定下回合先制 +1')
    elif not b.purge(v) and u.hp and v.hp:
        _recover_and_damage(b, u, v)
        if u.soul == 1992 and 0 < u.hp < u.maxhp and v.hp and v is b.enemy(u):
            fifth = next((m.id for m in v.skills.values() if m.fifth), None)
            if fifth is not None:
                b.pp(v, -1, (fifth,))
                for mid in v.pp:
                    if mid != fifth:
                        b.pp(v, min(-1, v.pp[fifth]-v.pp[mid]), (mid,))


def finish(b, u, v):
    if u.soul == 1356 and u.value('洪荒吸取') and v.hp:
        _record(b, u, '战阶末吸取', b.drain(u, v, v.maxhp//MARKS[1356][2][6], skill=False))
    elif u.soul == 2051:
        if u.value('洪荒护盾回复'):
            amount = _effective_shield(b, u) + (_effective_shield(b, v) if v.hp else 0)
            _record(b, u, '护盾值回复', b.heal(u, amount, skill=False))
        if u.value('洪荒衰弱') and v.hp:
            old = v.status.get('衰弱')
            applied = b.inflict(u, v, '衰弱', later=True) and v.status.get('衰弱') != old
            _record(b, u, '衰弱', applied)
            if not applied and u.hp and v.hp:
                _tether(b, u, v, 3)
    elif u.soul == 1357 and v.hp and '麻痹' not in v.status:
        u.give('魂印先制', 1, MARKS[1357][2][1], later=True, removable=False)
        _record(b, u, '对手无麻痹，下回合先制 +1')
    elif u.soul == 1409 and u.value('镇世回复'):
        _record(b, u, '战阶末回复', b.heal(u, u.maxhp//3, skill=False))
    elif u.soul in (1438, 1992) and v.hp:
        _anka(b, u, v)
