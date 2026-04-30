"""Streamlit Fantasy Baseball Optimizer App."""

from __future__ import annotations

import logging
import sys
import os
from typing import Optional

import pandas as pd
import plotly.express as px
import streamlit as st

# Allow running as a top-level script (Streamlit Community Cloud) or as a package
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    # Running as a package (local dev: `streamlit run fantasy_optimizer/app.py`)
    from .ai_analyst import AIAnalyst
    from .cache_utils import load_espn_bundle
    from .models import LeagueSettings, Matchup, OptimizedLineup, Player, WaiverCandidate
    from .optimizer import LineupOptimizer
    from .projections import enrich_projections
    from .settings import settings
    from .storage import SnapshotStore
    from .waivers import WaiverAnalyzer
except ImportError:
    # Running as a plain script (Streamlit Community Cloud)
    from fantasy_optimizer.ai_analyst import AIAnalyst
    from fantasy_optimizer.cache_utils import load_espn_bundle
    from fantasy_optimizer.models import LeagueSettings, Matchup, OptimizedLineup, Player, WaiverCandidate
    from fantasy_optimizer.optimizer import LineupOptimizer
    from fantasy_optimizer.projections import enrich_projections
    from fantasy_optimizer.settings import settings
    from fantasy_optimizer.storage import SnapshotStore
    from fantasy_optimizer.waivers import WaiverAnalyzer

logging.basicConfig(level=settings.LOG_LEVEL)
logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="Fantasy Baseball Optimizer",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Sidebar ──────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("⚾ Fantasy Optimizer")

    if settings.has_required_secrets:
        st.success("✅ Secrets loaded")
    else:
        st.error("❌ Missing secrets — set ESPN_S2, ESPN_SWID, OLLAMA_API_KEY")

    with st.expander("secrets.toml example"):
        st.code(
            """ESPN_LEAGUE_ID=123456
ESPN_YEAR=2026
ESPN_S2="your_espn_s2"
ESPN_SWID="{your-swid}"
OLLAMA_API_KEY="your_key"
OLLAMA_BASE_URL="https://ollama.com/v1"
OLLAMA_MODEL="qwen3:32b-cloud"
""",
            language="toml",
        )

    if st.button("🔄 Clear cache"):
        load_espn_bundle.clear()
        st.success("Cache cleared")

    st.divider()

    waiver_top_n = st.slider("Waiver candidates", min_value=5, max_value=30, value=settings.WAIVER_TOP_N)
    fa_limit = st.slider("FA fetch limit", min_value=20, max_value=150, value=50)

    st.divider()

    fetch_clicked = st.button("🚀 Fetch & Optimize", type="primary", use_container_width=True)

# ── Data loading & optimization ───────────────────────────────────────────────

if fetch_clicked:
    if not settings.has_required_secrets:
        st.error("Cannot fetch — missing ESPN or Ollama credentials. See sidebar.")
        st.stop()

    with st.spinner("Loading ESPN data…"):
        try:
            roster, free_agents, matchup, league_settings = load_espn_bundle(
                max_owned_pct=settings.WAIVER_MAX_OWN_PCT,
                limit=fa_limit,
            )
        except Exception as exc:
            st.error(f"ESPN API error: {exc}")
            logger.exception("ESPN fetch failed")
            st.stop()

    with st.spinner("Enriching projections…"):
        enrich_projections(roster)
        enrich_projections(free_agents)

    with st.spinner("Optimizing lineup…"):
        active_slots = [s for s in league_settings.lineup_slots if s.is_active]
        try:
            opt = LineupOptimizer(roster=roster, active_slots=active_slots)
            lineup: OptimizedLineup = opt.optimize()
        except RuntimeError as exc:
            st.error(f"Optimizer error: {exc}")
            logger.exception("Optimization failed")
            st.stop()

    with st.spinner("Analyzing waivers…"):
        wa = WaiverAnalyzer(my_roster=roster, free_agents=free_agents, top_n=waiver_top_n)
        waivers: list[WaiverCandidate] = wa.analyze()

    with st.spinner("Saving snapshot…"):
        store = SnapshotStore()
        store.save_snapshot(roster=roster, lineup=lineup, waivers=waivers, matchup=matchup)

    st.session_state["roster"] = roster
    st.session_state["free_agents"] = free_agents
    st.session_state["matchup"] = matchup
    st.session_state["league_settings"] = league_settings
    st.session_state["lineup"] = lineup
    st.session_state["waivers"] = waivers
    st.success("Done!")

# ── Guard: require data ───────────────────────────────────────────────────────

if "lineup" not in st.session_state:
    st.info("Click **Fetch & Optimize** in the sidebar to load your league data.")
    st.stop()

lineup: OptimizedLineup = st.session_state["lineup"]
waivers: list[WaiverCandidate] = st.session_state["waivers"]
matchup: Optional[Matchup] = st.session_state.get("matchup")
roster: list[Player] = st.session_state.get("roster", [])

# ── KPI metrics ───────────────────────────────────────────────────────────────

