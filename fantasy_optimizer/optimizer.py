"""Mixed-integer lineup optimizer using PuLP + CBC."""

from __future__ import annotations

import logging
from typing import Optional

import pulp  # type: ignore

try:
    from .models import LineupSlot, OptimizedLineup, Player
except ImportError:
    from fantasy_optimizer.models import LineupSlot, OptimizedLineup, Player

logger = logging.getLogger(__name__)

# Ineligible statuses — exclude from optimization
INELIGIBLE_STATUSES = {"IL15", "IL60", "SUSP", "NA"}

# Slot eligibility: which player position labels can fill each lineup slot name
SLOT_ELIGIBILITY: dict[str, set[str]] = {
    "C": {"C"},
    "1B": {"1B", "UTIL"},
    "2B": {"2B", "2B/SS", "UTIL"},
    "3B": {"3B", "3B/SS", "UTIL"},
    "SS": {"SS", "2B/SS", "3B/SS", "UTIL"},
    "OF": {"OF", "UTIL"},
    "UTIL": {"1B", "2B", "3B", "SS", "OF", "C"},
    "SP": {"SP", "P"},
    "RP": {"RP", "P"},
    "P": {"SP", "RP"},
    "2B/SS": {"2B", "SS", "2B/SS"},
    "3B/SS": {"3B", "SS", "3B/SS"},
}


def _player_can_fill_slot(player: Player, slot_name: str) -> bool:
    """Return True if any of the player's eligible slots can satisfy the lineup slot."""
    required_positions = SLOT_ELIGIBILITY.get(slot_name, set())
    for pos in player.eligible_slots:
        if pos in required_positions:
            return True
    return False


class LineupOptimizer:
    """MIP lineup optimizer."""

    def __init__(
        self,
        roster: list[Player],
        active_slots: list[LineupSlot],
        lock_ids: Optional[list[int]] = None,
        exclude_ids: Optional[list[int]] = None,
    ) -> None:
        self.active_slots = [s for s in active_slots if s.is_active]
        self.lock_ids: set[int] = set(lock_ids or [])
        self.exclude_ids: set[int] = set(exclude_ids or [])

        # Filter out ineligible players
        self.roster = [p for p in roster if p.status not in INELIGIBLE_STATUSES]

    def optimize(self) -> OptimizedLineup:
        """Run the MIP and return the optimal lineup."""
        prob = pulp.LpProblem("fantasy_lineup", pulp.LpMaximize)

        players = self.roster
        slots = self.active_slots

        # Binary decision variable: x[player_id, slot_label] = 1 if player fills slot
        x: dict[tuple[int, str], pulp.LpVariable] = {}
        for player in players:
            for slot in slots:
                if _player_can_fill_slot(player, slot.slot_name):
                    var = pulp.LpVariable(
                        f"x_{player.player_id}_{slot.slot_label}",
                        cat="Binary",
                    )
                    x[(player.player_id, slot.slot_label)] = var

        # Objective: maximize projected points
        prob += pulp.lpSum(
            x[(pid, sl)] * player.proj_points
            for player in players
            for slot in slots
            for pid, sl in [(player.player_id, slot.slot_label)]
            if (pid, sl) in x
        )

        # Constraint: each active slot filled by exactly 1 player
        for slot in slots:
            slot_vars = [
                x[(player.player_id, slot.slot_label)]
                for player in players
                if (player.player_id, slot.slot_label) in x
            ]
            if slot_vars:
                prob += pulp.lpSum(slot_vars) == 1, f"slot_filled_{slot.slot_label}"
            else:
                logger.warning("No eligible players for slot %s", slot.slot_label)

        # Constraint: each player fills at most 1 slot
        for player in players:
            player_vars = [
                x[(player.player_id, slot.slot_label)]
                for slot in slots
                if (player.player_id, slot.slot_label) in x
            ]
            if player_vars:
                prob += pulp.lpSum(player_vars) <= 1, f"player_once_{player.player_id}"

        # Constraint: locked players must fill exactly 1 slot
        for player in players:
            if player.player_id in self.lock_ids:
                player_vars = [
                    x[(player.player_id, slot.slot_label)]
                    for slot in slots
                    if (player.player_id, slot.slot_label) in x
                ]
                if player_vars:
                    prob += pulp.lpSum(player_vars) == 1, f"locked_{player.player_id}"

        # Constraint: excluded players have no assignment
        for player in players:
            if player.player_id in self.exclude_ids:
                for slot in slots:
                    if (player.player_id, slot.slot_label) in x:
                        prob += x[(player.player_id, slot.slot_label)] == 0

        # Solve
        solver = pulp.PULP_CBC_CMD(msg=0)
        prob.solve(solver)

        if pulp.LpStatus[prob.status] != "Optimal":
            raise RuntimeError(
                f"Optimizer did not find optimal solution. Status: {pulp.LpStatus[prob.status]}"
            )

        # Collect results — key by slot_label (not slot_name) to preserve duplicates
        player_map = {p.player_id: p for p in players}
        result_slots: dict[str, Player] = {}
        total_proj = 0.0

        for slot in slots:
            for player in players:
                key = (player.player_id, slot.slot_label)
                if key in x and pulp.value(x[key]) > 0.5:
                    result_slots[slot.slot_label] = player
                    total_proj += player.proj_points
                    break

        reasoning = (
            f"Optimized {len(result_slots)} of {len(slots)} active slots. "
            f"Total projected: {total_proj:.1f} pts."
        )

        return OptimizedLineup(
            slots=result_slots,
            total_proj=total_proj,
            reasoning=reasoning,
        )
