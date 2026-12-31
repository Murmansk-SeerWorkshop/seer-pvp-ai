"""Rules 5 trial callbacks for seven verified soulmarks, SeerAPI 4c7b35c4."""
from .catalog import parts
from .soul_group_c_common import active, attack_bonus, current_cast, landed, members, recorder
from .soul_group_c_special import STANCE, marked_attack
from .soul_terms import _verified
from .state import CONTROL, WEAK


# Only read numeric positions corroborated by the descriptions. In particular
# [1, 0] is an opaque switch pair, not a duration, level or probability.
MARKS = {
    1745: (4532, 2136, (2, 3, 0, 1, 3, 100, 100, 1),
           '登场两回合无视正双防、对手先制最高 3，首登附痕。按先制和及承伤结算，阵亡反转强化并登记后继刻',
           '痕限制零威力攻击的文案冲突、刻痕跨队员结算待公共事件接入'),
    1764: STANCE,
    1791: (4586, 2175, (1, 1, 40, 40, 3, 1),
           '按配置槽位结算铭文，叵允许零 PP。单方持有时在场回合初结算空元之录。首次非真实伤害致死清章解异常，当回合保留 1 体力、免异常，之后在场每回合减 200 上限',
           '仐忽略自身弱化、卌跨换宠、卪叠加、双方争夺消逝、补位收录待公共事件接入、真实伤害保命，诗章技能另按技能覆盖'),
    1805: (4599, 2193, (2, 2, 4, 0, 1, 40, 1),
           '命起与魂落各 2 层起。双方低威力攻击转层尝试睡眠，失败分别免攻或附伤。未击败按层数回血、回气及护队，击败时传递异常和负等级',
           '随机招威力未定、后备初始化和离场异常快照待接入，转移与免疫交互待核'),
    1806: (4600, 2197, (1, 0),
           '首发开局给其他队友各 3 级未来链接，主动换下按等级同步。自身被击败清链，存活队友每级恢复 300 体力及全部技能 1 PP',
           '受击系数和消耗、未来奇点与指令，后备初始化与队友阵亡清链待中央接入'),
    1824: (4618, 2216, (300, 100, 1),
           '龙系或有窥目的对手使用属性技时当回合免异常。自己使用攻击或对方攻击命中后附窥目并固定吸取 300，已有窥目则解放并转诅咒或尝试害怕',
           '龙系及窥目视作龙系时的克制和本系系数'),
    1829: (4622, 2217, (1, 0),
           '回合初烧伤，烧伤时禁疗。回合结束后对仍烧伤的对手按旧战意附真伤，再按场下火系数叠战意。每层攻击增伤 5%、固定及百分比减伤 4%，满 10 层已有异常抗性必触发',
           '命运庇护失去全免抗性、减伤叠加口径'),
}


_record = recorder(MARKS)


def _guard_team(b, u):
    party = b.party[u.side]
    party['免异常次数'] = max(1, party.get('免异常次数', 0))


def _passive(u, key, value=1):
    # Leave independently timed skill effects intact. Refresh the standing
    # effect on each new turn and entry, so a switch clears it normally.
    if key not in u.effects:
        u.give(key, 1, value, removable=False)
        # A pre-existing one-turn immunity can have identical timing. Only
        # withdraw an effect that was granted by this particular soul.
        u.effects[key]._trial_soul = u.soul


def _drop_passive(u, key):
    effect = u.effects.get(key)
    if (getattr(effect, '_trial_soul', None) == u.soul and not effect.removable
            and effect.start == u.turn and effect.stop == u.turn+1):
        del u.effects[key]


_IMMUNITIES = (('固有免控', '免固定'), ('免弱化', '免百分比'))
_SIGILS = ('圣诰', '邪诲')


def _form(u, *, grant):
    # Glossaries 232–235. The skill handler owns changes to 形态. All seven
    # non-attack moves of 4554 already have must_hit in the pinned learnset.
    form = u.memory['形态']
    u.temp['圣邪当前形态'] = form
    for key in _IMMUNITIES[form]:
        _passive(u, key)
    if grant:
        u.charges['圣邪先制'] = 1
        u.charges['穿免攻'] = max(1, u.charges['穿免攻'])
    if u.charges['圣邪先制']:
        _passive(u, '必中')


