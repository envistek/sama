"""SAMA-Adapt | Gender-Responsive Climate Risk to Finance Platform.

Run locally:  streamlit run app.py
"""
from pathlib import Path

import pandas as pd
import hashlib

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from engine.finance import finance_table, load_sources
from engine.gva import GVAConfig, load_survey, run_gva
from engine.mapping import (CATS, IGNORE, LENSES, NEW, S_MATCH, S_NEW, S_PROFILE, S_SIMILAR, S_TEXT,
                            S_VILLAGE, build_mapped, check_survey, coverage, guess_village_col,
                            is_template_format, profile_apply, profile_dump, scoring_sheet,
                            template_questions)
from engine.mapping import _answers
from engine.report import village_report

ROOT = Path(__file__).parent
TEAL, CORAL, SAND = "#0d6e6e", "#e07a5f", "#f2cc8f"

st.set_page_config(page_title="SAMA-Adapt", page_icon="⚖️", layout="wide")
st.markdown(
    f"""
    <style>
      .sama-title {{font-size:2.2rem;font-weight:800;color:{TEAL};margin-bottom:0}}
      .sama-tag {{font-size:1.05rem;color:#555;margin-top:0}}
      .sama-step {{background:#f4faf9;border-left:4px solid {TEAL};padding:.6rem .9rem;border-radius:6px}}
      footer {{visibility:hidden}}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_config():
    return GVAConfig.from_folder(ROOT / "config"), load_sources(ROOT / "config")


def _sig(*parts) -> str:
    return hashlib.md5(repr(parts).encode()).hexdigest()


def _answer_frame(col: str) -> pd.DataFrame:
    counts = st.session_state.answer_counts[col]
    m0 = st.session_state.marks0[col]
    return pd.DataFrame({"Answer": list(m0.keys()),
                         "Responses": [int(counts.get(a, 0)) for a in m0],
                         "Mark (1-5)": [m0[a] for a in m0]})


def _current_marks() -> dict:
    """Proposed marks with every user edit applied (including questions not on screen)."""
    out = {}
    for i, col in enumerate(st.session_state.marks0):
        m = dict(st.session_state.marks0[col])
        keys = list(m.keys())
        state = st.session_state.get(f"ans_{st.session_state.gen}_{i}", {})
        for r, ch in state.get("edited_rows", {}).items():
            if "Mark (1-5)" in ch and int(r) < len(keys):
                v = ch["Mark (1-5)"]
                m[keys[int(r)]] = None if v is None or pd.isna(v) else float(v)
        out[col] = m
    return out


cfg, sources = get_config()
TEMPLATE_COLS = list(load_survey(ROOT / "data" / "sample_survey_mssrf.csv").columns)

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown(f"<div class='sama-title' style='font-size:1.6rem'>SAMA-Adapt</div>", unsafe_allow_html=True)
    st.caption("Gender-Responsive Climate Risk to Finance Platform")
    st.divider()
    st.subheader("1. Survey data")
    up = st.file_uploader("Upload household survey (CSV or Excel)", type=["csv", "xlsx", "xlsm"])
    if up is None:
        st.info("Showing the anonymised sample dataset (4 villages, 842 households).")
        survey = load_survey(ROOT / "data" / "sample_survey_mssrf.csv")
    else:
        survey = load_survey(up)
    st.download_button("Download survey template",
                       pd.DataFrame(columns=TEMPLATE_COLS).to_csv(index=False).encode(),
                       "sama_survey_template.csv")
    prof = st.file_uploader("Mapping profile (optional)", type=["json"], key="prof",
                            help="Reuse a saved question mapping for this survey version, "
                                 "for example one profile per state or questionnaire version.")
    st.subheader("2. Driver threshold")
    use_default = st.toggle("Use tool default (score above 4)", value=True)
    thr = None if use_default else st.slider("Flag a question as a driver when its village score is above",
                                             1.0, 5.0, 4.0, 0.1)
    st.subheader("3. Village locations (optional)")
    loc_file = st.file_uploader("CSV with Village, Latitude, Longitude", type=["csv"], key="loc")
    st.divider()
    st.caption("Developed by **EnvisTek Environment & Climate Services**  \n[envistek.in](https://envistek.in)")

# ---------------------------------------------------------------- check the survey against the template
vcol_default = guess_village_col(survey)
vcol = st.session_state.get("vcol_pick", vcol_default)
if vcol not in survey.columns:
    vcol = vcol_default
sig = _sig(getattr(up, "name", "sample"), survey.shape, tuple(survey.columns), vcol,
           getattr(prof, "name", None), getattr(prof, "size", None))
if st.session_state.get("sig") != sig:
    qmap0, marks0 = check_survey(survey, cfg, vcol, profile_cols=TEMPLATE_COLS)
    if prof is not None:
        try:
            qmap0, marks0, pv = profile_apply(prof.getvalue(), qmap0, marks0)
        except Exception as e:  # noqa: BLE001
            st.sidebar.error(f"Could not read the mapping profile: {e}")
    order = {S_NEW: 0, S_SIMILAR: 1, S_MATCH: 2, S_PROFILE: 3, S_TEXT: 4, S_VILLAGE: 5}
    qmap0 = qmap0.assign(_o=qmap0["Status"].map(order), _c=(qmap0["Check"] == "").astype(int))
    qmap0 = qmap0.sort_values(["_o", "_c"], kind="stable").drop(columns=["_o", "_c"]).reset_index(drop=True)
    st.session_state.update(sig=sig, qmap0=qmap0, marks0=marks0,
                            gen=st.session_state.get("gen", 0) + 1,
                            template=is_template_format(qmap0),
                            answer_counts={c: _answers(survey[c]).to_dict() for c in marks0})

qmap0, template_mode = st.session_state.qmap0, st.session_state.template

# ---------------------------------------------------------------- header
st.markdown("<div class='sama-title'>SAMA-Adapt</div>", unsafe_allow_html=True)
st.markdown("<p class='sama-tag'>From household survey to gender-responsive adaptation plan to finance, "
            "in one flow.</p>", unsafe_allow_html=True)
head = st.container()
banner = st.container()

tabs = st.tabs(["⓪ Check & Map", "① Assess", "② Prioritise", "③ Plan", "④ Finance", "Method & About"])

# ---------------------------------------------------------------- 0 check & map
with tabs[0]:
    st.markdown("<div class='sama-step'><b>Check & Map:</b> SAMA-Adapt compares the uploaded survey with the "
                "template. Matching questions are scored automatically. For reworded or new questions, "
                "you decide which component each one belongs to and how each answer is scored.</div>",
                unsafe_allow_html=True)
    st.write("")
    customise = False
    if template_mode:
        st.success("This survey matches the template exactly. It is scored the same way as the original "
                   "Excel tool.")
        customise = st.toggle("Customise the mapping anyway", value=False)
    if not template_mode or customise:
        st.selectbox("Which column holds the village name?", list(survey.columns),
                     index=list(survey.columns).index(vcol), key="vcol_pick")
        st.markdown("**Step A: assign each question.** Rows that need attention come first. "
                    "*Use as* links a question to a template question (its actions and threshold carry over), "
                    "marks it as a *New indicator*, or ignores it.")
        qopts = [IGNORE, NEW] + template_questions(cfg)
        qmap = st.data_editor(
            qmap0, key=f"qmap_{st.session_state.gen}", hide_index=True, width="stretch", height=430,
            disabled=["Survey question", "Status", "Answers scored %", "Check", "Closest template question",
                      "Similarity %", "Distinct answers"],
            column_config={
                "Survey question": st.column_config.TextColumn(width="large"),
                "Check": st.column_config.TextColumn(width="medium"),
                "Use as": st.column_config.SelectboxColumn(options=qopts, width="large"),
                "Category": st.column_config.SelectboxColumn(options=CATS),
                "Gender lens": st.column_config.SelectboxColumn(options=LENSES),
                "Answers scored %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%"),
            })
        marks = _current_marks()

        st.markdown("**Step B: score the answers.** 5 = most vulnerable, 1 = least vulnerable. "
                    "Leave a mark blank to skip that answer (it is treated as missing, not as zero).")
        live = qmap[(qmap["Use as"] != IGNORE) & (qmap["Status"] != S_VILLAGE)]
        if live.empty:
            st.info("No questions are in use yet. Assign at least one question in Step A.")
        else:
            def _label(r):
                miss = sum(1 for v in marks[r["Survey question"]].values() if v is None)
                flag = "⚠ " if miss or "confirm" in r["Check"] or "approximately" in r["Check"] else "✓ "
                return flag + r["Survey question"]
            labels = {_label(r): r["Survey question"] for _, r in live.iterrows()}
            pick = labels[st.selectbox("Question", list(labels.keys()))]
            i = list(st.session_state.marks0).index(pick)
            info = qmap0.set_index("Survey question").loc[pick]
            if info["Check"]:
                st.caption(f"Check: {info['Check']}")
            if info["Use as"] not in (IGNORE, NEW):
                key = cfg.question_answers[cfg.question_answers.iloc[:, 0].str.strip() == info["Use as"]]
                if not key.empty:
                    with st.expander("Template answer key for this question"):
                        st.dataframe(key.iloc[:, 1:3], hide_index=True, width="stretch")
            st.data_editor(_answer_frame(pick), key=f"ans_{st.session_state.gen}_{i}", hide_index=True,
                           width="stretch", disabled=["Answer", "Responses"],
                           column_config={"Mark (1-5)": st.column_config.NumberColumn(
                               min_value=1, max_value=5, step=1)})
            marks = _current_marks()

        cv = coverage(qmap.assign(**{"Answers scored %": qmap0["Answers scored %"]}))
        k = st.columns(4)
        k[0].metric("Questions in file", cv["columns"])
        k[1].metric("In use", cv["used"])
        k[2].metric("Need a category", cv["needs_category"])
        k[3].metric("Matched to template", cv["matched"] + cv["similar"])

        d = st.columns(2)
        d[0].download_button("⬇ Save mapping profile (JSON)", profile_dump(qmap, marks, vcol),
                             "sama_mapping_profile.json", "application/json",
                             help="Load it later from the sidebar to reuse this mapping.")
        d[1].download_button("⬇ Scoring sheet for review (CSV)",
                             scoring_sheet(qmap, marks).to_csv(index=False).encode("utf-8-sig"),
                             "sama_scoring_sheet.csv", "text/csv",
                             help="Question, answer and mark for every scored answer, to cross-check offline.")

# ---------------------------------------------------------------- run the analysis
try:
    if template_mode and not customise:
        R = run_gva(survey, cfg, thr)
        idx_cfg = cfg
    else:
        survey_m, idx_cfg, warns = build_mapped(survey, cfg, qmap, marks, vcol)
        for w in warns:
            banner.warning(w)
        if survey_m.shape[1] <= 2:
            banner.warning("No questions are mapped yet. Open ⓪ Check & Map to assign questions.")
            st.stop()
        R = run_gva(survey_m, idx_cfg, thr, strict_excel=False)
        banner.info(f"This survey differs from the template. Results use the mapping in ⓪ Check & Map: "
                    f"{cv['used']} questions in use, {cv['needs_category']} still need a category. "
                    "Please review the mapping before sharing results.")
except Exception as e:  # friendly message for wrong files
    st.error(f"Could not process this file. Details: {e}")
    st.stop()

idx, avgs, drivers, summ, plan = R["index"], R["averages"], R["drivers"], R["driver_summary"], R["plan"]
villages = list(idx.index)

c = head.columns(4)
c[0].metric("Villages assessed", len(villages))
c[1].metric("Households", f"{len(survey):,}")
c[2].metric("Indicators scored", avgs.shape[1])
c[3].metric("Villages with priority drivers", len(drivers))

# ---------------------------------------------------------------- 1 assess
with tabs[1]:
    st.markdown("<div class='sama-step'><b>Assess:</b> vulnerability index for each village, split into "
                "gender-specific and non-gender indicators, following the IPCC AR5 framing of "
                "Exposure, Sensitivity and Adaptive Capacity. Scores run 1 (low) to 5 (high vulnerability).</div>",
                unsafe_allow_html=True)
    st.write("")
    comp = st.radio("Component", ["Exposure", "Sensitivity", "Adaptive Capacity"], horizontal=True)
    long = idx[[f"{comp} (Gender-Specific)", f"{comp} (Non-Gender)"]].reset_index().melt(
        id_vars="Village", var_name="Lens", value_name="Score")
    long["Lens"] = long["Lens"].str.extract(r"\((.*)\)")
    fig = px.bar(long, x="Village", y="Score", color="Lens", barmode="group", text_auto=".2f",
                 color_discrete_map={"Gender-Specific": CORAL, "Non-Gender": TEAL}, range_y=[0, 5])
    fig.update_layout(height=420, legend_title=None, margin=dict(t=30))
    st.plotly_chart(fig, width="stretch")

    st.markdown("**Gender gap** (gender-specific minus non-gender score; positive means gender factors "
                "add to vulnerability)")
    gap = pd.DataFrame({c_: idx[f"{c_} (Gender-Specific)"] - idx[f"{c_} (Non-Gender)"]
                        for c_ in ["Exposure", "Sensitivity", "Adaptive Capacity"]})
    hm = go.Figure(go.Heatmap(z=gap.values, x=gap.columns, y=gap.index, colorscale="RdBu_r", zmid=0,
                              text=gap.round(2).values, texttemplate="%{text}"))
    hm.update_layout(height=60 + 55 * len(gap), margin=dict(t=10, b=10))
    st.plotly_chart(hm, width="stretch")

    with st.expander("Full index table"):
        st.dataframe(idx.style.format("{:.2f}").background_gradient(cmap="OrRd", vmin=1, vmax=5),
                     width="stretch")

    if loc_file is not None:
        loc = pd.read_csv(loc_file)
        m = loc.merge(idx.reset_index(), on="Village", how="inner")
        m["Overall"] = idx.mean(axis=1).reindex(m["Village"]).values
        mp = px.scatter_map(m, lat="Latitude", lon="Longitude", color="Overall", size="Overall",
                            hover_name="Village", color_continuous_scale="OrRd", zoom=9, height=450)
        st.plotly_chart(mp, width="stretch")
    else:
        st.caption("Add a village locations CSV in the sidebar to see the vulnerability map.")

# ---------------------------------------------------------------- 2 prioritise
with tabs[2]:
    st.markdown("<div class='sama-step'><b>Prioritise:</b> survey questions where the village score crosses "
                "the threshold become vulnerability drivers.</div>", unsafe_allow_html=True)
    st.write("")
    if summ.empty:
        st.warning("No drivers above the current threshold.")
    else:
        f2 = px.bar(summ, x="Village", y="Driver share (%)", text="Count", color_discrete_sequence=[TEAL])
        f2.update_layout(height=350, margin=dict(t=20))
        st.plotly_chart(f2, width="stretch")
        v = st.selectbox("Village", list(drivers.keys()), key="pv")
        d = plan[v]["actions"][["Driver", "Score", "Category", "Gender lens"]]
        f3 = px.bar(d.iloc[::-1], x="Score", y="Driver", orientation="h", color="Gender lens",
                    color_discrete_map={"Gender-Specific": CORAL, "Non-Gender": TEAL}, range_x=[0, 5])
        f3.update_layout(height=120 + 40 * len(d), yaxis_title=None, margin=dict(t=20),
                         yaxis=dict(tickmode="array", tickvals=d["Driver"][::-1],
                                    ticktext=[t[:70] + ("…" if len(t) > 70 else "") for t in d["Driver"][::-1]]))
        st.plotly_chart(f3, width="stretch")

# ---------------------------------------------------------------- 3 plan
with tabs[3]:
    st.markdown("<div class='sama-step'><b>Plan:</b> each driver is linked to water and agriculture "
                "adaptation actions, plus community strategies from participatory (PRA) sessions.</div>",
                unsafe_allow_html=True)
    st.write("")
    if drivers:
        v = st.selectbox("Village", list(drivers.keys()), key="plv")
        a = plan[v]["actions"]
        st.dataframe(a.style.format({"Score": "{:.2f}"}), width="stretch", hide_index=True)
        if plan[v]["pra"]:
            st.markdown("**Community (PRA) strategies**")
            for i, p in enumerate(plan[v]["pra"], 1):
                st.markdown(f"{i}. {p}")

# ---------------------------------------------------------------- 4 finance
with tabs[4]:
    st.markdown("<div class='sama-step'><b>Finance:</b> each action is matched to indicative funding windows "
                "(government schemes, CSR, development and climate finance). Add a rough cost to build a "
                "fundable village investment plan.</div>", unsafe_allow_html=True)
    st.write("")
    if drivers:
        v = st.selectbox("Village", list(drivers.keys()), key="fv")
        ft = finance_table(plan[v], sources)
        ft["Est. cost (Rs. lakh)"] = 0.0
        ft = ft[["Sector", "Action", "Suggested funding windows", "Est. cost (Rs. lakh)",
                 "Gender lens", "Driver addressed"]]
        ed = st.data_editor(ft, width="stretch", hide_index=True,
                            disabled=[c_ for c_ in ft.columns if c_ != "Est. cost (Rs. lakh)"])
        total = ed["Est. cost (Rs. lakh)"].sum()
        g = ed[ed["Gender lens"] == "Gender-Specific"]["Est. cost (Rs. lakh)"].sum()
        k = st.columns(3)
        k[0].metric("Actions", len(ed))
        k[1].metric("Total estimate (Rs. lakh)", f"{total:,.2f}")
        k[2].metric("Gender-tagged share", f"{(g / total * 100):.0f}%" if total else "n/a")

        win = ed.assign(w=ed["Suggested funding windows"].str.split("; ")).explode("w")
        wc = win.groupby("w").size().sort_values().reset_index(name="Actions")
        f4 = px.bar(wc, x="Actions", y="w", orientation="h", color_discrete_sequence=[SAND])
        f4.update_layout(height=120 + 30 * len(wc), yaxis_title=None, margin=dict(t=20))
        st.plotly_chart(f4, width="stretch")

        share = summ.set_index("Village")["Driver share (%)"].get(v)
        pdf = village_report(v, idx.loc[v], plan[v], ed, share)
        st.download_button("⬇ Download village report (PDF)", pdf, f"SAMA-Adapt_{v}.pdf", "application/pdf",
                           type="primary")
        st.caption("Funding windows are indicative and meant to start planning conversations. "
                   "Check current scheme guidelines and eligibility before preparing proposals.")

# ---------------------------------------------------------------- about
with tabs[5]:
    st.markdown("""
### How SAMA-Adapt works
0. **Check & Map:** the survey is compared with the template. Matching questions are scored automatically;
   reworded or new questions are assigned to a component and gender lens by the user, who also scores
   their answers. Mappings can be saved as a profile and reused for the same questionnaire version.
1. **Score:** each survey answer is converted to a vulnerability mark (1 to 5) using a transparent answer key.
2. **Average:** marks are averaged for each village.
3. **Index:** questions are grouped into Exposure, Sensitivity and Adaptive Capacity, and tagged as
   gender-specific or non-gender, giving six sub-indices per village.
4. **Prioritise:** questions scoring above the threshold become vulnerability drivers.
5. **Plan:** drivers are ranked and linked to sector adaptation actions and community (PRA) strategies.
6. **Finance:** actions are matched to indicative funding windows and costed into a village investment plan.

All answer keys, category tags, thresholds, actions and funding rules sit in editable files in the
`config` folder, so the method can be adapted to any state, sector or language.

**Data privacy:** the sample dataset is anonymised. Uploaded files are processed in memory for the session.

---
*SAMA-Adapt is developed by **EnvisTek Environment & Climate Services**, Chennai.*
""")
