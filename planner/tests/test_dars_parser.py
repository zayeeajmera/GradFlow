"""
Unit tests: DARS parser — normalize_course_token, SELECT FROM (canonical SUBJECT NUMBER), credits, sections.
"""
import pytest
import sys
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from planner.dars_parser import (
    normalize_course,
    normalize_course_id,
    normalize_course_token,
    is_term_code_token,
    parse_course_list_with_subject_propagation,
    _parse_dars_text,
    _parse_credits_remaining_explicit,
    _parse_credits_earned,
    _parse_credits_required_total,
)


def test_normalize_course_token_accepts_canonical():
    """Accept COMP SCI 407, MATH 222, PHYSICS 103."""
    assert normalize_course_token("COMP SCI 407") == "COMP SCI 407"
    assert normalize_course_token("MATH 222") == "MATH 222"
    assert normalize_course_token("PHYSICS 103") == "PHYSICS 103"
    assert normalize_course_token("COMPSCI 300") == "COMP SCI 300"
    assert normalize_course_token("COMP SCI300") == "COMP SCI 300"


def test_normalize_course_id_cs_and_rejects():
    """normalize_course_id: CS300/CS567 -> COMP SCI 300/567; reject HUMANITIES12, term codes."""
    assert normalize_course_id("CS300") == "COMP SCI 300"
    assert normalize_course_id("CS567") == "COMP SCI 567"
    assert normalize_course_id("COMPSCI300") == "COMP SCI 300"
    assert normalize_course_id("COMP SCI 300") == "COMP SCI 300"
    assert normalize_course_id("HUMANITIES12") is None
    assert normalize_course_id("SP26") is None
    assert normalize_course_id("FA25") is None


def test_normalize_course_token_rejects_non_course():
    """Reject ONLY, MAXIMUM, EARNED, NEED, CREDITS, single digits."""
    assert normalize_course_token("ONLY") is None
    assert normalize_course_token("MAXIMUM") is None
    assert normalize_course_token("EARNED") is None
    assert normalize_course_token("NEED") is None
    assert normalize_course_token("REMAINING") is None
    assert normalize_course_token("CREDITS") is None
    assert normalize_course_token("7") is None
    assert normalize_course_token("AND") is None
    assert normalize_course_token("OR") is None


def test_select_from_returns_canonical_only():
    """SELECT FROM: COMP SCI 407, 412, 425 -> only 'COMP SCI ###' entries."""
    line = "SELECT FROM: COMP SCI 407, 412, 425"
    result = parse_course_list_with_subject_propagation(line, "COMP SCI")
    assert result == ["COMP SCI 407", "COMP SCI 412", "COMP SCI 425"]
    for r in result:
        assert r.startswith("COMP SCI ")
        assert r.split()[-1].isdigit()
        assert "AND" not in r and "OR" not in r


def test_select_from_subject_propagation():
    """Subject propagation: COMP SCI 407, 412, 425 -> all COMP SCI."""
    line = "COMP SCI 407, 412, 425"
    result = parse_course_list_with_subject_propagation(line, "COMP SCI")
    assert set(result) == {"COMP SCI 407", "COMP SCI 412", "COMP SCI 425"}
    assert len(result) == 3


def test_select_from_ignores_and_or():
    """AND/OR tokens are ignored; output is only course codes."""
    line = "SELECT FROM: COMP SCI 407 AND 412 OR 425"
    result = parse_course_list_with_subject_propagation(line, "COMP SCI")
    assert "AND" not in result and "OR" not in result
    assert "COMP SCI 407" in result and "COMP SCI 412" in result and "COMP SCI 425" in result


def test_credits_remaining_explicit_phrase():
    """Credits remaining: or Credits Needed: with number immediately after."""
    assert _parse_credits_remaining_explicit("Credits remaining: 45") == 45.0
    assert _parse_credits_remaining_explicit("Credits Needed: 30") == 30.0
    assert _parse_credits_remaining_explicit("Something Credits remaining: 12.5 other 99") == 12.5


