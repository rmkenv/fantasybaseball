"""Waiver wire analysis — rank add/drop moves by projected value."""

from __future__ import annotations

import logging
from typing import Optional

try:
    from .models import Player, WaiverCandidate
except ImportError:
    from fantasy_optimizer.models import Player, WaiverCandidate

logger = logging.getLogger(__name__)

# Pitcher slots
PITCHER_SLOTS = {"SP", "RP", "P"}


def _is_pitcher(player: Player) -> bool:
    return any(s in PITCHER_SLOTS for s in player.eligible_slots)


def _slots_overlap(a: Player, b: Player) -> bool:
    """Return True if the two players share at least one eligible slot."""
    return bool(set(a.eligible_slots) & set(b.eligible_slots))


def _find_weakest_at_shared_slot(
    roster: list[Player],
    fa: Player,
) -> Optional[Player]:
    """Find the rostered player with the lowest proj_points who shares a slot with fa."""
    candidates = [p for p in roster if _slots_overlap(p, fa)]
    if not candidates:
        return None
    return min(candidates, key=lambda p: p.proj_points)


def _build_reason(fa: Player, incumbent: Optional[Player], value_add: float) -> str:
    parts: list[str] = []
    parts.append(f"+{value_add:.1f} pts vs {incumbent.name if incumbent else 'N/A'}")
    if fa.games_this_period >= 6:
        parts.append(f"{fa.games_this_period} games this period")
    if fa.probable_starts >= 2:
        parts.append("two-start pitcher")
    if fa.percent_owned < 10.0:
        parts.append(f"only {fa.percent_owned:.0f}% owned — stashable")
    return "; ".join(parts)


def _compute_priority(
    fa: Player,
    value_add: float,
    is_active: bool,
) -> float:
    score = value_add
    if fa.probable_starts >= 2:
        score += 8.0
    if fa.games_this_period >= 6:
        score += 3.0
    if fa.percent_owned < 10.0:
        score += 2.0
    if not is_active:
        score *= 0.70
    return score


class WaiverAnalyzer:
    """Rank free agent pickups by projected value-add over incumbent roster players."""

    def __init__(
        self,
        my_roster: list[Player],
        free_agents: list[Player],
        top_n: int = 15,
    ) -> None:
        self.my_roster = my_roster
        self.fa_pool = free_agents[:top_n]
        self.top_n = top_n

    def analyze(self) -> list[WaiverCandidate]:
        """Return sorted list of waiver candidates with positive value-add."""
        results: list[WaiverCandidate] = []

        for fa in self.fa_pool:
            incumbent = _find_weakest_at_shared_slot(self.my_roster, fa)
            if incumbent is None:
                continue

            value_add = fa.proj_points - incumbent.proj_points
            if value_add <= 0:
                continue

            is_active = fa.status == "ACTIVE"
            priority = _compute_priority(fa, value_add, is_active)
            reason = _build_reason(fa, incumbent, value_add)

            results.append(
                WaiverCandidate(
                    player=fa,
                    value_add=value_add,
                    replaces=incumbent,
                    reason=reason,
                    priority_score=priority,
                )
            )

        results.sort(key=lambda c: c.priority_score, reverse=True)
        return results
