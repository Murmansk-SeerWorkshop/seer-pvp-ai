"""Trial forms and per-cast checks. The EID flags are not numeric effect sizes."""
from dataclasses import replace

from .soul_group_d_team import party_members
from .state import WEAK
from .terms import references


_PP_ACTIVE = '命中按该招损失 PP 扣对手所选技能 PP 或附加神游，回合结束后逐招随机重置 PP，达加罩阈值预约下回合附伤增幅'
_PP_MISSING = '固定和百分比增伤 25% 需来源侧接口、命中与同招改 PP 的先后及特殊面板空区间'
MARKS = {
    2059: (4872, 2478, (1, 0),
           '百天浮世络弹控免弱、借瞬杀，一莲托生延长与改态，按累计实扣 54% 分双态，光系随机弱化或回后排，混沌系先制、必暴、增伤',
           '借顽强与回神需保命接口，其他通用特性、技能重开浮世络、双莲叠加及随机池实战核对'),
    2089: (4902, 2510, (1, 0), _PP_ACTIVE + '，总和 ≥25 加罩，≤25 加盾免异常', _PP_MISSING),
    2105: (4902, 2510, (1, 1), _PP_ACTIVE + '，总和 ≥20 加罩，≤30 加盾免异常', _PP_MISSING),
    2162: (13311, 2567, (1, 0), '神魂之器按记录预约前几格免 PP 限制，单段致死攻击后免疫下次攻击',
           '转系、记录免疫、免疫代价、逐段致死及零 PP 选择需对应接口，视作致死、场下支援与第五技能联动待核'),
}


def _record(b, u, label, **details):
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + label, True, soul=u.soul, eid=eid,
                      args=list(args), **details)


def _lotuses(u):
    # Only verified inherent slots 2415/2416 can modify the soul's own timer.
    return tuple(mid in u.skills and references()['skills'].get(str(mid)) == [[eid, []]]
                 for mid, eid in ((29267, 2415), (29268, 2416)))


def initialize(b, u, v):
    # Sign 226 and glossary 596 encode the four prefixes as 1, 3, 7 and 15.
    if u.soul == 2162 and '神魂之器' not in b.party[u.side]:
        b.party[u.side]['神魂之器'] = 15
        _record(b, u, '神魂之器', records=15)


def immune(b, u, v, kind):
    # Query the *current* element. A subsequent change of element also stops
    # the immunities. Never overwrite a skill's independent immunity timer.
    if u.soul == 2162 and u.element == '神灵':
        bit = {'异常': 1, '弱化': 2, '百分比': 4, '固定': 8}.get(kind, 0)
        return bool(b.party[u.side].get('神魂之器', 0) & bit)


def enter(b, u, v):
    if u.soul == 2059:
        # 477. Charges and timers reset on departure, temp survives a same-turn return.
        turns = 3 + sum(_lotuses(u))
        u.charges['百天浮世络'] = turns
        u.temp['浮世络入场前承伤'] = u.temp['受到伤害']
        u.give('弹控', turns, removable=False)
        u.give('免弱化', turns, removable=False)
        _record(b, u, '百天浮世络', turns=turns)
    elif u.soul == 2162:
        # Older trial dispatchers have no bench initialization.
        initialize(b, u, v)


def _form(b, u):
    # Effects._damage credits loss before survival effects. Healing, HP costs
    # and amounts absorbed by shields or cover do not count as damage here.
    u.charges['浮世络承伤'] += u.temp['受到伤害'] - u.temp['浮世络入场前承伤']
    u.spend('百天浮世络')
    if not u.charges['百天浮世络']:
        loss = u.charges.pop('浮世络承伤')
        anger, mercy = _lotuses(u)
        gentle = mercy if anger != mercy else 100*loss < 54*u.maxhp
        form = '怀生菩怜态' if gentle else '拒赦怒威态'
        u.charges[form] = 1
        _record(b, u, form, total_loss=loss, max_hp=u.maxhp)


