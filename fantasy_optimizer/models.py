"""Domain dataclasses for the fantasy optimizer."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Player:
    player_id: int
    name: str
    team: str
    eligible_slots: list[str]
    status: str = "ACTIVE"
    on_my_roster: bool = False
    percent_owned: float = 0.0
    batting_order: int = 0
    proj_points: float = 0.0
    proj_stats: dict = field(default_factory=dict)
    games_this_period: int = 0
    probable_starts: int = 0

    def to_dict(self) -> dict:
        return {
            "player_id": self.player_id,
            "name": self.name,
            "team": self.team,
            "eligible_slots": self.eligible_slots,
            "status": self.status,
            "on_my_roster": self.on_my_roster,
            "percent_owned": self.percent_owned,
            "batting_order": self.batting_order,
            "proj_points": round(self.proj_points, 3),
            "proj_stats": self.proj_stats,
            "games_this_period": self.games_this_period,
            "probable_starts": self.probable_starts,
        }


@dataclass
class LineupSlot:
    slot_id: int
    slot_name: str
    slot_label: str  # e.g. "OF1", "OF2" — unique per instance
    is_active: bool = True


@dataclass
class LeagueSettings:
    scoring_type: str
    lineup_slots: list[LineupSlot]
    roster_size: int
    trade_deadline: Optional[str]
    waiver_type: str
    scoring_period: int

    def to_dict(self) -> dict:
        return {
            "scoring_type": self.scoring_type,
            "lineup_slots": [
                {
                    "slot_id": s.slot_id,
                    "slot_name": s.slot_name,
                    "slot_label": s.slot_label,
                    "is_active": s.is_active,
                }
                for s in self.lineup_slots
            ],
            "roster_size": self.roster_size,
            "trade_deadline": self.trade_deadline,
            "waiver_type": self.waiver_type,
            "scoring_period": self.scoring_period,
        }


@dataclass
class Matchup:
    my_team_id: int
    opp_team_id: int
    scoring_period: int
    my_score: Optional[float] = None
    opp_score: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "my_team_id": self.my_team_id,
            "opp_team_id": self.opp_team_id,
            "scoring_period": self.scoring_period,
            "my_score": self.my_score,
            "opp_score": self.opp_score,
        }


@dataclass
class OptimizedLineup:
    slots: dict[str, Player]  # slot_label → Player
    total_proj: float
    reasoning: str = ""

    def to_dict(self) -> dict:
        return {
            "slots": {label: p.to_dict() for label, p in self.slots.items()},
            "total_proj": round(self.total_proj, 3),
            "reasoning": self.reasoning,
        }


@dataclass
class WaiverCandidate:
    player: Player
    value_add: float
    replaces: Optional[Player]
    reason: str
    priority_score: float

    def to_dict(self) -> dict:
        return {
            "player": self.player.to_dict(),
            "value_add": round(self.value_add, 3),
            "replaces": self.replaces.to_dict() if self.replaces else None,
            "reason": self.reason,
            "priority_score": round(self.priority_score, 3),
        }