def _stance_used(b, c, current):
    u, v = c.user, c.target
    old = u.temp['圣邪当前形态']
    if old != u.memory['形态']:
        for key in _IMMUNITIES[old]:
            _drop_passive(u, key)
        _form(u, grant=True)
        _record(b, u, '切换形态')
    if not c.move.attack:
        return
    # The engine consumes 穿免攻 before accuracy. Do not spend it twice.
    if u.spend('圣邪先制'):
        _drop_passive(u, '必中')
    if current and b._current_attack(c, u, v):
        # Resolve pre-existing marks before this soul's selected-hit grant.
        # The skill handles 2062/2077/2078 additions and all annihilations.
        marked_attack(b, v, u, c)
    if (current and u.hp and v.hp and u.temp['选择技能'] and b._current_attack(c, u, v)
            and not getattr(c, '_stance_granted', False)):
        c._stance_granted = True
        key = _SIGILS[u.memory['形态']]
        if v.memory[key] < 3:
            v.memory[key] += 1
            _record(b, u, f'为对手附加{key}')


def _resolve_pages(b, u):
    # Glossaries 239 and 240. Do not guess who receives a contested body.
    if any(p.soul == 1791 and p.hp for p in members(b, 1-u.side)):
        return
    for side in (0, 1):
        for p in members(b, side):
            if p is b.front(p.side) or not p.out or p.hp or p.reserve or p.maxhp <= 0:
                continue
            gain = min(p.maxhp, u.maxhp)//10
            p.memory['消逝'] = 1
            p.maxhp = 0  # As in 2105, limit_hp has a floor of 1 for living units.
            b.note(p, '消逝')
            u.memory['空妄诗章'] = min(12, u.memory['空妄诗章']+1)
            if gain:
                b.limit_hp(u, u.maxhp+gain, reason='空元之录')
            _record(b, u, '空元之录')


def _standing_bonus(u):
    # Ordinary boosts add. A forced same-turn return can reuse temp, even
    # though it clears effects. Only replace this mark's previous bonus.
    if u.soul == 1791 and u.memory['卪']:
        percent = 10
        _passive(u, '减伤', .1)
    elif u.soul == 1829 and u.memory['战意']:
        percent = u.memory['战意']*5
    else:
        return
    attack_bonus(u, percent)


def _opening(b, u):
    # Keep the original front-only fallbacks for older dispatchers. Never
    # refresh already spent links or reset counters when a reserve enters.
    if u.soul == 1805 and '命起' not in u.memory and '魂落' not in u.memory:
        u.memory['命起'], u.memory['魂落'] = MARKS[1805][2][:2]
        _record(b, u, '命起与魂落各两层')
    elif u.soul == 1806 and not u.memory['未来链接已授予']:
        u.memory['未来链接已授予'] = 1
        for p in members(b, u.side):
            if p is not u and p.hp:
                p.memory['未来链接'] = 3
                _record(b, u, f'为{p.name}附加 3 级未来链接')


def initialize(b, u, v):
    if (u.soul in (1805, 1806) and b.rules_version >= 5 and b.experimental
            and b.phase == '开局' and b.turn == 1 and not u.entries and u.trial_only
            and u.hp and not u.memory['消逝'] and b.enemy(u) is v
            and 0 <= u.slot < len(b.teams[u.side]) and b.teams[u.side][u.slot] is u
            and (u.uid, u.soul_eid) == MARKS[u.soul][:2]):
        _verified(u.soul, u.soul_eid, MARKS[u.soul][2])
        _opening(b, u)


def _entry_immunity(b, u):
    old = b.previous_member(u.side)
    if old is None or old is u:
        return
    # 386/388: sample before the old unit's reset_field. The two-turn
    # clock starts on the arriving unit, possibly one turn ahead of b.turn.
    names = tuple(dict.fromkeys(old.marks.get('离场异常', ())))
    if not names:
        return
    if len(names) >= MARKS[1805][2][2]:
        u.give('命起免全部异常', 2, removable=False)
    else:
        for name in names:
            u.give('命起免·'+name, 2, removable=False)
    _record(b, u, '出战免疫上只精灵所处异常')


def blocks_status(b, u, v, status):
    return (u.soul == 1805 and active(b, u, MARKS) and b.enemy(u) is v
            and bool(u.value('命起免全部异常') or u.value('命起免·'+status)))


