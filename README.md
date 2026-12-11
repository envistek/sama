# SAMA-Adapt

**Gender-Responsive Climate Risk to Finance Platform**
Developed by EnvisTek Environment & Climate Services, Chennai ([envistek.in](https://envistek.in))

SAMA-Adapt turns a household climate vulnerability survey into a gender-responsive adaptation plan, then links each action to indicative funding windows.

| Step | What it does |
|---|---|
| ① Assess | Vulnerability index for each village: Exposure, Sensitivity and Adaptive Capacity, each split into gender-specific and non-gender |
| ② Prioritise | Flags questions whose village score is above the threshold as vulnerability drivers |
| ③ Plan | Links drivers to water and agriculture actions, plus community (PRA) strategies |
| ④ Finance | Matches actions to funding windows, lets you enter costs, and exports a PDF village report |

---

## 1. Run it on your own computer (Windows)

You need Python 3.10 or newer ([python.org](https://www.python.org/downloads/); tick **"Add Python to PATH"** during install).

Open **Command Prompt** in the `SAMA-Adapt` folder (in File Explorer, click the address bar, type `cmd`, press Enter). Then run:

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Your browser opens at `http://localhost:8501`. Press `Ctrl + C` in the Command Prompt window to stop it.

Next time you only need:

```bat
.venv\Scripts\activate
streamlit run app.py
```

### Check that it still matches the Excel tool

```bat
python -m pytest -q
```

You should see `5 passed`. These tests compare the Python results with the original workbook outputs: answer marks, village averages, the 6 sub-indices, drivers and adaptation lists.

---

## 2. Put it online for free (Streamlit Community Cloud)

1. Create a free account at [github.com](https://github.com). Make a **new public repository** called `sama-adapt`.
2. Upload everything in this folder **except** `.venv` (drag and drop on the repository page, then click *Commit changes*).
3. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
4. Click **Create app** → choose the `sama-adapt` repository, branch `main`, main file `app.py`.
5. Under *Advanced settings*, choose a custom subdomain, for example `sama-adapt`. That gives you `https://sama-adapt.streamlit.app`.
6. Click **Deploy**. The first build takes 2 to 4 minutes.

**Link it from envistek.in:** add a "Launch SAMA-Adapt" button pointing to the app URL. Alternatively, in your hosting panel, set a redirect from `sama.envistek.in` to the app URL.

**Before a demo:** free apps go to sleep after about 12 hours without visitors. Open the link yourself about 30 minutes before the meeting so it is awake.

**Backup host:** [Posit Connect Cloud](https://connect.posit.cloud) (free plan) also runs Streamlit apps straight from the same GitHub repository.

---

## 3. Using your own data

- **Survey:** upload a CSV or Excel file in the sidebar. Use *Download survey template* to get the expected column headings. The first column is the respondent ID, and the third column must be `Village:`.
- **Map:** fill in `config/village_locations_TEMPLATE.csv` (Village, Latitude, Longitude) and upload it in the sidebar.
- **Method settings** (all plain CSV files in `config/`, editable in Excel):

| File | Controls |
|---|---|
| `question_answers.csv` | Answer to mark key (1 to 5) |
| `category_mapping.csv` | Exposure / Sensitivity / Adaptive Capacity tag for each question |
| `gender_mapping.csv` | Gender-specific or non-gender tag, with the reasoning |
| `driver_thresholds.csv` | Score above which a question becomes a driver (default 4) |
| `adaptation_mapping.csv` | Water and agriculture action for each question |
| `pra_strategies.csv` | Community strategies for each village from PRA sessions |
| `funding_sources.csv` | Funding windows and the keywords used to match actions |

**Privacy:** apps on the free tier are public. Only upload anonymised data there. The bundled sample replaces all names with respondent IDs.

---

## 4. Project layout

```
SAMA-Adapt/
├── app.py                  # web interface (Streamlit)
├── engine/
│   ├── gva.py              # scoring engine (no web code; reusable in an API later)
│   ├── finance.py          # action-to-funding matching
│   └── report.py           # PDF village report
├── config/                 # editable method settings (see above)
├── data/sample_survey_mssrf.csv   # anonymised sample (4 villages, 842 households)
├── tests/                  # Excel-equivalence tests and reference outputs
├── .streamlit/config.toml  # colours and settings
└── requirements.txt
```

## 5. Roadmap

- CCRA module (district rainfall extremes, exposure, sensitivity, adaptive capacity)
- Direct import from KoboToolbox / ODK
- Tamil and Hindi interface
- Login, multi-project storage and state-level dashboards (needs a small paid server)

Funding windows shown in the app are indicative matches to start planning conversations. Always check current scheme guidelines and eligibility.


## Surveys that differ from the template (Check & Map)

Field surveys often use an older questionnaire, reworded questions or new questions.
The **⓪ Check & Map** tab handles this:

1. Every column is compared with the template: *Matches template*, *Wording differs* (closest template
   question suggested), *New question*, or *ID / free text*.
2. **Step A:** for each question choose *Use as* (a template question, a *New indicator*, or *Ignore*),
   plus its Category and Gender lens.
3. **Step B:** score each answer from 1 (least vulnerable) to 5 (most vulnerable). Blank = missing.
   Answers that differ only in spacing or case are matched automatically; approximate matches and
   1 to 5 numbers are flagged in the *Check* column for review.
4. Save the mapping as a **profile (JSON)** and load it from the sidebar next time, for example one
   profile per state or questionnaire version. A **scoring sheet (CSV)** can be downloaded for
   offline cross-checking.

Surveys that match the template exactly are still scored exactly like the Excel workbook.
For mapped surveys, unscored answers are treated as missing rather than zero.
