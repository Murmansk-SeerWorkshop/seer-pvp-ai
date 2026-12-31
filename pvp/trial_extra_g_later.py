"""SeerAPI 4c7b35c4 trial clauses, EIDs 1640–2031. The provider gates each cast."""
from .terms import status_name
from .trial_extra_g_common import inflict


CLAUSES = {
    1640: ('iconInherent', 'prepare', {34899: (), 38148: ()}),
    1665: ('iconHit', 'hit', {29188: (1, 20)}),
    1668: ('iconHit', 'hit', {38389: (10,)}),
    1689: ('iconHit', 'hit', {35071: (1, 1)}),
    1719: ('iconHit', ('hit', 'verdict'), {37812: (2, 50, 50)}),
    1726: ('iconHit', 'hit', {35375: (1, 2, 1)}),
    1827: ('iconHit', 'verdict', {37203: (1,)}),
    1857: ('iconHit', 'prepare', {36130: (50, 2), 38251: (80, 3)}),
    1863: ('iconHit', 'prepare', {37685: (5, 3)}),
    1877: ('iconHit', 'hit', {37304: (300, 300)}),
    1895: ('iconHit', 'hit', {28701: (300, 100, 23)}),
    1928: ('iconHit', 'hit', {36656: (4,)}),
    1978: ('iconHit', 'hit', {29246: (100, 7, 3)}),
    2031: ('iconHit', 'hit', {29255: (20, 30, 20, 7), 36850: (10, 20, 10, 29),
                             38389: (20, 29, 20, 20)}),
}


def prepare(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1640 and u.hp == u.maxhp:
        c.crit = True
        return True
    if eid == 1857:
        boost, threshold = args
        if any(n < threshold for n in v.pp.values()):
            boost *= 2
        c.power = c.power * (100 + boost) // 100
        return True
    if eid == 1863:
        # PP cost has already been paid, including for this fifth move.
        c.hits = args[0] + args[1] * sum(n < u.skills[s].pp for s, n in u.pp.items())
        return True
    return False


def _equalize_pp(b, unit, remaining):
    # Experimental reading of 2031: add actual changes per slot, including
    # increases. The engine caps each slot and owns the PP ledger.
    return sum(abs(b.pp(unit, remaining - n, (sid,)))
               for sid, n in unit.pp.items() if n != remaining)


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1665:
        # One roll, as for the living-slot counterpart 1669.
        fallen = b.fallen(u.side)
        double = b.chance(fallen * args[1] / 100)
        return b.change(u, args[0] * (2 if double else 1))
    if eid == 1668:
        # Skill 38389 has already equalized both sides' PP in the previous slot.
        amount = args[0] * sum(v.skills[s].pp - n for s, n in v.pp.items())
        if not amount:
            return False
        loss, unreceived = b.pink_result(u, v, amount, '固定')
        return bool(loss or (unreceived and b.damage(u, v, amount, '真实')))
    if eid == 1689 and not c.crit:
        restored = b.pp(u, args[0])
        lost = b.pp(v, -args[1])
        return bool(restored or lost)
    if eid == 1719:
        # 37812 is single-hit. Distinguish a finishing critical from a later
        # death at end of turn. Only the final verdict can grant the effect.
        c._trial_1719_finish = bool(c.crit and c.damage and not v.hp)
        return True
    if eid in (1726, 1928):
        # Read the condition before stealing, as for 37193. A blocked theft
        # does not make a boosted opponent eligible for the other branch.
        if not v.up:
            if eid == 1726:
                return b.change(v, -args[2])
            return bool(b.drain(u, v, v.maxhp // args[0]))
        stolen = b.steal(u, v)
        if stolen and eid == 1726:
            v.give('降先制', args[0], args[1], later=True)
        return stolen
    if eid == 1877:
        purged = b.purge(v)
        healed = b.heal(u, args[0])
        if purged:
            b.drain(u, v, args[1], '固定')
        return bool(purged or healed)
    if eid == 1895:
        loss, unreceived = b.pink_result(u, v, args[0], '固定', drain=True)
        if not unreceived:
            return bool(loss)
        return inflict(b, u, v, status_name(args[2]), chance=args[1] / 100)
    if eid == 1978:
        # Follow 36614's same-EID fallback even on an empty or blocked clear.
        cleared = b.clear_stages(v)
        if cleared and inflict(b, u, v, status_name(args[1]), chance=args[0] / 100):
            return True
        return bool(b.damage(u, v, u.maxhp // args[2], '百分比') or cleared)
    if eid == 2031:
        remaining = u.pp[c.pp_slot]
        own = _equalize_pp(b, u, remaining)
        foe = _equalize_pp(b, v, remaining)
        if foe >= args[0]:
            b.inflict(u, v, status_name(args[1]))
        if own >= args[2]:
            b.inflict(u, v, status_name(args[3]))
        return bool(own or foe)
    return False


def verdict(b, c, eid, args, ko):
    if eid == 1719:
        finishing_crit = c.__dict__.pop('_trial_1719_finish', None)
        if ko and finishing_crit is not None:
            bonus = args[1] + (args[2] if finishing_crit else 0)
            c.user.give('增伤', args[0], bonus / 100, later=True)
            return True
    if eid == 1827 and ko:
        # Same EID as 37511. The opposing party keeps this across replacement.
        b.party[c.target.side]['下一属性无效'] = args[0]
        return True
    return False
