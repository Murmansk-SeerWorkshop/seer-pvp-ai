"""Rules-5 trial clauses for 3407, 4942 and 4947 (SeerAPI 4c7b35c4)."""
from .trial_extra_k_basics import _heal_bench, inflict


CASES = {
    2478: {38407: (100, 0)},
    2480: {38408: (3,)},
    2483: {38408: (1, 30)},
    2484: {38408: ()},
    2486: {38408: (1, 100)},
    2487: {38409: ()},
    2532: {29444: (260, 260, 100)},
    2567: {29445: (3,)},
    2568: {38522: (1,)},
    2574: {38541: (3,)},
}
PHASES = {2484: 'priority', 2486: 'prepare', 2487: 'verdict'}


def priority(b, u, mid, eid, args):
    return len(b.enemy(u).status) if eid == 2484 and mid == 38408 else 0


def prepare(b, c, eid, args):
    if eid != 2486 or not c.target.status:
        return False
    step, percent = args
    # Glossary 325. The extra increase is an independent factor, evaluated
    # before direct damage. The later hit clauses read the then-current count.
    c.multiplier *= 1 + (len(c.target.status)//step)*percent/100
    return True


def verdict(b, c, eid, args, ko):
    if eid != 2487 or ko:
        return False
    # Glossaries 519/520. Reuse soul 2093's counters for this stay.
    layers = c.user.charges
    left, right = layers['九劫之痕'], layers['百炼之炎']
    if left == right:
        return False
    # Integer layers, rounding of an odd total still needs field evidence.
    layers['九劫之痕'] = layers['百炼之炎'] = (left+right)//2
    return True


def _bench_drain(b, u, v, step, amount, cap):
    # Same EID as 38485 in armor.hit. Recover only the amount taken.
    total = b.party[u.side].get('场下受伤', 0)
    taken = min(total//step*amount, v.maxhp*cap//100, v.hp)
    if not taken:
        return False
    taken = b.siphon_hp(u, v, taken, legacy_kind='扣除体力')
    if b.rules_version < 15 and not v.hp:
        b.blessing(v)
    if not taken:
        return False
    _heal_bench(b, u, taken)
    return True


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 2478 and u.hp < v.hp:
        return inflict(b, u, v, *args)
    if eid == 2480 and not v.status:
        return bool(b.pp(u, args[0]))
    if eid == 2483 and v.status:
        steps = len(v.status)//args[0]
        return bool(b.damage(u, v, v.maxhp*steps*args[1]//100, '百分比'))
    if eid == 2532:
        return _bench_drain(b, u, v, *args)
    if eid == 2567:
        # 4942's only soul (2141) consumes this marker at attack preparation.
        u.give('冰呪', args[0], removable=False)
        return True
    if eid == 2568:
        reversed_keys = b.reverse_down(u)
        if any(u.stages[key] > 0 for key in reversed_keys):
            v.charges['封属'] = args[0]
            return True
    if eid == 2574:
        # Same party-wide window as 38538 in thunder.hit.
        for party in b.party:
            party['隔绝'] = b.turn+args[0]-1
        return True
    return False