def test_credits_earned_and_required():
    """Parse credits earned and total required."""
    assert _parse_credits_earned("Total Credits Earned: 75") == 75.0
    assert _parse_credits_required_total("Credits Required: 120") == 120.0


def test_credits_earned_from_earned_keyword():
    """credits_earned ONLY from global 'Credits earned:' label; not from EARNED: 3 COURSES inside sections."""
    assert _parse_credits_earned("Credits earned: 50") == 50.0
    assert _parse_credits_earned("Earned: 50") is None  # not the global label
    assert _parse_credits_earned("credits earned: 33.5") == 33.5
    assert _parse_credits_earned("EARNED: 100") is None  # section EARNED, not Credits earned
    text = """
Credits earned: 42
OK
FA25 COMP SCI 200 A
"""
    out = _parse_dars_text(text)
    assert out["credits_earned"] == 42.0


def test_credits_multiple_numbers_takes_after_phrase():
    """When multiple numbers exist, use the one after the phrase (regex group)."""
    line = "Credits remaining: 45 (total 120 earned 75)"
    assert _parse_credits_remaining_explicit(line) == 45.0


def test_credits_earned_from_course_rows_with_grade():
    """credits_earned = sum of credits on lines that have a grade token (T, A-D, etc.), not from global Credits earned line."""
    text = """
Credits required (total): 120
Credits earned: 999
OK
FA25 MATH 221 5.00 T
FA25 COMP SCI 240 3.00 BC
FA25 ECON 101 4.00 A
"""
    out = _parse_dars_text(text)
    # Should be 5 + 3 + 4 = 12 from course rows, not 999
    assert out["credits_earned"] == 12.0
    assert out["credits_remaining"] == 108.0


def test_credits_earned_dedupe_by_course_id():
    """Same course on multiple lines counts credits only once (no double-counting)."""
    text = """
Credits required (total): 120
OK
FA25 COMP SCI 240 3.00 BC
FA25 MATH 221 5.00 T
FA25 COMP SCI 240 3.00 BC
FA25 COMP SCI 240 3.00 A-
"""
    out = _parse_dars_text(text)
    # COMP SCI 240 counted once (3), MATH 221 once (5) -> 8 total, not 3+5+3+3=14
    assert out["credits_earned"] == 8.0


def test_credits_in_progress_from_inp_rows():
    """credits_in_progress = sum of credits on lines with INP (in-progress table)."""
    text = """
Courses currently in-progress
IP Spring 2026 (SP26)
SP26 MATH 340 3.00 INP
SP26 COMP SCI 252 3.00 INP
SP26 COMP SCI 400 4.00 INP
----------
OK
FA25 COMP SCI 200 3.00 A
"""
    out = _parse_dars_text(text)
    assert out["credits_in_progress"] == 10.0  # 3 + 3 + 4
    assert out["credits_earned"] == 3.0  # from FA25 line only


def test_parse_dars_completed_in_progress_sections():
    """Parser: in-progress from table (INP rows); completed/transfer from OK/EARNED blocks; remaining from NEEDS TO."""
    text = """
Courses currently in-progress
IP Spring 2026 (SP26)
SP26 COMP SCI 300 3.00 INP
------
OK
FA25 COMP SCI 200 A
FA25 MATH 221 B
------
Needs to
COMP SCI 400
"""
    out = _parse_dars_text(text)
    assert "COMP SCI 200" in out["completed_courses"]
    assert "MATH 221" in out["completed_courses"]
    assert "COMP SCI 300" in out["in_progress_courses"]
    blocks = out["remaining_blocks"]
    assert len(blocks) >= 1
    assert "COMP SCI 400" in (blocks[0].get("needs_to_courses") or blocks[0].get("needed_courses"))


