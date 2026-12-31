"""Rules-5 trial souls. EIDs with [1, 0] use the reviewed text for amounts."""
from .catalog import same_type
from .state import bind_faith, follows
from .soul_group_d_team import party_members


MARKS = {
    2117: (4921, 2527, (1, 0),
           '开局消耗上限 20% 加五维并记录，登场调整较低上限对手，战斗阶段末回 1/4，常规溢出转临时上限至离场',
           '后排初始面板依赖开局通知，面板不足扣减、抗性槽响应与累加、受疗修正下溢出、最优系别'),
    2128: (4933, 2539, (1, 0),
           '开局按双攻判正邪，登场改变信仰，体力每损失 10% 额外增伤 15%、每剩 15% 额外减伤 10%，单段无干扰增伤和减伤积意念供均疗或下次攻击附固定',
           '后排初始化与意念附伤依赖开局和用招前通知，双人副位、多倍率及受限增伤的意念计量、减伤与盾或转化的计量顺序'),
    2141: (4942, 2546, (1, 0),
           '在场减攻击和固定伤害 50%，回合初对手有强化则三回合冰呪必暴穿减伤 20%，否则当回合增伤 50%，被击败消回合并尝试冰封，此前无回合效果则为死亡补位预留三回合冰呪',
           '被击败时点和后继冰呪依赖中央接线，霜域血装、强化转弱化与忽略弱化、冰封时长'),
    2147: (4947, 2547, (1, 0),
           '攻击无视正双防，对手无强化则下回合攻击先制 +2，按异常判两回合减伤或回血，场上有武道时开启胜之道，双方攻击记录低于 200 则下回合增伤 100%，下回合攻击附记录的 50% 百分比伤害',
           '记录附伤依赖用招前通知，不武获取与清算、胜之道与其他抵挡的次序、跨换宠攻击记录'),
    2172: (4971, 2577, (1, 0),
           '首回合登场清强化、盾、罩、异常，成功得洞天机并封属。负先制或弱化减攻伤 50%，对手正先制或强化回 1/3。在场响应对手登场积天机，最低 PP 攻击触发洞天机',
           '后续登场依赖上回合攻击免疫记录、场下支援、循天机、复合系别及天机多条件顺序'),
    2144: (4995, 2553, (1, 0),
           '回合初无强化己方免下次异常且自身免秒杀，先手扣对手最低 PP 首招，归零回满并得两回合八方真武帝，后手对手免百分比则尝试石化并触发同一保护。气吞山河每层攻伤增减 20%，五层常驻八方真武帝',
           '己方先手、气吞山河、属性伤害和秒杀免疫依赖中央通知，双防换算与回血附伤、驱逐与系别保护、多重减伤顺序'),
    753: (5000, 1038, (1, 1, 4, 50, 1, 1, 50, 1),
          '免异常免弱化，登场消回合成功封下招，体力较高必先，阶段末按已损体力 50% 附伤后回 1/4 与随机两招各 1 PP，实受攻击伤害免下次攻伤，对手已出招后首次致死保留并回溯',
          '轮回依赖选招和盾后扣血前通知，虚无原文与排版冲突、轮回出手前与己方换下、非伤害归零'),
}

_STATS = ('atk', 'def', 'spa', 'spd', 'spe')


def _record(b, u, label, **details):
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + label, True, soul=u.soul,
                      eid=eid, args=list(args), **details)


def _opening(b, u):
    # enter also runs on an active switch during turn one and between turns.
    return b.turn == u.turn == 1 and u.entries == 1 and u.slot == 0


def _opening_panel(b, u):
    if u.soul == 2117 and not u.memory['极龙记录']:
        cost = u.maxhp // 5
        b.limit_hp(u, u.maxhp - cost, src=u, reason='天堂极龙兽消耗体力上限')
        for key in _STATS:
            u.base[key] += cost
        u.memory['极龙记录'] = u.maxhp
        _record(b, u, '消耗体力上限提升五项能力', amount=cost)
    elif b.rules_version >= 9 and u.soul == 2144 and '双防提升' not in u.memory:
        gain = (u.base['def'] + u.base['spd']) * 15 // 100
        u.memory['双防提升'] = gain
        for key in ('atk', 'spa', 'def', 'spd'):
            u.base[key] += gain
        b.adjust_hp_stat(u, gain, '镇世神岳')
        _record(b, u, '双防提升速度外的能力值', amount=gain)
    elif u.soul == 2128 and '正邪' not in u.memory:
        u.memory['正邪'] = (u.base['atk'] > u.base['spa']) - (u.base['atk'] < u.base['spa'])


