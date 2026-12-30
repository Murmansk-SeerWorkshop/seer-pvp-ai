"""Fixtures for the offline battle tests."""
from pvp.catalog import _ArchivedId

# Reproduce the historical, passive-free test setup without adding a selectable ID.
NEUTRAL = _ArchivedId.BIRD


def finish_replacement(b):
    """Exercise the public choice boundary even when only one reserve is alive."""
    if len(b.pending) != 1 or len(b.actions(b.pending[0])) != 1:
        raise AssertionError(f'expected one forced replacement, got {b.pending}')
    b.step(b.actions(0)[0], b.actions(1)[0])