def test_parse_dars_select_from_in_blocks():
    """Parser puts SELECT FROM in remaining_blocks[].select_from_groups with canonical options."""
    text = """
Needs to
Some requirement
SELECT FROM: COMP SCI 407, 412, 425
"""
    out = _parse_dars_text(text)
    blocks = out["remaining_blocks"]
    assert len(blocks) >= 1
    groups = blocks[0].get("select_from_groups") or []
    assert len(groups) >= 1
    opts = groups[0].get("options") or []
    assert "COMP SCI 407" in opts
    assert "COMP SCI 412" in opts
    assert "COMP SCI 425" in opts


def test_needs_to_populates_remaining_and_block_credits():
    """'NEEDS TO' lines populate remaining requirements; block_credits_needed when present in block."""
    text = """
OK
FA25 COMP SCI 200 A
NEEDS TO  Core
COMP SCI 354
3 credits needed
NEEDS TO  Electives
MATH 431
credits needed: 6
"""
    out = _parse_dars_text(text)
    blocks = out["remaining_blocks"]
    assert len(blocks) >= 2
    needs_to_courses = []
    block_credits = []
    for b in blocks:
        needs_to_courses.extend(b.get("needs_to_courses") or [])
        if b.get("block_credits_needed") is not None:
            block_credits.append(b["block_credits_needed"])
    assert "COMP SCI 354" in needs_to_courses
    assert "MATH 431" in needs_to_courses
    assert 3.0 in block_credits
    assert 6.0 in block_credits


def test_parse_dars_credits_computed_fallback():
    """credits_remaining only from explicit 'Credits remaining' line; leave null when absent."""
    text = """
Credits Required: 120
Credits earned: 75
Credits remaining: 45
OK
FA25 COMP SCI 200 A
"""
    out = _parse_dars_text(text)
    assert out["credits_earned"] == 75.0
    assert out["credits_required_total"] == 120.0
    assert out["credits_remaining"] == 45.0


# Ground-truth fixture: template format (in-progress section, OK/EARNED block, NEEDS TO / SELECT FROM).
_STUDENT_EXAMPLE_DARS = """
Courses currently in-progress
IP Spring 2025 (SP25)
SP25 THEATRE 160 3.00 INP
SP25 MATH 340 3.00 INP
SP25 COUN PSY 225 3.00 INP
SP25 COMP SCI 400 3.00 INP
SP25 COMP SCI 252 3.00 INP
----------
OK
EARNED: 12 COURSES
FA23 COMP SCI 200 3.00 T
FA23 MATH 221 5.00 T
FA23 SPANISH S03 3.00 T
FA23 PHYSICS 103 4.00 T
FA23 PHYSICS 104 4.00 T
FA24 MATH 222 5.00 A
FA24 COMP SCI 300 3.00 B+
FA24 COMP SCI 240 3.00 A-
FA24 ECON 101 3.00 B
FA24 THEATRE 130 3.00 A
FA24 THEATRE 262 3.00 A-
----------
NEEDS TO  Intermediate/Advanced
COMP SCI 354
SELECT FROM: COMP SCI 407, 412, 425
"""


def test_is_term_code_token():
    """Term codes like F A25, S P26, Spring 2026 must be recognized and excluded from course lists."""
    assert is_term_code_token("F A25") is True
    assert is_term_code_token("S P26") is True
    assert is_term_code_token("SP26") is True
    assert is_term_code_token("FA25") is True
    assert is_term_code_token("Spring 2026") is True
    assert is_term_code_token("Fall 2026") is True
    assert is_term_code_token("COMP SCI 407") is False
    assert is_term_code_token("MATH 222") is False


