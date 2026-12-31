"""Trial soulmarks for 3406–3491. The caller binds rules, owner, EID and args."""
from .state import WEAK, attached_names


_AIO_PENDING = '吸取是否仅限低体待核，未接无视双防以外的强化'
_SLEEP_PENDING = '整招原伤与其他定额减伤的先后、睡眠时长待核'
MARKS = {
    718: (3406, 1003, (65, 1, 3, 3, 3, 1, 1),
          '回合初按对手强化种类每种附伤 65 或攻击先制 +1 并概率麻痹。阶段末双低自救一次，跨换宠保留下三招先制 +3 与攻击翻倍',
          '无伤害公式时的攻击响应、麻痹概率取血时点及未写明的时长'),
    722: (3407, 1007, (1, 50, 2, 2, 2, 80, 3, 1),
          '回合初体力较高则攻击先制 +1、增伤 50%，对手异常则阶段末回血并按实回附伤。阶段末体力较低则麻痹，成功烧伤，失败后两次攻击先制 +2 并各尝试 80% 焚烬',
          '焚烬命中条件与时长、烧伤时长文本冲突、附伤基数待核'),
    2093: (3407, 2511, (1, 0),
           '回合初高体攻击先制 +1 与用招雷解，阶段末低体麻痹，双印记专属免疫、九劫弱化附真伤、回合末转化与成对保留。结束后异常回血，低体对手未烧伤则后两次攻击先制 +2 和焚烬，高体自身无雷解则对手后两次属性技先制 -2 且无法对我方前排施加异常',
           '原异常效果屏蔽、百炼即时烧伤、后继传承、比较顺序和焚烬时长待核'),
    752: (3437, 1035, (50, 25, 200, 50, 50),
          '用招固定吸取 200，攻击增伤 50%，低体额外增伤 25%，当回合无视双防提升，50% 附加攻击伤害一半的百分比伤害',
          _AIO_PENDING),
    1209: (3437, 1035, (60, 25, 200, 60, 50),
           '用招固定吸取 200，攻击增伤 60%，低体额外增伤 25%，当回合无视双防提升，60% 附加攻击伤害一半的百分比伤害',
           _AIO_PENDING),
    782: (3467, 1067, (1, 2, 1, 2, 1),
          '对手用招期间首次致死当回合各段保留 1 体力，含属性与真实伤害，消双方强化与回合并烧伤一次。回合初体力高则整招受击焚烬，失败消回合，阶段末体力低回已损一半',
          '对手出手窗口、焚烬时长及保命与其他响应的先后待核'),
    804: (3491, 1086, (3, 250, 2, 75, 300, 1),
          '回合初低于 1/3 免攻且阶段末恢复 250，高于 1/2 攻击减伤 75% 并在减伤前不足 300 时令对手睡眠',
          _SLEEP_PENDING + '、回复量文本冲突'),
    1736: (3491, 2128, (3, 300, 3, 75, 300, 300, 1),
           '回合初低于 1/3 免攻且阶段末固定吸取 300，高于 1/3 攻击减伤 75% 并在减伤前不足 300 时令对手睡眠',
           _SLEEP_PENDING),
}


def _record(b, u, label, **details):
    _, eid, args, *_ = MARKS[u.soul]
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·' + label, True, soul=u.soul,
                      eid=eid, args=list(args), **details)


def _restore_bonus(u):
    if u.soul in (722, 752, 1209) and '本招增伤前值' in u.temp:
        u.temp['增伤'] = u.temp.pop('本招增伤前值')


def enter(b, u, v):
    # reset_field drops effects, but temp normally lasts until the next turn.
    _restore_bonus(u)
    if u.soul in (804, 1736):
        u.temp.pop('魔君减伤', None)
        u.temp.pop('梦中增伤', None)
    elif u.soul == 2093:
        if pairs := u.memory.pop('格劳恩斯·保留组数', 0):
            u.charges['九劫之痕'] = u.charges['百炼之炎'] = pairs
            _record(b, u, '双印记返场', pairs=pairs)


def leave(b, u, v, reason):
    _restore_bonus(u)
    # 519 and 520 treat one layer of each as a pair. The owner's charges
    # reset on departure. The successor needs a separate team-level grant.
    if u.soul == 2093 and u.hp and reason in ('主动', '驱逐'):
        pairs = min(u.charges['九劫之痕'], u.charges['百炼之炎'])
        if pairs:
            u.memory['格劳恩斯·保留组数'] = pairs
            _record(b, u, '下场保留成对印记', pairs=pairs)


