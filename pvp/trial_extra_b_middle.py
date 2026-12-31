"""Reviewed B clauses 561–957, using the SeerAPI 4c7b35c4 trial signatures."""
from .oracle import draw as draw_statuses
from .catalog import STAGES, effectiveness
from .peak_terms import stage_change
from .state import CONTROL, WEAK
from .terms import status_name
from .trial_extra_a_common import inflict


CLAUSES = {
    561: ('iconHit', 'hit', {37558: ()}),
    593: ('iconHit', 'hit', {33403: (0, 0, 50)}),
    609: ('iconHit', 'prepare', {16688: (7,)}),
    616: ('iconInherent', 'priority', {23836: (3, 2)}),
    640: ('iconHit', 'hit', {37646: (50, 7, 2)}),
    656: ('iconHit', 'hit', {16400: (45, 1), 35843: (30, 3)}),
    705: ('iconHit', 'hit', {23836: ()}),
    763: ('iconHit', 'hit', {30753: (1, 0, 0, 0, 1, 0)}),
    786: ('iconHit', 'hit', {24507: (2,), 30814: (2,), 31845: (1,),
                             35812: (1,), 37220: (1,), 37554: (1,)}),
    808: ('iconHit', 'hit', {30952: (80,)}),
    831: ('iconHit', 'hit', {33460: (30,), 38147: (20,)}),
    957: ('iconHit', 'hit', {37643: (1, 7, 1)}),
}

# Same EID and pool as 36134 in tide.hit. Draw distinct kinds before attempting
# any of them, so an immunity or reflection never grants a replacement draw.
_STATUS_POOL = (*CONTROL, *sorted(WEAK))


def priority(b, u, mid, eid, args):
    if eid == 616 and 0 < u.hp*args[0] < u.maxhp:
        return args[1]
    return 0


def prepare(b, c, eid, args):
    # Glossary 324 changes power before damage, not the final multiplier.
    if eid == 609 and status_name(args[0]) in c.target.status:
        c.power *= 2
        return True
    return False


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 561 and c.first:
        # Same EID as 22745. Battle._execute checks this after the opposing
        # skill, before the KO verdict. The grant never rolls into next turn.
        u.give('堕世', 1)
        return True
    if eid in (593, 831):
        # 593 uses the owner selector followed by the stat index (攻击 through 特防).
        base = (v if args[0] else u).stat(STAGES[args[1]]) if eid == 593 else u.maxhp
        return bool(b.damage(u, v, base*args[-1]//100, '百分比'))
    if eid == 640:
        chance = args[0]*(2 if effectiveness(v.element, u.element) > 1 else 1)
        return inflict(b, u, v, status_name(args[1]), turns=args[2], chance=chance/100)
    if eid == 656 and b.chance(args[0]/100):
        ids = b.rng.sample(list(v.pp), min(args[1], len(v.pp)))
        return bool(b.pp(v, -99, ids))
    if eid == 705 and u.hp and v.hp and u.hp != v.hp:
        mine, theirs = v.hp, u.hp
        b.set_hp(u, mine, '交换体力')
        b.set_hp(v, theirs, '交换体力', src=u)
        return True
    if eid == 763 and not u.up:
        return b.change(u, *stage_change(args))
    if eid == 786 and v.hp:
        applied = False
        for status in draw_statuses(b, u, _STATUS_POOL, args[0]):
            applied |= inflict(b, u, v, status)
        return applied
    if eid == 808 and u.up:
        return bool(b.damage(u, v, u.up*args[0], '固定'))
    if eid == 957:
        lowered = b.change(v, -args[0])
        raised = status_name(args[1]) in v.status and b.change(u, args[2])
        return lowered or raised
    return False
