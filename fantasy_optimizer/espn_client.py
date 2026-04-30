"""ESPN Fantasy Baseball API client."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import Optional

import requests

try:
    from .http_utils import get_with_retry
    from .models import LeagueSettings, LineupSlot, Matchup, Player
    from .settings import settings
except ImportError:
    from fantasy_optimizer.http_utils import get_with_retry
    from fantasy_optimizer.models import LeagueSettings, LineupSlot, Matchup, Player
    from fantasy_optimizer.settings import settings

logger = logging.getLogger(__name__)

# ESPN numeric stat ID → name
STAT_MAP: dict[int, str] = {
    0: "AB",
    1: "H",
    2: "AVG",
    5: "HR",
    6: "RBI",
    7: "SB",
    12: "R",
    17: "IP",
    18: "GS",
    19: "W",
    20: "L",
    21: "SV",
    23: "BS",
    24: "HD",
    27: "K",
    34: "ERA",
    35: "WHIP",
    41: "QS",
}

# Points scoring weights
POINTS_SCORING: dict[str, float] = {
    "R": 1.0,
    "HR": 4.0,
    "RBI": 1.0,
    "SB": 2.0,
    "W": 5.0,
    "SV": 5.0,
    "K": 1.0,
    "IP": 3.0,
    "ER": -3.0,
    "QS": 3.0,
    "BS": -3.0,
    "L": -4.0,
}

# Slot ID → slot name
SLOT_ID_MAP: dict[int, str] = {
    0: "C",
    1: "1B",
    2: "1B",
    3: "2B",
    4: "2B",
    5: "3B",
    6: "SS",
    7: "2B/SS",
    8: "3B/SS",
    12: "OF",
    13: "OF",
    14: "SP",
    15: "RP",
    16: "UTIL",
    17: "P",
    20: "BN",
    21: "IL",
}

# Active (non-bench) slot IDs
ACTIVE_SLOT_IDS = {0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 13, 14, 15, 16, 17}


def _build_session() -> requests.Session:
    session = requests.Session()
    session.cookies.set("espn_s2", settings.ESPN_S2)
    session.cookies.set("SWID", settings.ESPN_SWID)
    return session


def _extract_proj_points(pool_entry: dict) -> float:
    """Extract projected points for the current period.

    Looks for statSourceId=1 (projected) AND statSplitTypeId=5 (current period).
    Falls back to appliedStatTotal if no match found.
    """
    stats_list: list[dict] = pool_entry.get("stats", [])
    for stat_block in stats_list:
        if stat_block.get("statSourceId") == 1 and stat_block.get("statSplitTypeId") == 5:
            return float(stat_block.get("appliedTotal", 0.0))

    # Fallback
    return float(pool_entry.get("appliedStatTotal", 0.0))


def _extract_proj_stats(pool_entry: dict) -> dict:
    """Extract stat name → value dict from the projected stat block."""
    stats_list: list[dict] = pool_entry.get("stats", [])
    for stat_block in stats_list:
        if stat_block.get("statSourceId") == 1 and stat_block.get("statSplitTypeId") == 5:
            raw = stat_block.get("stats", {})
            return {STAT_MAP[int(k)]: v for k, v in raw.items() if int(k) in STAT_MAP}
    return {}


def _parse_player(entry: dict, on_my_roster: bool = False) -> Player:
    """Parse a single player from roster or pool entry."""
    player_info = entry.get("playerPoolEntry", entry)
    player_data = player_info.get("player", {})

    player_id = player_data.get("id", 0)
    name = player_data.get("fullName", "Unknown")
    pro_team_id = player_data.get("proTeamId", 0)

    # Map proTeamId to abbreviation (ESPN uses numeric IDs; use team abbrev if available)
    team = player_data.get("proTeam", {}).get("abbrev", str(pro_team_id))

    # Eligible slots
    eligible_slots_raw: list[int] = player_data.get("eligibleSlots", [])
    eligible_slots = [SLOT_ID_MAP[s] for s in eligible_slots_raw if s in SLOT_ID_MAP]
    # Deduplicate while preserving order
    seen: set[str] = set()
    unique_slots: list[str] = []
    for s in eligible_slots:
        if s not in seen:
            seen.add(s)
            unique_slots.append(s)

    status_raw = player_info.get("onTeamId", None)
    injury_status = player_info.get("injuryStatus", "ACTIVE")

    percent_owned = player_info.get("percentOwned", 0.0)
    batting_order = player_data.get("lineupLocked", False)  # placeholder; ESPN doesn't expose well

    # Batting order position
    batting_order_pos = player_data.get("battingOrder", 0)

    proj_points = _extract_proj_points(player_info)
    proj_stats = _extract_proj_stats(player_info)

    # Schedule info — ESPN exposes scheduledGames in some views; default gracefully
    games_this_period = player_info.get("scheduledGames", 0)
    probable_starts = player_info.get("probableStarts", 0)

    return Player(
        player_id=player_id,
        name=name,
        team=team,
        eligible_slots=unique_slots,
        status=injury_status if injury_status else "ACTIVE",
        on_my_roster=on_my_roster,
        percent_owned=float(percent_owned),
        batting_order=int(batting_order_pos) if isinstance(batting_order_pos, (int, float)) else 0,
        proj_points=float(proj_points),
        proj_stats=proj_stats,
        games_this_period=int(games_this_period),
        probable_starts=int(probable_starts),
    )


def _find_my_team_id(teams: list[dict]) -> Optional[int]:
    """Find my team by matching SWID against owners list."""
    swid = settings.ESPN_SWID.strip("{}")
    for team in teams:
        owners = team.get("owners", [])
        for owner in owners:
            owner_stripped = owner.strip("{}")
            if owner_stripped.lower() == swid.lower():
                return team.get("id")
    # Fallback to ESPN_TEAM_ID setting
    return settings.ESPN_TEAM_ID


class ESPNClient:
    """Client for ESPN Fantasy Baseball internal API."""

    def __init__(self) -> None:
        self.session = _build_session()
        self.base_url = settings.espn_base_url

    def get_settings(self) -> LeagueSettings:
        """Fetch league settings and build lineup slot list with unique labels."""
        resp = get_with_retry(
            self.session,
            self.base_url,
            params={"view": ["mSettings", "mTeam"]},
        )
        data = resp.json()

        settings_data = data.get("settings", {})
        roster_settings = settings_data.get("rosterSettings", {})
        scoring_settings = settings_data.get("scoringSettings", {})

        lineup_slot_counts: dict[str, int] = roster_settings.get("lineupSlotCounts", {})
        roster_size = roster_settings.get("rosterSize", 25)
        scoring_type = scoring_settings.get("scoringType", "POINTS")
        trade_deadline = settings_data.get("tradeSettings", {}).get("deadlineDate")
        waiver_type = settings_data.get("waiverSettings", {}).get("waiverOrderType", "UNKNOWN")

        scoring_period = data.get("scoringPeriodId", 1)

        # Build unique slot labels
        name_counter: dict[str, int] = defaultdict(int)
        lineup_slots: list[LineupSlot] = []
        for slot_id_str, count in lineup_slot_counts.items():
            slot_id = int(slot_id_str)
            slot_name = SLOT_ID_MAP.get(slot_id, f"SLOT{slot_id}")
            is_active = slot_id in ACTIVE_SLOT_IDS
            for _ in range(count):
                name_counter[slot_name] += 1
                label = f"{slot_name}{name_counter[slot_name]}"
                lineup_slots.append(
                    LineupSlot(
                        slot_id=slot_id,
                        slot_name=slot_name,
                        slot_label=label,
                        is_active=is_active,
                    )
                )

        return LeagueSettings(
            scoring_type=scoring_type,
            lineup_slots=lineup_slots,
            roster_size=roster_size,
            trade_deadline=str(trade_deadline) if trade_deadline else None,
            waiver_type=waiver_type,
            scoring_period=scoring_period,
        )

    def get_my_roster(self) -> list[Player]:
        """Fetch my roster by matching SWID against owners."""
        resp = get_with_retry(
            self.session,
            self.base_url,
            params={"view": ["mRoster", "mTeam"]},
        )
        data = resp.json()

        teams: list[dict] = data.get("teams", [])
        my_team_id = _find_my_team_id(teams)

        roster: list[Player] = []
        for team in teams:
            if team.get("id") != my_team_id:
                continue
            entries = team.get("roster", {}).get("entries", [])
            for entry in entries:
                player = _parse_player(entry, on_my_roster=True)
                roster.append(player)
        return roster

    def get_free_agents(
        self,
        max_owned_pct: float = 40.0,
        limit: int = 50,
    ) -> list[Player]:
        """Fetch free agents sorted by ownership descending."""
        x_fantasy_filter = json.dumps(
            {
                "players": {
                    "filterStatus": {"value": ["FREEAGENT", "WAIVERS"]},
                    "sortPercOwned": {"sortAsc": False, "sortPriority": 1},
                    "limit": limit,
                    "filterOwned": {"value": False},
                }
            }
        )
        resp = get_with_retry(
            self.session,
            self.base_url,
            params={"view": "kona_player_info"},
            headers={"X-Fantasy-Filter": x_fantasy_filter},
        )
        data = resp.json()

        players: list[Player] = []
        for entry in data.get("players", []):
            player = _parse_player(entry, on_my_roster=False)
            if player.percent_owned <= max_owned_pct:
                players.append(player)
        return players

    def get_current_matchup(self) -> Optional[Matchup]:
        """Find the undecided matchup containing my team."""
        resp = get_with_retry(
            self.session,
            self.base_url,
            params={"view": ["mMatchupScore", "mTeam"]},
        )
        data = resp.json()

        teams: list[dict] = data.get("teams", [])
        my_team_id = _find_my_team_id(teams)
        if my_team_id is None:
            return None

        scoring_period = data.get("scoringPeriodId", 1)
        schedule: list[dict] = data.get("schedule", [])

        for matchup in schedule:
            if matchup.get("winner", "UNDECIDED") != "UNDECIDED":
                continue
            home = matchup.get("home", {})
            away = matchup.get("away", {})
            home_id = home.get("teamId")
            away_id = away.get("teamId")

            if my_team_id not in (home_id, away_id):
                continue

            if my_team_id == home_id:
                my_score = home.get("totalPoints")
                opp_score = away.get("totalPoints")
                opp_team_id = away_id
            else:
                my_score = away.get("totalPoints")
                opp_score = home.get("totalPoints")
                opp_team_id = home_id

            return Matchup(
                my_team_id=my_team_id,
                opp_team_id=opp_team_id or 0,
                scoring_period=scoring_period,
                my_score=float(my_score) if my_score is not None else None,
                opp_score=float(opp_score) if opp_score is not None else None,
            )

        return None
