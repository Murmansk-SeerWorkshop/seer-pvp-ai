"""Cast identity and field-slot timers shared by trial groups C and I."""
from dataclasses import replace

from .oracle import draw as draw_statuses
from .state import CONTROL


def actual_cast(c, user, target):
    if (c is None or c.bonus or c.user is not user or c.target is not target
            or c.user_entry != user.entries or c.target_entry != target.entries):
        return False
    learned = user.skills.get(c.id)
    # EID 696 and soul 2059 can replace the per-cast move during prepare.
    # The attack category, power and all other learned fields remain fixed.
    if learned is None:
        return False
    return c.move is learned or c.move == replace(learned, crit=c.move.crit, element=c.move.element)


def acted(u):
    # step() sets acted after execute(), but a real use already spent the action.
    return u.acted or bool(u.temp['使用技能'])


def key(sid, eid):
    return f'试验反制·{sid}·{eid}'


def attack_charge(u, v, marker, c):
    """Glossary 598. Apply one charge across all segments of this attack only."""
    # The engine creates a distinct Cast per segment. The use count instead
    # increments once before them all, and reset_turn clears the cached value.
    use = (u.entries, v.slot, v.entries, v.temp['使用技能'], c.id)
    previous, value = u.temp.get(marker, (None, 0))
    if previous != use:
        value = u.charges.pop(marker, 0)
        if value and v.temp['使用技能']:
            u.temp[marker] = use, value
    return value


def arm(b, u, sid, eid, duration, *, later=False):
    if not u.hp or b.front(u.side) is not u:
        return False
    u.give(key(sid, eid), duration, sid, later=later)
    return True


def active(b, u, sid, eid):
    return bool(u.hp and b.front(u.side) is u and u.value(key(sid, eid)) == sid)


def applied(b, u, v, name, percent=100, turns=1, *, later=False, on_trigger=None):
    # Glossary 319. Conversion to 星赐 does not extend the requested ailment.
    before = v.status.get(name, 0)
    return (b.inflict(u, v, name, turns, chance=percent/100, later=later, on_trigger=on_trigger)
            and v.status.get(name, 0) > before)


def random_pair(b, u, v, pool, count, *, later=True):
    """Draw before either attempt. Immunity never grants a replacement draw."""
    # Delay lost actions only. Periodic statuses have their own tick in deadline().
    results = [applied(b, u, v, name, later=later and (name in CONTROL or name == '臣服'))
               for name in draw_statuses(b, u, pool, count)]
    return any(results)
