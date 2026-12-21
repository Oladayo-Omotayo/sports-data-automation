"""Cleaning and validation of raw OpenLigaDB match payloads.

The API returns nested JSON: each match carries half-time and full-time
result objects. Only the full-time result (``After90Minutes``) counts
towards the league table. Validation is strict: a finished match without
a full-time score, a duplicated match ID, or a negative score raises
immediately rather than silently corrupting downstream analytics.
"""
from __future__ import annotations

import logging

import pandas as pd

log = logging.getLogger(__name__)


def _full_time_score(match: dict) -> tuple[int, int] | None:
    for result in match.get("matchResults") or []:
        if result.get("resultTypeKind") == "After90Minutes":
            return int(result["pointsTeam1"]), int(result["pointsTeam2"])
    return None


def matches_to_frame(raw: list[dict]) -> pd.DataFrame:
    """Flatten raw match JSON into one validated row per match."""
    rows, seen_ids = [], set()
    for match in raw:
        match_id = match["matchID"]
        if match_id in seen_ids:
            raise ValueError(f"duplicate matchID in payload: {match_id}")
        seen_ids.add(match_id)
        finished = bool(match.get("matchIsFinished"))
        score = _full_time_score(match)
        if finished and score is None:
            raise ValueError(f"finished match {match_id} has no full-time result")
        if score is not None and (score[0] < 0 or score[1] < 0):
            raise ValueError(f"negative score in match {match_id}")
        rows.append({
            "match_id": match_id,
            "matchday": (match.get("group") or {}).get("groupOrderID"),
            "kickoff_utc": match.get("matchDateTimeUTC"),
            "home_team_id": match["team1"]["teamId"],
            "home_team": match["team1"]["teamName"],
            "away_team_id": match["team2"]["teamId"],
            "away_team": match["team2"]["teamName"],
            "finished": finished,
            "home_goals": score[0] if score else None,
            "away_goals": score[1] if score else None,
        })
    frame = pd.DataFrame(rows)
    frame["kickoff_utc"] = pd.to_datetime(frame["kickoff_utc"], utc=True, errors="coerce")
    frame = frame.sort_values(["matchday", "kickoff_utc", "match_id"]).reset_index(drop=True)
    log.info("cleaned %d matches (%d finished)", len(frame), int(frame["finished"].sum()))
    return frame


def official_table_to_frame(raw: list[dict]) -> pd.DataFrame:
    """Normalise the provider's official table for reconciliation."""
    frame = pd.DataFrame([{
        "team_id": row["teamId"], "team": row["teamName"],
        "played": row["matches"], "won": row["won"], "drawn": row["draw"],
        "lost": row["lost"], "goals_for": row["goals"],
        "goals_against": row["opponentGoals"], "goal_diff": row["goalDiff"],
        "points": row["points"],
    } for row in raw])
    frame.insert(0, "position", range(1, len(frame) + 1))
    return frame
