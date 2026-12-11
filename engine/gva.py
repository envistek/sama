"""
SAMA-Adapt | Gender Vulnerability Assessment (GVA) engine.

Pure-Python port of the GVA workbook macros. Every function mirrors one
Excel/VBA step so results can be checked cell by cell against the workbook:

    score_responses()       <- ConvertAnswersToMarks
    village_averages()      <- CalculateVillageWiseAverages
    vulnerability_index()   <- CalculateVillageVulnerabilityIndex
    vulnerability_drivers() <- FilterVillagesByThresholdDynamicDelimited
    adaptation_plan()       <- CreateVillagewiseAdaptation

No Streamlit imports here, so the same engine can later sit behind an API.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

VILLAGE_COL = "Village:"
CATEGORIES = ["Adaptive Capacity", "Exposure", "Sensitivity"]
EXCLUDED_FROM_AVERAGES = [
    "Crop cultivated",
    "Which crop is highly affected due to climate change?",
    "Actions to be addressed as Climate Change adaptation strategies on agriculture? (Select all that apply)",
    "Actions to be addressed as Climate Change adaptation strategies on water resources? (Select all that apply)",
]


# ---------------------------------------------------------------- helpers
def _is_num(v) -> bool:
    if v is None:
        return False
    if isinstance(v, (int, float)) and not pd.isna(v):
        return True
    s = str(v).strip()
    if s == "":
        return False
    try:
        float(s)
        return True
    except ValueError:
        return False


def _norm(v) -> str:
    """Text form used for answer matching (5.0 -> '5')."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


# ---------------------------------------------------------------- config
@dataclass
class GVAConfig:
    question_answers: pd.DataFrame  # Question, Answers, Mark
    category_map: dict              # question -> category (lower case)
    gender_map: dict                # question -> 'gender-specific' / 'non-gender'
    gender_reason: dict             # question -> reasoning text
    thresholds: dict                # question -> threshold
    adaptation: pd.DataFrame        # question, water action, agriculture action
    pra: pd.DataFrame               # village, PRA strategy 1..n

    @classmethod
    def from_folder(cls, folder: str | Path) -> "GVAConfig":
        f = Path(folder)
        rd = lambda n: pd.read_csv(f / n, dtype=str, keep_default_na=False)
        qa = rd("question_answers.csv")
        cat = rd("category_mapping.csv")
        gen = rd("gender_mapping.csv")
        thr = rd("driver_thresholds.csv")
        ada = rd("adaptation_mapping.csv")
        pra = rd("pra_strategies.csv")

        def mapping(df, lower=True, col=1):
            out = {}
            for _, r in df.iterrows():
                q, v = r.iloc[0].strip(), r.iloc[col].strip()
                if q and v:
                    out[q] = v.lower() if lower else v
            return out

        thresholds = {}
        for _, r in thr.iterrows():
            q = r.iloc[0].strip()
            if q:
                thresholds[q] = float(r.iloc[1]) if _is_num(r.iloc[1]) else 0.0
        return cls(
            question_answers=qa,
            category_map=mapping(cat),
            gender_map=mapping(gen),
            gender_reason=mapping(gen, lower=False, col=2) if gen.shape[1] > 2 else {},
            thresholds=thresholds,
            adaptation=ada,
            pra=pra,
        )


# ---------------------------------------------------------------- step 1
def score_responses(survey: pd.DataFrame, cfg: GVAConfig) -> pd.DataFrame:
    """Replace each answer with its mark; unmatched answers stay as text."""
    lut = {}
    for _, r in cfg.question_answers.iterrows():
        key = (r.iloc[0], r.iloc[1])
        if key not in lut:  # VBA takes the first match
            lut[key] = r.iloc[2]
    out = survey.copy()
    for col in survey.columns[1:]:  # first column (ID) copied as is
        out[col] = [
            (float(lut[(col, _norm(v))]) if _is_num(lut[(col, _norm(v))]) else lut[(col, _norm(v))])
            if (col, _norm(v)) in lut else v
            for v in survey[col]
        ]
    return out


# ---------------------------------------------------------------- step 2
def village_averages(scored: pd.DataFrame, strict_excel: bool = True) -> pd.DataFrame:
    """Mean mark per village for every numeric question.

    strict_excel=True mirrors the workbook exactly: a column counts as numeric
    when the first respondent's value is numeric, and the divisor is the number
    of respondents in the village (blank or unscored answers count as zero).

    strict_excel=False (used for mapped surveys): a column counts when any
    answer is scored, and unscored answers are treated as missing, not zero.
    """
    first = scored.iloc[0]
    df = scored.copy()
    df["_v"] = df[VILLAGE_COL].astype(str).str.strip()
    df = df[df["_v"] != ""]
    if strict_excel:
        cols = [c for c in scored.columns
                if c != VILLAGE_COL and c not in EXCLUDED_FROM_AVERAGES and _is_num(first[c])]
        num = df[cols].apply(lambda s: pd.to_numeric(s, errors="coerce")).fillna(0.0)
        num["_v"] = df["_v"]
        res = num.groupby("_v", sort=False).sum().div(num.groupby("_v", sort=False).size(), axis=0)
    else:
        pool = [c for c in scored.columns[1:] if c != VILLAGE_COL and c not in EXCLUDED_FROM_AVERAGES]
        num = df[pool].apply(lambda s: pd.to_numeric(s.map(lambda v: v if _is_num(v) else None),
                                                     errors="coerce"))
        num = num.loc[:, num.notna().any()]
        num["_v"] = df["_v"]
        res = num.groupby("_v", sort=False).mean()
    res.index.name = "Village"
    return res


