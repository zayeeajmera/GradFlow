"""
Graduation planner engine: constraint-based scheduling with strict prerequisite enforcement.
Never recommends completed or in-progress courses. Enforces min/max credits. Handles select_from elective groups.
"""
from __future__ import annotations

import copy
import re
from typing import Any

from .data_loader import (
    get_course_by_id,
    get_credits,
    get_prerequisites,
    get_terms,
    load_uw_courses,
    _normalize_course_id,
)
from .dars_parser import normalize_course, normalize_course_id

# Credit constraints: Fall/Spring min 12, max 18; Summer max default 9, no min
MIN_CREDITS_FALL_SPRING = 12
MAX_CREDITS_FALL_SPRING = 18
MAX_CREDITS_SUMMER_DEFAULT = 9


def _course_number_fewer_than_3_digits(course_id: str) -> bool:
    """True if the course number part has fewer than 3 digits (e.g. COMP SCI 15, CS30). Such courses are disregarded (often not in catalog / not offered in Fall)."""
    if not course_id:
        return True
    m = re.search(r"\d+", course_id)
    if not m:
        return True
    return len(m.group(0)) < 3


def _ensure_course_data() -> dict:
    return load_uw_courses(force_refresh=False)


def _all_prereqs_satisfied(
    course_id: str,
    completed_or_scheduled: set[str],
    course_data: dict,
) -> bool:
    """True iff every prerequisite of course_id is in completed_or_scheduled (past or in-progress counts)."""
    prereqs = get_prerequisites(course_data, course_id)
    return all(p in completed_or_scheduled for p in prereqs)


def _offered_in_term(course_id: str, term_name: str, course_data: dict) -> bool:
    """True if course is offered in the given term (e.g. 'Fall 2026')."""
    term_type = term_name.split()[0]
    offered = get_terms(course_data, course_id)
    return term_type in offered


def _credits_for(course_id: str, course_data: dict) -> int:
    return get_credits(course_data, course_id)


def _semester_sequence(
    num_semesters: int,
    enable_summer: bool,
    start_year: int = 2026,
) -> list[str]:
    """Generate ordered list of semester labels: Fall 2026, Spring 2027, Summer 2027, ..."""
    out = []
    year = start_year
    for i in range(num_semesters):
        if enable_summer and (i % 3 == 2):
            out.append(f"Summer {year}")
        elif i % 2 == 0:
            out.append(f"Fall {year}")
        else:
            out.append(f"Spring {year}")
            year += 1
    return out


def _eligible_courses(
    remaining: set[str],
    completed_or_scheduled: set[str],
    term_name: str,
    course_data: dict,
) -> list[str]:
    """Courses in remaining that are offered this term and have all prereqs satisfied."""
    eligible = []
    for c in remaining:
        if not _all_prereqs_satisfied(c, completed_or_scheduled, course_data):
            continue
        if not _offered_in_term(c, term_name, course_data):
            continue
        eligible.append(c)
    return eligible


def _elective_group_satisfied(group: set[str], done: set[str]) -> bool:
    """True if at least one course in group has been scheduled (is in done)."""
    return bool(group & done)


