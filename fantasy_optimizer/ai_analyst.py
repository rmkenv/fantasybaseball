"""AI-powered analysis via Ollama Cloud (OpenAI-compatible API)."""

from __future__ import annotations

import json
import logging
from typing import Optional

from openai import OpenAI

try:
    from .models import Matchup, OptimizedLineup, WaiverCandidate
    from .settings import settings
except ImportError:
    from fantasy_optimizer.models import Matchup, OptimizedLineup, WaiverCandidate
    from fantasy_optimizer.settings import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are an expert fantasy baseball analyst. Use structured data to give concise, "
    "actionable, data-driven advice. Prioritize winning the current scoring period."
)


def _get_client() -> OpenAI:
    return OpenAI(
        base_url=settings.OLLAMA_BASE_URL,
        api_key=settings.OLLAMA_API_KEY,
    )


def _chat(prompt: str) -> str:
    client = _get_client()
    response = client.chat.completions.create(
        model=settings.OLLAMA_MODEL,
        max_tokens=1000,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    )
    return response.choices[0].message.content or ""


class AIAnalyst:
    """Generate AI-powered fantasy baseball analysis."""

    def explain_lineup(
        self,
        lineup: OptimizedLineup,
        matchup: Optional[Matchup] = None,
    ) -> str:
        """Generate lineup explanation with key start/sit calls and risks."""
        slot_data = [
            {
                "slot": label,
                "player": p.name,
                "team": p.team,
                "proj": round(p.proj_points, 1),
                "games": p.games_this_period,
                "starts": p.probable_starts,
                "status": p.status,
            }
            for label, p in sorted(lineup.slots.items())
        ]
        prompt_parts = [
            f"Here is my optimized fantasy baseball lineup for this scoring period:",
            f"Total projected points: {lineup.total_proj:.1f}",
            f"Lineup:\n{json.dumps(slot_data, indent=2)}",
        ]
        if matchup:
            prompt_parts.append(
                f"\nCurrent matchup: My score {matchup.my_score} vs opponent {matchup.opp_score}"
            )
        prompt_parts.append(
            "\nPlease provide: (1) a brief summary of lineup strength, "
            "(2) key start/sit decisions to monitor, (3) biggest risks this week."
        )
        return _chat("\n".join(prompt_parts))

    def explain_waivers(
        self,
        candidates: list[WaiverCandidate],
        top_n: int = 5,
    ) -> str:
        """Generate waiver wire recommendations ranked by urgency."""
        top = candidates[:top_n]
        waiver_data = [
            {
                "add": c.player.name,
                "drop": c.replaces.name if c.replaces else "N/A",
                "value_add": round(c.value_add, 1),
                "priority": round(c.priority_score, 1),
                "reason": c.reason,
            }
            for c in top
        ]
        prompt = (
            f"Here are my top waiver wire candidates:\n"
            f"{json.dumps(waiver_data, indent=2)}\n\n"
            "Please rank these by urgency and name the single best move I should make immediately. "
            "Explain why it is the highest priority."
        )
        return _chat(prompt)

    def weekly_brief(
        self,
        lineup: OptimizedLineup,
        waivers: list[WaiverCandidate],
        matchup: Optional[Matchup] = None,
    ) -> str:
        """Generate a concise weekly brief in markdown."""
        top3 = waivers[:3]
        waiver_summary = [
            f"- Add {c.player.name}, drop {c.replaces.name if c.replaces else 'N/A'} "
            f"(+{c.value_add:.1f} pts)"
            for c in top3
        ]
        matchup_line = ""
        if matchup:
            matchup_line = (
                f"Current score: {matchup.my_score} vs opponent {matchup.opp_score}. "
            )

        prompt = (
            f"Lineup total projected: {lineup.total_proj:.1f} pts. "
            f"{matchup_line}"
            f"Top 3 waiver moves:\n" + "\n".join(waiver_summary) + "\n\n"
            "Write a concise weekly fantasy baseball brief in markdown. "
            "Cover: lineup outlook, top waiver priority, and what I need to win this matchup."
        )
        return _chat(prompt)