def enter(b, u, v):
    if not active(b, u, MARKS):
        return
    args = MARKS[u.soul][2]
    if u.soul == 1745:
        u.give('无视强化', args[0], removable=False)
        u.give('迹限先', args[0], args[1], removable=False)
        if u.entries == 1 and v.hp:
            v.memory['痕'] = 1
        _record(b, u, '登场无视强化')
    elif u.soul == 1764:
        u.memory.setdefault('形态', 0)
        _form(u, grant=True)
        _record(b, u, '登场形态与下次攻击')
    elif u.soul in (1791, 1829):
        _standing_bonus(u)
        if u.soul == 1791 and u.memory['空元之渎'] == u.turn:
            _passive(u, '固有免控')
    elif u.soul == 1805:
        if u.entries == 1:
            _opening(b, u)
        _entry_immunity(b, u)
    elif u.soul == 1806 and b.turn == 1 and u.entries == 1 and u.slot == 0:
        _opening(b, u)


def start(b, u, v):
    if not active(b, u, MARKS):
        return
    if u.soul == 1764:
        _form(u, grant=False)
    elif u.soul == 1791:
        _standing_bonus(u)
        # 335/360. The rune belongs to the equipped third slot. The turn
        # starts before either command has been selected.
        if len(u.skills) >= 3 and not tuple(u.skills.values())[2].fifth and b.cleanse(u):
            _record(b, u, '乂解除异常')
        _resolve_pages(b, u)
    elif u.soul == 1829:
        _standing_bonus(u)
        if v.hp:
            b.inflict(u, v, '烧伤')


def after_turn(b, u, v):
    if not active(b, u, MARKS) or b.enemy(u) is not v:
        return
    if u.soul == 1791 and u.memory['空元之渎']:
        b.limit_hp(u, u.maxhp-200, reason='空元之渎')
        _record(b, u, '空元之渎降低体力上限')
    if u.soul != 1829:
        return
    old = u.memory['战意']
    if old and v.hp and '烧伤' in v.status:
        b.damage(u, v, old*10, '真实', reason='战意')
    # No living-only qualifier in the source. Vanished members cease to exist.
    fire = sum('火' in parts(p.element) for p in members(b, u.side) if p is not u)
    u.memory['战意'] = min(20, old+2+fire)
    _record(b, u, f'战意 {u.memory["战意"]} 层')
    if old < 10 <= u.memory['战意']:
        # 256, resistance_category 0/1. Only equipped positive resistances
        # trigger. Neither damage resistances nor attached states qualify.
        for name, rate in u.resist.items():
            if rate and (name in CONTROL or name in WEAK or name == '狂信'):
                u.resist[name] = 100
        u.memory['命运庇护'] = 1
        _record(b, u, '命运庇护')


def before_extra_damage(b, u, v, kind, amount):
    # 255. Read current layers once after resistance, before cap and cover.
    # Do not install a second 减粉 effect or replace another source's timer.
    if (u.soul == 1829 and active(b, u, MARKS) and b.enemy(u) is v
            and kind in ('固定', '百分比') and amount > 0):
        return amount * (100-4*min(20, u.memory['战意'])) // 100


def pending_damage(b, u, v, kind, amount, c, *, declared=False):
    """1791. After shields and conversion. Glossary 322 exempts true damage."""
    if u.soul != 1791:
        return
    if (not active(b, u, MARKS) or b.enemy(u) is not v or kind not in ('攻击', '固定', '百分比', '属性')
            or (not declared and amount < u.hp)
            or (c and (c.target is not u or not current_cast(b, c)))):
        return amount
    # 363. A second lethal segment in the same turn is still capped but
    # neither consumes any newly obtained pages nor grants a second cleanse.
    # The skill-side poem checks this same nonzero turn number for free use.
    first = u.memory['空元之渎']
    if first and first != u.turn:
        return amount
    if not first:
        u.memory['空元之渎'] = u.turn
        u.memory.pop('空妄诗章', None)
        b.cleanse(u)
        _passive(u, '固有免控')
        _record(b, u, '空元之渎首次致死保留体力')
    return u.hp - 1


def _front(b, u, v):
    return (u.soul in MARKS and b.rules_version >= 5 and b.experimental and u.trial_only
            and b.front(u.side) is u and b.enemy(u) is v and not u.memory['消逝']
            and (u.uid, u.soul_eid) == MARKS[u.soul][:2])