def blocks_status(b, u, v, status):
    return bool(u.soul == 2093 and u.hp and (
        (status == '麻痹' and u.charges['九劫之痕'])
        or (status == '焚烬' and u.charges['百炼之炎'])))


def start(b, u, v):
    if not u.hp:
        return
    # Non-removable one-turn snapshots expire on leaving, even on a forced return.
    if u.soul == 718 and v.hp:
        if v.up:
            u.give('圣霆·强化种类', 1, v.up, removable=False)
        else:
            u.give('圣霆·无强化', 1, removable=False)
        _record(b, u, '记录对手强化种类', kinds=v.up)
    elif u.soul in (722, 2093) and v.hp:
        if u.hp > v.hp:
            u.give('格劳恩斯·攻击先制', 1, removable=False)
            _record(b, u, '攻击先制 +1')
        if u.soul == 722 and v.status:
            u.give('格劳恩斯·对手异常', 1, removable=False)
            _record(b, u, '记录对手异常')
    elif u.soul == 782 and u.hp > v.hp > 0:
        u.give('艾恩斯·受击焚烬', 1, removable=False)
        _record(b, u, '本回合受击尝试焚烬')
    elif u.soul in (804, 1736):
        low, _, high, percent = MARKS[u.soul][2][:4]
        if u.hp * low < u.maxhp:
            u.give('免攻', 1, removable=False)  # 318: invalidates the attack itself.
            u.give('修普诺斯·低体', 1, removable=False)
            _record(b, u, '当回合免攻')
        elif u.hp * high > u.maxhp:
            # attack_reductions adds this ordinary temporary slot to 减伤.
            # Replacing the latter would erase 24586 / 599 and its remaining turns.
            if u.charges['梦中转攻']:
                u.temp['梦中增伤'] = percent / 100
                _record(b, u, f'反弹睡眠或疲惫后攻击增伤 {percent}%')
            else:
                u.temp['魔君减伤'] = percent / 100
                _record(b, u, f'攻击减伤 {percent}%')


def priority_bonus(b, u, mid):
    if not u.hp or mid not in u.skills:
        return 0
    attack = u.skills[mid].attack
    if u.soul == 718:
        args = MARKS[718][2]
        return ((args[4] if u.memory['圣霆·强化余次'] else 0)
                + (args[1] if attack and u.value('圣霆·无强化') else 0))
    if u.soul in (722, 2093) and attack:
        # 2093's actual arguments are opaque. Its text explicitly gives +1 and +2.
        initial, bonus = (1, 2) if u.soul == 2093 else (MARKS[722][2][0], MARKS[722][2][4])
        return ((initial if u.value('格劳恩斯·攻击先制') else 0)
                + (bonus if u.charges['格劳恩斯·攻击余次'] else 0))
    return 0


def _apply(b, u, v, name, turns, *, later=False):
    # 319: replacement with 星赐 counts as failure, even if inflict returned True.
    before = v.status.get(name, 0)
    return (b.inflict(u, v, name, turns, later=later)
            and v.status.get(name, 0) > before)


def _layer(u, name):
    # 519/520: at most three of each.
    u.charges[name] = min(3, u.charges[name] + 1)


def _apply_leijie(b, u, v):
    if _apply(b, u, u, '雷解', 3):
        _layer(u, '九劫之痕')
        _record(b, u, '雷解触发，累积九劫之痕')
    else:
        b.inflict(u, v, '焚烬', 3)


def use(b, u, v, c):
    """476. Once per real use, before invalidation and accuracy, including status moves."""
    if (not u.hp or not v.hp or c.bonus or c.user is not u or c.target is not v
            or u is not b.front(u.side) or v is not b.enemy(u)
            or c.user_entry != u.entries or c.target_entry != v.entries):
        return
    if u.soul in (752, 1209):
        # The formatted descriptions list 200 independently. Compare before
        # the fixed drain (323), even if the drain will reverse the HP order.
        c._aio_lower = u.hp < v.hp
        if c.move.attack:
            u.give('无视强化', 1)
        loss = b.drain(u, v, MARKS[u.soul][2][2], '固定', skill=False)
        _record(b, u, '使用技能时吸取', lower=c._aio_lower, loss=loss)
    elif u.soul == 2093 and c.move.attack and u.value('格劳恩斯·攻击先制'):
        c._thunder_attempted = True
        _apply_leijie(b, u, v)


