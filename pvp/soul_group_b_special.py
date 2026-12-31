"""Rule-5 field effects that can outlive the active group-B owner.

These helpers are for the shared resolver, not a second MARKS registry. The
target can even be a standard opponent in an experimental battle. See the
integration points in docs/modules/pets/group_b.md.
"""
from . import soul_group_b_late as late, soul_group_b_middle as middle, soul_group_b_tail as tail
from .soul_group_b import MARKS as _MARKS
from .soul_group_b_roster import members
from .soul_terms import _verified
from .state import control_names


def _live(b, u):
    return (b.rules_version >= 5 and b.experimental and u.hp and not u.memory['消逝']
            and u is b.front(u.side))


def _owner(p, soul):
    uid, eid, args, *_ = _MARKS[soul]
    if (p.uid, p.soul, p.soul_eid) != (uid, soul, eid) or not p.trial_only or p.memory['消逝']:
        return False
    _verified(soul, eid, args)
    return True


def _totem(b, u):
    """Off-field duration is tied to the owner, not the number of replacements."""
    for p in members(b, u.side):
        if not _owner(p, 1509) or not p.memory['图腾在场回合']:
            continue
        left = p.memory['图腾离场回合']
        if p is u or (left and b.turn < left + tail.MARKS[1509][2][0]):
            return p


def type_cap(b, c):
    """After type selection, before STAB and the damage formula."""
    u = c.target
    if not _live(b, u) or not b._current_attack(c, c.user, u):
        return None
    if (u.value('镇世克制上限') and _owner(u, 1409)) or _totem(b, u):
        return 2
    return None


def sure_attack(b, u, move):
    """Precision for mixed loadouts, before accuracy, never a status move."""
    return bool(_live(b, u) and move.attack and move.id in u.skills
                and u.soul in (2139, 1555, 1735) and _owner(u, u.soul) and tail.sure_attack(u))


def blocks_status(b, u, status):
    """The immunity check precedes the notification that an immunity occurred."""
    if not _live(b, u):
        return False
    if late.pact_immunity(b, u):
        return True
    if _owner(u, 2098) and middle.blocks_status(b, u, b.enemy(u), status):
        return True
    # 427/428. Record the triggering status first. Only later applications
    # this turn can be stopped, even if a different ally is now in front.
    if any(p.hp and p.temp['双龙免异常'] and _owner(p, 2028) for p in members(b, u.side)):
        return True
    controls = control_names(b)
    if status in controls:
        p = _totem(b, u)
        return bool(p and p.memory['贤之庇护'] and p.memory['图腾免控记录'] & (1 << controls.index(status)))
    return False


def reflect_as(b, u, v, status):
    """1834. Return the replacement name, never apply or reflect by recursion."""
    if (_live(b, u) and v is b.enemy(u) and v.hp and status
            and u.value('暗王反弹') and _owner(u, 1834)):
        return '害怕'


def status_event(b, u, status, *, immune=False):
    """After a new status or a confirmed immunity. Exclude conversions (310)."""
    if not _live(b, u):
        return
    if immune:
        v = b.enemy(u)
        if status == '麻痹' and _live(b, v) and _owner(v, 2121):
            v.temp['圣光麻痹被免疫'] = 1
        return
    if status in ('臣服', '疲惫'):
        dragon = '金祖之龍' if status == '臣服' else '玄源之㡣'
        for p in members(b, u.side):
            if p.hp and _owner(p, 2028) and not p.memory[dragon+'阵亡']:
                p.temp['双龙免异常'] = 1
                b.note(p, f'试验 · {dragon}令己方本回合免疫后续异常')
    if _owner(u, 2028):
        u.temp['镇世受异常'] = u.entries
    elif status == '麻痹' and _owner(u, 2121):
        u.temp['圣光受到麻痹'] = u.entries


def no_priority(b, u, move, value=0):
    """Check the final numerical priority without changing forced action order."""
    if not _live(b, u):
        return False
    v = b.enemy(u)
    if move.attack and (u.value('倪克斯失先') or (v.hp and v.value('谧夜之幕') and _owner(v, 1735))):
        return True
    if move.attack and value > 0 and u.value('圣光攻击先制上限'):
        return True
    # Glossary 471. Ignore a positive priority only when at least one side
    # is abnormal. Never turn a negative priority into a neutral one.
    if value > 0 and v.hp and (u.status or v.status) and _owner(v, 1971):
        return value <= min(3, v.memory['寂杀之魄']) * (3 if v.status else 1)
    return False


