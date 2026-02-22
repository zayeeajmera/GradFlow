# GradFLow: UW–Madison DARS Degree Planner

MVP web app that generates a personalized graduation plan for UW–Madison Computer Science majors using your DARS report and course data from [static.uwcourses.com](https://static.uwcourses.com/).

## Features

- **DARS upload or paste** – Parse a DARS PDF or pasted text into completed courses and remaining requirements.
- **Course data** – Fetches CS course data (credits, prerequisites, term offerings) from https://static.uwcourses.com/ and caches it in `data/uw_courses.json`.
- **Three plans** – Fastest Completion, Balanced, and Summer-Optimized, with strict prerequisite enforcement and credit/term constraints.

## Quick start (Windows 11 / PowerShell)

If you get “running scripts is disabled,” run once in an elevated PowerShell or for the current user:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### One-time setup

From the project root in PowerShell:

```powershell
cd "c:\Users\zayee\Documents\UW Madison\MadHacks 2026"
.\setup.ps1
```

This creates a Python venv, installs backend and frontend dependencies, and optionally installs pytest.

### Run the app

**Terminal 1 – Backend:**

```powershell
cd "c:\Users\zayee\Documents\UW Madison\MadHacks 2026"
.\run-backend.ps1
```

Or manually:

```powershell
cd "c:\Users\zayee\Documents\UW Madison\MadHacks 2026"
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\Activate.ps1
uvicorn backend.main:app --reload --app-dir backend
```

Backend runs at **http://localhost:8000** (API docs: http://localhost:8000/docs).

**Terminal 2 – Frontend:**

```powershell
cd "c:\Users\zayee\Documents\UW Madison\MadHacks 2026"
.\run-frontend.ps1
```

Or manually:

```powershell
cd "c:\Users\zayee\Documents\UW Madison\MadHacks 2026\frontend"
npm install
npm run dev
```

Frontend runs at **http://localhost:5173**. Keep the backend running on port 8000 so API calls work.

### Run tests (planner)

From project root:

```powershell
cd "c:\Users\zayee\Documents\UW Madison\MadHacks 2026"
.\.venv\Scripts\Activate.ps1
pytest planner\tests\ -v
```

Requires cached `data/uw_courses.json` (created the first time you generate a plan).

---

## Quick start (other platforms)

### 1. Backend (Python)

From the **project root**:

```bash
python -m venv .venv
source .venv/bin/activate   # macOS/Linux
pip install -r backend/requirements.txt
export PYTHONPATH=.
uvicorn backend.main:app --reload --app-dir backend
```

Or from the **backend** folder (backend adds parent to `sys.path`):

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

First plan generation downloads and caches course data to `data/uw_courses.json`.

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

### 3. Run tests

```bash
pip install pytest
pytest planner/tests/ -v
```

## Project structure

- **backend/** – FastAPI app: `POST /api/parse_dars`, `POST /api/generate_plan`, `POST /api/recommend`
- **planner/** – Pure Python: data loader (UW courses cache), DARS parser, planner engine, tests
- **recommender/** – Interest-based course recommender (user–user similarity on 1–5 ratings)
- **data/** – Cache: `uw_courses.json` (created on first use), `interest_ratings.csv` (synthetic dataset for recommendations)
- **frontend/** – React + Vite UI
- **scripts/extract_dars_to_excel.py** – Extract DARS from a PDF (or pasted text) into an **Excel (.xlsx) file**
- **scripts/build_interest_dataset.py** – Build synthetic interest ratings dataset for the recommender (see below).

### DARS extraction to Excel

To see how the parser categorized your DARS and edit it before plan generation:

```powershell
cd "c:\Users\zayee\Documents\UW Madison\MadHacks 2026"
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\Activate.ps1
python scripts/extract_dars_to_excel.py path\to\your\dars.pdf -o my_dars.xlsx
```

Or with pasted DARS text:

```powershell
python scripts/extract_dars_to_excel.py --text "paste your DARS text here" -o my_dars.xlsx
```

The Excel file has sheets: **Summary** (credits, warnings), **Completed**, **In progress**, **Pre-existing (transfer)**, and **Remaining blocks**. Edit the workbook as needed; the rest of the app can later consume data from a similar structure (e.g. re-import from Excel if you add that flow).

## API

- **POST /api/parse_dars**  
  - Body: `multipart/form-data` with `pdf` file **or** `text` (DARS paste).  
  - Response: `{ completed_courses, remaining_blocks, remaining_credits?, warnings }`

- **POST /api/generate_plan**  
  - Body: JSON = parse_dars result + `preferences` + optional `recommended_courses` (from interest recommender) + optional `use_ai: true`.  
  - With `recommended_courses`: the rule-based planner prefers these when building semesters (prereqs and completed/pre-existing still enforced).  
  - With `use_ai: true`: one AI-generated plan is returned (uses OpenAI; set `OPENAI_API_KEY`). The AI uses recommendations, respects prerequisites, includes gen eds, and never schedules completed or pre-existing courses.  
  - Response: `{ plans, warnings, stats, ai_used? }`. Each plan: `[ { semester, courses, total_credits }, ... ]`

- **POST /api/recommend**  
  - Body: `{ "ratings": { "CS252": 4, "MATH222": 3, ... }, "top_k": 10 }`. Ratings are 1–5 (5 = most interested).  
  - Response: `{ "recommendations": [ { "course_id": "CS400", "score": 3.85 }, ... ] }`  
  - Uses collaborative filtering: finds users with similar ratings, then recommends courses those users ranked highly that you haven’t rated.

### Interest-based recommendations (ML)

The recommender uses a **synthetic interest dataset** (user × course ratings 1–5). After building a substantial dataset, an ML-style model (user–user similarity) recommends courses that similar users ranked highly.

1. **Build the dataset** (run once, or to refresh):

```powershell
cd "c:\Users\zayee\Documents\UW Madison\MadHacks 2026"
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\Activate.ps1
python scripts/build_interest_dataset.py -o data/interest_ratings.csv --users 1500 --ratings-per-user 25
```

This writes `data/interest_ratings.csv` with many synthetic users and ratings. Increase `--users` and `--ratings-per-user` for a larger dataset.

2. **Call the API**: send your own ratings (e.g. CS252: 4). The backend finds users who rated the same courses similarly and returns courses they rated highly that you haven’t rated.

## Notes

- **Page order**: The app shows (1) Course interests & recommendations, (2) DARS upload, (3) Preferences, (4) Plans. Get recommendations first, then parse DARS and generate plans; recommended courses are used when building plans.
- **AI plans**: Set `OPENAI_API_KEY` in the environment to use "Use AI to build plan". The AI generates one plan that prefers your recommended courses, respects prerequisites, and includes gen eds.
- No auth, no database; in-memory only.
- Course data is loaded from https://static.uwcourses.com/ (global_graph + course JSONs) and cached under `data/`.
- Prerequisites are enforced: a course is only scheduled when all its prereqs are completed or in an earlier semester in that plan.
