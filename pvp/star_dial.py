"""星辰万象·天启星魂. SeerAPI 1879/2272, terms 265, 276, 278, 438, 441."""

from dataclasses import replace

from .state import is_control
from .terms import references, trigger_tag


def talent_power(iv):
    """1470. Apply the five observed IV bands, not the base panel value."""
    return 100 + 20 * sum(iv >= point for point in (11, 21, 26, 31))


def form(b, u, move):
    """13745 and 13746 share the command, accuracy, PP, hit clauses and slot."""
    if (
        b.rules_version < 11
        or not b.experimental
        or move.id != 28810
        or u.uid != 4677
        or u.skills.get(move.id) is not move
        or trigger_tag(2210) != 'iconInherent'
        or references()['skills'].get('28810', [])[:1] != [[2210, []]]
    ):
        return move
    physical, special = '星赐' in u.status, '星哲' in u.status
    if physical == special:
        return move
    return replace(move, attack=True, special=special, element=u.element, power=talent_power(u.iv), crit=0.0625)


def awaken(b, u):
    b.cleanse(u)
    difference = u.stat('atk') - u.stat('spa')
    if difference:
        # A self-application that still checks the active team's immunity.
        b.inflict(u, u, '星赐' if difference > 0 else '星哲', 2, from_field=True)
    b.note(u, '进行星启')


def enter(b, u, v):
    awaken(b, u)
    if u.memory['星盘回返']:
        u.give('免攻', 1, removable=False)


def start(b, u, v):
    if u.memory['星盘回返']:
        u.give('免攻', 1, removable=False)


def blocks_status(b, u, v, name):
    blessed, wise = '星赐' in u.status, '星哲' in u.status
    return (
        (blessed and name == '疲惫') or (wise and name == '害怕') or (blessed and wise and is_control(b, name))
    )


def used(b, c):
    u, v = c.user, c.target
    if (
        not c.bonus
        and c.move.attack
        and not c.move.special
        and u.hp
        and v.hp
        and b.enemy(u) is v
        and v.entries == c.target_entry
    ):
        b.drain(u, v, (v.stat('def') + v.stat('spd')) * 30 // 100, skill=False)


def removed(b, u, v, status, reason):
    # Only a natural debit advances the clock. A refresh or cleanse is silent.
    if reason == '到期' and not u.memory['星盘回返'] and not u.temp['已执行回返']:
        u.temp['星盘待转'] = 1
        return True
    return False


def incoming(b, u, v, kind, amount, c):
    if kind in ('攻击', '固定', '百分比') and u.charges['星盘减伤回合'] == b.turn:
        return amount // 100
    return amount


def end(b, u, v):
    if u.charges['星盘减伤回合'] == b.turn:
        u.temp['星启待触发'] = 1
        if v.hp and v.pp:
            b.pp(v, -99, (b.rng.choice(list(v.pp)),))


def after(b, u, v):
    if u.temp.pop('星盘待转', 0) and not u.memory['星盘回返']:
        dial = min(12, u.memory['星盘'] + 1)
        u.memory['星盘'] = dial
        u.charges['星盘减伤回合'] = b.turn + 1
        if dial == 12:
            u.memory['星盘回返'] = 1
        b.note(u, f'转动星盘至 {dial} 刻')
    if u.temp.pop('星启待触发', 0):
        awaken(b, u)


def returning(b, u):
    # The extra action does not depend on a selected skill or a successful hit.
    if (
        not u.hp
        or u.soul != 1879
        or u.uid != 4677
        or not u.memory['星盘回返']
        or not u.memory['星盘']
        or u.temp['已执行回返']
        or not b.enemy(u).hp
    ):
        return
    u.temp['已执行回返'] = 1
    u.memory['星盘'] -= 1
    if not u.memory['星盘']:
        u.memory.pop('星盘回返', None)
    b.element_damage(u, b.enemy(u), 120, '神秘轮回', reason='覆宙星回')
    b.note(u, f"覆宙星回，剩余 {u.memory['星盘']} 刻")


def dial_drain(b, c, per_mark):
    u, v = c.user, c.target
    amount = u.memory['星盘'] * per_mark
    if not amount or not v.hp:
        return False
    if not u.memory['星盘回返']:
        return bool(b.drain(u, v, amount))
    loss = b.siphon_hp(u, v, amount, reason='星澜')
    b.heal(u, loss)
    return bool(loss)


HOOKS = dict(
    enter=enter,
    start=start,
    used=used,
    blocks_status=blocks_status,
    status_removed=removed,
    incoming_damage=incoming,
    turn_end=end,
    after_turn=after,
)
