"""League standings recomputed from raw results, plus reconciliation.

Football scoring rules implemented here (DFL Spielordnung, section 2
no. 3(c), as summarised by the Bundesliga Group for 2025/26):
- 3 points for a win, 1 for a draw, 0 for a loss;
- teams level on points are separated, in order, by overall goal
  difference, overall goals scored, the head-to-head comparison
  (points, then goal difference, in matches between the tied teams),
  away goals in the head-to-head comparison, and total away goals.
  If teams are still level the DFL stages a deciding match at a neutral
  venue; this code then falls back to team name purely for a stable,
  deterministic order and flags nothing as decided.
Recomputing the table from match results and reconciling it against the
provider's official table is the core data-quality check of this project:
if the two disagree, the automation has a bug or the feed has changed.
"""
from __future__ import annotations

import pandas as pd

COLUMNS = ["position", "team_id", "team", "played", "won", "drawn", "lost",
           "goals_for", "goals_against", "goal_diff", "points", "away_goals"]


def compute_standings(matches: pd.DataFrame) -> pd.DataFrame:
    """Build the league table from finished matches only."""
    finished = matches[matches["finished"]].copy()
    teams: dict[int, dict] = {}

    def entry(team_id: int, name: str) -> dict:
        return teams.setdefault(team_id, {
            "team_id": team_id, "team": name, "played": 0, "won": 0,
            "drawn": 0, "lost": 0, "goals_for": 0, "goals_against": 0,
            "points": 0, "away_goals": 0})

    for row in finished.itertuples():
        home = entry(row.home_team_id, row.home_team)
        away = entry(row.away_team_id, row.away_team)
        home["played"] += 1
        away["played"] += 1
        home["goals_for"] += row.home_goals
        home["goals_against"] += row.away_goals
        away["goals_for"] += row.away_goals
        away["goals_against"] += row.home_goals
        away["away_goals"] += row.away_goals
        if row.home_goals > row.away_goals:
            home["won"] += 1; home["points"] += 3; away["lost"] += 1
        elif row.home_goals < row.away_goals:
            away["won"] += 1; away["points"] += 3; home["lost"] += 1
        else:
            home["drawn"] += 1; away["drawn"] += 1
            home["points"] += 1; away["points"] += 1

    table = pd.DataFrame(teams.values())
    table["goal_diff"] = table["goals_for"] - table["goals_against"]
    table = _apply_tiebreakers(table, finished)
    table.insert(0, "position", range(1, len(table) + 1))
    return table[COLUMNS]


def _head_to_head(team_ids: set[int], finished: pd.DataFrame) -> dict[int, tuple[int, int, int]]:
    """(points, goal difference, away goals) from matches among tied teams."""
    stats = {tid: [0, 0, 0] for tid in team_ids}  # points, GD, away goals
    subset = finished[finished["home_team_id"].isin(team_ids)
                      & finished["away_team_id"].isin(team_ids)]
    for row in subset.itertuples():
        home, away = stats[row.home_team_id], stats[row.away_team_id]
        home[1] += row.home_goals - row.away_goals
        away[1] += row.away_goals - row.home_goals
        away[2] += row.away_goals
        if row.home_goals > row.away_goals:
            home[0] += 3
        elif row.home_goals < row.away_goals:
            away[0] += 3
        else:
            home[0] += 1; away[0] += 1
    return {tid: tuple(values) for tid, values in stats.items()}


def _apply_tiebreakers(table: pd.DataFrame, finished: pd.DataFrame) -> pd.DataFrame:
    """Order by points, GD, goals scored, then the DFL head-to-head chain."""
    table = table.sort_values(["points", "goal_diff", "goals_for", "team"],
                              ascending=[False, False, False, True]).reset_index(drop=True)
    ordered: list[pd.DataFrame] = []
    for _, group in table.groupby(["points", "goal_diff", "goals_for"], sort=False):
        if len(group) == 1:
            ordered.append(group)
            continue
        h2h = _head_to_head(set(group["team_id"]), finished)
        group = group.assign(
            _h2h_points=[h2h[tid][0] for tid in group["team_id"]],
            _h2h_gd=[h2h[tid][1] for tid in group["team_id"]],
            _h2h_away=[h2h[tid][2] for tid in group["team_id"]])
        group = group.sort_values(
            ["_h2h_points", "_h2h_gd", "_h2h_away", "away_goals", "team"],
            ascending=[False, False, False, False, True])
        ordered.append(group.drop(columns=["_h2h_points", "_h2h_gd", "_h2h_away"]))
    return pd.concat(ordered, ignore_index=True)


def reconcile(computed: pd.DataFrame, official: pd.DataFrame) -> pd.DataFrame:
    """Compare recomputed vs official table; one row per team, diffs flagged."""
    merged = computed.merge(official, on=["team_id", "team"],
                            suffixes=("_computed", "_official"))
    checks = ["position", "played", "won", "drawn", "lost",
              "goals_for", "goals_against", "goal_diff", "points"]
    for col in checks:
        merged[f"{col}_match"] = merged[f"{col}_computed"] == merged[f"{col}_official"]
    merged["all_match"] = merged[[f"{c}_match" for c in checks]].all(axis=1)
    return merged
