"""Rule-five trial callbacks for 3507, 3516, 3541 and 3550."""
from .soul_group_a_roster import members
from .terms import references, skill_args, trigger_tag

_ICE = '回合初对手未冰封则全技能先制 +1，命中后 50% 冰封，未触发则消回合，攻击时对手冰封则附加其最大体力 1/3'
_DRAIN = '，否则战斗阶段结束时吸取对手最大体力 1/3，按实扣补盾至多到 400'
MARKS = {
    817: (3507, 1104, (50, 3, 1, 1), _ICE,
          '冰封时长、命中抑制与随招顺序的特殊处理'),
    1718: (3507, 2109, (1, 50, 3, 3, 1),
           '回合初对手未冰封则全技能先制 +1，造成伤害前 50% 冰封，失败消回合。攻击时按是否冰封附伤或吸取对手最大体力 1/3',
           '属性技的判定时点、提前击倒、命中抑制和冰封时长待核'),
    828: (3516, 1113, (300, 3, 3, 1, 50, 1), '回合初有强化加 300 盾' + _DRAIN +
          '，对手出手击破全部有效护盾后附伤 1/3，对手下次使用攻击技能的回合攻击减伤 50%。三泪失效期间不触发',
          '原文击破与排版消失有差异，盾来源区分、叠加与同招补盾口径待核'),
    1985: (3516, 2411, (1, 0), '回合初有强化加 400 盾' + _DRAIN +
           '，有效护盾击破时附伤 1/3、下次受攻击额外减伤 50%，含明示击破的消耗。普通消耗、消除和三泪失效期间不触发。消强或被吸强加 400 盾与封邪之嶂，受击后清更高敌盾。'
           '单次实扣固伤或百分比高于自身上限 1/3 时按盾回血，盾为 400 正整数倍时种蛊，回复后按蛊数汲取、在场返还，阵亡减蛊',
           '场下双体致死汲取、封邪之嶂队友护盾增益与穿盾回复、盾叠加及额外减伤顺序待核'),
    847: (3541, 1133, (1, 100, 2, 2, 1, 3, 1),
          '首登封对手下次攻击、消回合，消除成功则同回合初害怕。回合初过半锁回合，低于一半全技能先制 +1、战斗阶段末回 1/3',
          '切换登场错过回合初的害怕、封攻归属和穿免攻交互'),
    849: (3550, 1128, (3, 3, 1, 10, 10, 10, 30, 1),
          '首登对场下敌方真伤、己方回血各 1/3，再登 1/9，第五击败后下次登场不削弱。己方满血登场先制 +1，'
          '开局和己方登场时为自身恢复固伤、百分比及异常免疫。己方每阵亡一只攻击增减伤 10%，末位锁回合，随招按敌方存活后备数回血并按实回附伤。'
          '对手末位时行动期间禁疗，被击败后 30% 随机令一只敌方普通后备归零',
          '离场至队友登场前的免疫空窗、抗性视为 100%、场下双体归零及后续死亡响应待核'),
}

_NEXT = '莱茵破盾减伤'
_ARMED = '莱茵本招减伤'
_REFRESH = '莱茵本招再破盾'
_NO_BREAK = '莱茵本招非击破'
_FULL_ENTRY = '帝君下次登场不削弱'


def _record(b, u, name, triggered=True, **details):
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + name, bool(triggered),
                      soul=u.soul, eid=eid, args=list(args), **details)


def _bench(b, side):
    return (p for p in members(b, side) if p is not b.front(side) and p.hp and not p.out)


def _fallen(b, u):
    return b.fallen(u.side)


def _formation(b, u):
    # The formatted 849 text specifies ordinary attack damage in both directions.
    # This is the ordinary additive slot consumed by passives.attack_reductions.
    u.temp['魔君减伤'] = _fallen(b, u) * MARKS[849][2][3] / 100
    lock = u.effects.get('锁回合')
    if any(_bench(b, u.side)):
        # A revived ally can end the condition during a turn. Preserve a
        # removable lock supplied by a skill in the meantime.
        if u.effects.pop('帝君之威', None) and lock and not lock.removable:
            del u.effects['锁回合']
    elif not lock:
        u.give('锁回合', 1, removable=False)
        u.give('帝君之威', 1, removable=False)


