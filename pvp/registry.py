"""Dispatch by verified soul EID for lifecycle hooks, by owner for move handlers.

Standard owners keep their reviewed rules inside a trial match. Trial-only
owners never inherit standard callbacks, even when IDs overlap.
"""
from math import isfinite

from . import oracle
from .peak_terms import SOULS
from .terms import references
from .trial_hooks import eligible
from . import soul_arrivals, trial_passives as trial
from . import (ancient, armor, basic, blade, captain, chaos, constellation, dragon,
               forest, guardian, ice, machines, monica, mystic, radiance, rong, sand,
               serpent, star, thunder, tide, trial_effects, trial_souls, warriors, wuwei)


KITS = {3056: machines, 4797: machines, 3291: star, 3311: radiance, 4676: mystic,
        3524: ancient, 4903: blade,
        3613: forest, 3414: chaos, 4643: constellation, 4510: captain,
        3432: ice, 3673: serpent, 3711: monica, 3788: guardian,
        4354: sand, 4422: tide, 4500: dragon, 4661: wuwei, 4930: armor, 4946: thunder, 4950: rong}


# Resolve hooks by the selected soul's verified EID. Move execution still
# uses the owner's learnset, including the shared warrior handlers.
SOUL_HANDLERS = {eid: KITS.get(uid) for uid, eid, _ in SOULS.values()}
# The two warriors share a script with separate hit functions and no soul hooks.
WARRIOR_HITS = {4766: warriors.gaia, 3586: warriors.incaros}


def soul_handler(u, phase):
    if not u.trial_only:
        return getattr(SOUL_HANDLERS[u.soul_eid], phase, None)


_TRIAL_SOUL_PHASES = {'enter': 'enter', 'start': 'start', 'battle_end': 'finish', 'after_turn': 'after_turn'}
GROUP_SOUL_PHASES = frozenset(('initialize', 'selected', 'use', 'defeated_at', 'defeated', 'opponent_action_end',
                               'reflect_status', 'blocks_status', 'reflect_extra_damage',
                               'before_extra_damage', 'after_extra_damage', 'lethal_damage',
                               'post_ko', 'before_impact'))


def trial_soul_handler(b, u, phase):
    """Bench slots participate only during initialization, before either entry."""
    if b.rules_version < 5 or not b.experimental or not u.trial_only:
        return
    if phase == 'initialize':
        if b.phase != '开局' or u.entries or u not in b.teams[u.side]:
            return
    elif u is not b.front(u.side):
        return
    if phase in GROUP_SOUL_PHASES:
        allow_dead = phase in ('defeated_at', 'defeated', 'opponent_action_end')
        resolve = getattr(trial_souls, 'get_hook', None)
        if resolve and (u.hp or allow_dead):
            return resolve(b, u, phase, allow_dead=allow_dead)
    elif u.hp:
        if phase == 'opponent_used':
            return trial_souls.get_hook(b, u, phase)
        if phase == 'end':
            return trial_souls.get_hook(b, u, 'turn_end')
        if name := _TRIAL_SOUL_PHASES.get(phase):
            return getattr(trial_souls, name, None)


def _trial_handler(b, u, phase):
    """Rule 3 extensions belong to the active trial owner, never to its slot."""
    if b.rules_version >= 3 and u.trial_only and u.hp and u is b.front(u.side):
        return getattr(trial_effects, phase, None)


def equipped_event(b, u, phase, *payload):
    """Skill-only reactions. Skip a dispatch if no active slot has the clause."""
    if (u.trial_only and eligible(b, u, phase)
            and next(trial_effects.listeners(u, phase, b.rules_version), None) is not None):
        return trial_event(b, u, phase, *payload)


def trial_event(b, u, phase, *payload):
    """Only a departure listener may receive a defeated trial front."""
    if u.trial_only and eligible(b, u, phase):
        handler = getattr(trial_effects, 'events', None)
        if handler:
            return handler(b, u, phase, *payload)


