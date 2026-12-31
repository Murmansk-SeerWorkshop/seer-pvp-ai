"""Rule 5 trial clauses for defeat, party members and the next entrant."""
from .terms import status_name


CASES = {
    69: {28383: (5,)},
    587: {33755: (3, 500), 37559: (3, 500)},
    897: {33756: (1, 50), 36670: (1, 50)},
    1101: {38523: (100, 3, 1)},
    1147: {38539: ()},
    1299: {25898: ()},
    1306: {31582: ()},
    1307: {31582: (100,)},
    1381: {35842: (2,)},
    1702: {28583: (300,), 38163: (200,)},
    2017: {37913: ()},
}
PHASES = {
    587: ('hit', 'defeated'),
    897: 'verdict',
    1101: ('hit', 'missed'),
    1147: 'verdict',
    1299: ('hit', 'opponent_use', 'opponent_used'),
    1307: 'verdict',
    2017: 'verdict',
}


def inflict(b, u, v, percent, code):
    # Glossary 319. Like trial_effects._applied, distinguish conversion to
    # 星赐 from an applied control that may immediately start evolving.
    before = v.status.get('星赐')
    return (b.inflict(u, v, status_name(code), chance=percent/100)
            and v.status.get('星赐') == before)


def _bench(b, member):
    return (p for p in b.teams[member.side] if p is not b.front(member.side)
            and p.hp and not p.memory['消逝'])


def _heal_bench(b, u, amount):
    return bool(sum(b.heal(p, amount) for p in _bench(b, u)))


def _lose_hp(b, u, v, amount):
    if v.hp <= 1:
        return False
    before = v.hp
    b.set_hp(v, max(1, before-amount), '扣除体力', src=u)
    return v.hp < before


def _hurt_bench(b, u, v, *, unplayed=False):
    # 1306 specifies 未出场, while 1299 includes all living 不在场 members.
    changed = False
    for p in _bench(b, v):
        if not unplayed or not p.entries:
            if b.rules_version >= 15:
                changed |= bool(b.damage(u, p, 100, '真实', reason='场下扣除体力'))
            else:
                changed |= _lose_hp(b, u, p, 100)
    return changed


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 69:
        # The item phase precedes skill hits. The five affected turns start next turn.
        v.give('体力药剂反转', args[0], later=True)
    elif eid == 587:
        u.give('被击败扣血', args[0], c.id, missed_window=v.acted)
    elif eid == 1101:
        if not v.hp or not b.chance(args[0]/100):
            return False
        b.ko(u, v, instant=True)  # Glossary 354, including the usual survival checks.
    elif eid == 1299:
        u.give('轮回之狱', 3, c.id, later=v.acted)
    elif eid == 1306:
        return c.damage < 350 and _hurt_bench(b, u, v, unplayed=True)
    elif eid == 1381:
        if not b.purge(v):
            return False
        u.give('弹控', args[0], missed_window=v.acted)
    elif eid == 1702:
        # Same EID as 37352. field_rules.transfer excludes expulsion and KO.
        u.marks['星祈'] = args[0]
    else:
        return False
    return True


def verdict(b, c, eid, args, ko):
    u, v = c.user, c.target
    if ko:
        if (eid == 2017 and not v.hp and not v.reserve and not v.temp['主动退场']
                and v is b.enemy(u) and not b.party[v.side].get('后继失先')):
            # As in 38538, Battle.enter consumes this on the losing side.
            b.party[v.side]['后继失先'] = True
            return True
    elif eid == 897:
        # Glossary 332. Both reviewed skills grant exactly one separate 50% reduction.
        if u.charges['减半'] < args[0]:
            u.charges['减半'] = args[0]
            return True
    elif eid == 1147:
        return bool(b.clear_stages(v))
    elif eid == 1307:
        return _heal_bench(b, u, args[0])
    return False


def _armed(u, sid, key):
    return sid in u.skills and u.value(key) == sid


def defeated(b, u, v, sid, eid, args):
    if (eid != 587 or sid not in u.skills or u.due_value('被击败扣血') != sid or u.hp or u.reserve
            or u.temp['主动退场'] or u.temp['不触发遗愿'] or u.memory['消逝']
            or u is not b.front(u.side) or v is not b.enemy(u)):
        return False
    u.consume_due('被击败扣血')
    return _lose_hp(b, u, v, args[1])


def _current(b, c, user, target):
    return (not c.bonus and c.user is user and c.target is target and c.id in user.skills
            and c.move.attack == user.skills[c.id].attack
            and user is b.front(user.side) and target is b.enemy(user)
            and c.user_entry == user.entries and c.target_entry == target.entries)


def missed(b, u, v, sid, eid, args, c):
    # 1101 explicitly branches on a miss of this skill. An invalidated move,
    # a muted hit clause and a forced hit cannot also take its miss branch.
    if (eid != 1101 or c.id != sid or not c.missed or c.invalid or c.hit_muted
            or c.bypass or not u.hp or not _current(b, c, u, v)):
        return False
    _, count, stages = args
    b.set_hp(u, 0, '归零', src=u, reason='极度·冰点未命中')
    b.pp(v, -99, b.rng.sample(list(v.pp), min(count, len(v.pp))))
    b.change(v, -stages)
    return True


def opponent_use(b, u, v, sid, eid, args, c):
    # Glossary 476 places use before hit and damage checks.
    return (eid == 1299 and _armed(u, sid, '轮回之狱') and not c.move.attack
            and _current(b, c, v, u) and _heal_bench(b, u, 100))


def opponent_used(b, u, v, sid, eid, args, c):
    # Glossary 598 also defines the damage of a missed/invalid attack as 0.
    return (eid == 1299 and _armed(u, sid, '轮回之狱') and c.move.attack
            and _current(b, c, v, u) and c.damage < 300 and _hurt_bench(b, u, v))
