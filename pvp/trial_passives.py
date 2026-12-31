"""Rule-five trial effects spanning multiple entries or the damage pipeline.

Ordinary move and soul subscribers remain in registry/trial_hooks. These are
the additional *queries* and notifications whose target may be a standard
member of an experimental team. In particular, querying a move never spends
anything, rolls RNG, or emits a ledger event.
"""
from . import soul_group_b, soul_group_b_special as team, soul_group_c, trial_souls
from .soul_group_b_early import team_cap  # shared by attack and elemental damage
from .soul_group_b_late import successor_used  # re-export for the use boundary


def invoke(b, u, phase, *args, allow_dead=False):
    resolve = getattr(trial_souls, 'get_hook', None)
    if u.trial_only and resolve and (hook := resolve(b, u, phase, allow_dead=allow_dead)):
        return hook(b, u, b.enemy(u), *args)


def carrier_leave(b, u, reason):
    from .soul_group_b_early import team_leave
    team_leave(b, u, reason)
    if b.rules_version>=11 and u.charges['伏尸损失']:
        b.party[u.side]['伏尸结转'] = u.charges.pop('伏尸损失')
    soul_group_c.carrier_leave(b, u, b.enemy(u), reason)


def extra_bonus(b, src, kind, direct):
    # C's clauses only modify the owner's direct packets. Keep the original
    # one-argument callbacks for otherwise unrelated damage bonuses.
    flags = (direct,) if src.soul in soul_group_c.MARKS else ()
    return invoke(b, src, 'extra_damage_bonus', kind, *flags) or 0


def capped_priorities(b, values):
    # Calculate both caps from the same snapshot (not the first capped result).
    caps = [invoke(b, b.front(s), 'priority_cap', values[s]) for s in (0, 1)]
    return tuple(min(value, caps[1-s]) if caps[1-s] is not None else value
                 for s, value in enumerate(values))


def landed(b, c):
    team.attacked(b, c)
    soul_group_c.marked_attack(b, c.target, c.user, c)
    trial_souls.original_star_hit(b, c.target, c.user, c)


def status_attempt(b, src, dst, status, chance):
    if src is not b.enemy(dst) or dst is not b.front(dst.side) or chance >= 1:
        return
    for p in b.members(dst.side):
        if (p is dst and p.soul == 2144) or (p.soul == 2038 and chance <= .5):
            invoke(b, p, 'status_attempt', status, chance)


def team_entry(b, entrant):
    for owner in b.members(entrant.side):
        if owner.soul == 849 and owner is not entrant:
            invoke(b, owner, 'team_entry', entrant, allow_dead=True)


def after_heal(b, target, gain):
    if target.memory['留魂之蛊']:
        for owner in b.members(1-target.side):
            if owner.soul == 1985:
                invoke(b, owner, 'after_heal', target, gain, allow_dead=True)


def team_after_turn(b, side):
    u = b.front(side)
    team.team_after_turn(b, u)
    if b.rules_version >= 11 and u.charges['失心迷阵']:
        from .soul_lanterns import maze
        maze(b, u)
    trial_souls.original_team_after_turn(b, u, b.enemy(u))
    for p in b.members(side):
        if b.rules_version >= 11 and p.soul == 1258 and p is not u and p.hp:
            p.memory['蓄力层'] = min(9,p.memory['蓄力层']+1)
        if p.soul == 1972 or (b.rules_version >= 11 and p.soul in (1605, 1920)):
            invoke(b, p, 'team_after_turn', allow_dead=True)


