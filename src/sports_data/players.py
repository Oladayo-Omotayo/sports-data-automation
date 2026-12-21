"""Player-level goal-event analysis from the OpenLigaDB payload.

The provider's ``goals`` list is useful but imperfect: it can contain
placeholder rows with no scorer name and occasional duplicate rows for
the same goal. Parsing therefore keeps named events only and drops an
exact repeat of the same scorer, minute and resulting score
in the same match (a genuine two-goals-in-one-minute brace survives).
Coverage (named events vs total goals from full-time scores) is always
reported alongside the analysis so nobody over-reads an incomplete feed:
for Bundesliga 2025/26 coverage is near-complete, while lower leagues
are much patchier.
"""
from __future__ import annotations

import logging

import pandas as pd

log = logging.getLogger(__name__)

MINUTE_BANDS = [(1, 15), (16, 30), (31, 45), (46, 60), (61, 75), (76, 90), (91, 130)]


def goal_events_to_frame(raw: list[dict]) -> pd.DataFrame:
    """One row per named, de-duplicated goal event."""
    rows = []
    for match in raw:
        seen: set[tuple] = set()
        goals = sorted(match.get("goals") or [], key=lambda g: g.get("goalID") or 0)
        confirmed = {(g.get("goalGetterID"), g.get("matchMinute"))
                     for g in goals if g.get("scoringTeamId")}
        for goal in goals:
            name = (goal.get("goalGetterName") or "").strip()
            if not name:
                continue  # placeholder row, not a scorer event
            if not goal.get("scoringTeamId") and \
                    (goal.get("goalGetterID"), goal.get("matchMinute")) in confirmed:
                continue  # pre-goal placeholder duplicated by a confirmed row
            key = (goal.get("goalGetterID"), goal.get("matchMinute"),
                   goal.get("scoreTeam1"), goal.get("scoreTeam2"))
            if key in seen:
                continue  # duplicate row for the same goal
            seen.add(key)
            scoring_team_id = goal.get("scoringTeamId")
            team = None
            if scoring_team_id == match["team1"]["teamId"]:
                team = match["team1"]["teamName"]
            elif scoring_team_id == match["team2"]["teamId"]:
                team = match["team2"]["teamName"]
            rows.append({
                "match_id": match["matchID"],
                "matchday": (match.get("group") or {}).get("groupOrderID"),
                "minute": goal.get("matchMinute"),
                "scorer_id": goal.get("goalGetterID"),
                "scorer": name,
                "scoring_team_id": scoring_team_id,
                "scoring_team": team,
                "is_penalty": bool(goal.get("isPenalty")),
                "is_own_goal": bool(goal.get("isOwnGoal")),
                "is_overtime": bool(goal.get("isOvertime")),
            })
    frame = pd.DataFrame(rows, columns=["match_id", "matchday", "minute", "scorer_id",
                                        "scorer", "scoring_team_id", "scoring_team",
                                        "is_penalty", "is_own_goal", "is_overtime"])
    log.info("parsed %d named goal events", len(frame))
    return frame


def top_scorers(events: pd.DataFrame, limit: int = 20) -> pd.DataFrame:
    """Goals per scorer (own goals excluded), with penalties split out."""
    scored = events[~events["is_own_goal"]]
    if scored.empty:
        return pd.DataFrame(columns=["rank", "scorer", "team", "goals", "penalties"])
    grouped = (scored.groupby(["scorer_id", "scorer"], as_index=False)
               .agg(team=("scoring_team", lambda s: s.dropna().mode().iloc[0]
                          if s.notna().any() else None),
                    goals=("scorer", "size"),
                    penalties=("is_penalty", "sum")))
    grouped = grouped.sort_values(["goals", "penalties", "scorer"],
                                  ascending=[False, True, True]).head(limit)
    grouped.insert(0, "rank", range(1, len(grouped) + 1))
    return grouped[["rank", "scorer", "team", "goals", "penalties"]].reset_index(drop=True)


def minute_of_goal(events: pd.DataFrame) -> pd.DataFrame:
    """Goal counts and shares by 15-minute band (stoppage time in 90+)."""
    timed = events[events["minute"].notna()]
    rows = []
    for low, high in MINUTE_BANDS:
        label = "90+" if low == 91 else f"{low}-{high}"
        count = int(((timed["minute"] >= low) & (timed["minute"] <= high)).sum())
        rows.append({"minute_band": label, "goals": count,
                     "share_pct": round(100 * count / len(timed), 1) if len(timed) else 0.0})
    return pd.DataFrame(rows)


def goal_event_coverage(events: pd.DataFrame, total_goals: int) -> dict:
    """How much of the season's scoring the named events account for."""
    return {
        "named_goal_events": int(len(events)),
        "total_goals_from_scores": int(total_goals),
        "goal_event_coverage_pct": round(100 * len(events) / total_goals, 1) if total_goals else 0.0,
        "penalties": int(events["is_penalty"].sum()) if len(events) else 0,
        "own_goals": int(events["is_own_goal"].sum()) if len(events) else 0,
    }
