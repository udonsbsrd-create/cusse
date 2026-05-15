# Naive Query Discovery Engine

Growth query discovery app with a FastAPI + SQLite backend and a Next.js + TypeScript dashboard.

## Project Layout

- `backend/` - FastAPI API, SQLite persistence, scrapers, scoring/classification.
- `frontend/` - Next.js dashboard based on the provided HTML mockup.
- `naive-query-engine.html` - original static mockup.

## Run Locally

Backend:

```powershell
cd C:\Users\Prajeesh\Downloads\curss\backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Frontend:

```powershell
cd C:\Users\Prajeesh\Downloads\curss\frontend
npm install
npm run dev
```

Open `http://127.0.0.1:3000`.

## Optional Search Scoring

Set `SERPER_API_KEY` to use Serper for competition and `site:usenaive.ai` checks. Without it, competition falls back to a deterministic heuristic and `naive_has_content` defaults false.

```powershell
$env:SERPER_API_KEY="..."
```

By default, each scrape scores the top 80 activity-ranked results so the on-demand job stays responsive. Override with:

```powershell
$env:MAX_SCRAPE_RESULTS="150"
```