def test_term_tokens_not_in_any_course_list():
    """Parsing DARS that contains term codes (F A25, S P26) must NOT include them in completed/in_progress/remaining_blocks."""
    text = """
FALL 2024
COMP SCI 300  A
F A25
S P26
Spring 2026
NEEDS TO  Core
SELECT FROM: COMP SCI 407, 412, F A25, S P26, 425
"""
    out = _parse_dars_text(text)
    all_courses = (
        list(out.get("completed_courses") or [])
        + list(out.get("in_progress_courses") or [])
        + list(out.get("pre_existing_credits") or [])
    )
    for b in out.get("remaining_blocks") or []:
        all_courses.extend(b.get("needs_to_courses") or [])
        for g in b.get("select_from_groups") or []:
            all_courses.extend(g.get("options") or [])
    term_codes = ["F A25", "S P26", "SP26", "FA25", "Spring 2026", "Fall 2026"]
    for tc in term_codes:
        assert tc not in all_courses, f"Term code {tc!r} must not appear in any course list"


def test_completed_in_progress_not_empty_when_present():
    """When DARS has in-progress section and OK/EARNED block, completed and in_progress must not be empty."""
    text = """
Courses currently in-progress
IP Spring 2025 (SP25)
SP25 COMP SCI 400 3.00 INP
------
OK
FA25 MATH 222 A
FA25 COMP SCI 300 B+
------
NEEDS TO
COMP SCI 354
"""
    out = _parse_dars_text(text)
    assert len(out["completed_courses"]) >= 2, "completed_courses should contain MATH 222, COMP SCI 300"
    assert len(out["in_progress_courses"]) >= 1, "in_progress_courses should contain COMP SCI 400"


def test_credits_remaining_never_negative():
    """Credits remaining from explicit line only; when present, clamped to >= 0."""
    text = """
Credits earned: 10
Credits required (total): 1
Credits remaining: 0
OK
FA25 COMP SCI 200 A
"""
    out = _parse_dars_text(text)
    assert out["credits_earned"] == 10.0
    assert out["credits_required_total"] == 1.0
    assert out["credits_remaining"] is not None
    assert out["credits_remaining"] >= 0, "credits_remaining must not be negative"


def test_select_from_propagation_excludes_term_codes():
    """SELECT FROM line with term codes and commas yields only full COMP SCI ### items."""
    line = "SELECT FROM: COMP SCI 407, 412, F A25, S P26, 425"
    result = parse_course_list_with_subject_propagation(line, "COMP SCI")
    assert "COMP SCI 407" in result
    assert "COMP SCI 412" in result
    assert "COMP SCI 425" in result
    assert "F A25" not in result
    assert "S P26" not in result
    for r in result:
        assert r.startswith("COMP SCI ") and r.split()[-1].isdigit()


def test_grade_t_transfer_pre_existing_not_scheduled():
    """Grade 'T' courses (in OK/EARNED block) land in pre_existing_credits and are never recommended again."""
    text = """
Courses currently in-progress
IP Spring 2025
SP25 COMP SCI 300 3.00 INP
------
OK
FA25 COMP SCI 252 T
FA25 MATH 222 A
------
NEEDS TO
COMP SCI 354
COMP SCI 252
"""
    out = _parse_dars_text(text)
    pre = set(out.get("pre_existing_credits") or [])
    remaining_needs = []
    for b in out.get("remaining_blocks") or []:
        remaining_needs.extend(b.get("needs_to_courses") or [])
    assert "COMP SCI 252" in pre, "Grade T course must be in pre_existing_credits"
    assert "COMP SCI 252" in remaining_needs, "252 still appears as requirement in block"
    done_set = (
        set(out.get("completed_courses") or [])
        | set(out.get("in_progress_courses") or [])
        | pre
    )
    assert "COMP SCI 252" in done_set, "Transfer course must count as done (prereq satisfied; never schedule)"
    plans, _, _ = __import__("planner.planner_engine", fromlist=["generate_plans"]).generate_plans(out)
    scheduled = set()
    for plan in plans:
        for sem in plan:
            scheduled |= set(sem.get("courses") or [])
    assert "COMP SCI 252" not in scheduled, "Grade T (transfer) course must not be scheduled again"