def _ward(b, u):
    # The immunity is innate. Do not mutate the user's panel or resistances.
    for key in ('免固定', '免百分比', '固有免控'):
        u.give(key, b.limit, removable=False)


def initialize(b, u, v):
    if u.soul == 849 and not u.entries and u.hp:
        _ward(b, u)
        _record(b, u, '帝君之御')


def team_entry(b, u, v, entrant):
    # 849 depends on roster membership, even after ordinary defeat (239).
    # Use the entrant's clock. Replacement can precede the next turn's reset.
    if (u.soul != 849 or u.memory['消逝'] or entrant is u or entrant is not b.front(u.side)
            or entrant.memory['消逝'] or not entrant.entries):
        return
    # reset_field cleared the departing owner's innate markers. Its own ward
    # does not depend on the entrant's HP, unlike the priority grant.
    if u.hp and not u.out:
        _ward(b, u)
    if not entrant.hp or entrant.hp != entrant.maxhp or entrant.value('帝君队友先制'):
        return
    entrant.give('帝君队友先制', 1, MARKS[849][2][2], removable=False)
    _record(b, u, '帝君之援·队友', target_slot=entrant.slot, entry=entrant.entries)


def enter(b, u, v):
    if u.soul == 828:
        u.temp.pop('魔君减伤', None)
    elif u.soul == 1985:
        # reset_field drops charges but not turn-local data on a forced return.
        u.temp.pop(_ARMED, None)
        u.temp.pop(_REFRESH, None)
    elif u.soul == 847 and u.entries == 1 and v.hp:
        # As with 1217, model a lock on the current opponent's attack.
        v.charges['封攻'] = max(v.charges['封攻'], MARKS[847][2][0])
        purged = b.purge(v)
        if purged:
            # Entry can precede reset_turn. A mid-turn switch must not delay
            # "当回合开始时" into the following turn or affect a new target.
            u.give('魔灵消回合', 1, v.slot + 1, removable=False)
        _record(b, u, '魔灵首登封攻', purged=purged)
    elif u.soul == 849:
        harm, recovery, priority = MARKS[849][2][:3]
        _formation(b, u)
        _ward(b, u)
        if u.hp == u.maxhp:
            u.give('帝君之援', 1, priority, removable=False)
        # 31582/1308 restores both divisors for exactly one entry.
        boosted = u.memory.pop(_FULL_ENTRY, 0)
        if u.entries != 1 and not boosted:
            harm = recovery = 9
        for p in _bench(b, v.side):
            b.damage(u, p, p.maxhp // harm, '真实')
        for p in _bench(b, u.side):
            b.heal(p, p.maxhp // recovery, skill=False)
        _record(b, u, '帝君登场', entry=u.entries, boosted=bool(boosted))


def start(b, u, v):
    if u.soul in (817, 1718):
        if v.hp and '冰封' not in v.status:
            u.give('苍月先制', 1, removable=False)
            _record(b, u, '苍月先制')
    elif u.soul in (828, 1985):
        if u.up:
            # 1985 has opaque [1, 0]. Its shield and drain values are textual.
            points = MARKS[828][2][0] if u.soul == 828 else 400
            u.shield += points
            b.note(u, f'试验 · 魂印 {u.soul} 护盾 +{points}')
            _record(b, u, '莱茵护盾', gained=points)
        else:
            u.give('莱茵吸取', 1, removable=False)
    elif u.soul == 847:
        _, chance, high, low, priority, _, _ = MARKS[847][2]
        if v.hp and u.value('魔灵消回合') == v.slot + 1:
            applied = b.inflict(u, v, '害怕', chance=chance / 100)
            _record(b, u, '魔灵消回合后害怕', applied and '害怕' in v.status)
        if u.hp * high > u.maxhp:
            u.give('锁回合', 1)
            _record(b, u, '魔灵锁回合')
        elif u.hp * low < u.maxhp:
            u.give('魔灵低血', 1, priority, removable=False)
            _record(b, u, '魔灵低血先制')
    elif u.soul == 849:
        _formation(b, u)


def priority_bonus(b, u, mid):
    if mid not in u.skills:
        return 0
    if u.soul in (817, 1718):
        return u.value('苍月先制')
    if u.soul == 847:
        return u.value('魔灵低血')
    if u.soul == 849:
        return u.value('帝君之援')
    return 0


def _attack_key(c):
    # The engine constructs a new Cast for each additional segment. These
    # values stay equal within one attack, unlike the Cast's identity.
    return c.user.slot, c.user_entry, c.target_entry, c.id, c.user.uses[c.id]


def _disabled(b, u):
    check = getattr(b, 'shield_disabled', None)
    return bool(check and check(u))


def _effective_shield(b, u):
    read = getattr(b, 'effective_shield', None)
    if read:
        return read(u)
    return 0 if _disabled(b, u) else u.shield


def opponent_use(b, u, v, c):
    # 476: a use precedes invalidation and accuracy. 828 consumes on use,
    # whereas 1985 needs a landed attack (466), once for all its segments.
    if u.soul == 828:
        c._reinhardt_shield = _effective_shield(b, u)
        u.temp.pop(_NO_BREAK, None)
        if c.move.attack and u.spend(_NEXT):
            u.temp['魔君减伤'] = MARKS[828][2][4] / 100
            _record(b, u, '莱茵当回合减伤')
    elif u.soul == 1985:
        u.temp[_ARMED] = _attack_key(c) if c.move.attack and u.charges[_NEXT] else 0
        u.temp.pop(_REFRESH, None)
    elif u.soul == 849:
        _formation(b, u)


def opponent_used(b, u, c):
    if u.soul == 1985:
        # Missed and invalid moves get no on_attack. Drop just the snapshot.
        u.temp.pop(_ARMED, None)
        u.temp.pop(_REFRESH, None)
        return
    # The original and analyzed text say 击破. The formatted description
    # supplies the later check, so a replenished shield cannot retaliate.
    if (u.soul != 828 or not c.__dict__.pop('_reinhardt_shield', 0)
            or u.temp.pop(_NO_BREAK, 0) or u.shield or _disabled(b, u)):
        return
    v = c.user
    divisor, uses = MARKS[828][2][2:4]
    u.charges[_NEXT] = uses
    if v.hp:
        b.damage(u, v, v.maxhp // divisor, '百分比')
    _record(b, u, '莱茵出手后破盾')


def shield_broken(b, u, v, kind):
    if u.soul not in (828, 1985) or kind != '盾' or u.shield:
        return
    # The cause is scoped to this notification. Empty means a legacy or
    # direct event. Explicit consumption and removal are not breakage.
    cause = b.shield_cause(u) if hasattr(b, 'shield_cause') else ''
    broken = cause in ('', '击破') and not _disabled(b, u)
    if u.soul == 828:
        u.temp[_NO_BREAK] = int(not broken)
        return
    if not broken:
        return
    # The new charge is valid only from the next attack. A second break
    # during a protected attack must survive consumption of the old charge.
    u.charges[_NEXT] = 1
    u.temp[_REFRESH] = 1
    if v.hp:
        b.damage(u, v, v.maxhp // 3, '百分比')
    _record(b, u, '莱茵破盾附伤')


def incoming_damage(b, u, v, kind, amount, c):
    if (u.soul == 1985 and kind == '攻击' and u.temp[_ARMED]
            and b._current_attack(c, v, u) and u.temp[_ARMED] == _attack_key(c)):
        # Extra reduction is multiplicative. Follow the engine's ordinary
        # handling of a reduction ceiling and the attacker's ignore fraction.
        rate = .3 if v.temp['减伤上限'] else .5
        return int(amount * (1 - rate * (1 - c.ignore_reduction)))


def on_attack(b, u, v, c):
    if u.soul != 1985 or not b._current_attack(c, v, u):
        return
    if u.temp[_ARMED] == _attack_key(c):
        del u.temp[_ARMED]
        if not u.temp.pop(_REFRESH, 0):
            u.spend(_NEXT)
        _record(b, u, '莱茵下次受攻击减伤')
    if u.memory['封邪之嶂'] and v.hp and _effective_shield(b, v) > _effective_shield(b, u):
        removed = b.clear_shield(v)
        _record(b, u, '封邪之嶂消盾', removed, removed=removed)


def boosts_cleared(b, u, v, removed):
    # Both a purge of positive stages and a steal pass through clear_stages.
    if u.soul == 1985 and any(n > 0 for n in removed.values()):
        u.memory['封邪之嶂'] = min(4, u.memory['封邪之嶂'] + 1)
        u.shield += 400
        _record(b, u, '封邪之嶂加盾', layers=u.memory['封邪之嶂'], gained=400)


def after_extra_damage(b, u, v, kind, loss):
    if (u.soul == 1985 and kind in ('固定', '百分比') and loss * 3 > u.maxhp
            and (shield := _effective_shield(b, u))):
        recovered = b.heal(u, shield, skill=False)
        _record(b, u, '莱茵按盾回血', recovered, recovered=recovered)


def after_heal(b, u, v, target, gain):
    """470. Once per parasite per turn, even across a leave and reentry."""
    if u.soul != 1985 or gain <= 0 or not target.hp or target.out:
        return
    memory = target.memory
    count = min(4, memory['留魂之蛊'])
    # 470. Each successful recovery spends one trigger. Recoveries after
    # the turn debit already count towards the following turn's allowance.
    window = target.turn + int(b.rules_version >= 15 and target.turn_closed)
    spent = memory['蛊已汲取'] if memory['蛊汲取回合'] == window else 0
    if count <= spent:
        return
    uses = 1 if b.rules_version >= 15 else count - spent
    amount = 40 * uses
    if b.rules_version < 15 and target is not v and target.reserve and amount >= target.hp:
        # The engine only transfers a reserve body at front-slot KO. Do not
        # strand a living second body in an unselectable bench slot.
        _record(b, u, '跳过场下双体致死汲取', False, target_slot=target.slot)
        return
    # Commit the count before any nested recovery. If both parties carry
    # parasites, a returned heal can itself be siphoned only once.
    memory['蛊汲取回合'], memory['蛊已汲取'] = window, spent + uses
    loss = b.siphon_hp(u, target, amount, reason='留魂之蛊')
    if b.rules_version < 15 and not target.hp:
        b.blessing(target)
        if not target.hp and target is not v and not target.reserve:
            target.out = True
    recovered = 0
    if loss and u is b.front(u.side) and u.hp and not u.out:
        recovered = b.heal(u, loss, skill=False)
    _record(b, u, '留魂之蛊汲取', loss, target_slot=target.slot, count=uses,
            loss=loss, recovered=recovered)


def blocks_opponent_heal(b, u, v):
    # 405 covers all healing from action start through the end callbacks.
    return (u.soul == 849 and v.hp > 0 and v.temp['行动开始'] and not v.temp['行动结束']
            and not any(_bench(b, v.side)))


def defeated(b, u, v):
    if u.soul == 1985:
        # Glossary 470: the count survives switching, so include the bench.
        for p in members(b, v.side):
            if p.memory['留魂之蛊'] > 0:
                p.memory['留魂之蛊'] -= 1
                _record(b, u, '莱茵阵亡减蛊', target_slot=p.slot, count=p.memory['留魂之蛊'])
    elif u.soul == 849 and not u.temp['主动退场']:
        targets = list(_bench(b, v.side))
        if not targets or not b.chance(MARKS[849][2][6] / 100):
            _record(b, u, '帝君之殒', False)
            return
        p = b.rng.choice(targets)
        # Don't reroll or remove a paired slot without a bench-body transition.
        if not p.reserve:
            b.ko(u, p)
            if not p.hp:
                p.out = True
        _record(b, u, '帝君之殒', p.out, target_slot=p.slot, paired=bool(p.reserve))


def verdict(b, c, ko):
    u, v = c.user, c.target
    if (u.soul != 849 or c.id != 31582 or c.id not in u.skills or not ko or v.hp
            or v.reserve or v.temp['主动退场'] or not b._current_attack(c, u, v)
            or not c.allows(1308) or trigger_tag(1308) != 'iconHit' or skill_args(c.id, 1308, 0) != ()):
        return
    # Bind just the soul interaction. Yield to a dedicated skill handler.
    from .trial_effects import covered
    rows = references()['skills'][str(c.id)]
    flags = covered(c.id, rules_version=b.rules_version)
    if any(code == 1308 and not done for (code, _), done in zip(rows, flags, strict=True)):
        u.memory[_FULL_ENTRY] = 1
        _record(b, u, '纵横三千界击败后下次登场不削弱', move=c.id, skill_eid=1308)


def finish(b, u, v):
    if u.soul in (828, 1985) and v.hp:
        if u.value('莱茵吸取'):
            divisor = MARKS[828][2][1] if u.soul == 828 else 3
            loss = b.drain(u, v, v.maxhp // divisor, skill=False)
            if not u.hp:
                return
            # Only the drain's grant is capped. Never shrink an existing shield.
            gained = min(loss, max(0, 400 - u.shield))
            u.shield += gained
            _record(b, u, '莱茵吸取补盾', loss, gained=gained)
        if u.soul == 1985 and v.hp and (shield := _effective_shield(b, u)) and shield % 400 == 0:
            # 470. A new parasite remains eligible even after an earlier heal.
            if v.memory['留魂之蛊'] < 4:
                v.memory['留魂之蛊'] += 1
                _record(b, u, '留魂之蛊计数', count=v.memory['留魂之蛊'])
    elif u.soul == 847 and u.value('魔灵低血'):
        recovered = b.heal(u, u.maxhp // MARKS[847][2][5], skill=False)
        _record(b, u, '魔灵低血回复', recovered, recovered=recovered)


def prepare(b, c):
    u = c.user
    if u.soul != 849 or c.bonus or not c.move.attack or c.invalid or c.missed:
        return
    # As in trial 1305, use defeated roster slots, excluding vanished units.
    fallen = _fallen(b, u)
    _record(b, u, '帝君之阵增伤', fallen, fallen=fallen)


def damage_bonus(b, u, v, c):
    if u.soul == 849:
        return _fallen(b, u) * MARKS[849][2][4] / 100


def used(b, c):
    u, v = c.user, c.target
    if (c.bonus or not u.hp or u is not b.front(u.side) or u.entries != c.user_entry
            or v is not b.enemy(u) or v.entries != c.target_entry):
        return
    if u.soul == 849:
        count = sum(1 for _ in _bench(b, v.side))
        if count:
            recovered = b.heal(u, u.maxhp * count // MARKS[849][2][5], skill=False)
            if v.hp and recovered:
                b.damage(u, v, recovered, '百分比')
            _record(b, u, '帝君之阵回复与附伤', recovered, recovered=recovered)
        return
    if u.soul in (817, 1718) and not getattr(c, '_moon_checked', False):
        # 817 after the hit. For 1718 this also supports engines that have
        # no pre-impact event yet, without replaying an earlier decision.
        _moon(b, u, v, c)


def before_impact(b, u, v, c):
    if u.soul == 1718 and not getattr(c, '_moon_checked', False):
        _moon(b, u, v, c)


def _moon(b, u, v, c):
    if not v.hp or c.invalid or c.missed or (c.hit_muted and not c.bypass):
        return
    c._moon_checked = True
    args = MARKS[u.soul][2]
    chance, divisor = args[:2] if u.soul == 817 else args[1:3]
    # Glossary 319 includes conversion to 星赐. As in trial_effects._applied,
    # a successful status call alone cannot prove the requested status landed.
    before = v.status.get('星赐')
    applied = b.inflict(u, v, '冰封', chance=chance / 100) and v.status.get('星赐') == before
    _record(b, u, '苍月冰封', applied)
    if not _still_here(b, u, v, c):
        return
    if not applied:
        b.purge(v)
    # Glossary 367: "然后" checks the resulting status even on a failed roll.
    if c.move.attack and _still_here(b, u, v, c):
        if '冰封' in v.status:
            b.damage(u, v, v.maxhp // divisor, '百分比')
        elif u.soul == 1718:
            b.drain(u, v, v.maxhp // args[3], skill=False)


def _still_here(b, u, v, c):
    return (u.hp and v.hp and u is b.front(u.side) and v is b.enemy(u)
            and u.entries == c.user_entry and v.entries == c.target_entry)
