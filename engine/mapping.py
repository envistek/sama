"""
SAMA-Adapt | questionnaire check and user mapping.

Surveys in the field drift from the template: older versions, reworded
questions, extra spaces in answers, new questions. This module

    check_survey()   compares a survey with the template and proposes a mapping
    build_mapped()   turns the user's mapping into a survey + config the engine runs on
    profile_*()      saves / loads a mapping as JSON, so one survey version
                     can be reused across blocks and states

The template path (a survey that already matches) is untouched, so results
for template data stay identical to the Excel workbook.
"""
from __future__ import annotations

import difflib
import json
import re
import unicodedata
from dataclasses import replace

import pandas as pd

from engine.gva import EXCLUDED_FROM_AVERAGES, VILLAGE_COL, GVAConfig, _is_num, _norm

CATS = ["Exposure", "Sensitivity", "Adaptive Capacity"]
LENSES = ["Gender-Specific", "Non-Gender"]
IGNORE = "Ignore (not scored)"
NEW = "New indicator"
SUGGEST_AT = 0.75  # similarity needed to pre-select a template question

S_MATCH = "Matches template"
S_SIMILAR = "Wording differs"
S_NEW = "New question"
S_TEXT = "ID / free text"
S_VILLAGE = "Village column"
S_PROFILE = "Profile (not scored)"


# ---------------------------------------------------------------- text helpers
def loose(v) -> str:
    """Forgiving form for matching: case, spaces, curly quotes and dashes ignored."""
    s = unicodedata.normalize("NFKC", _norm(v)).lower()
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", "", s)
    return s.rstrip(".?:")


def _sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def _answers(series: pd.Series) -> pd.Series:
    """Distinct non-blank answers with counts, keyed exactly as the engine sees them."""
    vals = [_norm(v) for v in series]
    vals = [v for v in vals if v.strip() != ""]
    return pd.Series(vals, dtype=object).value_counts()


def _template_lut(cfg: GVAConfig) -> dict:
    """template question -> {loose answer: mark} (first match wins, as in the workbook)."""
    lut: dict = {}
    for _, r in cfg.question_answers.iterrows():
        q = str(r.iloc[0]).strip()
        lut.setdefault(q, {}).setdefault(loose(r.iloc[1]), r.iloc[2])
    return lut


def template_questions(cfg: GVAConfig) -> list:
    return list(cfg.category_map.keys())


# ---------------------------------------------------------------- check
def guess_village_col(survey: pd.DataFrame) -> str:
    for c in survey.columns:
        if loose(c).startswith("village"):
            return c
    return survey.columns[0]


def _approx(answer: str, key: dict):
    """Template mark for an answer that is worded a little differently (one clear candidate only)."""
    la = loose(answer)
    if len(la) < 3:
        return None
    hits = {m for k, m in key.items() if k and (la in k or k in la)}
    if len(hits) == 1:
        return hits.pop()
    if not re.search(r"[a-z]{4}", la):  # number ranges like 18-30 vs 18-35 are never guessed
        return None
    best = max(key.items(), key=lambda kv: difflib.SequenceMatcher(None, la, kv[0]).ratio(), default=None)
    if best and difflib.SequenceMatcher(None, la, best[0]).ratio() >= 0.8:
        return best[1]
    return None