def test_regression_sp26_math_340_inp_in_progress():
    """In-progress section: SP26 MATH 340 3.00 INP must add MATH 340. OK/EARNED block: FA25 COMP SCI 400 3.00 A → completed."""
    text = """
Courses currently in-progress
IP Spring 2026 (SP26)
SP26 MATH 340 3.00 INP
------
OK
FA25 COMP SCI 400 3.00 A
------
NEEDS TO
COMP SCI 354
"""
    out = _parse_dars_text(text)
    assert "MATH 340" in (out.get("in_progress_courses") or []), "SP26 MATH 340 3.00 INP must be in_progress"
    assert "COMP SCI 400" in (out.get("completed_courses") or [])
    needs = []
    for b in out.get("remaining_blocks") or []:
        needs.extend(b.get("needs_to_courses") or [])
    assert "MATH 340" not in needs, "Course-history line must not appear in remaining_blocks"
    assert "COMP SCI 354" in needs


def test_regression_remaining_blocks_exclude_course_history_lines():
    """Completed/transfer from OK/EARNED block only; in-progress from table only; remaining_blocks from NEEDS/SELECT FROM."""
    text = """
Courses currently in-progress
IP Spring 2025
SPRING 2025
SP26 COMP SCI 400 3.00 INP
------
OK
FALL 2024
FA25 MATH 222 A
FA25 COMP SCI 300 B+
------
--> NEEDS: 6.00 CREDITS
COMP SCI 354
COMP SCI 367
"""
    out = _parse_dars_text(text)
    completed = set(out.get("completed_courses") or [])
    in_progress = set(out.get("in_progress_courses") or [])
    assert "MATH 222" in completed
    assert "COMP SCI 300" in completed
    assert "COMP SCI 400" in in_progress
    for b in out.get("remaining_blocks") or []:
        needs = set(b.get("needs_to_courses") or [])
        assert "MATH 222" not in needs and "COMP SCI 300" not in needs and "COMP SCI 400" not in needs, (
            "remaining_blocks must not include courses from course-history lines"
        )
        assert "COMP SCI 354" in needs or "COMP SCI 367" in needs


# Fixture matching DARS template: in-progress section, OK/EARNED block, NEEDS: CREDITS + SELECT FROM
_DARS_TEMPLATE_FIXTURE = """
Something above
Courses currently in-progress
IP Spring 2026 (SP26)
SP26 COMP SCI252 3.00 INP
SP26 COMP SCI400 3.00 INP
SP26 COUN PSY225 3.00 INP
SP26 MATH 340 3.00 INP
SP26 THEATRE 160 3.00 INP
----------
OK
EARNED: 3 COURSES
FA25 MATH 221 5.00 T
FA25 COMP SCI240 3.00 BC
FA25 COMP SCI300 3.00 B
----------
--> NEEDS: 12.00 CREDITS
SELECT FROM: COMP SCI 407, 412, 425
"""


def test_regression_ip_spring_2026_not_a_course():
    """IP Spring 2026 (SP26) header must NOT be treated as a course."""
    out = _parse_dars_text(_DARS_TEMPLATE_FIXTURE)
    all_courses = (
        list(out.get("completed_courses") or [])
        + list(out.get("in_progress_courses") or [])
        + list(out.get("pre_existing_credits") or [])
    )
    for b in out.get("remaining_blocks") or []:
        all_courses.extend(b.get("needs_to_courses") or [])
        for g in b.get("select_from_groups") or []:
            all_courses.extend(g.get("options") or [])
    assert "IP Spring 2026" not in all_courses
    assert "SP26" not in all_courses


def test_regression_in_progress_from_table_only():
    """in_progress_courses must be exactly from in-progress table rows with INP."""
    out = _parse_dars_text(_DARS_TEMPLATE_FIXTURE)
    ip = set(out.get("in_progress_courses") or [])
    expected = {"COMP SCI 252", "COMP SCI 400", "COUN PSY 225", "MATH 340", "THEATRE 160"}
    assert ip == expected, f"in_progress_courses: got {ip}"