def start(b, u, v):
    if u.soul == 2059 and u.charges['拒赦怒威态']:
        # Ordinary bonus (479), summed with ordinary increases by Battle.strike.
        u.give('增伤', 1, 1, removable=False)
    elif u.soul == 2162:
        # One timer per named slot. Refreshing tomorrow cannot erase today's
        # fourth free slot when a record disappeared during the previous turn.
        records = b.party[u.side].get('神魂之器', 0).bit_count()
        for mid in list(u.skills)[:records]:
            u.give(f'神魂免限{mid}', 1, later=True, removable=False)


def free_pp(b, u, v, mid):
    if u.soul == 2162 and mid in u.skills:
        return bool(u.value(f'神魂免限{mid}'))


def _immunity_cost(b, u, v, amount, records):
    removed = 4 - records.bit_count()
    cost = min(amount * removed, u.maxhp) // 4
    if cost:
        b.damage(v, u, cost, '真实', reason='神魂之器免疫代价')


def damage_immunity(b, u, v, kind, amount):
    """Only an explicit immunity, never a cover, resistance or empty hit."""
    if u.soul == 2162:
        _immunity_cost(b, u, v, amount, b.party[u.side].get('神魂之器', 15))


def before_hp_loss(b, u, v, kind, amount, c):
    if (u.soul != 2162 or kind == '真实' or u.element == '神灵' or amount < u.hp
            or '神魂之器' not in b.party[u.side]):
        return
    # A first removal cannot charge itself. On subsequent entries the existing
    # cost applies to the new immunity, with a separate true-damage ledger row.
    old = b.party[u.side]['神魂之器']
    if not b.override_element(u, '神灵'):
        return
    records = b.party[u.side]['神魂之器'] = old >> 1
    _record(b, u, '神魂之器免疫致死伤害', records=records, prevented=amount)
    _immunity_cost(b, u, v, amount, old)
    return 0


def _borrowed(u, v, trait):
    return (u.charges['百天浮世络'] and v.hp and not v.memory['消逝']
            and trait in v.traits and not u.charges['算力限制'])


def survive_damage(b, u, v, kind, loss):
    # Glossary 477 overrides the usual trait probability. Pet effects 2120 and
    # 2124 retain 2 HP and use a one-eighth threshold at maximum star level.
    if u.soul != 2059:
        return
    if not u.hp and _borrowed(u, v, '顽强') and b.chance(.99):
        b.set_hp(u, 2, '保命', reason='百天浮世络·顽强')
        _record(b, u, '百天浮世络·顽强')
    if u.hp*8 <= u.maxhp and _borrowed(u, v, '回神') and b.chance(.99):
        b.set_hp(u, u.maxhp, '保命', reason='百天浮世络·回神')
        _record(b, u, '百天浮世络·回神')


def priority_bonus(b, u, mid):
    return int(u.soul == 2059 and mid in u.skills and bool(u.charges['拒赦怒威态']))


def prepare(b, c):
    u = c.user
    if not c.move.attack or c.invalid or c.missed:
        return
    if u.soul == 2059:
        # Cast-local copy. Catalog skills are frozen and shared across battles.
        if u.charges['怀生菩怜态']:
            c.move = replace(c.move, element='光')
        elif u.charges['拒赦怒威态']:
            c.move = replace(c.move, element='混沌')
            c.crit = True
    elif u.soul == 2162:
        # Glossaries 363/435. The target may have healed, revived or taken
        # different damage before after_attack. Never infer lethality from KO.
        c._sp_target_hp = c.target.hp


def after_attack(b, c):
    u = c.user
    if (u.soul == 2162 and c.move.attack and c.hits == 1 and c.damage > 0
            and not getattr(c, '_sp_credited', False)
            and not c.invalid and not c.missed and c.target.entries == c.target_entry
            and c.damage == getattr(c, '_sp_target_hp', None)):
        u.charges['免攻'] = max(1, u.charges['免攻'])  # 318, 560
        _record(b, u, '致死攻击后免疫下次攻击', attack_damage=c.damage)


