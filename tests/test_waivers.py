"""Tests for WaiverAnalyzer."""

from __future__ import annotations

import pytest

from fantasy_optimizer.models import Player
from fantasy_optimizer.waivers import WaiverAnalyzer


def _make_player(
    pid: int,
    name: str,
    slots: list[str],
    proj: float,
    status: str = "ACTIVE",
    pct_owned: float = 5.0,
    probable_starts: int = 0,
    games: int = 5,
) -> Player:
    return Player(
        player_id=pid,
        name=name,
        team="NYY",
        eligible_slots=slots,
        status=status,
        percent_owned=pct_owned,
        proj_points=proj,
        probable_starts=probable_starts,
        games_this_period=games,
    )


# ── test_waiver_finds_positive_swap ──────────────────────────────────────────

def test_waiver_finds_positive_swap():
    """FA OF with proj=9 should beat rostered OF with proj=5, value_add==4."""
    roster = [_make_player(1, "WeakOF", ["OF"], proj=5.0, status="ACTIVE")]
    fa = [_make_player(2, "StrongOF", ["OF"], proj=9.0)]

    results = WaiverAnalyzer(my_roster=roster, free_agents=fa, top_n=15).analyze()

    assert len(results) == 1
    assert results[0].player.player_id == 2
    assert results[0].replaces is not None
    assert results[0].replaces.player_id == 1
    assert abs(results[0].value_add - 4.0) < 0.01


# ── test_waiver_skips_negative_swaps ─────────────────────────────────────────

def test_waiver_skips_negative_swaps():
    """FA weaker than all roster players should produce no candidates."""
    roster = [_make_player(1, "StrongOF", ["OF"], proj=15.0)]
    fa = [_make_player(2, "WeakOF", ["OF"], proj=8.0)]

    results = WaiverAnalyzer(my_roster=roster, free_agents=fa, top_n=15).analyze()

    assert len(results) == 0


# ── test_priority_score_boosts_two_starts ────────────────────────────────────

def test_priority_score_boosts_two_starts():
    """FA pitcher with probable_starts=2 should have priority > raw value_add."""
    roster = [_make_player(1, "WeakSP", ["SP"], proj=5.0)]
    fa = [_make_player(2, "TwoStartSP", ["SP"], proj=8.0, probable_starts=2)]

    results = WaiverAnalyzer(my_roster=roster, free_agents=fa, top_n=15).analyze()

    assert len(results) == 1
    c = results[0]
    assert c.priority_score > c.value_add
