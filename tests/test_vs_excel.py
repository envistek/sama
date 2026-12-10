"""Checks that the Python engine reproduces the original Excel workbook outputs.

Run from the project folder:   python -m pytest -q
"""
import math
from pathlib import Path

import pandas as pd

from engine.gva import GVAConfig, load_survey, run_gva

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "tests"
CFG = GVAConfig.from_folder(ROOT / "config")
R = run_gva(load_survey(ROOT / "data" / "sample_survey_mssrf.csv"), CFG)


def xl(name):
    return pd.read_csv(T / f"excel_{name}.csv", dtype=str, keep_default_na=False)


def close(a, b, tol=1e-9):
    return math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol)


def test_marks_match_excel():
    ref = xl("village_survey_withmark")
    got = R["scored"]
    assert ref.shape == got.shape
    bad = 0
    for c in ref.columns[1:]:
        for a, b in zip(ref[c], got[c]):
            a, b = str(a).strip(), "" if b is None else str(b).strip()
            try:
                ok = close(a, b)
            except ValueError:
                ok = a == b
            bad += not ok
    assert bad == 0, f"{bad} cells differ"


def test_village_averages_match_excel():
    ref = xl("Village_Averages").set_index("Village")
    got = R["averages"]
    assert list(ref.index) == list(got.index)
    assert list(ref.columns) == list(got.columns)
    for v in ref.index:
        for c in ref.columns:
            assert close(ref.loc[v, c], got.loc[v, c]), (v, c)


def test_vulnerability_index_matches_excel():
    ref = xl("Village_VulnerabilityIndex").set_index("Village")
    got = R["index"]
    for v in ref.index:
        for c in ref.columns:
            assert close(ref.loc[v, c], got.loc[v, c]), (v, c)


def test_drivers_match_excel():
    ref = xl("Village_VulnerabilityDrivers").set_index("Village")
    for v in ref.index:
        expected = [x for x in ref.loc[v] if x]
        assert R["drivers"][v] == expected, v
    cnt = xl("Village_VulnerabilityCount")
    assert list(cnt["Village"]) == list(R["driver_summary"]["Village"])
    assert list(cnt["Count"].astype(int)) == list(R["driver_summary"]["Count"])


def test_adaptation_plan_matches_excel():
    ref = xl("Villagewise_Adaptation")
    for _, row in ref.iterrows():
        v, sector = row["Village"], row["Sector"]
        expected = [x for x in row.iloc[2:] if x]
        p = R["plan"][v]
        if sector == "Water":
            got = list(p["actions"]["Water action"])
        elif sector == "Agriculture":
            got = list(p["actions"]["Agriculture action"])
        else:
            got = p["pra"]
        assert got == expected, (v, sector)