def prepare(b, c):
    u, v = c.user, c.target
    if not u.hp or not v.hp or not b._current_attack(c, u, v):
        return
    if u.soul == 718 and u.memory['圣霆·强化余次']:
        c.multiplier *= 2
        _record(b, u, '圣霆攻击翻倍')
    elif u.soul == 2093:
        if u.value('格劳恩斯·攻击先制') and not getattr(c, '_thunder_attempted', False):
            # Keep 522 on landed attacks in engines still lacking use().
            _apply_leijie(b, u, v)
        # Native 雷解 is paid before on_attacked, which can in turn clear
        # 雷解 or add a weak ailment before the soul receives after_attack.
        c._jiujie_weak = (WEAK.intersection(u.status)
                          if u.charges['九劫之痕'] and '雷解' not in u.status else set())
    elif u.soul in (752, 1209) or (u.soul == 722 and u.value('格劳恩斯·攻击先制')):
        args = MARKS[u.soul][2]
        if u.soul == 722:
            ordinary = args[1]
        else:
            ordinary = args[0]
            # 173: do not restore a marker already purged by the foe's response.
            if not hasattr(c, '_aio_lower'):
                u.give('无视强化', 1)
            if getattr(c, '_aio_lower', u.hp < v.hp):
                c.multiplier *= 1 + args[1] / 100  # 325: independent multiplier.
        # An expulsion before used() can strand the original Cast. Retain the
        # pre-cast value on its owner until use ends or the owner leaves.
        u.temp['本招增伤前值'] = u.temp['增伤']
        u.temp['增伤'] += ordinary / 100
        _record(b, u, f'攻击增伤 {ordinary}%', multiplier=c.multiplier)


def _leiyi_attack(b, u, v):
    kinds = u.value('圣霆·强化种类')
    if kinds:
        b.damage(u, v, kinds * MARKS[718][2][0], '固定')
    elif u.value('圣霆·无强化'):
        b.inflict(u, v, '麻痹', chance=v.hp / v.maxhp)