def check_survey(survey: pd.DataFrame, cfg: GVAConfig, village_col: str | None = None,
                 profile_cols: list | None = None):
    """Compare a survey with the template.

    Returns (qmap, marks):
      qmap  one row per survey column with status, closest template question,
            and a proposed mapping (Use as / Category / Gender lens)
      marks {column: {answer: mark or None}} proposed answer scores
    """
    village_col = village_col or guess_village_col(survey)
    tq = template_questions(cfg)
    tq_loose = {loose(q): q for q in tq}
    lut = _template_lut(cfg)
    excluded = {loose(q) for q in EXCLUDED_FROM_AVERAGES}
    profile = {loose(c) for c in (profile_cols or [])} - set(tq_loose)
    taken = {tq_loose[loose(c)] for c in survey.columns if loose(c) in tq_loose}
    # best free template question for each non-matching column, strongest pairs first
    cand = []
    for c in survey.columns:
        if loose(c) not in tq_loose:
            cand += [(_sim(c, q), c, q) for q in tq if q not in taken]
    suggest = {}
    for sc, c, q in sorted(cand, key=lambda x: -x[0]):
        if c not in suggest and q not in taken and sc >= SUGGEST_AT:
            suggest[c] = (q, sc)
            taken.add(q)

    rows, marks = [], {}
    for col in survey.columns:
        ans = _answers(survey[col])
        n_resp = int(ans.sum())
        row = {"Survey question": col, "Status": "", "Closest template question": "",
               "Similarity %": None, "Distinct answers": len(ans),
               "Use as": IGNORE, "Category": None, "Gender lens": None, "Check": ""}
        if col == village_col:
            row["Status"] = S_VILLAGE
            rows.append(row)
            continue

        known = tq_loose.get(loose(col))
        if known:
            best, score = known, 1.0
        elif col in suggest:
            best, score = suggest[col]
        else:
            best, score = max(((q, _sim(col, q)) for q in tq), key=lambda x: x[1])
        row["Closest template question"] = best
        row["Similarity %"] = round(score * 100)

        all_num = n_resp > 0 and all(_is_num(a) for a in ans.index)
        free_text = (not all_num) and len(ans) > max(25, 0.5 * max(n_resp, 1))
        if known:
            row["Status"], use = S_MATCH, known
        elif loose(col) in profile:
            row["Status"], use = S_PROFILE, None
        elif loose(col) in excluded or free_text or n_resp == 0:
            row["Status"], use = S_TEXT, None
        elif col in suggest:
            row["Status"], use = S_SIMILAR, best
        else:
            row["Status"], use = S_NEW, NEW

        if use and use != NEW:
            row["Use as"] = use
            row["Category"] = cfg.category_map.get(use, "").title() or None
            row["Gender lens"] = cfg.gender_map.get(use, "").title() or None
        elif use == NEW:
            row["Use as"] = NEW  # category left blank: the user decides

        # proposed answer marks
        m, n_approx, n_num = {}, 0, 0
        key = lut.get(use, {}) if use and use != NEW else {}
        likert = all_num and all(1 <= float(a) <= 5 for a in ans.index)
        for a in ans.index:
            mk = key.get(loose(a))
            if mk is None and key and not all_num:
                mk = _approx(a, key)
                n_approx += mk is not None
            if mk is None and use and likert:
                mk = float(a)  # 1 to 5 answers taken as marks: direction must be confirmed
                n_num += 1
            m[a] = float(mk) if _is_num(mk) else None
        marks[col] = m
        notes = []
        if n_num:
            notes.append("1 to 5 numbers used as scores: confirm 5 = most vulnerable")
        if n_approx:
            notes.append(f"{n_approx} answer(s) matched approximately")
        unscored = sum(1 for v in m.values() if v is None)
        if use and unscored:
            notes.append(f"{unscored} answer(s) without a score")
        if use == NEW:
            notes.append("set Category and Gender lens")
        row["Check"] = "; ".join(notes)
        row["Answers scored %"] = (
            round(100 * sum(ans[a] for a, v in m.items() if v is not None) / n_resp) if n_resp else 0)
        rows.append(row)

    cols = ["Survey question", "Status", "Answers scored %", "Check", "Use as", "Category", "Gender lens",
            "Closest template question", "Similarity %", "Distinct answers"]
    return pd.DataFrame(rows)[cols], marks


def is_template_format(qmap: pd.DataFrame) -> bool:
    """True when every scorable question matches the template and its answers are fully keyed."""
    q = qmap[~qmap["Status"].isin([S_VILLAGE, S_TEXT, S_PROFILE])]
    return (not q.empty and (q["Status"] == S_MATCH).all()
            and (q["Answers scored %"].fillna(0) >= 99).all()
            and not q["Check"].str.contains("approximately|confirm", regex=True).any())


def coverage(qmap: pd.DataFrame) -> dict:
    used = qmap[(qmap["Use as"] != IGNORE) & qmap["Category"].notna() & qmap["Gender lens"].notna()]
    return {
        "columns": len(qmap),
        "matched": int((qmap["Status"] == S_MATCH).sum()),
        "similar": int((qmap["Status"] == S_SIMILAR).sum()),
        "new": int((qmap["Status"] == S_NEW).sum()),
        "used": len(used),
        "needs_category": int(((qmap["Use as"] == NEW) &
                               (qmap["Category"].isna() | qmap["Gender lens"].isna())).sum()),
        "low_answers": int(((used["Answers scored %"].fillna(0)) < 80).sum()),
    }


