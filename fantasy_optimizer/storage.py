"""SQLite snapshot storage for historical trend tracking."""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd

try:
    from .models import Matchup, OptimizedLineup, Player, WaiverCandidate
    from .settings import settings
except ImportError:
    from fantasy_optimizer.models import Matchup, OptimizedLineup, Player, WaiverCandidate
    from fantasy_optimizer.settings import settings

logger = logging.getLogger(__name__)


class SnapshotStore:
    """Persist and query optimizer snapshots."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = Path(db_path or settings.DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    roster_json TEXT,
                    lineup_json TEXT,
                    waivers_json TEXT,
                    matchup_json TEXT
                )
                """
            )
            conn.commit()

    def save_snapshot(
        self,
        roster: list[Player],
        lineup: OptimizedLineup,
        waivers: list[WaiverCandidate],
        matchup: Optional[Matchup] = None,
    ) -> int:
        created_at = datetime.now(timezone.utc).isoformat()
        roster_json = json.dumps([p.to_dict() for p in roster])
        lineup_json = json.dumps(lineup.to_dict())
        waivers_json = json.dumps([w.to_dict() for w in waivers])
        matchup_json = json.dumps(matchup.to_dict() if matchup else None)

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO snapshots (created_at, roster_json, lineup_json, waivers_json, matchup_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (created_at, roster_json, lineup_json, waivers_json, matchup_json),
            )
            conn.commit()
            return cur.lastrowid  # type: ignore[return-value]

    def list_snapshots(self, limit: int = 20) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, created_at FROM snapshots ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{"id": r[0], "created_at": r[1]} for r in rows]

    def history_dataframe(self, limit: int = 100) -> pd.DataFrame:
        """Build a DataFrame of snapshot metrics for trend charts."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, created_at, lineup_json, waivers_json, matchup_json "
                "FROM snapshots ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()

        records = []
        for row in rows:
            snap_id, created_at, lineup_json, waivers_json, matchup_json = row
            try:
                lineup_data = json.loads(lineup_json or "{}")
                lineup_total = lineup_data.get("total_proj")
            except Exception:
                lineup_total = None

            try:
                waivers_data = json.loads(waivers_json or "[]")
                waiver_count = len(waivers_data)
                top_waiver_value = waivers_data[0]["value_add"] if waivers_data else None
            except Exception:
                waiver_count = 0
                top_waiver_value = None

            try:
                matchup_data = json.loads(matchup_json or "null")
                my_score = matchup_data["my_score"] if matchup_data else None
                opp_score = matchup_data["opp_score"] if matchup_data else None
            except Exception:
                my_score = None
                opp_score = None

            records.append(
                {
                    "snapshot_id": snap_id,
                    "created_at": created_at,
                    "lineup_total_proj": lineup_total,
                    "waiver_count": waiver_count,
                    "top_waiver_value": top_waiver_value,
                    "my_score": my_score,
                    "opp_score": opp_score,
                }
            )

        df = pd.DataFrame(records)
        if not df.empty:
            df["created_at"] = pd.to_datetime(df["created_at"], utc=True, errors="coerce")
            df = df.sort_values("snapshot_id")
        return df
