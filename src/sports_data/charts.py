"""Charts (SVG, colour-blind-safe palette) from computed tables."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BLUE, ORANGE, GREY = "#0072B2", "#E69F00", "#666666"
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False,
                     "axes.spines.right": False})


def points_chart(standings: pd.DataFrame, out: Path) -> Path:
    ordered = standings.sort_values("points")
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(ordered["team"], ordered["points"], color=BLUE)
    for team, pts in zip(ordered["team"], ordered["points"]):
        ax.text(pts + 1, team, str(pts), va="center", fontsize=9)
    ax.set_xlabel("Points"); ax.set_title("Bundesliga 2025/26 — points by team (recomputed from results)")
    ax.set_xlim(0, ordered["points"].max() * 1.12)
    fig.tight_layout(); fig.savefig(out, format="svg"); plt.close(fig)
    return out


def home_away_chart(splits: pd.DataFrame, out: Path) -> Path:
    ordered = splits.sort_values("home_points", ascending=True)
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(ordered["team"], ordered["home_points"], color=BLUE, label="Home points")
    ax.barh(ordered["team"], ordered["away_points"], left=ordered["home_points"],
            color=ORANGE, label="Away points")
    ax.set_xlabel("Points"); ax.legend(frameon=False)
    ax.set_title("Where points were earned — home vs away")
    fig.tight_layout(); fig.savefig(out, format="svg"); plt.close(fig)
    return out


def attack_defence_chart(standings: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.scatter(standings["goals_for"], standings["goals_against"], color=BLUE, s=70)
    for row in standings.itertuples():
        ax.annotate(row.team.replace("FC ", "").replace(" 05", ""),
                    (row.goals_for, row.goals_against), fontsize=7.5,
                    xytext=(4, 4), textcoords="offset points")
    ax.set_xlabel("Goals scored"); ax.set_ylabel("Goals conceded")
    ax.set_title("Attack vs defence (bottom-right is best)")
    fig.tight_layout(); fig.savefig(out, format="svg"); plt.close(fig)
    return out


def top_scorers_chart(scorers: pd.DataFrame, out: Path, title: str) -> Path:
    ordered = scorers.head(10).sort_values("goals")
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.barh(ordered["scorer"], ordered["goals"], color=BLUE)
    for scorer, goals in zip(ordered["scorer"], ordered["goals"]):
        ax.text(goals + 0.4, scorer, str(goals), va="center", fontsize=9)
    ax.set_xlabel("Goals (own goals excluded)"); ax.set_title(title)
    ax.set_xlim(0, ordered["goals"].max() * 1.15)
    fig.tight_layout(); fig.savefig(out, format="svg"); plt.close(fig)
    return out


def minute_of_goal_chart(bands: pd.DataFrame, out: Path, title: str) -> Path:
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.bar(bands["minute_band"], bands["goals"], color=BLUE)
    for band, goals, share in zip(bands["minute_band"], bands["goals"], bands["share_pct"]):
        ax.text(band, goals + 4, f"{goals}\n({share}%)", ha="center", fontsize=8.5)
    ax.set_xlabel("Match minute band"); ax.set_ylabel("Goals")
    ax.set_title(title); ax.set_ylim(0, bands["goals"].max() * 1.22)
    fig.tight_layout(); fig.savefig(out, format="svg"); plt.close(fig)
    return out


def cross_season_chart(summary: pd.DataFrame, out: Path, title: str) -> Path:
    fig, ax = plt.subplots(figsize=(9, 5))
    labels = [f"{int(s)}/{(int(s) + 1) % 100:02d}" for s in summary["season"]]
    ax.bar(labels, summary["goals_per_match"], color=BLUE)
    for label, value in zip(labels, summary["goals_per_match"]):
        ax.text(label, value + 0.05, f"{value:.2f}", ha="center", fontsize=9)
    ax.set_ylabel("Goals per match"); ax.set_title(title)
    ax.set_ylim(0, summary["goals_per_match"].max() * 1.2)
    fig.tight_layout(); fig.savefig(out, format="svg"); plt.close(fig)
    return out