def enter(b, u):
    # Consume each queued effect once, on the actual entrant. An independent
    # reflection timer avoids overwriting a longer (or removable) skill.
    side = b.party[u.side]
    if b.rules_version >= 11:
        from .trial_reactions import grants
        grants(b, u, side)
        from .trial_rituals import receive
        receive(b,u)
        from .soul_variants import successor
        successor(b,u)
        if side.pop('狩杀补位',0):
            from .soul_lanterns import mark
            mark(b,b.enemy(u),u)
        from .soul_closing import successor as corpse_successor
        corpse_successor(b,u,side)
        if side.pop('极光封属',0):
            u.charges['封属'] += 1
        for name, turns in side.pop('预言传递',{}).items():
            if turns:
                b.inflict(b.enemy(u), u, name, turns)
        for key, n in side.pop('圣心交接', {}).items():
            b.change(u, n, (key,))
        from .soul_watchers import relay
        relay(b, u, side)
        from .trial_corona import recipient
        recipient(b,u,side)
    if b.rules_version >= 11 and side.pop('首招附加失效', 0):
        u.charges['首招附加失效'] = 1
    if side.pop('后继首招必先必中', 0):
        u.charges['首招必先必中'] = 1
    if b.rules_version >= 11 and ('多维一心' in side or '刹那天迁' in side):
        from .soul_ryze import successor
        successor(b, u)
    if turns := side.pop('后继余晖', 0):
        u.give('余晖弹控', turns, removable=False)
        b.note(u, f'余晖 · {turns} 回合反弹异常')
    if turns := side.pop('后继冰呪', 0):
        u.give('冰呪', turns, removable=False)
        b.note(u, f'冰呪 · {turns} 回合攻击必暴并穿透减伤')


def pending(b, dst, kind, amount, cast, event):
    """Shield and sharing are complete. Never charge survival on a zero packet."""
    if amount <= 0 or not dst.hp or dst is not b.front(dst.side):
        return amount
    if kind == '真实' and dst.soul == 1971:
        # Only a soul notification. Ordinary damage listeners cannot reduce it.
        invoke(b, dst, 'incoming_damage', kind, amount, cast)
    adjusted = invoke(b, dst, 'pending_damage', kind, amount, cast)
    if adjusted is None:
        return amount
    if type(adjusted) is not int or not 0 <= adjusted <= amount:
        raise ValueError('魂印扣血前调整值应为不超过原值的非负整数')
    if event and adjusted < amount:
        event['prevented'] = event.get('prevented', 0) + amount - adjusted
    return adjusted


def before_survival(b, src, dst, kind, loss, cast, *, lethal=False):
    if dst is b.enemy(src):
        # 428. Freeze the lethal verdict now. Only the threshold on a landed
        # attack waits for the target's own response (004/059, 2026-11-20).
        if b.rules_version >= 15 and src.soul == 2028:
            if not lethal:
                if kind == '攻击' and b._current_attack(cast, src, dst):
                    cast.xuan_pending_loss = loss
                else:
                    invoke(b, src, 'dealt_damage', kind, loss, cast)
        else:
            invoke(b, src, 'dealt_damage', kind, loss, cast)
    if b.rules_version >= 11 and dst.soul in (1711, 2018, 2074, 2103) and dst.hp and loss:
        invoke(b, dst, 'received', kind, loss, cast)
    if b.rules_version >= 11 and dst.soul == 2030 and dst.hp and kind == '真实':
        from .soul_wings import after_true
        after_true(b, dst, src)
    if b.rules_version >= 11 and dst.soul == 2050 and kind == '攻击' and src is b.enemy(dst):
        invoke(b, dst, 'after_strike', loss, allow_dead=True)
    if kind == '属性' and dst.hp and src is b.enemy(dst):
        invoke(b, dst, 'element_loss', loss)
    if not dst.hp and (dst.soul == 1017 or dst.soul in soul_group_b.MARKS
                       or (b.rules_version >= 6 and dst.soul == 2099)
                       or (b.rules_version >= 11 and dst.soul in (2030, 2100, 2108))):
        invoke(b, dst, 'survive_damage', kind, loss, cast, allow_dead=True)


def after_survival(b, dst, kind, loss):
    # 2059 borrows survival traits. Its order relative to native traits needs
    # a field example. Do not dispatch the other groups' earlier hooks twice.
    if dst.soul in (1919, 2059):
        invoke(b, dst, 'survive_damage', kind, loss, allow_dead=True)