def _oracle(b, side):
    return next((p for p in members(b, side) if _owner(p, 1246)), None)


def protects_bench(b, u):
    """1246. Check strict half HP before an attempted decrease."""
    if b.rules_version >= 11 and b.experimental:
        from .soul_moons import bench_guard
        if bench_guard(b, u):
            return True
    return bool(b.rules_version >= 5 and b.experimental and u is not b.front(u.side)
                and not u.memory['消逝'] and 0 < 2*u.hp < u.maxhp and _oracle(b, u.side))


def blocks_bench_target(b, src, dst):
    """2098. Both teams' benched units are subject to the targeting restriction."""
    return (b.rules_version >= 5 and b.experimental and src is not b.front(src.side)
            and dst is b.front(dst.side)
            and (b.party[dst.side].get('血月') or
                 (b.rules_version >= 14 and any(p.get('神迹·源质') for p in b.party)) or
                 any(p.hp and _owner(p, 2098) for side in (0, 1) for p in members(b, side))))


def _golden(b, u, v):
    if not u.marks.get('黄金万象') or not any(p.out and _owner(p, 2098) for p in members(b, u.side)):
        return
    del u.marks['黄金万象']
    if not v.hp:
        return
    entries = u.entries, v.entries
    purged = b.purge(v)
    if not (_live(b, u) and _live(b, v) and entries == (u.entries, v.entries)):
        return
    cleared = b.clear_stages(v)
    if (purged or cleared) and _live(b, u) and u.entries == entries[0]:
        tail._seal(u, '固有免控', 1)
        b.note(u, '试验 · 消耗黄金万象，消除成功后免异常')


def team_enter(b, u):
    """After both arrivals, including the active-switch marker. Once per entrant."""
    if not _live(b, u):
        return
    v = b.enemy(u)
    late.successor_enter(b, u)
    if u.slot == 0 and u.entries == 1 and b.turn == 1:
        for p in members(b, u.side):
            if p is not u and p.hp and _owner(p, 2139) and '执行者' not in p.memory:
                tail.initialize(b, p, v)
    if (u.slot == 0 and u.entries == 1 and b.turn == 1 and not u.memory['已领神照']
            and (p := _oracle(b, u.side)) and p is not u):
        u.memory['已领神照'] = 1
        u.shield += p.maxhp * _MARKS[1246][2][5] // 100
        b.note(u, '试验 · 神照首发护盾')
    if u.temp['已切换'] and (p := _oracle(b, v.side)) and p is not v and not blocks_bench_target(b, p, u):
        middle.enemy_entry(b, p, u)
    _golden(b, u, v)


def _exile(b, u):
    # Glossaries 399 and 401. Never exclude forced replacements or make
    # the last back-line unit unavailable for an active switch.
    v = b.enemy(u)
    if not v.hp or u.temp['已判神秘结界']:
        return
    u.temp['已判神秘结界'] = 1
    bench = [p for p in members(b, v.side) if p is not v and p.hp]
    if len(bench) < 2:
        return
    count = min(len(bench)-1, b.rng.randint(1, 3 if len(bench) >= 4 else 2))
    for slot in b.rng.sample([p.slot for p in bench], count):
        p = b.teams[v.side][slot]
        if b.rules_version >= 6:
            # 399, 401. Start follows selection. Carry the chosen slots
            # across reset_turn for exactly the next voluntary decision.
            p.marks['放逐操作回合'] = b.turn + 1
        else:
            p.temp['神秘结界'] = 1
    b.note(u, f'试验 · 神秘结界放逐 {count} 只场下精灵')


def can_switch_in(b, p):
    """Use only in the voluntary switch list, not Battle.choices."""
    if b.rules_version >= 6 and b.experimental and p.marks.get('放逐操作回合') == b.turn:
        return False
    return not (b.rules_version >= 5 and b.experimental and p.temp['神秘结界'])


