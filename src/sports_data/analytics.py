"""Form and home/away analytics derived from cleaned results."""
from __future__ import annotations

import pandas as pd


def _result_letter(goals_for: int, goals_against: int) -> str:
    return "W" if goals_for > goals_against else "D" if goals_for == goals_against else "L"


def team_form(matches: pd.DataFrame, last_n: int = 5) -> pd.DataFrame:
    """Last-N form string (oldest to newest) and points taken, per team."""
    finished = matches[matches["finished"]].sort_values("kickoff_utc")
    records: dict[str, list[str]] = {}
    for row in finished.itertuples():
        records.setdefault(row.home_team, []).append(
            _result_letter(row.home_goals, row.away_goals))
        records.setdefault(row.away_team, []).append(
            _result_letter(row.away_goals, row.home_goals))
    rows = []
    for team, letters in records.items():
        recent = letters[-last_n:]
        rows.append({"team": team, "form_last5": "".join(recent),
                     "points_last5": sum({"W": 3, "D": 1, "L": 0}[c] for c in recent)})
    return pd.DataFrame(rows).sort_values(
        ["points_last5", "team"], ascending=[False, True]).reset_index(drop=True)


def home_away_splits(matches: pd.DataFrame) -> pd.DataFrame:
    """Points, goals and win rate split by home and away, per team."""
    finished = matches[matches["finished"]]
    rows = []
    teams = sorted(set(finished["home_team"]) | set(finished["away_team"]))
    for team in teams:
        home = finished[finished["home_team"] == team]
        away = finished[finished["away_team"] == team]
        def points(frame, gf, ga):
            return int(((frame[gf] > frame[ga]) * 3 + (frame[gf] == frame[ga])).sum())
        rows.append({
            "team": team,
            "home_played": len(home), "home_points": points(home, "home_goals", "away_goals"),
            "home_goals": int(home["home_goals"].sum()),
            "away_played": len(away), "away_points": points(away, "away_goals", "home_goals"),
            "away_goals": int(away["away_goals"].sum()),
        })
    frame = pd.DataFrame(rows)
    frame["home_ppg"] = (frame["home_points"] / frame["home_played"]).round(2)
    frame["away_ppg"] = (frame["away_points"] / frame["away_played"]).round(2)
    return frame.sort_values("home_points", ascending=False).reset_index(drop=True)


def season_summary(matches: pd.DataFrame) -> dict:
    """Headline season numbers for reporting."""
    finished = matches[matches["finished"]]
    goals = finished["home_goals"] + finished["away_goals"]
    return {
        "matches_total": int(len(matches)),
        "matches_finished": int(len(finished)),
        "teams": int(len(set(matches["home_team"]) | set(matches["away_team"]))),
        "total_goals": int(goals.sum()),
        "goals_per_match": round(float(goals.mean()), 2),
        "home_wins": int((finished["home_goals"] > finished["away_goals"]).sum()),
        "draws": int((finished["home_goals"] == finished["away_goals"]).sum()),
        "away_wins": int((finished["home_goals"] < finished["away_goals"]).sum()),
        "clean_sheets": int(((finished["home_goals"] == 0) | (finished["away_goals"] == 0)).sum()),
    }
