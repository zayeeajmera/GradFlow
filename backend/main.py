"""
FastAPI backend for UW-Madison CS DARS Degree Planner.
POST /api/parse_dars - parse DARS PDF or text to structured JSON
POST /api/generate_plan - generate graduation plans (fastest, balanced, summer-optimized)
"""
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import tempfile
import shutil
import os
import sys

# Add project root and planner to path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Load .env from project root so OPENAI_API_KEY is set for AI plans
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"))
except ImportError:
    pass

import asyncio

from planner.dars_parser import parse_dars_pdf_or_text
from planner.planner_engine import generate_plans
from recommender.recommender import recommend as recommend_courses

try:
    from backend.madgrades import get_course_grade_sync
except ImportError:
    from madgrades import get_course_grade_sync

try:
    from ai_planner import generate_plan_ai
except ImportError:
    try:
        from backend.ai_planner import generate_plan_ai
    except ImportError:
        generate_plan_ai = None

app = FastAPI(title="UW-Madison CS DARS Degree Planner")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/api/parse_dars")
async def parse_dars(pdf: UploadFile | None = File(None), text: str | None = Form(None)):
    if not pdf and not text:
        raise HTTPException(status_code=400, detail="Provide a DARS PDF file or paste DARS text.")
    if pdf:
        suffix = ".pdf" if (pdf.filename or "").lower().endswith(".pdf") else ".pdf"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as f:
            shutil.copyfileobj(pdf.file, f)
            f.flush()
            fname = f.name
        try:
            result = parse_dars_pdf_or_text(pdf_path=fname)
        finally:
            try:
                os.unlink(fname)
            except Exception:
                pass
        return result
    return parse_dars_pdf_or_text(dars_text=text or "")


def _get_recommender_plan_input(body: dict) -> dict:
    """Use the same recommender AI (collaborative filtering) as /api/recommend to get scored recommendations for the plan."""
    ratings = body.get("ratings") or {}
    if not isinstance(ratings, dict):
        return body
    normalized = {}
    for cid, v in ratings.items():
        try:
            r = int(v)
            if 1 <= r <= 5:
                normalized[str(cid).strip()] = r
        except (TypeError, ValueError):
            continue
    if not normalized:
        return body
    try:
        recs = recommend_courses(normalized, top_k=50)
        # Same AI as recommendations: ordered by score (higher first)
        body = dict(body)
        body["recommended_courses"] = [cid for cid, _ in recs]
    except Exception:
        pass
    return body


@app.post("/api/generate_plan")
async def generate_plan_api(body: dict):
    # Use same recommender AI to get recommendations for the plan (from user's ratings)
    body = _get_recommender_plan_input(body)

    use_ai = body.get("use_ai") is True
    if use_ai and generate_plan_ai:
        prefs = body.get("preferences") or {}
        plan, ai_warnings = generate_plan_ai(
            completed_courses=body.get("completed_courses") or [],
            in_progress_courses=body.get("in_progress_courses") or [],
            pre_existing_credits=body.get("pre_existing_credits") or [],
            remaining_blocks=body.get("remaining_blocks") or [],
            credits_remaining=body.get("credits_remaining"),
            recommended_courses=body.get("recommended_courses") or [],
            num_semesters=int(prefs.get("numSemesters", 4)),
            max_credits=min(int(prefs.get("maxCredits", 18)), 18),
            enable_summer=bool(prefs.get("enableSummer", False)),
            max_summer_credits=min(int(prefs.get("maxSummerCredits", 9)), 12),
        )
        return {
            "plans": [plan] if plan else [],
            "warnings": ai_warnings,
            "stats": {},
            "ai_used": True,
        }
    try:
        plans, warnings, stats = generate_plans(body)
        return {
            "plans": plans,
            "warnings": warnings,
            "stats": stats,
            "ai_used": False,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/recommend")
async def recommend_api(body: dict):
    """
    Get course recommendations from interest ratings.
    Body: { "ratings": { "CS252": 4, "MATH222": 3, ... }, "top_k": 10 }.
    Ratings are 1-5 (5 = most interested). Returns courses similar users ranked highly.
    """
    ratings = body.get("ratings") or {}
    if not isinstance(ratings, dict):
        raise HTTPException(status_code=400, detail="ratings must be an object of course_id -> 1-5")
    normalized = {}
    for cid, v in ratings.items():
        try:
            r = int(v)
            if 1 <= r <= 5:
                normalized[str(cid).strip()] = r
        except (TypeError, ValueError):
            continue
    top_k = min(int(body.get("top_k", 10)), 50)
    try:
        recs = recommend_courses(normalized, top_k=top_k)
        rec_list = [{"course_id": cid, "score": score} for cid, score in recs]
        # Enrich with Madgrades grade data (average GPA) when MADGRADES_API_TOKEN is set
        try:
            madgrades_tasks = [asyncio.to_thread(get_course_grade_sync, r["course_id"]) for r in rec_list]
            madgrades_results = await asyncio.gather(*madgrades_tasks, return_exceptions=True)
            for r, mg in zip(rec_list, madgrades_results):
                if isinstance(mg, dict) and "average_gpa" in mg:
                    r["madgrades"] = mg
                elif isinstance(mg, Exception):
                    pass  # skip on API error
        except Exception:
            pass
        out = {"recommendations": rec_list}
        if not out["recommendations"] and normalized:
            out["message"] = "No recommendations. Build the dataset: python scripts/build_interest_dataset.py"
        return out
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
def health():
    return {"status": "ok"}