def team_start(b, u):
    """Once after reset at turn start. The active totem owner has its own start."""
    if not _live(b, u):
        return
    if _owner(u, 1246):
        _exile(b, u)
    p = _totem(b, u)
    if p and p is not u and not u.temp['图腾后继已领']:
        u.temp['图腾后继已领'] = 1
        if p.memory['威之庇护']:
            u.cover += 300
        if p.memory['霸之庇护']:
            u.shield += 300
    party = b.party[u.side]
    p = next((p for p in members(b, u.side) if p is not u and _owner(p, 2139)), None)
    if not p or p.temp['场上执行者已领']:
        return
    count = party.get('执行者', 0) if p.out else p.memory['执行者']
    if count > 1 and (kinds := tail._copyable(b, b.enemy(u))):
        for kind in kinds:
            tail._seal(u, '免'+kind, 1)
        # Reserve the cost once for the whole team, before another member
        # can enter. A living owner also has a panel to adjust.
        p.temp['场上执行者已领'] = 1
        if p.out:
            party['执行者'] -= 1
        else:
            tail._executors(b, p, count-1)
        b.note(u, '试验 · 场上执行者复制免伤')


def _ghost(b, u):
    slot = u.value('鬼火缠绕') - 1
    team = b.teams[1-u.side]
    if 0 <= slot < len(team):
        origin = team[slot]
        if origin.out and not origin.hp and _owner(origin, 1569):
            return origin


def team_finish(b, u):
    """One battle-end tick. A canceled battle-end phase does not tick."""
    if not _live(b, u) or u.temp.get('B组战阶已判') == u.entries:
        return
    v = b.enemy(u)
    totem = _totem(b, u)
    if not (totem or v.temp.get('神印登场') == v.entries or u.value('鬼火缠绕')):
        return
    u.temp['B组战阶已判'] = u.entries
    if totem and totem is not u and totem.memory['贤之庇护']:
        b.heal(u, 300, skill=False)
    if not _live(b, u) or b.enemy(u) is not v:
        return
    if (v.temp.get('神印登场') == v.entries and (p := _oracle(b, u.side))
            and p is not u and not blocks_bench_target(b, p, v)):
        middle.finish(b, p, v)
    if _live(b, u) and (origin := _ghost(b, u)):
        b.damage(origin, u, u.value('鬼火伤害'), '百分比', reason='鬼火缠绕')


def _dark_owner(b, u):
    return next((p for p in members(b, 1-u.side)
                 if p.soul in (1204, 1834) and _owner(p, p.soul)), None)


def team_after_turn(b, u):
    """Tick the front carrier's mark once. Bench planters never borrow a slot."""
    if (_live(b, u) and ('黑暗之种' in u.memory or u.memory['晦暗之因'])
            and (p := _dark_owner(b, u))):
        middle.tick_darkness(b, p, u)


def heal_reduction(b, u):
    """Return a percentage for the common healing modifier, with no side effects."""
    if (b.rules_version >= 5 and b.experimental and u.hp and not u.memory['消逝']
            and u.memory['晦暗之因'] >= 5 and (p := _dark_owner(b, u))):
        return middle.darkness_heal_reduction(b, p, u)
    return 0


def received_damage(b, u, kind, amount, c=None, *, src=None, reflected=False):
    """One positive packet, before reduction. True damage stays untouched."""
    if amount <= 0 or not _live(b, u) or (c and c.bonus):
        return amount
    # A counter can be detached from the cast that caused it. Do not infer
    # an attacker from b.enemy(u), or apply its tether to a reflected packet.
    if not reflected and src is not None:
        adjusted = late.tether_damage(b, src, u, kind, amount, c)
        if adjusted is not None:
            amount = adjusted
    if kind in ('固定', '百分比') and u.value('命运之轮·易伤'):
        return amount * (100 + u.value('命运之轮·易伤')) // 100
    if kind == '攻击' and b._current_attack(c, b.enemy(u), u):
        if u.value('鬼火易伤') and _ghost(b, u):
            amount = amount * (100 + u.value('鬼火易伤')) // 100
        adjusted = late.successor_damage(b, u, kind, amount, c)
        if adjusted is not None:
            return adjusted
    return amount


def attacked(b, c):
    """Call once for the entire landed attack, including zero damage (466)."""
    u = c.target
    if (_live(b, u) and b._current_attack(c, b.enemy(u), u) and not getattr(c, '_ghost_hit', False)
            and (not c.hit_muted or c.bypass or c.raw or c.damage) and _ghost(b, u)):
        c._ghost_hit = True
        step, limit = tail.MARKS[1569][2][3:5]
        u.effects['鬼火易伤'].value = min(limit, u.value('鬼火易伤') + step)
