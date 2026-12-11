"""Checks for the questionnaire check and user mapping."""
from pathlib import Path

import pandas as pd

from engine.gva import GVAConfig, load_survey, run_gva
from engine.mapping import (S_MATCH, S_SIMILAR, build_mapped, check_survey, is_template_format,
                            profile_apply, profile_dump)

ROOT = Path(__file__).resolve().parents[1]
CFG = GVAConfig.from_folder(ROOT / "config")
SAMPLE = load_survey(ROOT / "data" / "sample_survey_mssrf.csv")
COLS = list(SAMPLE.columns)


def test_template_survey_is_recognised():
    q, _ = check_survey(SAMPLE, CFG, profile_cols=COLS)
    assert is_template_format(q)


def test_reworded_survey_maps_back_to_same_result():
    q0 = "How would you rate the safety of women during domestic and irrigation water collection?"
    assert q0 in SAMPLE.columns
    s = SAMPLE.rename(columns={q0: "How do you rate safety of women during domestic & irrigation water collection"})
    # same answers with different spacing and case
    col = "On average, how many hours do women in your household spend collecting water?"
    s[col] = s[col].map(lambda v: str(v).replace(" ", "").upper() if str(v).strip() else v)
    q, m = check_survey(s, CFG, profile_cols=COLS)
    assert not is_template_format(q)
    row = q.set_index("Survey question").loc[s.columns[list(SAMPLE.columns).index(q0)]]
    assert row["Status"] == S_SIMILAR and row["Use as"] == q0
    assert q.set_index("Survey question").loc[col, "Status"] == S_MATCH
    assert q.set_index("Survey question").loc[col, "Answers scored %"] >= 99
    sm, cfg2, warns = build_mapped(s, CFG, q, m, "Village:")
    got = run_gva(sm, cfg2, strict_excel=False)["index"]
    qa, ma = check_survey(SAMPLE, CFG, profile_cols=COLS)
    sa, cfga, _ = build_mapped(SAMPLE, CFG, qa, ma, "Village:")
    want = run_gva(sa, cfga, strict_excel=False)["index"]
    pd.testing.assert_frame_equal(got, want)


def test_profile_round_trip():
    q, m = check_survey(SAMPLE, CFG, profile_cols=COLS)
    q2 = q.copy()
    i = q2.index[q2["Status"] == S_MATCH][0]
    q2.at[i, "Category"] = "Exposure"
    col = q2.at[i, "Survey question"]
    m2 = {c: dict(v) for c, v in m.items()}
    a = next(iter(m2[col]))
    m2[col][a] = 2.0
    q3, m3, vcol = profile_apply(profile_dump(q2, m2, "Village:"), q, m)
    assert vcol == "Village:" and q3.at[i, "Category"] == "Exposure" and m3[col][a] == 2.0