# ---------------------------------------------------------------- build
def build_mapped(survey: pd.DataFrame, cfg: GVAConfig, qmap: pd.DataFrame, marks: dict,
                 village_col: str):
    """Survey and config shaped by the user's mapping, ready for run_gva(strict_excel=False).

    Columns mapped to a template question take its name (so its threshold and
    adaptation actions carry over); new indicators keep their own wording.
    Only the user's answer marks are used for mapped questions.
    """
    out = pd.DataFrame({"Respondent": range(1, len(survey) + 1),
                        VILLAGE_COL: survey[village_col].values})
    cat, gen, thr = dict(cfg.category_map), dict(cfg.gender_map), dict(cfg.thresholds)
    qa_rows, used, warnings = [], set(), []
    for _, r in qmap.iterrows():
        col, use = r["Survey question"], r["Use as"]
        if r["Status"] == S_VILLAGE or use in (None, "", IGNORE) or pd.isna(use):
            continue
        if pd.isna(r["Category"]) or pd.isna(r["Gender lens"]) or not r["Category"] or not r["Gender lens"]:
            continue
        final = str(col).strip() if use == NEW else use
        if final in used:
            warnings.append(f"Two survey columns mapped to the same question; kept the first: {final[:80]}")
            continue
        used.add(final)
        out[final] = survey[col].values
        cat[final] = str(r["Category"]).lower()
        gen[final] = str(r["Gender lens"]).lower()
        thr.setdefault(final, 4.0)
        for a, m in marks.get(col, {}).items():
            if m is not None and not pd.isna(m):
                qa_rows.append((final, a, str(int(m)) if float(m).is_integer() else str(m)))
    qa_cols = list(cfg.question_answers.columns)
    base = cfg.question_answers[~cfg.question_answers.iloc[:, 0].isin(used)]
    qa = pd.concat([pd.DataFrame(qa_rows, columns=qa_cols), base], ignore_index=True)
    new_cfg = replace(cfg, question_answers=qa, category_map=cat, gender_map=gen, thresholds=thr)
    return out, new_cfg, warnings


# ---------------------------------------------------------------- profiles
def profile_dump(qmap: pd.DataFrame, marks: dict, village_col: str, name: str = "") -> bytes:
    keep = qmap[["Survey question", "Use as", "Category", "Gender lens"]].where(qmap.notna(), None)
    return json.dumps({"tool": "SAMA-Adapt", "kind": "mapping-profile", "version": 1, "name": name,
                       "village_column": village_col, "questions": keep.to_dict("records"),
                       "answer_marks": marks}, ensure_ascii=False, indent=1).encode("utf-8")


def profile_apply(raw: bytes, qmap: pd.DataFrame, marks: dict):
    """Overlay a saved profile on a fresh check. Columns not in the profile keep the proposal."""
    p = json.loads(raw.decode("utf-8"))
    if p.get("kind") != "mapping-profile":
        raise ValueError("Not a SAMA-Adapt mapping profile")
    q = qmap.copy()
    saved = {r["Survey question"]: r for r in p.get("questions", [])}
    for i, r in q.iterrows():
        s = saved.get(r["Survey question"])
        if s:
            for k in ("Use as", "Category", "Gender lens"):
                q.at[i, k] = s.get(k)
    m = {c: dict(v) for c, v in marks.items()}
    for c, am in p.get("answer_marks", {}).items():
        if c in m:
            for a, v in am.items():
                if a in m[c]:
                    m[c][a] = v
    return q, m, p.get("village_column")


def scoring_sheet(qmap: pd.DataFrame, marks: dict) -> pd.DataFrame:
    """Flat question / answer / mark table for offline review by the team."""
    rows = []
    for _, r in qmap.iterrows():
        if r["Use as"] == IGNORE or r["Status"] == S_VILLAGE:
            continue
        for a, m in marks.get(r["Survey question"], {}).items():
            rows.append({"Survey question": r["Survey question"], "Mapped to": r["Use as"],
                         "Category": r["Category"], "Gender lens": r["Gender lens"],
                         "Answer": a, "Mark (1-5)": m})
    return pd.DataFrame(rows)