def test_regression_transfer_includes_math_221_T():
    """MATH 221 with grade T must be in pre_existing_credits (transfer)."""
    out = _parse_dars_text(_DARS_TEMPLATE_FIXTURE)
    pre = set(out.get("pre_existing_credits") or [])
    assert "MATH 221" in pre


def test_regression_completed_from_fa25_lines():
    """Completed must include COMP SCI 240 and COMP SCI 300 from FA25 lines (BC, B)."""
    out = _parse_dars_text(_DARS_TEMPLATE_FIXTURE)
    completed = set(out.get("completed_courses") or [])
    assert "COMP SCI 240" in completed
    assert "COMP SCI 300" in completed


def test_regression_econ_101_not_in_progress_unless_inp_row():
    """ECON 101 must NOT be in in_progress unless it appears as an INP row in the in-progress section."""
    out = _parse_dars_text(_DARS_TEMPLATE_FIXTURE)
    ip = set(out.get("in_progress_courses") or [])
    assert "ECON 101" not in ip


def test_regression_needs_credits_and_select_from():
    """Requirement block must parse NEEDS: 12.00 CREDITS and create a select_from group."""
    out = _parse_dars_text(_DARS_TEMPLATE_FIXTURE)
    blocks = out.get("remaining_blocks") or []
    assert len(blocks) >= 1
    block = blocks[0]
    assert block.get("block_credits_needed") == 12.0
    groups = block.get("select_from_groups") or []
    assert len(groups) >= 1
    opts = groups[0].get("options") or []
    assert "COMP SCI 407" in opts
    assert "COMP SCI 412" in opts
    assert "COMP SCI 425" in opts


def test_courses_needed_parsed_and_in_summary():
    """Lines with 'X courses needed' or 'NEEDS: X COURSES' should set courses_needed in block summary."""
    from planner.dars_parser import _parse_dars_text
    text = """
OK
FA25 MATH 221 5.00 A
Intermediate/Advanced
NEEDS: 12 CREDITS
2 courses needed
SELECT FROM: COMP SCI 407, 412, 425
"""
    out = _parse_dars_text(text)
    summary = out.get("remaining_blocks_summary") or []
    assert len(summary) >= 1
    b = summary[0]
    assert b.get("credits_needed") == 12.0
    assert b.get("courses_needed") == 2, "courses_needed should be parsed from '2 courses needed'"


def test_needs_courses_only_creates_block_with_courses_needed():
    """NEEDS: 2 COURSES or NEEDS: 1 COURSE (no CREDITS) should create block with block_courses_needed and name from previous line."""
    from planner.dars_parser import _parse_dars_text
    text = """
Software & Hardware
NEEDS: 2 COURSES
SELECT FROM: COMP SCI 407, 506, 536
Applications
NEEDS: 1 COURSE
SELECT FROM: COMP SCI 412, 425, 513
"""
    out = _parse_dars_text(text)
    summary = out.get("remaining_blocks_summary") or []
    assert len(summary) >= 2
    software = next((b for b in summary if "software" in (b.get("block_name") or "").lower() and "hardware" in (b.get("block_name") or "").lower()), None)
    apps = next((b for b in summary if "application" in (b.get("block_name") or "").lower()), None)
    assert software is not None and software.get("courses_needed") == 2
    assert apps is not None and apps.get("courses_needed") == 1


def test_ground_truth_student_example():
    """Parser returns EXACTLY the expected completed, pre_existing, in_progress (order-insensitive)."""
    out = _parse_dars_text(_STUDENT_EXAMPLE_DARS)
    completed = set(out.get("completed_courses") or [])
    pre_existing = set(out.get("pre_existing_credits") or [])
    in_progress = set(out.get("in_progress_courses") or [])

    expected_completed = {
        "MATH 222", "COMP SCI 300", "COMP SCI 240", "ECON 101", "THEATRE 130", "THEATRE 262",
    }
    expected_pre_existing = {
        "COMP SCI 200", "MATH 221", "SPANISH S03", "PHYSICS 103", "PHYSICS 104",
    }
    expected_in_progress = {
        "THEATRE 160", "MATH 340", "COUN PSY 225", "COMP SCI 400", "COMP SCI 252",
    }

    assert completed == expected_completed, f"completed_courses: got {completed}"
    assert pre_existing == expected_pre_existing, f"pre_existing_credits: got {pre_existing}"
    assert in_progress == expected_in_progress, f"in_progress_courses: got {in_progress}"


