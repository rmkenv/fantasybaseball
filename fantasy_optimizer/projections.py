"""Projection enrichment — park factors, schedule, injury, batting order."""

from __future__ import annotations

try:
    from .models import Player
except ImportError:
    from fantasy_optimizer.models import Player

# Normalized park factors (1.0 = league average)
PARK_FACTORS: dict[str, float] = {
    "COL": 1.18,
    "BOS": 1.09,
    "CIN": 1.07,
    "HOU": 1.06,
    "TEX": 1.05,
    "PHI": 1.04,
    "MIL": 1.03,
    "ARI": 1.02,
    "ATL": 1.02,
    "CHC": 1.01,
    "NYY": 1.00,
    "LAD": 0.99,
    "TOR": 0.99,
    "MIN": 0.99,
    "DET": 0.98,
    "SEA": 0.97,
    "OAK": 0.97,
    "MIA": 0.97,
    "SF": 0.96,
    "PIT": 0.96,
    "CWS": 0.95,
    "CLE": 0.95,
    "TB": 0.94,
    "LAA": 0.94,
    "STL": 0.94,
    "KC": 0.93,
    "WSH": 0.93,
    "BAL": 0.92,
    "SD": 0.91,
    "NYM": 0.90,
}

# Injury status discount multipliers
STATUS_DISCOUNTS: dict[str, float] = {
    "ACTIVE": 1.0,
    "DAY_TO_DAY": 0.8,
    "QUESTIONABLE": 0.7,
    "OUT": 0.15,
    "IL15": 0.05,
    "IL60": 0.01,
    "SUSP": 0.02,
    "NA": 0.01,
}

# Batting order position multipliers (0 = unknown)
BATTING_ORDER_MULT: dict[int, float] = {
    0: 1.0,
    1: 1.10,
    2: 1.08,
    3: 1.12,
    4: 1.10,
    5: 1.06,
    6: 0.98,
    7: 0.95,
    8: 0.92,
    9: 0.88,
}

# Pitcher-eligible slot names
PITCHER_SLOTS = {"SP", "RP", "P"}

# Schedule baseline (games per scoring period)
SCHEDULE_BASELINE = 5.0

# Two-start multiplier
TWO_START_MULT = 1.45


def _is_pitcher(player: Player) -> bool:
    return any(s in PITCHER_SLOTS for s in player.eligible_slots)


def _park_factor(team: str) -> float:
    return PARK_FACTORS.get(team, 1.0)


def _status_discount(status: str) -> float:
    return STATUS_DISCOUNTS.get(status, 1.0)


def _batting_order_mult(order: int) -> float:
    return BATTING_ORDER_MULT.get(order, 1.0)


def _schedule_density(games: int) -> float:
    return games / SCHEDULE_BASELINE if games > 0 else 1.0


def _opponent_era_mult(opp_era: float) -> float:
    """Opponent pitcher ERA quality multiplier for hitters (clipped to ±15%)."""
    return max(0.85, min(1.15, 1.0 + (opp_era - 4.10) / 4.10 * 0.5))


def enrich_projections(
    players: list[Player],
    opp_era: float = 4.10,
) -> None:
    """Enrich proj_points in-place for all players."""
    for player in players:
        base = player.proj_points
        status_disc = _status_discount(player.status)

        if _is_pitcher(player):
            starts_mult = TWO_START_MULT if player.probable_starts >= 2 else 1.0
            player.proj_points = base * status_disc * starts_mult
        else:
            pf = _park_factor(player.team)
            sched = _schedule_density(player.games_this_period)
            bat_mult = _batting_order_mult(player.batting_order)
            opp_mult = _opponent_era_mult(opp_era)
            player.proj_points = base * pf * sched * status_disc * bat_mult * opp_mult