# ---------------------------------------------------------------- step 3
def vulnerability_index(avgs: pd.DataFrame, cfg: GVAConfig) -> pd.DataFrame:
    """Six sub-indices: Exposure / Sensitivity / Adaptive Capacity x Gender-Specific / Non-Gender."""
    rows = {}
    for village, r in avgs.iterrows():
        sums = {(c, g): [0.0, 0] for c in CATEGORIES for g in ("Gender-Specific", "Non-Gender")}
        for q, v in r.items():
            q2 = str(q).strip()
            if q2 in cfg.category_map and q2 in cfg.gender_map and _is_num(v):
                cat = {"adaptive capacity": "Adaptive Capacity", "exposure": "Exposure",
                       "sensitivity": "Sensitivity"}.get(cfg.category_map[q2])
                if cat is None:
                    continue
                g = "Gender-Specific" if cfg.gender_map[q2] == "gender-specific" else "Non-Gender"
                sums[(cat, g)][0] += float(v)
                sums[(cat, g)][1] += 1
        rows[village] = {f"{c} ({g})": (s / n if n else float("nan")) for (c, g), (s, n) in sums.items()}
    order = [f"{c} ({g})" for c in CATEGORIES for g in ("Gender-Specific", "Non-Gender")]
    out = pd.DataFrame.from_dict(rows, orient="index")[order]
    out.index.name = "Village"
    return out


# ---------------------------------------------------------------- step 4
def vulnerability_drivers(avgs: pd.DataFrame, cfg: GVAConfig, threshold_override: float | None = None):
    """Questions whose village average is above the threshold.

    Returns (drivers: dict village -> [questions in column order],
             summary: DataFrame with count and % of all indicators, sorted).
    """
    drivers = {}
    for village, r in avgs.iterrows():
        found = []
        for q, v in r.items():
            if q in cfg.thresholds:
                t = cfg.thresholds[q] if threshold_override is None else threshold_override
                if float(v) > t:
                    found.append(q)
        if found:
            drivers[village] = found
    total = avgs.shape[1]
    summ = pd.DataFrame(
        [{"Village": v, "Driver share (%)": len(d) / total * 100, "Count": len(d)} for v, d in drivers.items()]
    )
    if not summ.empty:
        summ = summ.sort_values("Count", ascending=False, kind="stable").reset_index(drop=True)
    return drivers, summ


# ---------------------------------------------------------------- step 5
def _exchange_sort_desc(items):
    """Same (unstable) exchange sort as the VBA, so ties land identically."""
    a = list(items)
    for m in range(len(a) - 1):
        for n in range(m + 1, len(a)):
            if a[m][1] < a[n][1]:
                a[m], a[n] = a[n], a[m]
    return a


def adaptation_plan(drivers: dict, avgs: pd.DataFrame, cfg: GVAConfig) -> dict:
    """For each village: drivers ranked by score, with water, agriculture and PRA actions."""
    ada_lut = {}
    for _, r in cfg.adaptation.iterrows():
        # first, case-insensitive match (as VLOOKUP); spaces trimmed because
        # some mapping cells carry a stray trailing space
        k = str(r.iloc[0]).strip().lower()
        if k not in ada_lut:
            ada_lut[k] = (r.iloc[1], r.iloc[2])
    pra_lut = {str(r.iloc[0]).strip(): [s.strip() for s in r.iloc[1:] if str(s).strip()]
               for _, r in cfg.pra.iterrows()}
    plan = {}
    for village, qs in drivers.items():
        scored = [(q, float(avgs.loc[village, q]) if q in avgs.columns else 0.0) for q in qs]
        ranked = _exchange_sort_desc(scored)
        rows = []
        for q, score in ranked:
            w, a = ada_lut.get(q.strip().lower(), ("", ""))
            rows.append({
                "Driver": q,
                "Score": score,
                "Category": cfg.category_map.get(q.strip(), "").title(),
                "Gender lens": cfg.gender_map.get(q.strip(), "").title(),
                "Water action": w or "No water action found",
                "Agriculture action": a or "No agriculture action found",
            })
        pra = pra_lut.get(str(village).strip(), [])[: len(qs)]
        plan[village] = {"actions": pd.DataFrame(rows), "pra": pra}
    return plan


# ---------------------------------------------------------------- one call
def run_gva(survey: pd.DataFrame, cfg: GVAConfig, threshold_override: float | None = None,
            strict_excel: bool = True) -> dict:
    scored = score_responses(survey, cfg)
    avgs = village_averages(scored, strict_excel)
    index = vulnerability_index(avgs, cfg)
    drivers, summary = vulnerability_drivers(avgs, cfg, threshold_override)
    plan = adaptation_plan(drivers, avgs, cfg)
    return {"scored": scored, "averages": avgs, "index": index,
            "drivers": drivers, "driver_summary": summary, "plan": plan}


def load_survey(path_or_buffer) -> pd.DataFrame:
    name = getattr(path_or_buffer, "name", str(path_or_buffer)).lower()
    if name.endswith((".xlsx", ".xlsm", ".xls")):
        df = pd.read_excel(path_or_buffer, sheet_name=0, dtype=object)
    else:
        df = pd.read_csv(path_or_buffer, dtype=str, keep_default_na=False)
    df = df.dropna(how="all")
    df = df[df.iloc[:, 0].astype(str).str.strip().isin(["", "nan", "None"]) == False]  # noqa: E712
    return df.reset_index(drop=True)