# --- Regression tests for current failing behavior (G) ---


def test_regression_completed_not_empty_when_fa25_rows_exist():
    """completed_courses must NOT be empty when DARS has FA25 course rows in OK/EARNED block."""
    text = """
Courses currently in-progress
IP Spring 2026 (SP26)
------
OK
EARNED: 3 COURSES
FA25 MATH 221 5.00 T
FA25 COMP SCI 240 3.00 BC
FA25 COMP SCI 300 3.00 B
------
--> NEEDS: 12.00 CREDITS
"""
    out = _parse_dars_text(text)
    completed = out.get("completed_courses") or []
    assert len(completed) >= 2, "completed_courses should include COMP SCI 240 and COMP SCI 300 from FA25 rows"
    assert "COMP SCI 240" in completed
    assert "COMP SCI 300" in completed


def test_regression_grade_t_goes_to_pre_existing():
    """Grade T must classify as pre_existing_credits (transfer), not completed."""
    text = """
OK
FA25 MATH 221 5.00 T
FA25 COMP SCI 240 3.00 B
------
"""
    out = _parse_dars_text(text)
    pre = set(out.get("pre_existing_credits") or [])
    completed = set(out.get("completed_courses") or [])
    assert "MATH 221" in pre
    assert "MATH 221" not in completed


def test_regression_ip_spring_2026_never_a_course():
    """'IP Spring 2026 (SP26)' header must never appear in any course list."""
    text = """
Courses currently in-progress
IP Spring 2026 (SP26)
SP26 MATH 340 3.00 INP
------
"""
    out = _parse_dars_text(text)
    all_courses = (
        list(out.get("completed_courses") or [])
        + list(out.get("in_progress_courses") or [])
        + list(out.get("pre_existing_credits") or [])
    )
    for b in out.get("remaining_blocks") or []:
        all_courses.extend(b.get("needs_to_courses") or [])
    bad = [c for c in all_courses if "IP Spring" in c or c == "SP26" or "2026" in c]
    assert not bad, f"IP Spring 2026 / SP26 must not be a course: {bad}"


def test_regression_normalization_dedup_no_duplicates():
    """Variants COMP SCI300, COMP SCI 300, SCI 300 must normalize to COMP SCI 300 and dedupe to one."""
    assert normalize_course("COMP SCI300") == "COMP SCI 300"
    assert normalize_course("COMP SCI 300") == "COMP SCI 300"
    assert normalize_course("SCI 300") is None  # never collapse to SCI
    text = """
Courses currently in-progress
IP Spring 2026 (SP26)
SP26 COMP SCI300 3.00 INP
SP26 COMP SCI 300 3.00 INP
------
"""
    out = _parse_dars_text(text)
    ip = out.get("in_progress_courses") or []
    comp_sci_300_count = sum(1 for c in ip if c == "COMP SCI 300")
    assert comp_sci_300_count == 1, f"in_progress should have COMP SCI 300 once, got {ip}"


def test_regression_remaining_blocks_summary_only():
    """remaining_blocks_summary must contain only block_name and credits_needed (no huge course lists)."""
    out = _parse_dars_text(_DARS_TEMPLATE_FIXTURE)
    summary = out.get("remaining_blocks_summary") or []
    assert len(summary) >= 1
    for b in summary:
        assert "block_name" in b
        assert "credits_needed" in b
        # Summary must not contain needs_to_courses or select_from_groups
        assert "needs_to_courses" not in b
        assert "select_from_groups" not in b
    # Full remaining_blocks still has full data for planner
    full = out.get("remaining_blocks") or []
    assert len(full) >= 1
    assert any((b.get("needs_to_courses") or b.get("select_from_groups")) for b in full)