def leave(b, u, v, reason):
    if u.soul == 1805 and _front(b, u, v):
        u.marks.pop('命魂转移', None)
    if u.soul == 1791 and _front(b, u, v):
        # Without a bench hook the pending reduction cannot follow a
        # departing caster. An outgoing target clears its own charges.
        v.charges.pop('卌', None)


def defeated(b, u, v):
    # Contrary to ordinary active checks this hook needs an actual, final
    # defeat before choosing a successor, not a transient zero or reserve.
    if (u.soul not in (1745, 1806) or u.hp or not u.out or u.reserve
            or u.temp['不触发遗愿'] or u.temp['主动退场'] or not _front(b, u, v)):
        return
    if u.soul == 1745:
        if v.hp and b.reverse_up(v):
            _record(b, u, '阵亡反转对手强化')
        if b.choices(u.side):
            b.party[u.side]['后继刻'] = u.slot + 1
        return
    for p in b.teams[u.side]:
        levels = p.memory.pop('未来链接', 0)
        if not levels or not p.hp or p.out or p.memory['消逝']:
            continue
        b.heal(p, 300*levels, skill=False)
        b.pp(p, levels)
        _record(b, u, f'清除{p.name}的 {levels} 级未来链接并补偿')


def _issuer(b, side, sid):
    # A carrier can be a standard unit. Validate the actual source, including
    # its full argument tuple. A previously granted 刻/痕 survives its source.
    team = b.teams[side] if sid == 1745 else members(b, side)
    for p in team:
        if (p.trial_only and p.soul == sid and (p.uid, p.soul_eid) == MARKS[sid][:2]
                and (p.entries if sid == 1745 else p.hp)):
            _verified(sid, p.soul_eid, MARKS[sid][2])
            return p


def _carrier(b, u, v):
    return (b.rules_version >= 5 and b.experimental and not b.done and u.entries
            and b.front(u.side) is u and b.enemy(u) is v and not u.memory['消逝'])


def carrier_enter(b, u, v):
    if not _carrier(b, u, v) or not u.hp or u.out:
        return
    party = b.party[u.side]
    previous = b.previous[u.side]
    if previous is None:
        return
    old = b.teams[u.side][previous]
    if not old.out or old.hp or old.reserve:
        return
    # A decision with multiple replacements must not draw a status, clear
    # a mark, or settle pages until the actual successor has entered.
    if party.get('后继刻') == previous + 1 and _issuer(b, u.side, 1745) is old:
        del party['后继刻']
        u.memory['刻'] = 1
        _record(b, old, f'为{u.name}附加刻')
    if party.get('后继痕异常') == previous + 1:
        owner = _issuer(b, v.side, 1745)
        if owner:
            del party['后继痕异常']
            status = b.rng.choice(('疲惫', '害怕'))
            b.inflict(v, u, status)
            _record(b, owner, f'痕令后继精灵尝试进入{status}')
    if not old.memory['消逝']:
        owner = _issuer(b, u.side, 1791) or _issuer(b, v.side, 1791)
        if owner:
            _resolve_pages(b, owner)


def carrier_used(b, u, v, c):
    # 227/432. Even a missed attack was used. The benefit is attached to
    # the attacking carrier, independent of the soul currently in its slot.
    if (not u.memory['刻'] or not c.move.attack or not _carrier(b, u, v)
            or not u.hp or c.user is not u or c.target is not v
            or c.id not in u.skills or not current_cast(b, c)):
        return
    owner = _issuer(b, u.side, 1745)
    if not owner:
        return
    del u.memory['刻']
    if v.hp and not v.memory['消逝']:
        if v.memory['痕']:
            u.charges['免攻'] = max(1, u.charges['免攻'])
        else:
            v.memory['痕'] = 1
    _record(b, owner, f'{u.name}使用攻击后消耗刻')


def carrier_defeated(b, u, v):
    if (not _carrier(b, u, v) or u.hp or not u.out or u.reserve
            or u.temp['主动退场'] or u.temp['不触发遗愿']):
        return
    if u.memory['未来链接']:
        source = _issuer(b, u.side, 1806)
        if source and source is not u:
            del u.memory['未来链接']
            _record(b, source, f'{u.name}被击败清除未来链接')
    if u.memory['痕'] and _issuer(b, v.side, 1745) and b.choices(u.side):
        del u.memory['痕']
        b.party[u.side]['后继痕异常'] = u.slot + 1