def entry_point(u):
    """386, 385, 355. Only move explicitly timed soulmarks out of the entry window."""
    if u.soul in (1588, 1727, 1805, 1826, 2072, 2080):
        return '出战时'
    if u.soul in (849, 1061):
        return '出战后'
    return '登场时'


def trial_entries(b, arrivals):
    """Finish both soul and field entries before a skill can respond to either."""
    if not arrivals:
        return
    pairs = [(u, entry, b.enemy(u), b.enemy(u).entries) for u, entry in arrivals]
    if b.experimental and b.rules_version >= 5:
        from .soul_group_b_special import team_enter
        for u, entry, _, _ in pairs:
            if u.hp and u is b.front(u.side) and u.entries == entry:
                team_enter(b, u)
                if u.hp and u is b.front(u.side) and entry == u.entries:
                    trial.soul_group_c.carrier_enter(b, u, b.enemy(u))
    for u, entry, v, other_entry in pairs:
        if not u.hp or u is not b.front(u.side) or entry != u.entries:
            continue
        if v is b.enemy(u) and other_entry == v.entries:
            oracle.enter(b, u, v)
        trial_event(b, u, 'enter')
        if (u.hp and u is b.front(u.side) and entry == u.entries
                and v is b.enemy(u) and other_entry == v.entries):
            trial_event(b, v, 'enemy_entry')


def incoming_damage(b, u, kind, amount, cast):
    """One packet after reductions, before conversion and shields. Glossary 322."""
    if (b.rules_version < 5 or not u.trial_only or not u.hp or u is not b.front(u.side)
            or amount <= 0 or (cast and cast.bonus) or u.temp['受伤监听中']):
        return amount
    # A triggered counterattack can in turn meet another counterattack.
    # Keep the state local to this chain, including when a listener raises.
    u.temp['受伤监听中'] = 1
    try:
        adjusted = trial_event(b, u, 'incoming_damage', kind, amount, cast)
    finally:
        u.temp.pop('受伤监听中', None)
    if kind == '真实' or adjusted is None:
        return amount
    if type(adjusted) is not int or adjusted < 0:
        raise ValueError('技能调整后的承伤应为非负整数')
    return adjusted


def _active_pair(b, c):
    u, v = c.user, c.target
    return (u.hp and v.hp and u is b.front(u.side) and v is b.enemy(u)
            and u.entries == c.user_entry and v.entries == c.target_entry)


def soul_use(b, c):
    """Glossary 476. An opening soul reaction can end the cast before move rules."""
    if b.rules_version < 5 or not c.user.trial_only or c.bonus:
        return True
    if not _active_pair(b, c):
        return False
    b.trigger('use', c.user, c)
    return _active_pair(b, c)


def opponent_use(b, c):
    """An actual use, before accuracy and invalidation. A reaction may end the cast."""
    if b.rules_version < 5 or c.bonus or not (c.user.trial_only or c.target.trial_only):
        return True
    if not _active_pair(b, c):
        return False
    if hook := trial_souls.get_hook(b, c.user, 'pre_use'):
        hook(b, c.user, c.target, c)
        if not _active_pair(b, c):
            return False
    for owner, phase in ((c.user, 'on_use'), (c.target, 'on_opponent_use')):
        handler = _trial_handler(b, owner, phase)
        if handler:
            handler(b, c)
            if not _active_pair(b, c):
                return False
    if b.rules_version >= 11 and c.move.attack and c.target.spend('战魂附体'):
        b.grant_attack_immunity(c.target, 1)
        if c.pp_before_use == c.move.pp:
            c.target.charges['战魂粉伤'] = 1
    trial_event(b, c.target, 'opponent_use', c)
    return _active_pair(b, c)


