# Zippto Night Owl Analytics

End-to-end analytics, unit economics, A/B experimentation, forecasting, and interactive dashboard for **Zippto's Night Owl (00:00–04:00 IST)** late-night delivery launch (India AI Open, Round 2 — Data Analyst Build).

## Project Structure

```text
zippto-night-owl-analytics/
├── app.py                      # Streamlit interactive dashboard (entry point)
├── requirements.txt            # Pinned Python dependencies
├── .gitignore                  # Excludes raw data, secrets, venv, caches
├── .env.example                # Optional LLM key template for Ask the Data
├── sql/                        # Executable DuckDB SQL scripts
│   ├── 01_schema_and_views.sql
│   ├── 02_unit_economics.sql
│   └── 03_business_questions.sql
├── src/                        # Reproducible Python pipeline modules
│   ├── config.py
│   ├── explore.py
│   ├── clean.py
│   ├── warehouse.py
│   ├── questions.py
│   ├── experiment.py
│   ├── customer_behavior.py
│   ├── forecast.py
│   ├── chatbot.py
│   ├── report.py
│   └── dashboard_data.py
├── data/
│   ├── raw/                    # 9 original dataset files (gitignored)
│   ├── cleaned/                # Cleaned Parquet tables (generated)
│   └── warehouse/              # DuckDB database file (generated)
├── reports/                    # Generated markdown/JSON/CSV deliverables
└── tests/                      # Automated pytest suite
```

## Quickstart

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the full reproducible pipeline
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
- Raw data, generated database artifacts, `.env`, and `.streamlit/secrets.toml` are excluded from Git via `.gitignore`.
- Confirm dataset sharing permissions before publishing any raw or derived data files to a public repository.
