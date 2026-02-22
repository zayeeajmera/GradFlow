"""
Unit tests: prove that generated plans never schedule a course before its prerequisites.
Uses planner_engine with mock/cached course data (CS400 requires CS300, etc.).
"""
import pytest
import sys
import os

# Ensure planner package is importable
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from planner.planner_engine import generate_plans
from planner.data_loader import load_uw_courses, get_prerequisites, _normalize_course_id


def _get_plan_courses_by_semester(plan):
    """Return list of (semester_index, course) for every course in plan."""
    out = []
    for idx, sem in enumerate(plan):
        for c in sem.get("courses") or []:
            out.append((idx, c))
    return out


def _assert_no_prereq_violation(plan, completed: set, course_data: dict):
    """Assert for every course in plan, all its prereqs are in completed or in an earlier semester."""
    scheduled_so_far = set(completed)
    for idx, sem in enumerate(plan):
        for c in sem.get("courses") or []:
            prereqs = get_prerequisites(course_data, c)
            for p in prereqs:
                assert p in scheduled_so_far, (
                    f"Prereq violation: {c} requires {p}; "
                    f"p not in completed/scheduled-before (semester {idx}, {sem.get('semester')})"
                )
            scheduled_so_far.add(c)


def test_prereq_enforcement_cs400_after_cs300():
    """CS400 must not appear before CS300 in any plan."""
    inp = {
        "completed_courses": ["CS200", "MATH221"],
        "remaining_blocks": [{"name": "CS Core", "needed_courses": ["CS300", "CS400"]}],
        "preferences": {"maxCredits": 18, "numSemesters": 4, "enableSummer": False, "maxSummerCredits": 9},
    }
    plans, warnings, _ = generate_plans(inp)
    course_data = load_uw_courses()
    completed = {_normalize_course_id(c) for c in inp["completed_courses"]}
    for plan in plans:
        if not plan:
            continue
        _assert_no_prereq_violation(plan, completed, course_data)
        # Explicit: CS400 must appear in a semester after CS300
        sem_by_course = {c: idx for idx, sem in enumerate(plan) for c in (sem.get("courses") or [])}
        if "CS300" in sem_by_course and "CS400" in sem_by_course:
            assert sem_by_course["CS400"] > sem_by_course["CS300"], (
                "CS400 must be scheduled after CS300"
            )


def test_prereq_enforcement_chain():
    """For a chain A -> B -> C, C must not be before B, B not before A."""
    inp = {
        "completed_courses": ["CS200"],
        "remaining_blocks": [{"name": "Core", "needed_courses": ["CS300", "CS400", "CS354"]}],
        "preferences": {"maxCredits": 18, "numSemesters": 6, "enableSummer": False},
    }
    plans, _, _ = generate_plans(inp)
    course_data = load_uw_courses()
    completed = {_normalize_course_id(c) for c in inp["completed_courses"]}
    for plan in plans:
        _assert_no_prereq_violation(plan, completed, course_data)


def test_prereq_enforcement_no_course_before_its_prereq():
    """Generic: for every course in every plan, no prerequisite appears in a later semester."""
    inp = {
        "completed_courses": ["CS200", "MATH222", "MATH221"],
        "remaining_blocks": [
            {"name": "CS", "needed_courses": ["CS300", "CS400", "CS354", "CS367"]},
        ],
        "preferences": {"maxCredits": 18, "numSemesters": 6, "enableSummer": False, "maxSummerCredits": 9},
    }
    plans, warnings, _ = generate_plans(inp)
    course_data = load_uw_courses()
    completed = {_normalize_course_id(c) for c in inp["completed_courses"]}
    for name, plan in zip(["Fastest", "Balanced", "Summer-Optimized"], plans):
        _assert_no_prereq_violation(plan, completed, course_data)


def test_completed_and_in_progress_never_scheduled():
    """Planner must never recommend a course that is completed or in-progress."""
    inp = {
        "completed_courses": ["CS200", "MATH221"],
        "in_progress_courses": ["CS300"],
        "remaining_blocks": [{"name": "CS Core", "needed_courses": ["CS300", "CS400"]}],
        "preferences": {"maxCredits": 18, "minCredits": 12, "numSemesters": 4, "enableSummer": False},
    }
    plans, _, _ = generate_plans(inp)
    done = {"CS200", "MATH221", "CS300"}
    for plan in plans:
        for sem in plan:
            for c in sem.get("courses") or []:
                assert c not in done, f"Planner recommended completed/in-progress course: {c}"


def test_credit_constraints_fall_spring():
    """Fall/Spring semesters should respect min 12 and max 18 credits when possible."""
    inp = {
        "completed_courses": ["CS200", "MATH221"],
        "remaining_blocks": [{"name": "Core", "needed_courses": ["CS300", "CS400", "CS354"]}],
        "preferences": {"maxCredits": 18, "minCredits": 12, "numSemesters": 4, "enableSummer": False},
    }
    plans, _, _ = generate_plans(inp)
    for plan in plans:
        for sem in plan:
            if "Summer" in sem.get("semester", ""):
                continue
            cred = sem.get("total_credits", 0)
            assert cred <= 18, f"Semester {sem.get('semester')} exceeds 18 credits: {cred}"
            # Min 12 is best-effort; we only assert max
