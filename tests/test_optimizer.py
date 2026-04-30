"""Tests for LineupOptimizer."""

from __future__ import annotations

import pytest

from fantasy_optimizer.models import LineupSlot, Player
from fantasy_optimizer.optimizer import LineupOptimizer


def _make_player(
    pid: int,
    name: str,
    slots: list[str],
    proj: float = 10.0,
    status: str = "ACTIVE",
) -> Player:
    return Player(
        player_id=pid,
        name=name,
        team="NYY",
        eligible_slots=slots,
        status=status,
        proj_points=proj,
    )


def _make_slot(slot_id: int, slot_name: str, label: str, active: bool = True) -> LineupSlot:
    return LineupSlot(slot_id=slot_id, slot_name=slot_name, slot_label=label, is_active=active)


# ── test_optimizer_handles_duplicate_slots ────────────────────────────────────

def test_optimizer_handles_duplicate_slots():
    """Two OF slots (OF1, OF2) filled by two different OF-eligible players."""
    players = [
        _make_player(1, "Alpha", ["OF"], proj=12.0),
        _make_player(2, "Beta", ["OF"], proj=9.0),
    ]
    slots = [
        _make_slot(12, "OF", "OF1"),
        _make_slot(13, "OF", "OF2"),
    ]
    result = LineupOptimizer(roster=players, active_slots=slots).optimize()

    assert len(result.slots) == 2
    assert set(result.slots.keys()) == {"OF1", "OF2"}
    assigned_names = {p.name for p in result.slots.values()}
    assert "Alpha" in assigned_names
    assert "Beta" in assigned_names


# ── test_optimizer_respects_exclusions ────────────────────────────────────────

def test_optimizer_respects_exclusions():
    """Excluded player (id=1) must not appear in the result."""
    players = [
        _make_player(1, "Excluded", ["1B"], proj=20.0),
        _make_player(2, "Included", ["1B"], proj=8.0),
    ]
    slots = [_make_slot(1, "1B", "1B1")]
    result = LineupOptimizer(
        roster=players, active_slots=slots, exclude_ids=[1]
    ).optimize()

    assert 1 not in {p.player_id for p in result.slots.values()}
    assert 2 in {p.player_id for p in result.slots.values()}


# ── test_optimizer_respects_locks ─────────────────────────────────────────────

def test_optimizer_respects_locks():
    """Locked player (id=1) must appear in the result even if proj is lower."""
    players = [
        _make_player(1, "Locked", ["OF"], proj=5.0),
        _make_player(2, "Better", ["OF"], proj=15.0),
    ]
    slots = [_make_slot(12, "OF", "OF1")]
    result = LineupOptimizer(
        roster=players, active_slots=slots, lock_ids=[1]
    ).optimize()

    assert 1 in {p.player_id for p in result.slots.values()}
