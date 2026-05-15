# Query Discovery Backend

FastAPI + SQLite API for the growth query discovery engine.

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Optional search API keys:

```powershell
$env:SERPER_API_KEY="..."
$env:GOOGLE_API_KEY="..."
$env:GOOGLE_CSE_ID="..."
```

Without search API keys the app uses a deterministic competition heuristic and marks `naive_has_content` as false.