def test_regression_completed_contains_known_six_when_present():
    """When fixture has the 6 completed courses, completed_courses must contain them (order-insensitive)."""
    out = _parse_dars_text(_STUDENT_EXAMPLE_DARS)
    completed = set(out.get("completed_courses") or [])
    expected = {"COMP SCI 300", "COMP SCI 240", "MATH 222", "ECON 101", "THEATRE 130", "THEATRE 262"}
    for e in expected:
        assert e in completed, f"completed_courses should contain {e}, got {completed}"


def test_regression_pre_existing_contains_math_221_and_others_when_present():
    """Pre-existing must contain MATH 221 (grade T) and the other listed transfer credits when present."""
    out = _parse_dars_text(_STUDENT_EXAMPLE_DARS)
    pre = set(out.get("pre_existing_credits") or [])
    assert "MATH 221" in pre
    assert "COMP SCI 200" in pre
    assert "PHYSICS 103" in pre
    assert "PHYSICS 104" in pre


def test_regression_in_progress_five_no_duplicates():
    """In-progress must equal the 5 known courses with no duplicates."""
    out = _parse_dars_text(_DARS_TEMPLATE_FIXTURE)
    ip = out.get("in_progress_courses") or []
    ip_set = set(ip)
    assert len(ip_set) == len(ip), "in_progress_courses must have no duplicates"
    expected = {"COMP SCI 252", "COMP SCI 400", "COUN PSY 225", "MATH 340", "THEATRE 160"}
    assert ip_set == expected, f"in_progress_courses: got {ip_set}"


def test_regression_no_term_or_inprogress_credits_in_any_list():
    """No output list may contain term tokens (SP26/FA25) or headings like IN-PROGRESS 6.00 CREDITS."""
    text = """
Courses currently in-progress
IP Spring 2026 (SP26)
SP26 MATH 340 3.00 INP
IN-PROGRESS 6.00 CREDITS
------
OK
FA25 MATH 221 5.00 T
------
--> NEEDS: 12.00 CREDITS
"""
    out = _parse_dars_text(text)
    for name, lst in [
        ("completed_courses", out.get("completed_courses") or []),
        ("in_progress_courses", out.get("in_progress_courses") or []),
        ("pre_existing_credits", out.get("pre_existing_credits") or []),
    ]:
        for c in lst:
            assert "SP26" not in c and "FA25" not in c, f"{name} must not contain term token: {c}"
            assert "IN-PROGRESS" not in c, f"{name} must not contain IN-PROGRESS heading: {c}"
    for b in out.get("remaining_blocks_summary") or []:
        bn = (b.get("block_name") or "").upper()
        assert "IN-PROGRESS" not in bn or "CREDITS" not in bn, f"block_name must not be IN-PROGRESS X CREDITS: {bn}"


def test_regression_planner_never_schedules_done_or_unknown():
    """Planner must not recommend any course from completed, in_progress, or pre_existing; and not unknown courses."""
    out = _parse_dars_text(_DARS_TEMPLATE_FIXTURE)
    done_set = (
        set(out.get("completed_courses") or [])
        | set(out.get("in_progress_courses") or [])
        | set(out.get("pre_existing_credits") or [])
    )
    plans, warnings, _ = __import__("planner.planner_engine", fromlist=["generate_plans"]).generate_plans(out)
    scheduled = set()
    for plan in plans:
        for sem in plan:
            scheduled |= set(sem.get("courses") or [])
    # Scheduled courses are short ids (CS300); done_set is canonical. So we need to compare via a normalizer.
    from planner.data_loader import _normalize_course_id
    done_short = {_normalize_course_id(c) for c in done_set}
    overlap = scheduled & done_short
    assert not overlap, f"Planner must not schedule completed/in-progress/pre-existing: {overlap}"
