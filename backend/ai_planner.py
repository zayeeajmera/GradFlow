"""
AI-generated graduation plan using LLM. Uses recommended courses, respects prerequisites,
includes gen eds, and never includes completed or pre-existing courses.
"""
import json
import os
import re
from typing import Any

# Optional: only used when OPENAI_API_KEY is set
def generate_plan_ai(
    completed_courses: list[str],
    in_progress_courses: list[str],
    pre_existing_credits: list[str],
    remaining_blocks: list[dict],
    credits_remaining: float | None,
    recommended_courses: list[str],
    num_semesters: int,
    max_credits: int,
    enable_summer: bool,
    max_summer_credits: int,
) -> tuple[list[dict], list[str]]:
    """
    Call OpenAI to generate one semester-by-semester plan.
    Returns (plan as list of { semester, courses, total_credits }, warnings).
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return [], ["OPENAI_API_KEY not set. Set it for AI-generated plans, or use rule-based plans."]

    try:
        import openai
    except ImportError:
        return [], ["Install openai: pip install openai"]

    excluded = set(completed_courses or []) | set(in_progress_courses or []) | set(pre_existing_credits or [])
    rec_list = list(recommended_courses or [])[:20]
    blocks_text = json.dumps(remaining_blocks or [], indent=0)[:2000]

    prompt = f"""You are a UW-Madison CS degree planner. Generate a semester-by-semester graduation plan as JSON.

RULES (strict):
- Do NOT include any course that appears in: completed, in-progress, or pre-existing (transfer). These are already done.
- Respect prerequisites: only schedule a course when its prerequisites are completed, in-progress, or scheduled in an earlier semester.
- Each Fall/Spring semester: 12-18 credits. Summer (if enabled): up to {max_summer_credits} credits.
- Include gen ed / breadth courses in the plan to fill credits (e.g. COMM-B, QR-B, humanities, social science). Use real UW course codes when possible (e.g. ECON101, THEATRE120, COMARTS100).
- Prefer using these recommended courses (from the user's interests) when they fit prerequisites and credit limits: {rec_list}.
- Output exactly one JSON array of semesters. Each element: {{ "semester": "Fall 2026", "courses": ["CS400", "MATH341", ...], "total_credits": 15 }}.
- Semester labels: Fall 2026, Spring 2027, Summer 2027 (if summer enabled), Fall 2027, ... for {num_semesters} semesters.
- Course codes: use short form (CS300, MATH222, STAT324, not "COMP SCI 300").

Already completed or in-progress (DO NOT put these in the plan): {list(excluded)[:30]}

Remaining requirements (from DARS): {blocks_text}

Credits remaining to graduate: {credits_remaining}

Generate the plan as a JSON array only, no other text. Example: [{{"semester":"Fall 2026","courses":["CS400","MATH341","ECON101"],"total_credits":10}}, ...]"""

    warnings = []
    try:
        client = openai.OpenAI(api_key=api_key)
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=2000,
        )
        text = (resp.choices[0].message.content or "").strip()
    except Exception as e:
        return [], [f"AI request failed: {e}"]

    # Parse JSON from response (may be wrapped in markdown code block)
    json_match = re.search(r"\[[\s\S]*\]", text)
    if not json_match:
        return [], ["AI did not return a valid plan array."]
    try:
        plan = json.loads(json_match.group(0))
    except json.JSONDecodeError as e:
        return [], [f"Could not parse AI response: {e}"]

    if not isinstance(plan, list):
        return [], ["AI plan must be a list of semesters."]

    out = []
    for i, sem in enumerate(plan):
        if not isinstance(sem, dict):
            continue
        semester = sem.get("semester") or f"Semester {i+1}"
        courses = sem.get("courses") or []
        if not isinstance(courses, list):
            courses = []
        courses = [str(c).strip() for c in courses if c]
        total_credits = sem.get("total_credits")
        if total_credits is None and courses:
            total_credits = 3 * len(courses)
        out.append({
            "semester": semester,
            "courses": courses,
            "total_credits": total_credits or 0,
        })
    return out, warnings