def _schedule_greedy(
    requirements: set[str],
    completed: set[str],
    semester_labels: list[str],
    max_credits_fall_spring: int,
    min_credits_fall_spring: int,
    max_credits_summer: int,
    enable_summer: bool,
    course_data: dict,
    mode: str,
    elective_groups: list[set[str]] | None = None,
    preferred_courses: set[str] | None = None,
    preferred_order: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Greedy scheduler. Never schedules any course in completed (completed + in-progress + pre-existing).
    mode: 'fastest' | 'balanced' | 'summer'.
    elective_groups: list of sets; for each set we must schedule exactly 1 course from that set.
    preferred_courses: when present, prefer these (e.g. from interest recommender) when choosing eligible courses.
    preferred_order: when present, prefer in this order (same as recommender score order: first = highest score).
    """
    plan = []
    done = set(completed)
    remaining = set(requirements)
    elective = list(elective_groups) if elective_groups else []
    preferred = set(preferred_courses) if preferred_courses else set()
    order_rank = {c: i for i, c in enumerate(preferred_order or [])}

    for term_name in semester_labels:
        if not remaining and all(_elective_group_satisfied(g, done) for g in elective):
            break
        is_summer = "Summer" in term_name
        credit_cap = max_credits_summer if is_summer else max_credits_fall_spring
        min_credits = 0 if is_summer else min_credits_fall_spring
        if is_summer and not enable_summer:
            continue

        eligible = list(_eligible_courses(remaining, done, term_name, course_data))
        for g in elective:
            if _elective_group_satisfied(g, done):
                continue
            for c in g:
                if c in done or c in remaining:
                    continue
                if _all_prereqs_satisfied(c, done, course_data) and _offered_in_term(c, term_name, course_data):
                    eligible.append(c)
        # Add recommended/preferred courses as eligible so they can fill semesters (prereqs + offered, not already done)
        for c in preferred:
            if c in done or c in remaining:
                continue
            if _all_prereqs_satisfied(c, done, course_data) and _offered_in_term(c, term_name, course_data):
                if get_course_by_id(course_data, c) is not None:
                    eligible.append(c)
        eligible = list(dict.fromkeys(eligible))

        chosen = []
        credits_used = 0
        eligible_with_credits = [(c, _credits_for(c, course_data)) for c in eligible]
        # Prefer recommended courses in recommender score order (same AI as /api/recommend), then by credits by mode
        def _sort_key(item):
            c, cred = item
            is_preferred = 0 if c in preferred else 1
            rank = order_rank.get(c, 9999)
            if mode == "fastest":
                return (is_preferred, rank, -cred)
            if mode == "balanced":
                return (is_preferred, rank, cred)
            return (is_preferred, rank, -cred)
        eligible_with_credits.sort(key=_sort_key)

        for c, cred in eligible_with_credits:
            if credits_used + cred > credit_cap:
                continue
            if c in remaining:
                chosen.append(c)
                credits_used += cred
                remaining.discard(c)
            elif any(c in g and not (g & done) for g in elective):
                chosen.append(c)
                credits_used += cred
            elif c in preferred:
                chosen.append(c)
                credits_used += cred
            if credits_used >= credit_cap:
                break
            if mode == "balanced" and credits_used >= max(6, credit_cap // 2):
                break
        # Meet minimum for Fall/Spring
        if not is_summer and credits_used < min_credits:
            eligible2 = [x for x in eligible if x not in chosen]
            eligible2 = [(x, _credits_for(x, course_data)) for x in eligible2]
            eligible2.sort(key=lambda x: x[1])
            for c, cred in eligible2:
                if credits_used + cred <= credit_cap and credits_used < min_credits:
                    chosen.append(c)
                    credits_used += cred
                    if c in remaining:
                        remaining.discard(c)
                    if credits_used >= min_credits:
                        break

        done.update(chosen)
        plan.append({
            "semester": term_name,
            "courses": chosen,
            "total_credits": credits_used,
        })

    return plan


def generate_plans(input_obj: dict) -> tuple[list[list[dict]], list[str], dict]:
    """
    Input: parsed DARS (completed_courses, in_progress_courses, remaining_blocks, select_from) + preferences.
    Never schedules completed or in-progress courses. Enforces min 12 / max 18 Fall-Spring, summer max 6-9.
    Returns: (plans, warnings, stats).
    """
    course_data = _ensure_course_data()
    known_short = {c["id"] for c in (course_data.get("courses") or [])}
    completed_raw = input_obj.get("completed_courses") or []
    in_progress_raw = input_obj.get("in_progress_courses") or []
    pre_existing_raw = input_obj.get("pre_existing_credits") or []
    # Use short ids for internal sets (prereqs are stored short in catalog)
    completed = {_normalize_course_id(c) for c in completed_raw if normalize_course_id(c)}
    in_progress = {_normalize_course_id(c) for c in in_progress_raw if normalize_course_id(c)}
    pre_existing = {_normalize_course_id(c) for c in pre_existing_raw if normalize_course_id(c)}
    done_set = completed | in_progress | pre_existing  # never schedule any of these

    remaining_blocks = input_obj.get("remaining_blocks") or []
    select_from = input_obj.get("select_from") or []
    # Only include requirements that are in catalog (canonical -> short for scheduler)
    requirements = []
    excluded_unknown = []
    for block in remaining_blocks:
        if block.get("policy_constraint"):
            continue  # don't schedule policy/residency blocks as courses
        needs = block.get("needs_to_courses") or block.get("needed_courses") or []
        for c in needs:
            canonical = normalize_course_id(c) if c else None
            if not canonical:
                continue
            if _course_number_fewer_than_3_digits(canonical):
                continue
            short = _normalize_course_id(canonical)
            if short and short in done_set:
                continue
            if get_course_by_id(course_data, canonical) is None:
                excluded_unknown.append(canonical)
                continue
            short = _normalize_course_id(canonical)
            if short and short not in done_set:
                requirements.append(short)
    requirements = list(dict.fromkeys(requirements))
    requirements_set = set(requirements) & known_short  # only schedule catalog courses

    elective_groups = []
    for block in remaining_blocks:
        if block.get("policy_constraint"):
            continue
        for g in block.get("select_from_groups") or []:
            opts = g.get("options") or []
            opt_set = set()
            for x in opts:
                canonical = normalize_course_id(x) if x else None
                if not canonical:
                    continue
                if _course_number_fewer_than_3_digits(canonical):
                    continue
                if _normalize_course_id(canonical) in done_set:
                    continue
                if get_course_by_id(course_data, canonical) is None:
                    excluded_unknown.append(canonical)
                    continue
                short = _normalize_course_id(canonical)
                if short:
                    opt_set.add(short)
            opt_set -= done_set
            opt_set &= known_short
            if opt_set:
                elective_groups.append(opt_set)
    for g in select_from:
        opts = g.get("options") or []
        opt_set = set()
        for x in opts:
            canonical = normalize_course_id(x) if x else None
            if not canonical:
                continue
            if _course_number_fewer_than_3_digits(canonical):
                continue
            if _normalize_course_id(canonical) in done_set:
                continue
            if get_course_by_id(course_data, canonical) is None:
                excluded_unknown.append(canonical)
                continue
            short = _normalize_course_id(canonical)
            if short:
                opt_set.add(short)
        opt_set -= done_set
        opt_set &= known_short
        if opt_set:
            elective_groups.append(opt_set)

    prefs = input_obj.get("preferences") or {}
    num_semesters = int(prefs.get("numSemesters", 4))
    max_credits = min(int(prefs.get("maxCredits", 18)), MAX_CREDITS_FALL_SPRING)
    min_credits = max(MIN_CREDITS_FALL_SPRING, int(prefs.get("minCredits", MIN_CREDITS_FALL_SPRING)))
    max_summer = min(int(prefs.get("maxSummerCredits", MAX_CREDITS_SUMMER_DEFAULT)), 12)
    enable_summer = bool(prefs.get("enableSummer", False))

    # Recommended courses from same AI as /api/recommend (collaborative filtering); list order = score order (higher first)
    recommended_raw = input_obj.get("recommended_courses") or []
    preferred_set = set()
    preferred_order_list: list[str] = []
    for c in recommended_raw:
        canonical = normalize_course_id(c) if c else None
        if not canonical:
            continue
        short = _normalize_course_id(canonical)
        if short and short in known_short and short not in done_set:
            preferred_set.add(short)
            preferred_order_list.append(short)

    semester_labels = _semester_sequence(num_semesters, enable_summer)
    credits_remaining = input_obj.get("credits_remaining")
    credits_required_total = input_obj.get("credits_required_total")

    warnings = []
    missing = requirements_set - known_short
    for eg in elective_groups:
        missing |= eg - known_short
    if missing:
        warnings.append(f"Unknown courses (not in UW catalog): {sorted(missing)}. Excluded from plan.")
    excluded_unknown_set = sorted(set(excluded_unknown))
    if excluded_unknown_set:
        warnings.append(
            f"Some DARS courses were excluded (not in catalog—often not offered in Fall): {', '.join(excluded_unknown_set[:10])}{'...' if len(excluded_unknown_set) > 10 else ''}"
        )

    req_set = set(requirements_set)
    elective_sets = [set(g) for g in elective_groups]
    plan_fastest = _schedule_greedy(
        req_set,
        done_set,
        semester_labels,
        max_credits,
        min_credits,
        max_summer,
        enable_summer,
        course_data,
        "fastest",
        elective_groups=elective_sets,
        preferred_courses=preferred_set,
        preferred_order=preferred_order_list,
    )
    plan_balanced = _schedule_greedy(
        set(req_set),
        done_set,
        semester_labels,
        max_credits,
        min_credits,
        max_summer,
        enable_summer,
        course_data,
        "balanced",
        elective_groups=elective_sets,
        preferred_courses=preferred_set,
        preferred_order=preferred_order_list,
    )
    if enable_summer:
        plan_summer = _schedule_greedy(
            set(req_set),
            done_set,
            semester_labels,
            max_credits,
            min_credits,
            max_summer,
            True,
            course_data,
            "summer",
            elective_groups=elective_sets,
            preferred_courses=preferred_set,
            preferred_order=preferred_order_list,
        )
    else:
        plan_summer = copy.deepcopy(plan_balanced)

    scheduled_courses = set()
    for sem in plan_fastest:
        scheduled_courses |= set(sem.get("courses") or [])
    still_remaining = (requirements_set - done_set) - scheduled_courses
    still_elective = sum(1 for g in elective_groups if not (g & (scheduled_courses | done_set)))
    if still_remaining or still_elective > 0:
        warnings.append("Unable to schedule all requirements in the given semesters (constraints or offerings). Consider more semesters or summer.")

    stats = {
        "total_courses_to_schedule": len(requirements_set) + len(elective_groups),
        "total_semesters": len(semester_labels),
    }
    if credits_remaining is not None:
        stats["credits_remaining"] = credits_remaining
    if credits_required_total is not None:
        stats["credits_required_total"] = credits_required_total
    return [plan_fastest, plan_balanced, plan_summer], warnings, stats
