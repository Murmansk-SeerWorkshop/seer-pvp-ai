"""Rule 5 group L. Use the same form and layer counters as souls 2059, 2121 and 2172."""
from .terms import status_name


def _apply(b, u, v, name):
    before = v.status.get('星赐')
    return b.inflict(u, v, name) and v.status.get('星赐') == before


def _judgment(v, amount):
    # Glossary 547. Reaching the cap of three does not count as overflow.
    total = v.memory['荣光之裁'] + amount
    v.memory['荣光之裁'] = min(3, total)
    return total > 3


def _form_effect(b, u, v, eid):
    # 478/479. The base text, skill text and glossary agree on 怒威 (not
    # the 忿威 variant found only in the formatting override).
    gentle = u.charges['怀生菩怜态']
    if not gentle and not u.charges['拒赦怒威态']:
        return False
    status = '疲惫' if gentle else '害怕'
    if eid == 2409:
        return _apply(b, u, v, status)
    # 310. No new status application. Both benefits are independent of
    # whether there was an existing status to convert.
    converted = b.convert_status(v, status)
    if gentle:
        gain = v.shield*99//100
        u.shield += gain
        return bool(converted or gain)
    if v.hp:
        v.give('受疗降低', 1, 99)
        return True
    return converted


def _shadow(b, c):
    # 2626 is inherent. Snapshot the seal before the formula on successful
    # attacks. Only a use without preparation (e.g. a miss) needs the fallback.
    from .move_rules import locked

    v = c.target
    if getattr(c, '_trial_2626_checked', False) or not v.hp:
        return False
    c._trial_2626_checked = True
    party = b.party[v.side]
    if (v.value('封属') or v.charges['封属'] or locked(v) or v.value('技能无效')
            or v.charges['技能无效'] or party.get('下一属性无效')
            or party.get('全队封属截止', 0) >= b.turn):
        return b.override_element(v, '暗影')
    return False


def prepare(b, c, eid, args) -> bool:
    return eid == 2626 and _shadow(b, c)


def used(b, u, v, sid, eid, args, c) -> bool:
    if eid == 2626:
        return c.id == sid and _shadow(b, c)
    # Soul 2121 has already spent its layers. Expire the target immediately,
    # before another grant could restore the count and revive the seal.
    if (eid != 2551 or not c.move.attack or c.bonus or c.invalid or c.missed
            or not _thunder_active(u, sid) or u.soul != 1260):
        return False
    # The original 1260 can equip 38473 but has no lightning callback.
    # Apply 546 only to this skill's grant, under the same attack gate as 2121.
    count = u.charges['神圣之霆']
    if count < 6:
        del u.charges['神圣之霆']
        _end_thunder(u)
    if v.hp:
        hits = sum(_apply(b, u, v, '麻痹') for _ in range(count))
        if hits:
            u.memory['神圣之霆增量'] = min(5, u.memory['神圣之霆增量'] + hits)
        if hits < count:
            _judgment(v, count-hits)
    return bool(count < 6 or v.hp)


def verdict(b, c, eid, args, ko) -> bool:
    if not ko or c.target.hp:
        return False
    if eid == 2551:
        # 546. The attack's old layers have already been spent by soul 2121.
        # A new KO replaces the old target. Departure clears all four fields.
        u = c.user
        layers = min(6, u.charges['神圣之霆'] + 1 + u.memory['神圣之霆增量'])
        u.charges['神圣之霆'] = layers
        u.charges['圣鸣净界来源'] = c.id
        u.charges['圣鸣净界下限'] = layers
        u.charges.pop('圣鸣净界目标', None)
        u.charges.pop('圣鸣净界登场', None)
        return True
    if eid == 2629:
        # 602 has its own counter. The cap in 601 applies only to 天机.
        c.user.charges['洞天机'] += args[0]
        return True
    return False


def _end_thunder(u):
    for key in ('圣鸣净界来源', '圣鸣净界下限', '圣鸣净界目标', '圣鸣净界登场'):
        u.charges.pop(key, None)


def _thunder_active(u, sid):
    if u.charges['圣鸣净界来源'] != sid:
        return False
    if u.charges['神圣之霆'] < u.charges['圣鸣净界下限']:
        _end_thunder(u)
        return False
    return True


def enemy_entry(b, u, v, sid, eid, args) -> bool:
    if not _thunder_active(u, sid):
        return False
    if u.charges['圣鸣净界目标']:
        if (u.charges['圣鸣净界目标'], u.charges['圣鸣净界登场']) != (v.slot + 1, v.entries):
            _end_thunder(u)
        return False
    u.charges['圣鸣净界目标'] = v.slot + 1
    u.charges['圣鸣净界登场'] = v.entries
    return True


def opponent_use(b, u, v, sid, eid, args, c) -> bool:
    if (not _thunder_active(u, sid) or u.charges['圣鸣净界目标'] != v.slot + 1
            or u.charges['圣鸣净界登场'] != v.entries or c.move.attack
            or v.charges['首招附加失效'] or v.value('属性命中失效')):
        return False
    # The current use spends this single charge in Battle._execute. Do not
    # overwrite a timed seal or suppress an attack on a subsequent action.
    v.charges['首招附加失效'] = 1
    return True


def hit(b, c, eid, args) -> bool:
    u, v = c.user, c.target
    if eid in (2409, 2410):
        return _form_effect(b, u, v, eid)
    if eid == 2413 and all(u.pp[sid] < m.pp for sid, m in u.skills.items()):
        b.pp(u, 99)
        b.inflict(u, v, status_name(args[0]))
        return True
    if eid == 2414 and c.damage < args[0]:
        return bool(b.heal(u, u.maxhp*args[1]//100))
    if eid == 2550:
        if _judgment(v, args[0]):
            u.give('必暴', args[1], later=True)
        return True
    if eid == 2565:
        drops = {key: -n for key, n in u.stages.items() if n < 0}
        if not drops:
            return b.purge(v)
        if getattr(c, 'executor', False):
            b.purge(v)
        # As in 1856, add the matching positive levels without removing drops.
        changed = False
        for key, n in drops.items():
            changed |= b.change(u, n, (key,))
        return changed
    if eid == 2625:
        if b.reverse_up(v):
            b.purge(v)
            return True
        if b.clear_stages(v):
            v.charges['封攻'] = args[0]
            return True
    if eid == 2630:
        # 2026-12-04. Active recovery after reflection, before defeat.
        gained = b._recover(u, c.damage*args[0]//100, skill=True, lethal=not u.hp and b.pending_cast_valid(c))
        if gained and 0 < v.hp*100 < v.maxhp*args[1]:
            b.damage(u, v, gained*args[2]//100, '百分比')
        return bool(gained)
    return False
