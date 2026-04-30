"""Streamlit cache wrappers for ESPN data loading."""

from __future__ import annotations

from typing import Optional

import streamlit as st

try:
    from .espn_client import ESPNClient
    from .models import LeagueSettings, Matchup, Player
except ImportError:
    from fantasy_optimizer.espn_client import ESPNClient
    from fantasy_optimizer.models import LeagueSettings, Matchup, Player


@st.cache_data(ttl=300)
def load_espn_bundle(
    max_owned_pct: float = 40.0,
    limit: int = 50,
) -> tuple[list[Player], list[Player], Optional[Matchup], LeagueSettings]:
    """Cached ESPN data bundle: (roster, free_agents, matchup, league_settings).

    TTL is 5 minutes. Call load_espn_bundle.clear() to force refresh.
    """
    client = ESPNClient()
    roster = client.get_my_roster()
    free_agents = client.get_free_agents(max_owned_pct=max_owned_pct, limit=limit)
    matchup = client.get_current_matchup()
    league_settings = client.get_settings()
    return roster, free_agents, matchup, league_settings
