"""Isolated copies for checking battle state and settlement in tests."""
from copy import copy
import random
from .state import Body


def _copy_unit(u):
    # Base panels and frozen Skill records are only read by the resolver.
    clone = copy(u)
    clone.body = Body(u.lead, u.hp, u.pp.copy())
    if u.reserve:
        r = u.reserve
        clone.reserve = Body(r.role, r.hp, r.pp.copy())
    for key in ('stages', 'memory', 'marks', 'uses', 'charges', 'temp', 'status', 'resist', 'attempts', 'base'):
        setattr(clone, key, getattr(u, key).copy())
    clone.effects = {key: copy(value) for key, value in u.effects.items()}
    clone._expired = {key: copy(value) for key, value in u._expired.items()}
    clone.rival = None
    return clone


def fork(b, seed):
    new = copy(b)
    new.ledger = None
    new.rng = random.Random(seed)
    new.teams = [[_copy_unit(p) for p in team] for team in b.teams]
    new.party = [p.copy() for p in b.party]
    new.index = b.index.copy()
    new.previous = b.previous.copy()
    if b._commitment:
        side, owner, command = b._commitment
        new._commitment = (side, new.front(side), command) if owner is b.front(side) else None
    new.log = []
    new.opening = b.opening[:]
    for side in (0, 1):
        new.front(side).rival = new.front(1-side)
    return new