def spend_status_guard(b, u, v, status):
    """2059. Only a status that would otherwise apply can spend this charge."""
    if b.rules_version < 5 or u.charges['免异常吸取'] <= 0 or not v.hp or v is not b.enemy(u):
        return False
    handler = _trial_handler(b, u, 'spend_status_guard')
    if not handler:
        return False
    blocked = handler(b, u, v, status)
    if type(blocked) is not bool:
        raise ValueError('2059 必须返回是否实际免疫')
    return blocked


def damage_bonus(b, c):
    """Helper 174. Read-only ordinary rates add. Extra modifiers use c.multiplier."""
    u = c.user
    if (b.rules_version < 5 or not u.trial_only or not u.hp or not c.target.hp
            or not b._current_attack(c, u, c.target)):
        return 0
    handler = _trial_handler(b, u, 'damage_bonus')
    direct = handler(b, c) if handler else None
    grouped = trial_event(b, u, 'damage_bonus', c)
    total = 0
    for rate in (direct, grouped):
        if rate is not None:
            if type(rate) not in (int, float) or not isfinite(rate) or rate < 0:
                raise ValueError('普通增伤应为非负有限数值')
            total += rate
    return total


def transformed_move(b, u):
    """Glossary 297 is active only against the current living Mishuli."""
    if (b.rules_version < 5 or not b.experimental or not u.memory['入魅']
            or not u.hp or u is not b.front(u.side)):
        return
    v = b.enemy(u)
    if not v.hp or (v.uid, v.soul, v.soul_eid) != (4808, 1999, 2425):
        return
    provider = getattr(trial_effects, 'momo_move', None)
    if provider:
        return provider()
    # Engine-only checkout without the optional trial wrapper.
    from .catalog import skill
    return skill(4808, 13749, experimental=True)


def trial_sure_hit(b, u, move):
    handler = _trial_handler(b, u, 'sure_hit')
    return bool(handler and ((move.attack and u.value('攻击必中')) or handler(b, u, move.id)))


def priority_bonus(b, u, mid, *, move=None):
    """Read-only delta. Previews may query it again before either side spends PP."""
    if move is not None and move.id != mid:
        return trial_souls.priority_bonus(b, u, mid) if u.trial_only else 0
    handler = _trial_handler(b, u, 'priority_bonus')
    return handler(b, u, mid) if handler else 0


def finish(b, u):
    """2373 reads the soul's original HP comparison at the same battle boundary."""
    if b.rules_version >= 5:
        handler = _trial_handler(b, u, 'finish')
        if handler:
            handler(b, u, b.enemy(u))


def turn_end(b, u):
    handler = _trial_handler(b, u, 'turn_end')
    if handler:
        handler(b, u, b.enemy(u))
    trial_event(b, u, 'turn_end')


def after_turn(b, u):
    """Glossary 329. The preceding soul may have removed its own user."""
    if b.rules_version >= 5:
        handler = _trial_handler(b, u, 'after_turn')
        if handler:
            handler(b, u, b.enemy(u))
        trial_event(b, u, 'after_turn')


def action_end(b, u):
    """Glossary 426. Each action has its own boundary, including a switch."""
    if b.rules_version >= 5:
        handler = _trial_handler(b, u, 'action_end')
        if handler:
            handler(b, u, b.enemy(u))
        trial_event(b, u, 'action_end')


def leave(b, u, *, reason):
    """Departure cleanup alone accepts a dead trial owner."""
    if b.experimental and b.rules_version >= 5 and u is b.front(u.side):
        if b.rules_version >= 11 and any(p.soul == 1819 for p in b.members(u.side)):
            b.party[u.side]['上只等级'] = (u.slot, u.stages.copy())
        trial.carrier_leave(b, u, reason)
    if b.rules_version >= 5 and u.trial_only and u is b.front(u.side):
        trial_event(b, u, 'leave', reason)
        handler = getattr(trial_effects, 'leave', None)
        if handler:
            handler(b, u, b.enemy(u), reason=reason)


