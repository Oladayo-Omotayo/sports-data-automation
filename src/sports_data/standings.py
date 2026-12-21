"""League standings recomputed from raw results, plus reconciliation.

Football scoring rules implemented here:
- 3 points for a win, 1 for a draw, 0 for a loss;
- teams level on points are separated by goal difference, then by
  goals scored (the Bundesliga's first two tiebreakers). Head-to-head
  and further tiebreakers are noted as a limitation in the README.
Recomputing the table from match results and reconciling it against the
provider's official table is the core data-quality check of this project:
if the two disagree, the automation has a bug or the feed has changed.
"""
from __future__ import annotations

import pandas as pd

COLUMNS = ["position", "team_id", "team", "played", "won", "drawn", "lost",
           "goals_for", "goals_against", "goal_diff", "points"]


def compute_standings(matches: pd.DataFrame) -> pd.DataFrame:
    """Build the league table from finished matches only."""
    finished = matches[matches["finished"]].copy()
    teams: dict[int, dict] = {}

    def entry(team_id: int, name: str) -> dict:
        return teams.setdefault(team_id, {
            "team_id": team_id, "team": name, "played": 0, "won": 0,
            "drawn": 0, "lost": 0, "goals_for": 0, "goals_against": 0,
            "points": 0})

    for row in finished.itertuples():
        home = entry(row.home_team_id, row.home_team)
        away = entry(row.away_team_id, row.away_team)
        home["played"] += 1
        away["played"] += 1
        home["goals_for"] += row.home_goals
        home["goals_against"] += row.away_goals
        away["goals_for"] += row.away_goals
        away["goals_against"] += row.home_goals
        if row.home_goals > row.away_goals:
            home["won"] += 1; home["points"] += 3; away["lost"] += 1
        elif row.home_goals < row.away_goals:
            away["won"] += 1; away["points"] += 3; home["lost"] += 1
        else:
            home["drawn"] += 1; away["drawn"] += 1
            home["points"] += 1; away["points"] += 1

    table = pd.DataFrame(teams.values())
    table["goal_diff"] = table["goals_for"] - table["goals_against"]
    table = table.sort_values(
        ["points", "goal_diff", "goals_for", "team"],
        ascending=[False, False, False, True]).reset_index(drop=True)
    table.insert(0, "position", range(1, len(table) + 1))
    return table[COLUMNS]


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