col1, col2, col3, col4 = st.columns(4)
col1.metric("📊 Projected Points", f"{lineup.total_proj:.1f}")
col2.metric("📋 Waiver Moves", len(waivers))
top_value = waivers[0].value_add if waivers else 0.0
col3.metric("🔝 Top Waiver Value", f"+{top_value:.1f}")
if matchup:
    score_str = f"{matchup.my_score or '—'} vs {matchup.opp_score or '—'}"
    col4.metric("⚔️ Current Score", score_str)
else:
    col4.metric("⚔️ Current Score", "N/A")

st.divider()

# ── Tabs ──────────────────────────────────────────────────────────────────────

tab_lineup, tab_waivers, tab_ai, tab_history = st.tabs(
    ["🏆 Optimal Lineup", "📋 Waiver Suggestions", "🤖 AI Analysis", "📈 History"]
)

# ── Tab: Optimal Lineup ───────────────────────────────────────────────────────

with tab_lineup:
    st.subheader("Optimal Active Lineup")
    if lineup.slots:
        rows = []
        for label, player in sorted(lineup.slots.items()):
            rows.append(
                {
                    "Slot": label,
                    "Player": player.name,
                    "Team": player.team,
                    "Status": player.status,
                    "Games": player.games_this_period,
                    "Starts": player.probable_starts,
                    "Proj Pts": round(player.proj_points, 1),
                }
            )
        df_lineup = pd.DataFrame(rows).sort_values("Slot")
        st.dataframe(df_lineup, use_container_width=True, hide_index=True)
        st.caption(lineup.reasoning)
    else:
        st.warning("No lineup slots filled.")

# ── Tab: Waiver Suggestions ───────────────────────────────────────────────────

with tab_waivers:
    st.subheader("Waiver Wire Recommendations")
    if waivers:
        rows = []
        for c in waivers:
            rows.append(
                {
                    "Add": c.player.name,
                    "Drop": c.replaces.name if c.replaces else "—",
                    "Value Add": round(c.value_add, 1),
                    "Priority": round(c.priority_score, 1),
                    "Games": c.player.games_this_period,
                    "Starts": c.player.probable_starts,
                    "% Owned": f"{c.player.percent_owned:.0f}%",
                    "Reason": c.reason,
                }
            )
        df_waivers = pd.DataFrame(rows)
        st.dataframe(df_waivers, use_container_width=True, hide_index=True)
    else:
        st.info("No positive-value waiver moves found. Your roster looks solid!")

# ── Tab: AI Analysis ──────────────────────────────────────────────────────────

with tab_ai:
    st.subheader("AI-Powered Analysis")

    if not settings.OLLAMA_API_KEY:
        st.warning("Set OLLAMA_API_KEY to enable AI analysis.")
    else:
        if st.button("🤖 Generate AI Brief", type="primary"):
            analyst = AIAnalyst()
            with st.spinner("Generating weekly brief…"):
                try:
                    brief = analyst.weekly_brief(lineup=lineup, waivers=waivers, matchup=matchup)
                    st.session_state["ai_brief"] = brief
                except Exception as exc:
                    st.error(f"AI error: {exc}")
                    logger.exception("AI brief failed")

            with st.spinner("Generating waiver analysis…"):
                try:
                    waiver_analysis = analyst.explain_waivers(candidates=waivers)
                    st.session_state["ai_waivers"] = waiver_analysis
                except Exception as exc:
                    st.error(f"AI waiver analysis error: {exc}")

        if "ai_brief" in st.session_state:
            st.markdown("### Weekly Brief")
            st.markdown(st.session_state["ai_brief"])

        if "ai_waivers" in st.session_state:
            st.markdown("### Waiver Recommendations")
            st.markdown(st.session_state["ai_waivers"])

# ── Tab: History ──────────────────────────────────────────────────────────────

with tab_history:
    st.subheader("Snapshot History")
    store = SnapshotStore()

    snapshots = store.list_snapshots(limit=20)
    if snapshots:
        st.dataframe(pd.DataFrame(snapshots).sort_values("id", ascending=False), hide_index=True)
    else:
        st.info("No snapshots yet. Click Fetch & Optimize to save the first one.")

    df_hist = store.history_dataframe(limit=100)

    if df_hist.empty:
        st.info("No historical data to chart yet.")
    else:
        st.markdown("#### Projected Points Over Time")
        fig1 = px.line(
            df_hist,
            x="created_at",
            y="lineup_total_proj",
            markers=True,
            labels={"created_at": "Time", "lineup_total_proj": "Proj Pts"},
        )
        st.plotly_chart(fig1, use_container_width=True)

        st.markdown("#### Top Waiver Value Over Time")
        fig2 = px.bar(
            df_hist,
            x="created_at",
            y="top_waiver_value",
            labels={"created_at": "Time", "top_waiver_value": "Top Waiver +Pts"},
        )
        st.plotly_chart(fig2, use_container_width=True)

        score_df = df_hist.dropna(subset=["my_score"])
        if not score_df.empty:
            st.markdown("#### Matchup Score Over Time")
            fig3 = px.line(
                score_df.melt(
                    id_vars="created_at",
                    value_vars=["my_score", "opp_score"],
                    var_name="Team",
                    value_name="Score",
                ),
                x="created_at",
                y="Score",
                color="Team",
                markers=True,
                labels={"created_at": "Time"},
            )
            st.plotly_chart(fig3, use_container_width=True)