def dealt_damage(b, u, v, kind, loss, c):
    # At the actual debit, before revival. A multi-hit total cannot identify
    # the lethal segment or distinguish it from a subsequent attached hit.
    if u.soul != 2162:
        return
    if c is not None and kind == '攻击':
        c._sp_credited = True
    if not v.hp:
        u.charges['免攻'] = max(1, u.charges['免攻'])
        _record(b, u, '致死伤害后免疫下次攻击', kind=kind, loss=loss)
    elif b.rules_version >= 15 and not v.memory['消逝']:
        from .trial_souls import get_hook
        if hook := get_hook(b, v, 'declared_lethal'):
            hook(b, v, u, kind, loss, c, declared=True)


def _reroll(b, u):
    low, high = sorted((u.hp//100, (u.maxhp-u.hp)//100))
    high = min(10, high)
    if low > high:
        b.note(u, f'试验 · 魂印 {u.soul} 的随机 PP 区间为空，跳过')
        return
    for mid in u.pp:
        b.pp(u, b.rng.randint(low, high) - u.pp[mid], [mid])
    total = sum(u.pp.values())
    cover_at, shield_at = (25, 25) if u.soul == 2089 else (20, 30)
    # Inclusive, overlapping conditions in both variants of EID 2510.
    if total >= cover_at:
        u.cover += 10*total
        u.give('莱布缇附伤', 1, .25, later=True, removable=False)
    if total <= shield_at:
        u.shield += 10*(sum(m.pp for m in u.skills.values()) - total)
        u.give('固有免控', 1, later=True, removable=False)
    _record(b, u, '随机调整 PP 与盾罩', low=low, high=high, pp_total=total)


def extra_damage_bonus(b, u, v, kind):
    if u.soul in (2089, 2105) and u.value('莱布缇附伤'):
        return u.value('莱布缇附伤')


def after_turn(b, u, v):
    if u.soul == 2059 and u.charges['百天浮世络']:
        _form(b, u)
    elif u.soul in (2089, 2105):
        _reroll(b, u)


def used(b, c):
    u, v = c.user, c.target
    if not v.hp or v is not b.enemy(u) or v.entries != c.target_entry:
        return
    if u.soul == 2059 and _borrowed(u, v, '瞬杀'):
        # 477 removes the attack-skill requirement of 2122. One extra roll per
        # landed use, independent of innate traits and the number of segments.
        if not (c.invalid or c.missed or c.bonus) and b.chance(.99):
            # Glossary 354. This specific KO is a 秒杀. The common KO helper
            # also serves unrelated HP assignments that need no such check.
            if b.immune(v, '秒杀'):
                _record(b, u, '百天浮世络·对手免疫瞬杀')
                return
            b.ko(u, v, instant=True)
            _record(b, u, '百天浮世络·瞬杀')
    elif u.soul == 2059 and u.charges['怀生菩怜态']:
        # 478 is a use effect, independent of the move's hit. Sort the
        # 16 glossary weaknesses before drawing to avoid hash-seed drift.
        status = b.rng.choice(sorted(WEAK))
        applied = b.inflict(u, v, status)
        if not applied:
            for ally in party_members(b, u.side):
                if ally is not u and ally.hp:
                    b.heal(ally, 99, skill=False)
        _record(b, u, '怀生菩怜态', status=status, applied=applied)
    elif u.soul in (2089, 2105) and not (c.invalid or c.missed or c.bonus):
        # 433. Suppressing the move's hit clauses does not undo its hit or
        # suppress the soul's own reaction. A wholly invalid move never hit.
        if c.pp_slot not in u.skills:
            return
        lost = u.skills[c.pp_slot].pp - u.pp[c.pp_slot]
        if lost >= 5:
            applied = b.inflict(u, v, '神游')  # 305, expiry handled by conditions
            _record(b, u, '尝试附加神游', lost_pp=lost, applied=applied)
        elif lost > 0 and v.temp['选择技能'] and v.temp['选择编号'] in v.pp:
            b.pp(v, -lost, [v.temp['选择编号']])
            _record(b, u, '削减所选技能 PP', lost_pp=lost)