def priority_bonus(b, u, mid):
    if not active(b, u, MARKS) or mid not in u.skills:
        return 0
    if u.soul == 1764:
        return int(u.skills[mid].attack and u.charges['圣邪先制'] > 0)
    if u.soul == 1791 and mid == next(iter(u.skills)):
        return MARKS[1791][2][0]
    return 0


def prepare(b, c):
    u = c.user
    if (not active(b, u, MARKS) or u.soul != 1791 or not c.move.attack or c.invalid or c.missed
            or c.id != next(iter(u.skills)) or not current_cast(b, c)):
        return
    if '无视强化' not in u.effects:
        _passive(u, '无视强化')
        _record(b, u, '仐无视正双防')


def _runes(b, c, current):
    u, v = c.user, c.target
    slot = tuple(u.skills).index(c.id)+1
    args = MARKS[1791][2]
    if slot == 1:
        _drop_passive(u, '无视强化')
    elif slot == 2 and current and landed(c):
        # Glossary 464: with no stated recipient, credit the move in use.
        taken = -b.pp(v, -args[1])
        if taken:
            b.pp(u, taken, (c.id,))
            _record(b, u, '叵吸取 PP')
    elif slot == 4 and current:
        b.drain(u, v, v.maxhp*args[2]//100, skill=False)
        if u.hp and v.hp and current_cast(b, c):
            v.charges['卌'] = 1
        _record(b, u, '卌吸取体力')


def _trace_used(b, c, current):
    u, v = c.user, c.target
    _, _, low, levels, high, fixed, heal, _ = MARKS[1745][2]
    # Glossaries 339/340. Use the locked priorities, never a post-hit preview.
    n = u.temp['精灵先制'] + v.temp['精灵先制']
    if n <= low:
        if u.temp['技能承伤']:
            _guard_team(b, u)
        elif current:
            b.change(v, -levels)
        else:
            return
    elif n >= high:
        if not c.move.attack:
            b.heal(u, n*heal, skill=False)
        elif current:
            b.damage(u, v, n*fixed, '固定')
        else:
            return
    else:
        return
    _record(b, u, f'先制总和 {n}')


def _sleep(b, u, v, c, *, incoming):
    # 241/242. EID 604 draws only in prepare, after opponent_use. Never
    # mistake the printed zero for a roll, or draw twice for 37131.
    if c.id in (32589, 36744, 37131) and not c.power:
        return
    _, _, _, base, step, power, _ = MARKS[1805][2]
    debit, credit = ('命起', '魂落') if incoming else ('魂落', '命起')
    n = u.memory[debit]
    if n < step or (c.power or c.move.power) > base+n*power:
        return
    u.memory[debit] -= step
    u.memory[credit] += step
    # 319 includes immunity and conversion. On opponent_use the opponent
    # has already begun its action, even though acted is still false.
    before = v.status.get('星赐')
    if not b.inflict(u, v, '睡眠', later=incoming) or v.status.get('星赐') != before:
        if not incoming:
            b.damage(u, v, v.maxhp//3, '百分比')
        elif not u.value('免攻'):
            # 318. Use the normal invalidation gate (including 穿免攻)
            # and preserve existing charges for a future, different attack.
            _for_this_cast(u, c, '免攻', 1)
    _record(b, u, f'{debit}转{credit}')


def _for_this_cast(u, c, key, value):
    """Scope a guard to every segment of this cast, even if it is pierced."""
    prior = u.effects.pop(key, None)
    # An existing purgeable reduction must remain purgeable on this hit.
    u.give(key, 1, value, removable=bool(prior and prior.removable))
    c._middle_guard = key, prior, u.effects[key]


def opponent_use(b, u, v, c):
    if (not active(b, u, MARKS) or not v.hp or not current_cast(b, c)
            or c.user is not v or c.target is not u or c.id not in v.skills):
        return
    if u.soul == 1791 and c.move.attack and v.spend('卌'):
        # 361. Count one use, not each damage segment. A timed reduction
        # contributes its own rate and retains its normal deadline.
        _for_this_cast(u, c, '减伤', u.value('减伤') + MARKS[1791][2][3]/100)
        _record(b, u, '卌降低下次攻击伤害')
    elif u.soul == 1805 and c.move.attack:
        _sleep(b, u, v, c, incoming=True)
    elif (u.soul == 1824 and not c.move.attack
          and (v.memory['窥目'] or '龙' in parts(v.element))):
        _passive(u, '固有免控')
        _record(b, u, '龙系使用属性技时免异常')


def _gaze(b, u, v):
    amount, chance, _ = MARKS[1824][2]
    if not v.memory.pop('窥目', 0):
        v.memory['窥目'] = 1
        b.drain(u, v, amount, '固定', skill=False)
        _record(b, u, '附加窥目并吸取')
    else:
        if v.status:
            b.convert_status(v, '诅咒')
        else:
            b.inflict(u, v, '害怕', chance=chance/100)
        _record(b, u, '解放窥目')


def used(b, c):
    u, v = c.user, c.target
    if not active(b, u, MARKS) or not current_cast(b, c) or c.id not in u.skills:
        return
    current = v.hp > 0
    if u.soul == 1745:
        _trace_used(b, c, current)
    elif u.soul == 1764:
        _stance_used(b, c, current)
    elif u.soul == 1791:
        _runes(b, c, current)
    elif u.soul == 1805 and current and c.move.attack:
        _sleep(b, u, v, c, incoming=False)
    elif u.soul == 1824 and current and c.move.attack:
        _gaze(b, u, v)


def opponent_used(b, u, c):
    # Glossary 466 requires a hit for the defender. Shielding all damage
    # doesn't invalidate a hit. The attacker's own use is handled separately.
    v = c.user
    if not active(b, u, MARKS) or c.target is not u or c.bonus:
        return
    if guard := getattr(c, '_middle_guard', None):
        key, prior, granted = guard
        if u.effects.get(key) is granted:
            del u.effects[key]
            if prior:
                u.effects[key] = prior
    if u.soul == 1824 and v.hp and current_cast(b, c) and c.move.attack and landed(c):
        _gaze(b, u, v)


def enemy_entry(b, u, v):
    """1805. Consume one immutable snapshot at the actual opposing entry."""
    if u.soul != 1805 or not active(b, u, MARKS) or b.enemy(u) is not v or not v.hp:
        return
    snapshot = u.marks.get('命魂转移')
    if not snapshot:
        return
    entry, slot, old_entry, statuses, lowered = snapshot
    if v.slot == slot:  # Not yet a replacement.
        return
    del u.marks['命魂转移']
    old = b.teams[v.side][slot]
    if (u.entries != entry or b.previous[v.side] != slot or old.entries != old_entry
            or not old.out or old.hp or old.reserve or v.memory['消逝']):
        return
    # Match 2165/2173: carry the original deadline, not a fresh application.
    # Replacement clocks can already be one turn ahead of b.turn.
    for status, stop in statuses:
        if stop > v.turn:
            v.status[status] = max(v.status.get(status, 0), stop)
    for key, stage in lowered:
        b.change(v, stage, (key,))
    _record(b, u, f'向{v.name}转移异常与能力下降')


def verdict(b, c, ko):
    u = c.user
    # Suppression of an iconHit clause alone does not invalidate a soul verdict.
    if not active(b, u, MARKS) or not current_cast(b, c) or c.invalid or c.missed:
        return
    if u.soul == 1791 and ko and c.move.fifth and not c.target.hp:
        b.limit_hp(u, u.maxhp*80//100, reason='卪')
        u.memory['卪'] = 1
        _record(b, u, '卪削减体力上限')
    elif u.soul == 1805 and ko:
        v = c.target
        if (v.hp or v.reserve or v.temp['主动退场'] or v.memory['消逝']
                or not b.choices(v.side) or not (v.status or v.down)):
            return
        lowered = tuple((key, n) for key, n in v.stages.items() if n < 0)
        u.marks['命魂转移'] = (u.entries, v.slot, v.entries, tuple(v.status.items()), lowered)
    elif u.soul == 1805:
        up, down = u.memory['命起'], u.memory['魂落']
        if up >= down:
            b.heal(u, u.maxhp//4, skill=False)
        if down >= up:
            b.pp(u, 1)
        if up == down:
            _guard_team(b, u)
        _record(b, u, '未击败时按命起与魂落结算')