def on_attack(b, c):
    """Glossary 466. A landed attack triggers the recipient once, even at zero loss."""
    if b.rules_version >= 5 and c.target.trial_only and b._current_attack(c, c.user, c.target):
        handler = _trial_handler(b, c.target, 'on_attack')
        if handler:
            handler(b, c)
        trial_event(b, c.target, 'on_attack', c)


_HIT_MULTIPLIERS = {
    1481: (([50],), (1, 2)),
    1959: (([100, 8], [100, 15]), (1, 2)),
    2498: (([2, 5, 1, 1], [28, 31, 1, 1]), (1, 2, 4)),
}


def before_damage(b, c):
    """One reviewed hit clause can modify this attack after the last veto."""
    if b.rules_version < 5 or not c.user.trial_only or not c.target.hp:
        return
    handler = _trial_handler(b, c.user, 'before_damage')
    if not handler or not b._current_attack(c, c.user, c.target):
        return
    for eid, args in references()['skills'].get(str(c.id), ()):
        if eid not in _HIT_MULTIPLIERS or not c.allows(eid):
            continue
        reviewed, factors = _HIT_MULTIPLIERS[eid]
        extended = b.rules_version >= 11 and (eid, args) in ((1481, [30]), (1959, [100, 2]))
        if (args not in reviewed and not extended) or not trial_effects.has(c.id, eid, rules_version=b.rules_version):
            continue
        # Glossary 8. Clear the old sleep before 36696 can inflict a new one.
        b.cleanse(c.target, ['睡眠'])
        value = handler(b, c)
        if type(value) is not int or value not in factors:
            raise ValueError(f'{eid} 伤害倍率应为 ' + '、'.join(map(str, factors)))
        return value


def trial_attack_has(c, eid, *, rules_version):
    """Match the exact reviewed trial clause before using it in the damage formula."""
    minimum = 5 if eid in (195, 494, 1508, 1750, 2327, 2382, 2554) else 4
    if rules_version < minimum or c is None or not c.user.trial_only or not c.move.attack:
        return False
    if c.bonus and eid in (494, 1508, 1616, 1750, 2157, 2220, 2327, 2382, 2422, 2554):
        return False  # Glossary 331. These clauses belong to the original skill.
    # 38055 has [3, 16], distinct from standard 38074's [4, 22]. Never
    # accept a parameterized 1767 in place of a zero-argument clause.
    args = [3, 16] if eid == 2327 else []
    if rules_version >= 11 and c.id == 38244 and eid == 2327:
        args = [3, 39]
    return (trial_effects.has(c.id, eid, rules_version=rules_version)
            and [eid, args] in references()['skills'].get(str(c.id), ()))


def after_ko(b, c):
    """2089. A prior grant survives muted hit clauses on the finishing move."""
    u, v = c.user, c.target
    if (b.rules_version < 5 or not u.trial_only or c.bonus or c.invalid or c.missed
            or v.hp or v.reserve or v.temp['主动退场'] or v is not b.enemy(u)
            or u.entries != c.user_entry or v.entries != c.target_entry):
        return
    # 1727 is explicitly a victory reward (414), unlike 1999's check at 327.
    if b.rules_version >= 6 and u.soul == 1727:
        hook = trial_souls.get_hook(b, u, 'verdict')
        if hook:
            hook(b, c, True)
    equipped_event(b, u, 'after_ko', c)
    handler = _trial_handler(b, u, 'after_ko')
    if handler:
        handler(b, c)


def on_opponent_purge(b, u, v, removed):
    """2355 reacts once per purge, not once per removed effect."""
    if b.rules_version < 5 or not v.hp or v is not b.enemy(u) or u.temp['消回合监听中']:
        return
    handler = _trial_handler(b, u, 'on_opponent_purge')
    if handler:
        u.temp['消回合监听中'] = 1
        try:
            handler(b, u, v, removed)
        finally:
            u.temp.pop('消回合监听中', None)


