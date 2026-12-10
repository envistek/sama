"""SAMA-Adapt | Gender-Responsive Climate Risk to Finance Platform.

Run locally:  streamlit run app.py
"""
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from engine.finance import finance_table, load_sources
from engine.gva import GVAConfig, load_survey, run_gva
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


@st.cache_data
def compute(survey: pd.DataFrame, threshold):
    cfg, _ = get_config()
    return run_gva(survey, cfg, threshold)


cfg, sources = get_config()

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
                       survey.head(0).to_csv(index=False).encode(), "sama_survey_template.csv")
    st.subheader("2. Driver threshold")
    use_default = st.toggle("Use tool default (score above 4)", value=True)
    thr = None if use_default else st.slider("Flag a question as a driver when its village score is above",
                                             1.0, 5.0, 4.0, 0.1)
    st.subheader("3. Village locations (optional)")
    loc_file = st.file_uploader("CSV with Village, Latitude, Longitude", type=["csv"], key="loc")
    st.divider()
    st.caption("Developed by **EnvisTek Environment & Climate Services**  \n[envistek.in](https://envistek.in)")

try:
    R = compute(survey, thr)
except Exception as e:  # friendly message for wrong files
    st.error(f"Could not process this file. Please use the survey template columns. Details: {e}")
    st.stop()

idx, avgs, drivers, summ, plan = R["index"], R["averages"], R["drivers"], R["driver_summary"], R["plan"]
villages = list(idx.index)

# ---------------------------------------------------------------- header
st.markdown("<div class='sama-title'>SAMA-Adapt</div>", unsafe_allow_html=True)
st.markdown("<p class='sama-tag'>From household survey to gender-responsive adaptation plan to finance, "
            "in one flow.</p>", unsafe_allow_html=True)
c = st.columns(4)
c[0].metric("Villages assessed", len(villages))
c[1].metric("Households", f"{len(survey):,}")
c[2].metric("Indicators scored", avgs.shape[1])
c[3].metric("Villages with priority drivers", len(drivers))

tabs = st.tabs(["① Assess", "② Prioritise", "③ Plan", "④ Finance", "Method & About"])

# ---------------------------------------------------------------- 1 assess
with tabs[0]:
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
with tabs[1]:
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
with tabs[2]:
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
with tabs[3]:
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
with tabs[4]:
    st.markdown("""
### How SAMA-Adapt works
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
