# Deployment Guide — Zippto Night Owl Analytics

## 1. Local Verification Checklist

Before deploying anywhere, run the full reproducible pipeline and test suite:

```powershell
.venv\Scripts\Activate.ps1
python -m src.explore
python -m src.clean
python -m src.warehouse
python -m src.questions
python -m src.experiment
python -m src.customer_behavior
python -m src.forecast
python -m src.report
pytest
```

Launch locally:

```powershell
streamlit run app.py
```

Open `http://localhost:8501`.

## 2. Data-Sharing & GitHub Governance

- **Do NOT commit `data/raw/`, `.env`, or `.streamlit/secrets.toml` to a public repository.** These are already excluded in `.gitignore`.
- Before publishing any derived dataset (`data/warehouse/zippto_night_owl.duckdb` or `data/cleaned/*.parquet`), confirm competition/data-owner sharing permissions.
- Optional: if deploying to Streamlit Community Cloud without uploading raw CSVs, provide a pre-built DuckDB artifact or secure private storage connector via Streamlit Secrets (`st.secrets`).

## 3. Public GitHub Repository Setup

```powershell
git add .
git commit -m "Complete Zippto Night Owl analytics pipeline, dashboard, tests, and reports"
git branch -M main
git remote add origin https://github.com/<your-username>/zippto-night-owl-analytics.git
git push -u origin main
```

## 4. Streamlit Community Cloud Deployment

1. Visit https://share.streamlit.io/ and sign in with GitHub.
2. Click **New app** → select repository `zippto-night-owl-analytics`, branch `main`, main file path `app.py`.
3. Under **Advanced settings → Secrets** (optional, only if enabling LLM SQL mode in `Ask the Data`), add:
   ```toml
   OPENAI_API_KEY = "sk-..."
   OPENAI_MODEL = "gpt-4o-mini"
   ```
   *(Without any API key, the dashboard automatically uses the built-in deterministic read-only SQL engine.)*
4. Click **Deploy** and verify:
   - All 8 sidebar views load without error.
   - Global filters (City, Hour Band, Week Range, Experiment Group) update charts and KPIs accurately.
   - Clearing a filter shows a clean empty-state warning instead of crashing.
   - `Ask the Data` executes valid read-only SQL and refuses unsupported/mutation prompts.
