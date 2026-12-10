"""
SAMA-Adapt | Action-to-finance matching (demonstration module).

Each adaptation action is matched to indicative funding windows using the
keyword rules in config/funding_sources.csv. The rules are transparent and
editable; they suggest where to look, they do not confirm eligibility.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_sources(folder: str | Path) -> pd.DataFrame:
    df = pd.read_csv(Path(folder) / "funding_sources.csv", dtype=str, keep_default_na=False)
    df["_kw"] = df["Match keywords"].str.lower().str.split("|")
    return df


def match_action(action: str, sources: pd.DataFrame, top: int = 3) -> list[str]:
    text = str(action).lower()
    scores = []
    for _, s in sources.iterrows():
        hits = sum(1 for k in s["_kw"] if k and k in text)
        if hits:
            scores.append((hits, s["Funding window"]))
    scores.sort(key=lambda x: -x[0])
    return [name for _, name in scores[:top]]


def finance_table(village_plan: dict, sources: pd.DataFrame) -> pd.DataFrame:
    """One row per unique action for a village, with suggested funding windows."""
    acts = village_plan["actions"]
    rows, seen = [], set()

    def add(action, sector, driver="", gender=""):
        if not action or action.startswith("No ") or action in seen:
            return
        seen.add(action)
        rows.append({
            "Sector": sector,
            "Action": action,
            "Driver addressed": driver,
            "Gender lens": gender,
            "Suggested funding windows": "; ".join(match_action(action, sources)) or "Review manually",
        })

    for _, r in acts.iterrows():
        add(r["Water action"], "Water", r["Driver"], r["Gender lens"])
        add(r["Agriculture action"], "Agriculture", r["Driver"], r["Gender lens"])
    for p in village_plan["pra"]:
        add(p, "Community (PRA)")
    return pd.DataFrame(rows)