def on_purge(b, u, removed):
    """Dispatch once per successful purge, after removing the source marker."""
    if ((b.rules_version >= 4 and '消回合反制' in removed)
            or (b.rules_version >= 5 and u.uid == 4853 and removed)):
        handler = _trial_handler(b, u, 'on_purge')
        if handler:
            handler(b, u, b.enemy(u), removed)
    if removed:
        trial_event(b, u, 'purged', removed)


def prepare(b, c):
    (trial_effects if c.user.trial_only else basic).prepare(b, c)
    if getattr(b,'review_terms',()):
        from . import trial_review
        trial_review.prepare(b,c)


def hit(b, c):
    u = c.user
    if c.original_id is not None:
        if getattr(c,'echo_slot',None) is not None:
            from .trial_echo import verified
            if verified(b,c) and _active_pair(b,c):
                return trial_effects.hit(b,c)
            return
        if (soul_arrivals.converted(b, c) and b._current_attack(c, u, c.target)
                and (not c.hit_muted or c.bypass)):
            return trial_effects.hit(b, c)
        # A standard owner can also be enchanted. The slot still belongs to
        # the original move, but the landed clause is 450 on 13749 only.
        if (b.rules_version >= 5 and b.experimental and c.original_id in u.skills and c.id == 13749
                and b._current_attack(c, u, c.target) and (not c.hit_muted or c.bypass)):
            return getattr(trial_effects, 'momo_hit', trial_effects.hit)(b, c)
        return
    if u.trial_only:
        if getattr(b,'review_terms',()):
            from . import trial_review
            trial_review.hit(b,c)
        return trial_effects.hit(b, c)
    handler = KITS[u.uid].hit if u.uid in KITS else WARRIOR_HITS[u.uid]
    # None also means handled. Only an explicit False delegates a shared move.
    if handler(b, c) is False:
        basic.hit(b, c)


def recover_before_defeat(b, c):
    u, v = c.user, c.target
    if u.trial_only:
        trial_effects.recover_before_defeat(b, c)
    elif u.uid == 4946 and u.value('雷怒'):
        # 927. At zero the low-health check is true. Only actual recovery
        # becomes damage, even when healing was prevented or reduced.
        gained = b._recover(u, u.maxhp // thunder.HEAL_DIVISOR, skill=True, lethal=True)
        if gained:
            b.damage(u, v, gained, '百分比')


def move_hook(b, phase, c, *args):
    """Call an optional power, used or verdict hook for the move owner."""
    u = c.user
    if u.trial_only:
        if phase == 'used':
            trial_effects.used(b, c)
        elif phase == 'verdict' and (not c.hit_muted or c.bypass):
            # Deferred on-hit clauses (e.g. 1821) need the final KO decision.
            handler = _trial_handler(b, u, phase)
            if handler:
                handler(b, c, *args)
            if getattr(b,'review_terms',()):
                from . import trial_review
                trial_review.verdict(b,c,*args)
        # Suppression of a move's hit clauses does not suppress a soulmark.
        # Deferred uses may still need to restore state after displacing a foe.
        if (phase in ('used', 'verdict') and not c.bonus and u.entries == c.user_entry
                and not (b.rules_version >= 6 and phase == 'verdict' and u.soul == 1727)
                and (hook := trial_souls.get_hook(b, u, phase))):
            hook(b, c, *args)
        if phase == 'used' and not c.bonus and u.entries == c.user_entry:
            if c.damage > 0 and b._current_attack(c, u, c.target):
                trial_event(b, u, 'after_attack', c)
            if c.missed and not c.invalid:
                trial_event(b, u, 'missed', c)
            trial_event(b, u, 'used', c)
        return
    if u.uid in WARRIOR_HITS:
        if phase == 'verdict':
            warriors.verdict(b, c, *args)
        return
    handler = getattr(KITS[u.uid], phase, None)
    if handler:
        handler(b, c, *args)
