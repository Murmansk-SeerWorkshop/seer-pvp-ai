"""Secondary events for explicitly reviewed, equipped clauses of trial owners.

Each effect owns its activation marker. Merely equipping a skill never implies
that its hit clause or an ongoing effect is active. Primary hit/prepare rules
stay in trial_effects, and existing soul phases keep their original signatures.
"""
from math import isfinite

from . import trial_souls

_DEPARTING = frozenset(('leave', 'defeated'))
_OWN_CAST = frozenset(('use', 'after_ko', 'used', 'after_attack', 'missed', 'damage_bonus', 'before_damage'))
_ENEMY_CAST = frozenset(('before_opponent_damage', 'opponent_use', 'opponent_used', 'on_attack'))
# Only these new soul interfaces share the secondary skill event payload.
# Used, opponent_used, after_attack and all primary clocks already have hooks.
_SOUL_EVENTS = frozenset(('status_removed', 'opponent_use', 'on_attack', 'incoming_damage', 'shield_broken',
                          'boosts_cleared', 'purged', 'status_immunity', 'enemy_entry',
                          'action_end', 'leave', 'missed', 'damage_bonus'))
_NAMES = {
    'before_opponent_damage': '对手攻击伤害前', 'after_damage': '受到伤害后', 'reflect_status': '反弹异常', 'after_ko': '击败后', 'allow_zero_pp': '零次数可用', 'use': '用招时',
    'enemy_heal': '对手恢复后', 'segment_hit': '分段命中', 'status_removed': '异常移除',
    'enter': '登场', 'start': '回合开始', 'finish': '战斗阶段结束', 'turn_end': '回合结束',
    'after_turn': '回合结束后', 'leave': '离场', 'action_end': '行动结束', 'defeated': '阵亡',
    'enemy_entry': '对手登场', 'used': '出招后', 'missed': '未命中', 'after_attack': '造成攻击伤害后',
    'on_attack': '受到攻击', 'opponent_use': '对手用招时', 'opponent_used': '对手用招后',
    'before_damage': '伤害计算前', 'before_guard': '抵挡前减伤', 'lethal_damage': '致死伤害',
    'damage_bonus': '攻击增伤', 'incoming_damage': '受到伤害时', 'shield_broken': '护盾或护罩消失',
    'boosts_cleared': '强化被消除', 'purged': '回合效果被消除', 'status_immunity': '免疫异常',
}


def eligible(b, u, phase):
    return (b.rules_version >= 5 and b.experimental and u.trial_only
            and (u.hp or phase in _DEPARTING) and u is b.front(u.side)
            and (phase != 'defeated' or not u.hp))


def _valid(b, u, v, phase, args):
    if phase in _OWN_CAST or phase in _ENEMY_CAST:
        c, = args
        user, target = (u, v) if phase in _OWN_CAST else (v, u)
        if (c.bonus or c.user is not user or c.target is not target
                or c.user_entry != user.entries or c.target_entry != target.entries):
            return False
        if phase == 'before_opponent_damage':
            return b._current_attack(c, user, target) and not c.segment
        if phase == 'after_ko':
            return not (c.invalid or c.missed or c.interrupted or v.hp or v.reserve or v.temp['主动退场'])
        if phase == 'missed':
            return c.missed and not c.invalid
        if phase == 'before_damage':
            return b._current_attack(c, u, v) and not c.segment and c.id in u.skills
        if phase in ('after_attack', 'on_attack', 'damage_bonus'):
            return b._current_attack(c, user, target) and (phase != 'after_attack' or c.damage > 0)
    elif phase == 'segment_hit':
        c, index = args
        if type(index) is not int or index < 0:
            return False
        valid_segment = (c.segment == 0 and index < c.hits if b.rules_version >= 15
                         else c.segment == index)
        return valid_segment and b._current_attack(c, u, v) and c.id in u.skills
    elif phase == 'lethal_damage':
        kind, amount, c = args
        return (kind in ('攻击', '固定', '百分比', '属性', '真实') and type(amount) is int
                and amount >= u.hp > 0 and (not c or not c.bonus))
    elif phase in ('incoming_damage', 'before_guard'):
        kind, amount, c = args
        return (kind in ('攻击', '固定', '百分比', '属性') and type(amount) is int and amount > 0
                and (not c or not c.bonus))
    elif phase in ('purged', 'boosts_cleared'):
        return isinstance(args[0], dict) and bool(args[0])
    return True


def _listeners(b, u, phase):
    from .trial_effects import listeners

    resolve = getattr(trial_souls, 'get_hook', None)
    if phase in _SOUL_EVENTS and resolve:
        handler = resolve(b, u, phase, allow_dead=phase == 'leave')
        if handler:
            yield None, None, handler
    for sid, extra in listeners(u, phase, b.rules_version):
        yield sid, extra, extra.callback


def dispatch(b, u, phase, *payload):
    """Chain adjustments in slot/row order and short-circuit after a change of front.

    At most one instance of an owner/source/row may be reacting to the same
    event recursively. Different listeners and the other side still run.
    No active dispatch state survives a callback, including a failed callback.
    """
    if phase not in _NAMES or not eligible(b, u, phase):
        return
    v = b.enemy(u)
    if not _valid(b, u, v, phase, payload):
        return
    entry, enemy_entry = u.entries, v.entries
    incoming = phase in ('incoming_damage', 'before_guard', 'lethal_damage')
    additive = phase == 'damage_bonus'
    amount = payload[1] if incoming else 0
    called = False
    stack = getattr(b, '_trial_stack', ())
    for sid, extra, callback in _listeners(b, u, phase):
        if (not eligible(b, u, phase) or u.entries != entry or v is not b.enemy(u)
                or v.entries != enemy_entry or (incoming and not amount)
                or (phase == 'lethal_damage' and amount < u.hp)):
            break
        key = (id(u), entry, phase, sid, extra.eid if extra else u.soul)
        if key in stack:
            continue
        args = (payload[0], amount, payload[2]) if incoming else payload
        if extra:
            args = (sid, extra.eid, extra.args, *args)
        b._trial_stack = (*stack, key)
        try:
            value = callback(b, u, v, *args)
        finally:
            if stack:
                b._trial_stack = stack
            else:
                del b._trial_stack
        if not extra and value is None:
            continue
        called = True
        if phase == 'allow_zero_pp':
            if value:
                return True  # Legal-action queries never change the ledger.
            continue
        if additive:
            if type(value) not in (int, float) or not isfinite(value) or value < 0:
                raise ValueError('试验增伤比例应为非负有限值')
            amount += value
            continue  # Pure query. Never write the ledger while previewing a formula.
        if incoming:
            if type(value) is not int or value < 0:
                raise ValueError('试验伤害调整应返回非负整数')
            if phase == 'lethal_damage' and value > amount:
                raise ValueError('致死处理不得增加伤害')
            triggered = value != amount
            amount = value
        else:
            triggered = bool(value)
        if extra and triggered and b.ledger is not None:
            b.ledger.rule(b, u, '试验·' + _NAMES[phase], True, source_skill=sid,
                          seerapi=[dict(effect_id=extra.eid, args=list(extra.args))])
        if phase == 'reflect_status' and triggered:
            return True
    if called and (incoming or additive):
        return amount
