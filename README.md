# Zippto Night Owl Analytics

End-to-end analytics, unit economics, A/B experimentation, forecasting, and interactive dashboard for **Zippto's Night Owl (00:00–04:00 IST)** late-night delivery launch (India AI Open, Round 2 — Data Analyst Build).

**Repository:** https://github.com/priyanshu130018/zippto-night-owl

## Runtime Modes

- **Live DuckDB Mode (Local):** When `data/warehouse/zippto_night_owl.duckdb` exists locally, all 8 views support interactive City, Week Range, Experiment Group, and Hour Band filtering, store-night drill-downs, and read-only SQL queries in **Ask the Data**.
- **Report-Backed Fallback Mode (Cloud):** When `data/warehouse/zippto_night_owl.duckdb` is absent (for example on Streamlit Community Cloud where restricted raw/derived data is excluded from Git), `app.py` launches cleanly using verified precomputed artifacts in `reports/`. Live SQL execution and DB-dependent filters are safely disabled, and zero placeholder/fabricated figures are displayed.

## Python Version & Dependencies

Target runtime: **Python 3.12** (declared in `.python-version`).

Pinned dependencies in `requirements.txt` (`numpy==2.2.6`, `scipy==1.15.3`, `pandas==2.3.3`, `duckdb==1.5.6`, `streamlit==1.65.0`, `plotly==7.3.0`, `statsmodels==0.15.0`, `pyarrow==25.0.1`, `pytest==9.2.0`) all ship prebuilt Python 3.12 `manylinux` wheels. **Do not deploy on Python 3.14**, as `numpy==2.2.6` and `scipy==1.15.3` lack Python 3.14 wheels and fail building from source without `gfortran`.

## Project Structure

```text
zippto-night-owl-analytics/
├── .python-version             # Targets Python 3.12
├── app.py                      # Streamlit dashboard (live DuckDB + safe report fallback)
├── requirements.txt            # Pinned Python dependencies
├── DEPLOYMENT.md               # Streamlit Community Cloud deployment & troubleshooting guide
├── .gitignore                  # Excludes raw data, Parquet, DuckDB, secrets, venv
├── .env.example                # Optional LLM key template for Ask the Data
├── sql/                        # Executable DuckDB SQL scripts
├── src/                        # Reproducible Python pipeline modules
├── data/                       # Generated/raw data (excluded from Git)
├── reports/                    # Verified Markdown/JSON/CSV deliverables
└── tests/                      # Automated pytest suite
```

## Local Quickstart

```powershell
# 1. Create and activate a Python 3.12 virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the full reproducible pipeline (requires original files in data/raw/)
python -m src.explore
python -m src.clean
python -m src.warehouse
python -m src.questions
python -m src.experiment
python -m src.customer_behavior
python -m src.forecast
python -m src.report

# 4. Run automated tests
pytest

# 5. Launch the interactive dashboard
streamlit run app.py
```

## Data Governance & Secrets

- Raw files in `data/raw/` are never modified by any pipeline script.
- `data/raw/`, `data/cleaned/`, `data/warehouse/`, `.env`, and `.streamlit/secrets.toml` are excluded from Git via `.gitignore`.
- No unauthorized mirrors or public dataset download URLs are used. Confirm competition organizer permissions before publishing any raw or derived data artifacts.

See [DEPLOYMENT.md](DEPLOYMENT.md) for Streamlit Community Cloud setup and troubleshooting.
