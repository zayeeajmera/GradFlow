"""
Madgrades API client for UW-Madison grade distribution data.
Uses MADGRADES_API_TOKEN from environment (get token at https://api.madgrades.com/auth/github).
Returns average GPA / grade summary for a course so we can show it next to recommendations.
"""
import os
import re
from typing import Any
from urllib.parse import quote_plus

# Optional: use httpx for async; fallback to sync urllib so no new dep required
try:
    import httpx
except ImportError:
    httpx = None

BASE_URL = "https://api.madgrades.com/v1"
ENV_TOKEN = "MADGRADES_API_TOKEN"


def _course_id_to_search(course_id: str) -> str:
    """Convert our course_id (e.g. CS300, MATH222) to a display name for search."""
    cid = (course_id or "").strip().upper()
    if not cid:
        return ""
    # COMP SCI -> CS
    if cid.startswith("CS") and cid[2:].isdigit():
        return f"COMP SCI {cid[2:]}"
    # STAT, MATH, etc. — assume format SUBJECT + number
    m = re.match(r"^([A-Z][A-Z/&]+)(\d+)$", cid)
    if m:
        subj = m.group(1).replace("/", " ").replace("&", " ")
        return f"{subj} {m.group(2)}"
    return cid


def _gpa_from_distribution(grades: list[dict]) -> float | None:
    """Compute average GPA from grade distribution if API returns letter counts."""
    # Common mapping A=4, AB=3.5, B=3, BC=2.5, C=2, D=1, F=0
    letter_to_gpa = {
        "a": 4.0, "ab": 3.5, "b": 3.0, "bc": 2.5, "c": 2.0,
        "d": 1.0, "f": 0.0,
    }
    total_count = 0
    weighted = 0.0
    for g in grades:
        letter = (g.get("grade") or g.get("letter") or "").strip().lower()
        count = int(g.get("count", 0) or g.get("total_count", 0))
        if letter and count and letter in letter_to_gpa:
            total_count += count
            weighted += letter_to_gpa[letter] * count
    if total_count == 0:
        return None
    return round(weighted / total_count, 2)


def _fetch_sync(url: str, token: str) -> dict | None:
    """Sync GET with urllib."""
    try:
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError, URLError
        req = Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        with urlopen(req, timeout=5) as r:
            import json
            return json.loads(r.read().decode())
    except Exception:
        return None


async def _fetch_async(url: str, token: str) -> dict | None:
    """Async GET with httpx if available."""
    if httpx:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.get(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
                if r.status_code == 200:
                    return r.json()
        except Exception:
            pass
    return None


def get_course_grade_sync(course_id: str) -> dict[str, Any] | None:
    """
    Fetch grade summary for one course (sync). Returns None if no token or API error.
    Returns dict with average_gpa (float) and optionally summary (str).
    """
    token = os.environ.get(ENV_TOKEN)
    if not token:
        return None
    search_name = _course_id_to_search(course_id)
    if not search_name:
        return None
    # Try list courses with search; API might support ?search= or ?name=
    list_url = f"{BASE_URL}/courses?search={quote_plus(search_name)}"
    data = _fetch_sync(list_url, token)
    if not data or not isinstance(data, dict):
        return None
    courses = data.get("courses", data.get("data", []))
    if not isinstance(courses, list) or not courses:
        return None
    # Prefer exact match on name
    course = None
    for c in courses:
        name = (c.get("name") or c.get("title") or "").upper()
        cid = (c.get("id") or c.get("uuid") or c.get("course_id") or "")
        if search_name.upper() in name or (str(course_id).upper() in name):
            course = c
            break
    if not course:
        course = courses[0]
    course_id_api = course.get("id") or course.get("uuid")
    if not course_id_api:
        return None
    grades_url = f"{BASE_URL}/courses/{course_id_api}/grades"
    grades_data = _fetch_sync(grades_url, token)
    if not grades_data or not isinstance(grades_data, dict):
        return None
    # Response might be { "grades": [ { "grade": "A", "count": 10 }, ... ] } or similar
    grades_list = grades_data.get("grades", grades_data.get("grade_distribution", []))
    if isinstance(grades_list, list):
        avg = _gpa_from_distribution(grades_list)
        if avg is not None:
            return {"average_gpa": avg, "course_name": course.get("name") or search_name}
    # Some APIs return average_gpa directly
    if "average_gpa" in grades_data:
        return {"average_gpa": float(grades_data["average_gpa"]), "course_name": search_name}
    return None


async def get_course_grade_async(course_id: str) -> dict[str, Any] | None:
    """Async version: fetch grade summary for one course."""
    token = os.environ.get(ENV_TOKEN)
    if not token:
        return None
    search_name = _course_id_to_search(course_id)
    if not search_name:
        return None
    list_url = f"{BASE_URL}/courses?search={quote_plus(search_name)}"
    data = await _fetch_async(list_url, token)
    if not data or not isinstance(data, dict):
        return None
    courses = data.get("courses", data.get("data", []))
    if not isinstance(courses, list) or not courses:
        return None
    course = None
    for c in courses:
        name = (c.get("name") or c.get("title") or "").upper()
        if search_name.upper() in name or (str(course_id).upper() in name):
            course = c
            break
    if not course:
        course = courses[0]
    course_id_api = course.get("id") or course.get("uuid")
    if not course_id_api:
        return None
    grades_url = f"{BASE_URL}/courses/{course_id_api}/grades"
    grades_data = await _fetch_async(grades_url, token)
    if not grades_data or not isinstance(grades_data, dict):
        return None
    grades_list = grades_data.get("grades", grades_data.get("grade_distribution", []))
    if isinstance(grades_list, list):
        avg = _gpa_from_distribution(grades_list)
        if avg is not None:
            return {"average_gpa": avg, "course_name": course.get("name") or search_name}
    if "average_gpa" in grades_data:
        return {"average_gpa": float(grades_data["average_gpa"]), "course_name": search_name}
    return None