def initialize(b, u, v):
    # This phase precedes both entries, including when the owner is on the bench.
    if u.hp and b.turn == u.turn == 1 and not u.entries and v is b.enemy(u):
        _opening_panel(b, u)


def _dragon(b, u, v):
    if not v.hp or v.maxhp >= u.memory['极龙记录']:
        return
    amount = v.maxhp // 5
    # Do not invent a lower stat cap or reorder the other dragon's initialization.
    if (not amount or (b.rules_version < 13 and min(v.base[k] for k in _STATS) <= amount)
            or (v.soul == 2117 and not v.memory['极龙记录'])):
        b.note(u, '试验 · 魂印 2117 对手面板下限或初始化顺序待核，跳过对手调整')
        return
    b.limit_hp(v, v.maxhp + amount, src=u, reason='天堂极龙兽提升对手体力上限')
    for key in _STATS:
        v.base[key] = max(1, v.base[key]-amount)
    if b.rules_version >= 13:
        # Provisional S1-2 interpretation. Preserve the absolute wound, without
        # triggering heal listeners, extra body revivals or heal modifiers.
        b.set_hp(v, v.hp + amount, '增加体力', src=u, reason='天堂极龙兽提升对手体力上限')
        u.memory['极龙成长'] += 1
    _record(b, u, '对手体力上限提高，其他能力等量下降', amount=amount)


def dragon_status(b, u, status):
    # Do not derive slot order from a dict or from the resistance magnitude.
    index = u.resist_slots.get(status)
    if not index or not u.hp:
        return
    u.memory['极龙成长'] += 1
    if index == 1:
        b.pp(u, 99)
    else:
        b.enemy(u).give('封属' if index == 2 else '封攻', 1, later=True)
    _record(b, u, '极龙抗性槽响应', slot=index, status=status)


def _dragon_heal(b, u, v):
    if b.rules_version >= 13:
        if not u.hp:
            return
        amount = u.maxhp * (1 + min(3, u.memory['极龙成长'])) // 4
        u.charges['极龙择系'] = b.turn + 1

        def convert(adjusted):
            excess = adjusted - (u.maxhp - u.hp)
            if excess <= 0:
                return
            u.charges.pop('极龙择系', None)
            room = u.memory['极龙记录'] - u.charges['极龙临时上限']
            if room > 0:
                gain = min(excess, room)
                u.charges['极龙临时上限'] += gain
                b.limit_hp(u, u.maxhp + gain, src=u, reason='极龙溢出恢复转临时上限')
                _record(b, u, '临时体力上限', amount=gain)

        b._recover(u, amount, skill=False, before_credit=convert)
        return
    from . import passives

    amount = u.maxhp // 4
    excess = amount - (u.maxhp - u.hp)
    b.heal(u, amount, skill=False)
    # The public heal result is capped at missing HP. Without a pre-cap healing
    # event, only convert an unmodified overflow, never an unhealed deficit.
    room = u.memory['极龙记录'] - u.charges['极龙临时上限']
    if (excess <= 0 or room <= 0 or u.hp != u.maxhp or '星赎' in u.status or u.value('湮灭')
            or u.value('受疗降低') or v.value('抑疗') or v.value('减疗')
            or passives.heal_block(b, u) or passives.adjust_healing(b, u, amount) != amount):
        return
    amount = min(room, excess)
    u.charges['极龙临时上限'] += amount
    b.limit_hp(u, u.maxhp + amount, src=u, reason='极龙溢出恢复转临时上限')
    _record(b, u, '临时体力上限', amount=amount)


def leave(b, u, v, reason):
    if u.soul == 2117:
        # Glossary 536. Remove only the temporary component, keeping later
        # unrelated changes to the panel intact.
        amount = u.charges.pop('极龙临时上限', 0)
        if amount:
            b.limit_hp(u, u.maxhp - amount, src=u, reason='极龙离场撤销临时上限')


def _faith(b, u):
    # 517. A slot's allegiance persists through departure, unlike a field effect.
    stance = u.memory['正邪']
    if stance:
        for member in (party_members(b, u.side) if stance > 0 else (u,)):
            if b.rules_version >= 6:
                bind_faith(member, u)
            else:
                member.memory['信仰对象'] = u.uid
        _record(b, u, '正气·己方信仰' if stance > 0 else '邪气·自身信仰')