def after_attack(b, c):
    u, v = c.user, c.target
    if not u.hp or not v.hp or c.damage <= 0 or not b._current_attack(c, u, v):
        return
    if u.soul == 718:
        _leiyi_attack(b, u, v)
    elif (u.soul == 2093 and u.charges['九劫之痕'] and '雷解' not in u.status
          and getattr(c, '_jiujie_weak', WEAK).intersection(u.status)):
        # 519/522. Weak ailments keep their names until turn_end. Native
        # 雷解 already deals one packet on the whole attack in Battle.after_use.
        c._jiujie_weak = set()
        loss = b.damage(u, v, c.damage * 6 // 10, '真实', reason='九劫之痕·雷解')
        _record(b, u, '九劫之痕·雷解', attack_damage=c.damage, loss=loss)
    elif u.soul in (752, 1209):
        chance, ratio = MARKS[u.soul][2][3:]
        if b.chance(chance / 100):
            b.damage(u, v, c.damage * ratio // 100, '百分比')
            _record(b, u, '攻击后附伤', attack_damage=c.damage)


def used(b, c):
    u, v = c.user, c.target
    if c.bonus or not u.hp or u is not b.front(u.side) or u.entries != c.user_entry:
        return
    _restore_bonus(u)
    if u.soul == 718:
        # after_attack only sees positive HP loss. A landed attack entirely
        # absorbed by a shield still reached the attack formula (598).
        if not c.damage and c.raw > 0 and v.hp and b._current_attack(c, u, v):
            _leiyi_attack(b, u, v)
        if u.memory['圣霆·强化余次']:
            u.memory['圣霆·强化余次'] -= 1  # Includes status moves and unsuccessful casts.
    if u.soul in (722, 2093) and c.move.attack and u.spend('格劳恩斯·攻击余次'):
        if not v.hp or v is not b.enemy(u) or v.entries != c.target_entry:
            return
        if u.soul == 2093:
            b.inflict(u, v, '焚烬')
        elif not c.invalid and not c.missed:
            # Buffs 2794–2795: a chance with each of the next attacks.
            b.inflict(u, v, '焚烬', chance=MARKS[722][2][5] / 100)


def on_attack(b, u, v, c):
    """466. One reaction per landed move, using raw damage summed across segments."""
    if not u.hp or not v.hp or not b._current_attack(c, v, u):
        return
    if u.soul == 782 and u.value('艾恩斯·受击焚烬'):
        if not _apply(b, u, v, '焚烬', 1, later=True):
            b.purge(v)
            _record(b, u, '受击焚烬未触发，尝试消除回合效果')
    elif u.soul in (804, 1736) and (u.temp['魔君减伤'] or u.temp['梦中增伤']) and 0 < c.raw < MARKS[u.soul][2][4]:
        b.inflict(u, v, '睡眠', later=True)
        _record(b, u, '减伤前不足 300，尝试睡眠', raw=c.raw)


def lethal_damage(b, u, v, kind, amount, c, *, declared=False):
    """341/363/366/410. Check each final packet after shield, cover and sharing."""
    if (u.soul != 782 or not u.hp or (not declared and amount < u.hp)
            or u is not b.front(u.side)
            or kind not in ('攻击', '属性', '固定', '百分比', '真实')
            or v is not b.enemy(u) or (c is not None and c.bonus)):
        return
    if c is not None and kind in ('攻击', '属性') and (
            c.user is not v or c.target is not u or c.user_entry != v.entries
            or c.target_entry != u.entries or c.invalid or c.missed
            or (kind == '攻击' and not c.move.attack)):
        return
    floor, burn = MARKS[782][2][:2]
    if not u.value('艾恩斯·保留'):
        # Only an actual opposing skill, while its user is still acting,
        # opens the once-per-battle window. Subsequent lethal hits this turn
        # still stop at one HP, without repeating either reaction.
        in_action = b.in_action_window(v) if b.rules_version >= 15 else not v.acted
        if u.memory['艾恩斯·已触发'] or not v.temp['使用技能'] or not in_action:
            return
        u.memory['艾恩斯·已触发'] = 1
        u.give('艾恩斯·保留', 1, removable=False)
        for p in (u, v):
            if p.hp:
                b.clear_stages(p)
                b.purge(p)
        if v.hp:
            b.inflict(u, v, '烧伤', burn)
        _record(b, u, '首次致死保留体力，消强消回合与烧伤', damage_kind=kind)
    return max(0, min(amount, u.hp - floor))


def finish(b, u, v):
    if not u.hp:
        return
    if u.soul == 718:
        args = MARKS[718][2]
        if u.hp < v.hp and u.hp * args[2] < u.maxhp and not u.memory['圣霆·已触发']:
            u.memory['圣霆·已触发'] = 1
            u.memory['圣霆·强化余次'] = args[3]
            b.heal(u, u.maxhp, skill=False)
            b.clear_stages(u, positive=False)
            b.cleanse(u)
            b.purge(v)
            b.clear_shield(v)
            _record(b, u, '圣霆自救与后三招强化')
    elif u.soul in (722, 2093):
        if u.hp < v.hp:
            turns = 3 if u.soul == 2093 else MARKS[722][2][2]
            if _apply(b, u, v, '麻痹', turns, later=True):
                b.inflict(u, v, '烧伤', 3, later=True)
            elif u.soul == 2093:
                _layer(u, '百炼之炎')
                _record(b, u, '麻痹未触发，累积百炼之炎')
            else:
                u.charges['格劳恩斯·攻击余次'] = MARKS[722][2][3]
                _record(b, u, '麻痹未触发，下两次攻击先制 +2')
        if u.soul == 722 and u.value('格劳恩斯·对手异常'):
            gain = b.heal(u, u.maxhp // 3, skill=False)
            if gain and v.hp:
                b.damage(u, v, gain, '百分比')
    elif u.soul == 782 and u.hp < v.hp:
        b.heal(u, (u.maxhp - u.hp) // MARKS[782][2][3], skill=False)
    elif u.soul in (804, 1736) and u.value('修普诺斯·低体'):
        amount = MARKS[u.soul][2][1]
        if u.soul == 804:
            b.heal(u, amount, skill=False)
        elif v.hp:
            b.drain(u, v, amount, '固定', skill=False)


def turn_end(b, u, v):
    if u.soul == 2093 and u.hp:
        if u.charges['九劫之痕']:
            b.convert_status(u, '雷解', WEAK, turns=3, later=True)
        if v.hp and u.charges['百炼之炎']:
            b.convert_status(v, '烧伤', attached_names(b), turns=3, later=True)


def after_turn(b, u, v):
    if u.soul == 2093 and u.hp and u is b.front(u.side) and v is b.enemy(u):
        if u.status or (v.hp and v.status):
            b.heal(u, u.maxhp // 3, skill=False)
        if not u.hp or not v.hp or u is not b.front(u.side) or v is not b.enemy(u):
            return
        if u.hp < v.hp and '烧伤' not in v.status:
            u.charges['格劳恩斯·攻击余次'] = 2
            _record(b, u, '下两次攻击先制 +2，使用后尝试焚烬')
        elif u.hp > v.hp and '雷解' not in u.status:
            # Buff 4557 belongs to the target. The engine owns consumption
            # and application to status moves, including standard opponents.
            v.charges['格劳恩斯·属性限制'] = 2
            _record(b, u, '记录对手下两次属性技能限制')
