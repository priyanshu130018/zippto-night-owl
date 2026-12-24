# Deployment Guide — Zippto Night Owl Analytics

**Repository:** https://github.com/priyanshu130018/zippto-night-owl  
**Branch:** `main`  
**Main file path:** `app.py`  
**Target Python runtime:** **Python 3.12** (see `.python-version`)

---

## 1. Full DuckDB Mode vs Report-Backed Fallback Mode

| Feature | Live DuckDB Mode (`data/warehouse/zippto_night_owl.duckdb` present) | Report-Backed Fallback Mode (Cloud / no DB file) |
|---|---|---|
| Executive Overview KPIs & charts | Live DuckDB filtered queries | Exact verified totals from `reports/economics/*.csv` |
| Unit Economics waterfall, tables & reconciliation | Live DuckDB + store-night drill-down + City × Week heatmap | Full waterfall, reconciliation, city table, hour-band & weekly night charts from `reports/economics/*.csv` |
| Data Quality, Experiment, 12 Qs, Customer Behavior, Forecast | Verified reports | Verified reports (identical results) |
| Sidebar Global Filters (City, Week, Exp, Hour Band) | Enabled | Disabled (clear informational message shown) |
| Ask the Data (Read-Only SQL) | Enabled | Safely disabled (no SQL executed) |
| Missing report file handling | Graceful `st.info(...)` | Graceful `st.info(...)` (no crash, no fake numbers) |

---

## 2. Dataset Privacy Restrictions

- **Do NOT commit** `data/raw/`, `data/cleaned/`, `data/warehouse/zippto_night_owl.duckdb`, `.env`, or `.streamlit/secrets.toml` to a public repository. All are excluded by `.gitignore`.
- The dataset originates from the India AI Open competition portal without an explicit open redistribution license. Do **not** add unofficial GitHub mirror URLs or upload raw/derived competition files to public third-party storage without organizer approval.
- Because the DuckDB warehouse is intentionally excluded from Git, Streamlit Community Cloud automatically launches in **Report-Backed Fallback Mode**.

---

## 3. Local Setup & Verification

```powershell
# 1. Create and activate virtual environment (Python 3.12 recommended)
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install pinned dependencies
pip install -r requirements.txt

# 3. Rebuild data & reports (requires original 9 files in data/raw/)
python -m src.explore
python -m src.clean
python -m src.warehouse
python -m src.questions
python -m src.experiment
python -m src.customer_behavior
python -m src.forecast
python -m src.report

# 4. Run full automated test suite
pytest -v

# 5. Launch locally
streamlit run app.py
```

Open `http://localhost:8501`.

---

## 4. Streamlit Community Cloud Deployment (Python 3.12)

1. Visit https://share.streamlit.io/ and sign in with GitHub.
2. Click **Create app** → **Yep, I have an app**:
   - **Repository:** `priyanshu130018/zippto-night-owl`
   - **Branch:** `main`
   - **Main file path:** `app.py`
3. Click **Advanced settings** **before** deploying:
   - Set **Python version** to **`3.12`**.
   - *(Optional)* If you later attach a private DB and want LLM SQL in `Ask the Data`, add `OPENAI_API_KEY` and `OPENAI_MODEL` in **Secrets**. Not required in Report-Backed Fallback Mode.
4. Click **Deploy**.

### Changing Python Version on an Existing App

Streamlit Community Cloud locks the Python version of an existing app after initial creation (you cannot switch an existing `3.14` app to `3.12` in-place via `.python-version` alone):

1. Open your Streamlit Community Cloud dashboard → click `⋮` on the existing app → **Delete app**.
2. Click **Create app**, select `priyanshu130018/zippto-night-owl`, branch `main`, main file `app.py`.
3. Open **Advanced settings** and explicitly choose **Python 3.12**.
4. Click **Deploy** and verify the build logs show Python `3.12.x` installing prebuilt wheels.

---

## 5. Troubleshooting

### `numpy==2.2.6` / `scipy==1.15.3` fails with `gfortran` / source build error
- **Cause:** Streamlit Community Cloud defaulted to **Python 3.14**. Verified against PyPI metadata: `numpy==2.2.6` and `scipy==1.15.3` do **not** publish `cp314` Linux wheels, so `pip` falls back to compiling from source (requiring `gfortran`, which is not installed in the container).
- **Fix:** Delete and recreate the app on Streamlit Community Cloud selecting **Python 3.12** under **Advanced settings** (all 9 pinned packages in `requirements.txt` publish prebuilt `cp312` `manylinux` wheels or pure-Python `py3-none-any` wheels).

### `duckdb` installation or missing-database errors
- **Wheel error:** Ensure Python `3.12` is selected; `duckdb==1.5.6` provides prebuilt `cp312` Linux wheels.
- **Database file missing (`zippto_night_owl.duckdb`):** Expected on Streamlit Cloud because `data/warehouse/` is gitignored. The app automatically enters **Report-Backed Fallback Mode** with no crash.

### Dependency note
- `app.py` runtime imports: `streamlit`, `pandas`, `plotly`, `duckdb`.
- Pipeline & test suite imports (kept pinned in `requirements.txt` for full reproducibility): `numpy`, `scipy`, `statsmodels`, `pyarrow`, `pytest`.

---

## 6. Post-Deploy Verification Checklist

- Build logs confirm Python `3.12.x` and prebuilt wheel installs (no source compile of SciPy/NumPy).
- App opens cleanly with the **Report-Backed Mode** badge and informational banner.
- All 8 sidebar views load with zero tracebacks or errors.
- **Ask the Data** clearly states SQL execution is disabled in fallback mode.
- **12 Business Questions** displays Q1–Q12 answers, SQL queries, and CSV download.
