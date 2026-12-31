"""Rule 5 trial hits in group E, effect IDs 1092–1368."""
from .catalog import STAGES
from .terms import status_name
from .trial_extra_e_common import applied, feedback


CASES = {
    1092: {38162: (28, 2)},
    1110: {38382: (1,)},
    1135: {25513: (2,), 37093: (2,)},
    1137: {31404: (2, 3)},
    1168: {29350: (1,)},
    1189: {30854: (300,)},
    1192: {37093: ()},
    1215: {34904: (1,)},
    1222: {31142: (2,), 36653: (2,)},
    1229: {38407: (3,)},
    1273: {31478: (3,), 37647: (3,)},
    1298: {31577: ()},
    1316: {31580: (3, 1), 35390: (3, 1)},
    1323: {32665: (50,), 37357: (100,)},
    1356: {33693: (3,), 35811: (3,)},
    1359: {27926: (1,)},
    1368: {35439: (1,)},
}


def hit(b, c, eid, args):
    """The caller checks the learnset, signature and hit gates before dispatch."""
    u, v = c.user, c.target
    if eid == 1092 and not c.first:
        # The fallback is nested under 后出手 in the source's formatted text.
        if applied(b, u, v, status_name(args[0])):
            return True
        return bool(b.damage(u, v, u.hp//args[1], '百分比'))
    if eid == 1110:
        if not b.reverse_up(v):
            return bool(b.clear_stages(v))
        v.charges['封属'] = args[0]
        return True
    if eid == 1135 and u.hp*args[0] < u.maxhp:
        # 1135 and 1323 provisionally mirror 2528's actual recovery basis.
        gain = b.heal(u, u.maxhp)
        if gain:
            b.damage(u, v, gain, '固定')
        return bool(gain)
    if eid == 1137 and u.hp*args[0] < u.maxhp:
        return bool(b.drain(u, v, v.maxhp//args[1]))
    if eid == 1168:
        return b.change(u, args[0]*(2 if u.status or v.status else 1))
    if eid == 1189 and not c.first:
        return bool(b.drain(u, v, args[0], '固定'))
    if eid in (1192, 1359):
        cleared, transferred = feedback(b, u, v)
        if transferred and eid == 1359:
            b.change(u, args[0])
        return cleared
    if eid in (1215, 1368):
        if not b.clear_shield(v):
            return False
        if eid == 1215:
            b.change(v, -args[0]*(2 if u.hp < v.hp else 1))
        else:
            v.give('技能无效', args[0], later=True)
        return True
    if eid == 1222 and c.first:
        ids = b.rng.sample(list(v.pp), min(args[0], len(v.pp)))
        return bool(b.pp(v, -99, ids))
    if eid == 1229 and u.hp > v.hp:
        return bool(b.damage(u, v, u.hp//args[0], '百分比'))
    if eid == 1273 and u.hp == u.maxhp:
        return bool(b.damage(u, v, u.maxhp//args[0], '百分比'))
    if eid == 1298 and b.clear_stages(v):
        slots = b.choices(v.side)
        if slots:
            target = b.teams[v.side][b.rng.choice(slots)]
            if b.rules_version >= 15:
                b.damage(u, target, target.maxhp // 4, '真实', reason='消强扣除场下体力')
            else:
                b.set_hp(target, max(1, target.hp-target.maxhp//4), '扣除体力', src=u)
        return True
    if eid == 1316 and c.first:
        return b.change(u, args[1], b.rng.sample(STAGES, args[0]))
    if eid == 1323:
        gain = b.heal(u, c.damage*args[0]//100)
        if c.crit and gain:
            b.damage(u, v, gain, '百分比')
        return bool(gain)
    if eid == 1356 and c.crit:
        return bool(b.damage(u, v, v.maxhp//args[0], '百分比'))
    return False
