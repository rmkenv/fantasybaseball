"""Tests for ESPN client parsing logic."""

from __future__ import annotations

import pytest

from fantasy_optimizer.espn_client import (
    SLOT_ID_MAP,
    _extract_proj_points,
    _find_my_team_id,
)


# ── test_extract_projections_uses_applied_total_fallback ─────────────────────

def test_extract_projections_uses_applied_total_fallback():
    """When stats list is empty, fall back to appliedStatTotal."""
    pool_entry = {
        "stats": [],
        "appliedStatTotal": 42.5,
    }
    result = _extract_proj_points(pool_entry)
    assert result == pytest.approx(42.5)


def test_extract_projections_prefers_projected_period_block():
    """When statSourceId=1 and statSplitTypeId=5 block exists, use appliedTotal from it."""
    pool_entry = {
        "stats": [
            {
                "statSourceId": 0,  # actual, not projected
                "statSplitTypeId": 5,
                "appliedTotal": 99.0,
            },
            {
                "statSourceId": 1,  # projected
                "statSplitTypeId": 5,  # current period
                "appliedTotal": 18.3,
            },
        ],
        "appliedStatTotal": 99.0,
    }
    result = _extract_proj_points(pool_entry)
    assert result == pytest.approx(18.3)


# ── test_slot_id_mapping ──────────────────────────────────────────────────────

def test_slot_id_mapping():
    """Spot-check a few slot IDs against expected names."""
    assert SLOT_ID_MAP[12] == "OF"
    assert SLOT_ID_MAP[14] == "SP"
    assert SLOT_ID_MAP[20] == "BN"
    assert SLOT_ID_MAP[0] == "C"
    assert SLOT_ID_MAP[6] == "SS"


# ── test_find_my_team_by_swid ─────────────────────────────────────────────────

def test_find_my_team_by_swid(monkeypatch):
    """Find my team ID by matching SWID in owners list."""
    my_swid = "{ABC-123}"

    # Monkeypatch settings so the function uses our test SWID
    import fantasy_optimizer.espn_client as espn_mod
    import fantasy_optimizer.settings as settings_mod

    monkeypatch.setattr(settings_mod.settings, "ESPN_SWID", my_swid)
    monkeypatch.setattr(settings_mod.settings, "ESPN_TEAM_ID", None)
    monkeypatch.setattr(espn_mod.settings, "ESPN_SWID", my_swid)
    monkeypatch.setattr(espn_mod.settings, "ESPN_TEAM_ID", None)

    teams = [
        {"id": 1, "owners": ["{OTHER-111}"]},
        {"id": 7, "owners": ["{ABC-123}"]},
        {"id": 3, "owners": ["{YET-ANOTHER}"]},
    ]

    result = _find_my_team_id(teams)
    assert result == 7


def test_find_my_team_returns_none_when_no_match(monkeypatch):
    """Return None when SWID does not match any team and no fallback setting."""
    import fantasy_optimizer.espn_client as espn_mod
    import fantasy_optimizer.settings as settings_mod

    monkeypatch.setattr(settings_mod.settings, "ESPN_SWID", "{NO-MATCH}")
    monkeypatch.setattr(settings_mod.settings, "ESPN_TEAM_ID", None)
    monkeypatch.setattr(espn_mod.settings, "ESPN_SWID", "{NO-MATCH}")
    monkeypatch.setattr(espn_mod.settings, "ESPN_TEAM_ID", None)

    teams = [{"id": 1, "owners": ["{ABC-123}"]}]
    result = _find_my_team_id(teams)
    assert result is None