def _followers(b, u):
    return [p for p in party_members(b, u.side) if follows(p, u)]


def _faith_steps(b, u, *, lost):
    members = _followers(b, u)
    cap = sum(p.maxhp for p in members)
    hp = sum(p.hp for p in members)
    if not cap:
        return 0
    return (cap - hp) * 10 // cap if lost else hp * 100 // (15 * cap)


def _spend_faith(b, u):
    # 554. The stored resource survives switching. A pending attack here is
    # an entry-local grant, and an equal distribution rounds down per member.
    amount = u.memory['法之意念']
    if not amount or not u.memory['正邪']:
        return
    if not u.value('法念不减'):
        u.memory.pop('法之意念')
    if u.memory['正邪'] < 0:
        u.charges['意念附伤'] += amount
    else:
        living = [p for p in _followers(b, u) if p.hp]
        for p in living:
            b.heal(p, amount // len(living), skill=False)
    _record(b, u, '消耗法之意念', amount=amount)


def _bank_faith(u, amount):
    if u.temp['意念出场'] != u.entries:
        u.temp['意念出场'] = u.entries
        u.temp['意念变动'] = 0
    u.temp['意念变动'] += amount


def _martial(b, u):
    return bool(u.marks.get('武道') or u.charges['胜之道'] or b.party[u.side].get('不武'))


def _victory_guard(b, u, v, c):
    if not u.charges['胜之道'] or not _martial(b, v):
        return
    # Mirror the engine's inherent and stored guard pierce checks without
    # spending its charge here. Leave existing guard priority to the engine.
    from . import move_rules, registry, trial_effects

    if (c.invalid or c.pierce or v.charges['穿免攻'] or c.id in move_rules.PIERCE
            or u.value('免攻') or u.charges['免攻']
            or (v.trial_only and trial_effects.has(c.id, 699, rules_version=b.rules_version))
            or (c.first and registry.trial_attack_has(c, 1508, rules_version=b.rules_version))):
        return
    c.invalid = c.blocked = True
    u.spend('胜之道')  # 449/570. No successor is specified, so evolution closes it.
    _record(b, u, '胜之道抵挡并关闭')


def _divination(b, u, v):
    # No previous turn on turn one. On later turns a zero damage total
    # would not distinguish immunity from a miss, a shield or no attack.
    if u.turn != 1 or not v.hp:
        return
    cleared = int(bool(b.clear_stages(v)))
    cleared += bool(b.clear_shield(v))
    if hasattr(b, 'clear_cover'):
        cleared += bool(b.clear_cover(v))
    elif v.cover:  # Older offline harnesses predate the cover-break callback.
        v.cover = 0
        cleared += 1
    cleared += bool(b.cleanse(v))
    if cleared:
        u.charges['洞天机'] += cleared
        v.give('封属', 1)
        _record(b, u, '消除后获得洞天机并封属', categories=cleared)


def enter(b, u, v):
    if _opening(b, u):
        _opening_panel(b, u)
    if u.soul == 2117:
        _dragon(b, u, v)
    elif u.soul == 2128:
        _faith(b, u)
    elif u.soul == 2141:
        u.give('减伤', b.limit, .5, removable=False)
    elif u.soul == 2144 and u.memory['气吞山河'] == 5:
        _tortoise_guard(u, b.limit)
    elif u.soul == 2172:
        _divination(b, u, v)
    elif u.soul == 753:
        u.give('固有免控', b.limit, removable=False)
        u.give('免弱化', b.limit, removable=False)
        if v.hp and b.purge(v):
            v.charges['技能无效'] = max(1, v.charges['技能无效'])
            _record(b, u, '元素·下次技能无效')


def start(b, u, v):
    if u.soul == 2128:
        _spend_faith(b, u)
    elif u.soul == 2141 and v.hp:
        if v.up:
            u.give('冰呪', 3, removable=False)
            _record(b, u, '冰呪')
        else:
            u.temp['增伤'] += .5
            _record(b, u, '当回合攻击伤害提升 50%')
    elif u.soul == 2147:
        if u.status:
            u.give('减伤', 2, .5, removable=False)
        else:
            u.give('盖亚恢复', 2, removable=False)
        _record(b, u, '两回合减伤' if u.status else '两回合战斗阶段结束恢复')
        if _martial(b, u) or _martial(b, v):
            u.charges['胜之道'] = 1
            party = b.party[v.side]
            if party.get('不武'):
                party['不武'] -= 1
            _record(b, u, '开启胜之道')
    elif u.soul == 2144 and not u.up:
        party = b.party[u.side]
        party['免异常次数'] = max(1, party.get('免异常次数', 0))
        u.give('免秒杀', 1, removable=False)
        _record(b, u, '己方免疫下次异常，自身当回合免秒杀')
    elif u.soul == 753 and 0 < v.hp < u.hp and not u.value('必先'):
        # The rule-5 ordering hook (engine c20be52) checks this flag
        # independently of numerical skill priority and speed.
        u.give('必先', 1, removable=False)
        _record(b, u, '永恒·当回合必先')


def priority_bonus(b, u, mid):
    if u.soul == 2147 and mid in u.skills and u.skills[mid].attack:
        return u.value('盖亚先制')
    return 0


def before_extra_damage(b, u, v, kind, amount):
    # This phase follows resistance and precedes cover. Do not repeat it in
    # incoming_damage, which also sees fixed and percentage packets.
    if u.soul == 2141 and u.hp and kind == '固定':
        return amount // 2


def _ice_fall(b, u, v):
    return (u.soul == 2141 and not u.hp and not u.reserve and not u.memory['消逝']
            and not u.temp['不触发遗愿'] and not u.temp['主动退场']
            and u is b.front(u.side) and v is b.enemy(u) and v.hp and not v.memory['消逝'])


def _ice_verdict(b, u, v):
    # 313/326. Check active, unnamed effects before attempting the purge.
    # A lock can stop a purge without making the original effects absent.
    if u.temp.get('冰凌判定') == u.entries:
        return
    u.temp['冰凌判定'] = u.entries
    if not any(e.removable and e.start <= v.turn < e.stop for e in v.effects.values()):
        u.temp['冰呪待继'] = u.entries
    removed = b.purge(v)
    # A KO can end the battle phase before the second actor's turn. Keep the
    # freeze through replacement, but count this turn for a start-phase fall.
    frozen = b.inflict(u, v, '冰封', later=u.acted or v.acted)
    _record(b, u, '被击败消回合与冰封', removed=removed, frozen=frozen)


def defeated_at(b, u, v):
    if not u.out and u.temp['已判被击败'] and _ice_fall(b, u, v):
        _ice_verdict(b, u, v)


def defeated(b, u, v):
    if not u.out or not _ice_fall(b, u, v):
        return
    _ice_verdict(b, u, v)  # Fallback for dispatchers without defeated_at.
    if (u.temp.pop('冰呪待继', None) != u.entries or b.done or b.pending
            or (b.turn == b.limit and (u.acted or v.acted))
            or not any(p.hp and p is not u for p in party_members(b, u.side))):
        return
    # Do not pick a slot here. Automatic and manual replacements both enter
    # after this point. The common arrival handler must consume the grant once.
    b.party[u.side]['后继冰呪'] = 3
    _record(b, u, '死亡补位预留三回合冰呪')


def damage_bonus(b, u, v, c):
    if (u.soul == 2144 and u.hp and v.hp and u.memory['气吞山河']
            and b._current_attack(c, u, v)):
        return u.memory['气吞山河'] / 5


def incoming_damage(b, u, v, kind, amount, c):
    if (u.soul not in (2128, 2144, 2172) or not u.hp or kind != '攻击' or amount <= 0
            or (c is not None and not b._current_attack(c, v, u))):
        return
    if u.soul == 2172:
        if v.value('天机禁攻伤'):
            return 0
        if not u.down and u.temp['精灵先制'] >= 0:
            return
        rate = 50
    elif u.soul == 2144:
        rate = 20 * u.memory['气吞山河']
    else:
        rate = 10 * _faith_steps(b, u, lost=False)
    # The hook receives damage after the engine's existing reductions and
    # guards. Apply the attacker's pierce and ceiling to this rate only.
    if v.temp['减伤上限']:
        rate = min(rate, 30)
    ignore = c.ignore_reduction if c else 0
    if not rate or ignore >= 1:
        return
    adjusted = int(amount * (100 - rate * (1 - ignore)) / 100)
    if u.soul == 2128:
        _bank_faith(u, amount - adjusted)
    return adjusted


def turn_end(b, u, v):
    if u.soul == 2128 and u.hp and u.temp['意念出场'] == u.entries:
        amount = u.temp.pop('意念变动', 0)
        if amount:
            u.memory['法之意念'] += amount
            _record(b, u, '法之意念·增减伤', amount=amount)


def enemy_entry(b, u, v):
    if (u.soul != 2172 or not u.hp or not v.hp or u is not b.front(u.side)
            or v is not b.enemy(u)):
        return
    count = len({m.element for m in v.skills.values() if m.attack})
    party = b.party[u.side]
    before = party.get('天机', 0)
    if count and before < 7:
        party['天机'] = min(7, before + count)
        _record(b, u, '对手登场·天机', amount=party['天机'] - before)


def _oracle(b, u, v, c):
    # 601/602. PP is read at actual use, after payment, before accuracy. No
    # "first slot" qualifier here, so ties among attack skills all qualify.
    if (u.charges['洞天机'] and c.pp_slot in v.skills and v.skills[c.pp_slot].attack
            and v.pp[c.pp_slot] == min(v.pp[m.id] for m in v.skills.values() if m.attack)):
        c._洞天机 = True
    forced = getattr(c, '_洞天机', False)
    party = b.party[u.side]
    # As in monica.blocked, compare with the attacker's type. Leave the
    # component of a dual type unresolved rather than treating it as off-type.
    off_type = not same_type(v.element, c.move.element)
    if not (forced or off_type) or not party.get('天机'):
        return
    _respond(b, u, v, '洞天机响应' if forced else '天机响应')


def _respond(b, u, v, label):
    party = b.party[u.side]
    if not party.get('天机'):
        return
    party['天机'] -= 1
    v.give('天机禁攻伤', 1, removable=False)
    if party['天机']:
        party['天机'] -= 1
        b.inflict(u, v, '害怕', later=True)
    _record(b, u, label, remaining=party['天机'])


def _tortoise_guard(u, turns=2):
    for key in ('八方真武帝', '必中', '免攻击', '免固定', '免百分比', '免属性'):
        u.give(key, turns, removable=False)


def immune(b, u, v, kind):
    # 354/572. The instant-KO query is distinct from lethal damage or a cost.
    if u.soul == 2144 and u.hp and u is b.front(u.side) and v is b.enemy(u):
        if kind == '秒杀':
            return bool(u.value('免秒杀'))
        if kind in ('攻击', '属性', '固定', '百分比'):
            return bool(u.value('八方真武帝'))


def status_attempt(b, u, v, status, chance):
    # 328/337/571. An eligible attempt counts before its probability roll,
    # even when the status later fails. Re-entering does not refresh the cap.
    if (u.soul != 2144 or not u.hp or not v.hp or u is not b.front(u.side)
            or v is not b.enemy(u) or not status or type(chance) not in (int, float)
            or not 0 <= chance < 1 or u.memory['气吞山河'] >= 5
            or u.memory['气吞回合'] == u.turn):
        return
    u.memory['气吞回合'] = u.turn
    u.memory['气吞山河'] += 1
    if u.memory['气吞山河'] == 5:
        _tortoise_guard(u, b.limit)
    _record(b, u, '气吞山河', layers=u.memory['气吞山河'])


def _tortoise_first(b, u, v, c):
    if c.first:
        # 465. Iteration follows equipped slot order, including the fifth.
        mid = min(v.skills, key=v.pp.__getitem__)
        b.pp(v, -1, [mid])
        if not v.pp[mid]:
            b.pp(u, 99)
            _tortoise_guard(u)
        _record(b, u, '先出手扣首位最低 PP', move=mid, remaining=v.pp[mid])
    if u is c.user and u.value('八方真武帝'):
        c.bypass = True  # 572. Do not undo a skill invalidation or a damage veto.


def _current_use(b, c, user, target):
    return (not c.bonus and user.hp and target.hp and c.user is user and c.target is target
            and b.front(user.side) is user and b.enemy(user) is target
            and c.user_entry == user.entries and c.target_entry == target.entries)


def use(b, u, v, c):
    if not _current_use(b, c, u, v):
        return
    if (b.rules_version >= 11 and u.soul == 2172 and u.value('变天机') and c.move.attack
            and c.pp_slot in u.pp and u.skills[c.pp_slot].attack
            and u.pp[c.pp_slot] == max(u.pp[m.id] for m in u.skills.values() if m.attack)):
        _respond(b, u, v, '变天机响应')
    elif u.soul == 2144:
        _tortoise_first(b, u, v, c)
    elif c.move.attack and u.soul == 2147:
        # 476. This snapshot must precede purges, misses and invalidations.
        c._盖亚出招 = True
        if not v.up:
            u.give('盖亚先制', 1, 2, later=True, removable=False)
        amount = u.value('盖亚记录') // 2
        if amount:
            b.damage(u, v, amount, '百分比')
    elif c.move.attack and u.soul == 2128:
        amount = u.charges.pop('意念附伤', 0)
        if amount:
            b.damage(u, v, amount, '固定')


def opponent_use(b, u, v, c):
    if not _current_use(b, c, v, u):
        return
    if u.soul == 2144:
        _tortoise_first(b, u, v, c)
    elif u.soul == 2147 and c.move.attack:
        _victory_guard(b, u, v, c)
    elif u.soul == 2172 and c.move.attack:
        _oracle(b, u, v, c)
    elif u.soul == 753:
        # The opposing user may depart before another packet arrives. Keep
        # proof that the originally selected opponent actually used a skill.
        snapshot = u.temp.get('轮回快照')
        if snapshot and snapshot[:3] == (u.entries, v.slot, v.entries):
            u.temp['轮回对手出招'] = u.entries


def prepare(b, c):
    u, v = c.user, c.target
    if not c.move.attack or c.invalid or c.missed:
        return
    if u.soul == 2128:
        steps = _faith_steps(b, u, lost=True)
        if steps:
            factor = 1 + 15 * steps / 100  # 325, independent factor
            if c.multiplier == 1 and not u.value('最低伤害') and '沸涌' not in v.status:
                c._faith_factor = factor
            c.multiplier *= factor
            _record(b, u, '信仰对象损血增伤', steps=steps)
    elif u.soul == 2141 and u.value('冰呪'):
        c.crit = True
        c.ignore_reduction = max(c.ignore_reduction, .2)  # 567
    elif u.soul == 2147:
        u.give('无视强化', 1, removable=False)
        # Only an older dispatcher without the use phase needs this fallback.
        if not getattr(c, '_盖亚出招', False) and not v.up:
            u.give('盖亚先制', 1, 2, later=True, removable=False)


def after_attack(b, c):
    # The base formula already returns an integer. With a sole factor > 1,
    # floor(base * factor) has at most one integer preimage. Only bank the
    # difference after an exact forward check. No audit data or new RNG draw.
    u, v = c.user, c.target
    factor = getattr(c, '_faith_factor', 0)
    if (u.soul != 2128 or not factor or c.multiplier != factor or c.hits != 1
            or c.floor or c.damage != c.raw or c.damage <= 0 or c.limited
            or not b._current_attack(c, u, v)):
        return
    lower = int(c.raw / factor)
    for base in (lower, lower + 1):
        if int(base * factor) == c.raw:
            _bank_faith(u, c.raw - base)
            c._faith_factor = 0
            break


def _used(b, u, c):
    if u.soul == 2147 and c.move.attack:
        # 598. A failed attack still counts as an attack with zero damage.
        # c.damage already aggregates all direct hits, excluding attached damage.
        if u.temp['盖亚记录出场'] != u.entries:
            u.temp['盖亚攻击合计'] = 0
            u.temp['盖亚记录出场'] = u.entries
        u.temp['盖亚攻击合计'] += c.damage
    elif u.soul == 2144 and not c.first and c.target.temp['使用技能']:
        v = b.enemy(u)
        if v.hp and b.immune(v, '百分比'):
            applied = b.inflict(u, v, '石化', later=True)
            _tortoise_guard(u)
            _record(b, u, '对手免百分比·八方真武帝', petrified=applied)


def used(b, c):
    u, v = c.user, c.target
    if (u.hp and b.front(u.side) is u and u.entries == c.user_entry
            and b.enemy(u) is v and v.entries == c.target_entry):
        _used(b, u, c)


def opponent_used(b, u, c):
    if (u.hp and c.target is u and u.entries == c.target_entry
            and c.user is b.enemy(u) and c.user.entries == c.user_entry):
        if u.soul == 2172 and c.__dict__.pop('_洞天机', False):
            u.spend('洞天机')
        _used(b, u, c)


def on_attack(b, u, v, c):
    # 753. The source and its formatting disagree about blocking the entire
    # skill. Grant only direct damage immunity and keep on-hit clauses intact.
    if (u.soul == 753 and u.hp and c.damage > 0 and b._current_attack(c, v, u)
            and b.grant_attack_immunity(u, 1)):
        _record(b, u, '虚无·免疫下次攻击伤害')


def selected(b, u, v, choice, enemy_choice):
    # Snapshot before payment, and only if the opponent selected a skill.
    # This alone does not establish that they will actually get to use it.
    if (u.soul == 753 and u.hp and not u.memory['轮回已用'] and type(enemy_choice) is int
            and '轮回快照' not in u.temp):
        u.temp['轮回快照'] = (u.entries, v.slot, v.entries, u.hp, u.pp.copy(), u.stages.copy())


def before_hp_loss(b, u, v, kind, amount, c, *, declared=False):
    # 363/366. This must run on post-shield damage, never on a projected raw
    # attack. A second lethal packet in the same turn retains the same floor.
    if (u.soul != 753 or not u.hp or (not declared and amount < u.hp)
            or kind not in ('攻击', '固定', '百分比', '属性', '真实')
            or u is not b.front(u.side) or v is not b.enemy(u)
            or (c is not None and not b._current_attack(c, v, u))):
        return
    snapshot = u.temp.get('轮回快照')
    if not snapshot or snapshot[0] != u.entries:
        return
    if not u.temp['轮回保留']:
        if b.rules_version >= 15 and not b.in_action_window(v):
            return
        used = (u.temp.get('轮回对手出招') == u.entries
                or (snapshot[1:3] == (v.slot, v.entries) and (v.temp['使用技能'] or c is not None)))
        if u.memory['轮回已用'] or not used:
            return
        u.memory['轮回已用'] = u.temp['轮回保留'] = 1
        _record(b, u, '轮回·当回合保留 1 点体力')
    return u.hp - 1


def after_turn(b, u, v):
    if u.soul != 753 or not u.hp:
        return
    snapshot = u.temp.pop('轮回快照', None)
    if not snapshot or snapshot[0] != u.entries or not u.temp.pop('轮回保留', 0):
        return
    _, _, _, hp, pp, stages = snapshot
    # Restoration is a state assignment. No healing modifiers, stage bonuses,
    # PP-clear triggers or other field state are part of this snapshot.
    b.set_hp(u, hp, '轮回', src=u, reason='回溯至选招后体力')
    if b.ledger is not None:
        for mid, value in pp.items():
            b.ledger.pp(b, u, mid, u.pp[mid], value, '轮回')
    u.pp.update(pp)
    u.stages.update(stages)
    _record(b, u, '轮回·回溯体力、PP 和能力等级')


def _life(b, u, v):
    # 753 EID 1038. Only the divisor is unique. The two 50s and the 1s
    # do not define an unambiguous schema. Use the explicit text instead.
    amount = (u.maxhp - u.hp) // 2
    if amount and v.hp:
        b.damage(u, v, amount, '百分比')
    if not u.hp:  # Reflected percentage damage can end the effect here.
        return
    b.heal(u, u.maxhp // MARKS[753][2][2], skill=False)
    options = [mid for mid in u.pp if u.pp[mid] < u.skills[mid].pp]
    if options:
        b.pp(u, 1, b.rng.sample(options, 2) if len(options) > 2 else options)
    _record(b, u, '能量与生命')


def finish(b, u, v):
    if not u.hp:
        return
    if u.soul == 2117:
        _dragon_heal(b, u, v)
    elif u.soul == 2147:
        if u.value('盖亚恢复'):
            b.heal(u, u.maxhp * 3 // 10, skill=False)
        if u.temp.get('盖亚记录出场') == u.entries:
            total = u.temp['盖亚攻击合计']
            u.give('盖亚记录', 1, total, later=True, removable=False)
            if total < 200:
                u.give('增伤', 1, later=True, removable=False)
            _record(b, u, '双方攻击伤害合计', damage=total)
    elif u.soul == 2172 and v.hp and (v.temp['精灵先制'] > 0 or v.up):
        b.heal(u, u.maxhp // 3, skill=False)
    elif u.soul == 753:
        _life(b, u, v)
