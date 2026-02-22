"""
Parse UW-Madison DARS PDF or pasted text into structured JSON.
Template-specific: section anchors for Completed, In-progress, NEEDS TO, SELECT FROM.
Canonical course format: "SUBJECT NUMBER" (e.g. "COMP SCI 407", "MATH 222").
"""
import json
import os
import re
from typing import Any, Optional

# Reject these tokens — never treat as course codes (template-specific: IP SPRING 2026, GPA ON 15, etc.)
_REJECT_TOKENS = frozenset({
    "ONLY", "MAXIMUM", "MAY", "COUNT", "TOWARD", "EARNED", "NEED", "NEEDS",
    "REMAINING", "REMAIN", "IN", "PROGRESS", "COMPLETED", "CREDITS", "CREDIT",
    "HOURS", "AND", "OR", "FROM", "TO", "THE", "A", "AN", "SELECT", "SATISFIED",
    "DONE", "REQUIRED", "TOTAL", "DEGREE", "COURSE", "COURSES", "IP", "HR",
    "GPA", "ON", "SENIOR", "RESIDENCE", "AFTER", "COURSES",
})
# Phrases that must never be treated as a course (substring match)
_REJECT_PHRASES = (
    "IP SPRING", "IP FALL", "SPRING 2026", "FALL 2025",
    "GPA ON", "SENIOR 30", "RESIDENCE AFTER", "HUMANITIES12", "HUMANITIES 12",
    "IN-PROGRESS ", "EARNED: ", "RESIDENCE AFTER 86", "GPA ON 15",
)
# Subject: letters, spaces, &, / (e.g. COMP SCI, L I S, MATH, PHYSICS)
_SUBJECT_PATTERN = re.compile(r"^[A-Z][A-Z\s&/]{0,14}$", re.I)

# Term codes that must NEVER appear in any course list (F A25, S P26, Spring 2026, etc.)
_TERM_CODE_PATTERN = re.compile(
    r"^(?:F\s*A?\d{2,4}|S\s*P?\d{2,4}|FA\d{2,4}|SP\d{2,4}|SU\d{2,4}|"
    r"FALL\s*20\d{2}|SPRING\s*20\d{2}|SUMMER\s*20\d{2}|"
    r"(?:FALL|SPRING|SUMMER)\s*\d{2,4})$",
    re.I
)


def is_term_code_token(raw: str) -> bool:
    """True for F A25, S P26, SP26, FA25, P26, A25, Spring 2026, Fall 2026, etc. Exclude from all course lists."""
    if not raw or not isinstance(raw, str):
        return False
    s = raw.strip().upper()
    if not s:
        return False
    if _TERM_CODE_PATTERN.match(s):
        return True
    if re.match(r"^[FS]\s*[AP]?\s*\d{2,4}$", s):
        return True
    if re.match(r"^[AP]\d{2}$", s):  # A25, P26 (year abbrev)
        return True
    if re.match(r"^(?:FALL|SPRING|SUMMER)\s+20\d{2}$", s, re.I):
        return True
    return False


def _reject_phrase(raw: str) -> bool:
    """True if raw contains a rejected phrase (IP SPRING 2026, GPA ON 15, etc.)."""
    if not raw:
        return True
    u = (raw or "").strip().upper()
    for phrase in _REJECT_PHRASES:
        if phrase in u:
            return True
    return False


def normalize_course(raw: str) -> Optional[str]:
    """Canonical 'SUBJECT NUMBER'. COMP SCI252/COMPSCI 240 → COMP SCI 252/240. Reject term codes and invalid."""
    if not raw or is_term_code_token(raw) or _reject_phrase(raw):
        return None
    s = (raw or "").strip()
    # Normalize COMP SCI / COUN PSY spacing: merge subject+number then re-split
    s = re.sub(r"\s+", " ", s)
    u = s.upper()
    # COMPSCI240 / COMP SCI252 / COMP SCI 240 / "COMP SCI252" (two tokens joined) → COMP SCI 240
    m = re.match(r"^(COMP\s*SCI|COMPSCI)\s*(\d{2,4})$", u, re.I)
    if m:
        return f"COMP SCI {m.group(2)}"
    m = re.match(r"^COMP\s+SCI(\d{2,4})$", u, re.I)
    if m:
        return f"COMP SCI {m.group(1)}"
    m = re.match(r"^(COUN\s*PSY|COUNPSY)\s*(\d{2,4})$", u, re.I)
    if m:
        return f"COUN PSY {m.group(2)}"
    m = re.match(r"^COUN\s+PSY(\d{2,4})$", u, re.I)
    if m:
        return f"COUN PSY {m.group(1)}"
    # Already "COMP SCI 240" or "MATH 221"
    m = re.match(r"^(COMP\s+SCI)\s+(\d{2,4})$", u, re.I)
    if m:
        return f"COMP SCI {m.group(2)}"
    m = re.match(r"^(COUN\s+PSY)\s+(\d{2,4})$", u, re.I)
    if m:
        return f"COUN PSY {m.group(2)}"
    # NEVER collapse COMP SCI to SCI: reject "SCI 300" / "SCI300" as invalid
    if re.match(r"^SCI\s*\d{2,4}$", u, re.I):
        return None
    return normalize_course_token(raw)


def normalize_course_id(raw: str) -> Optional[str]:
    """
    Single canonical entry point: "SUBJECT NUMBER" (e.g. COMP SCI 300, MATH 222).
    Apply before adding to completed, in_progress, pre_existing, requirements.
    CS300/CS567/COMPSCI300/COMP SCI 300 -> COMP SCI 300. Reject non-courses (HUMANITIES12, term codes, etc.).
    """
    if not raw or not isinstance(raw, str):
        return None
    s = (raw or "").strip()
    if not s:
        return None
    u = s.upper()
    if is_term_code_token(s) or _reject_phrase(s):
        return None
    # CS15, CS300, CS567 -> COMP SCI 15, COMP SCI 300, COMP SCI 567
    m = re.match(r"^CS\s*(\d{2,4})$", u, re.I)
    if m:
        return f"COMP SCI {m.group(1)}"
    return normalize_course(s)


def normalize_course_token(raw: str) -> Optional[str]:
    """
    Convert a single token to canonical "SUBJECT NUMBER" or None.
    Accepts: COMP SCI 407, MATH 222, PHYSICS 103, COMPSCI 300, COMP SCI300.
    Rejects: non-course tokens (ONLY, MAXIMUM, EARNED, ...), single digits, punctuation.
    """
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None
    u = s.upper()
    # Reject known non-course tokens
    if u in _REJECT_TOKENS:
        return None
    # Reject punctuation-only
    if re.match(r"^[.,;:\-\s]+$", s):
        return None
    # Reject bare single digit (2+ digits need subject)
    if u.isdigit() and len(u) < 2:
        return None
    # Subject + number: try digits-only first (COMP SCI 300), then placement (SPANISH S03)
    m = re.match(r"^(?:([A-Z][A-Z\s&/]*?)\s*)?(\d{2,4})$", u, re.I)
    if not m:
        m = re.match(r"^(?:([A-Z][A-Z\s&/]*?)\s*)?([A-Z]\d{2,4})$", u, re.I)
    if m:
        subj, num = m.group(1), m.group(2)
        if not subj:
            return None
        subj = subj.strip()
        if subj in _REJECT_TOKENS or not _SUBJECT_PATTERN.match(subj):
            return None
        # Placement/test: "SPANISH S" + "03" -> SPANISH S03 (no space before number)
        if num.isdigit() and len(num) <= 2 and subj.rstrip().upper().endswith("S"):
            return f"{subj.rstrip()}{num}"
        # NEVER output "SCI 300"; subject must be full (COMP SCI, not SCI)
        if subj.upper() == "SCI":
            return None
        if "COMP" in subj.upper() and "SCI" in subj.upper():
            subj = "COMP SCI"
        elif re.match(r"COMP\s*SC\s*I", subj, re.I):
            subj = "COMP SCI"
        elif "L" in subj and "I" in subj and "S" in subj and len(subj) <= 6:
            subj = "L I S"
        elif "COUN" in subj.upper() and "PSY" in subj.upper():
            subj = "COUN PSY"
        elif re.match(r"COUN\s*PS\s*Y", subj, re.I):
            subj = "COUN PSY"
        return f"{subj} {num}"
    # Two-part: "COMP" "SCI" "407" handled in list parser
    if _SUBJECT_PATTERN.match(u) and not u.isdigit():
        if u in _REJECT_TOKENS:
            return None
        return None  # standalone subject token, no number — not a full course
    return None


def _canonical_to_catalog_id(canonical: str) -> str:
    """Convert canonical 'COMP SCI 407' to catalog lookup id (e.g. CS407, MATH222)."""
    from .data_loader import _normalize_course_id
    return _normalize_course_id(canonical or "")


def parse_course_list_with_subject_propagation(
    line: str,
    default_subject: Optional[str] = None,
) -> list[str]:
    """
    Parse a line like "SELECT FROM: COMP SCI 407, 412, 425" or "407, 412, 425".
    Returns list of canonical "SUBJECT NUMBER" strings only. Ignores AND/OR.
    """
    line = (line or "").strip()
    if not line:
        return []
    # Strip SELECT FROM prefix
    if re.match(r"^\s*SELECT\s+FROM\s*:\s*", line, re.I):
        line = re.sub(r"^\s*SELECT\s+FROM\s*:\s*", "", line, flags=re.I).strip()
    parts = re.split(r"[\s,;]+", line)
    parts = [p.strip() for p in parts if p.strip()]
    current_subject = default_subject
    result: list[str] = []
    seen: set[str] = set()

    i = 0
    while i < len(parts):
        tok = parts[i]
        if is_term_code_token(tok) or tok.upper() in _REJECT_TOKENS or re.match(r"^[.,;:]+$", tok):
            i += 1
            continue
        # Two-token term codes: "F" + "A25", "S" + "P26"
        if tok.upper() in ("F", "S") and i + 1 < len(parts):
            combined = (tok + " " + parts[i + 1]).strip().upper()
            if is_term_code_token(combined):
                i += 2
                continue
        if tok.isdigit():
            if len(tok) < 2:
                i += 1
                continue
            if current_subject:
                canonical = normalize_course(f"{current_subject} {tok}")
                if canonical and canonical not in seen:
                    seen.add(canonical)
                    result.append(canonical)
            i += 1
            continue
        # Token might be "COMPSCI407" or "COMP" "SCI" "407"
        normalized = normalize_course(tok)
        if normalized:
            if "COMP" in normalized and "SCI" in normalized:
                current_subject = "COMP SCI"
            else:
                # Extract subject part for propagation
                m = re.match(r"^(.+?)\s+(\d{2,4}|[A-Z]\d{2,4})$", normalized, re.I)
                if m:
                    current_subject = m.group(1).strip()
            if normalized not in seen:
                seen.add(normalized)
                result.append(normalized)
            i += 1
            continue
        # Multi-token subject: COMP, SCI then 407, 412
        if re.match(r"^[A-Z&/]+$", tok, re.I) and not tok.isdigit():
            build = [tok]
            j = i + 1
            while j < len(parts):
                nxt = parts[j]
                if is_term_code_token(nxt) or nxt.upper() in _REJECT_TOKENS:
                    break
                if nxt.isdigit() and len(nxt) >= 2:
                    break
                if re.match(r"^[A-Z&/]+$", nxt, re.I):
                    build.append(nxt)
                    j += 1
                else:
                    break
            combined = " ".join(build).upper()
            if "COMP" in combined and "SCI" in combined:
                current_subject = "COMP SCI"
            else:
                current_subject = " ".join(build).strip()
            i = j
            continue
        i += 1
    return result


# --- Anchors (template-specific)
_ANCHOR_IN_PROGRESS = re.compile(r"Courses\s+currently\s+in[- ]progress", re.I)
_ANCHOR_DASHED_SEP = re.compile(r"^[-]{2,}\s*$")  # line of dashes
# Start of block: OK, or EARNED:, or a line that is just "Earned" (Earned category in DARS)
_ANCHOR_OK_OR_EARNED = re.compile(r"\bOK\b|EARNED\s*:|^\s*EARNED\s*:?\s*$", re.I)
_ANCHOR_NEEDS_CREDITS = re.compile(r"-->\s*NEEDS\s*:\s*(\d+(?:\.\d+)?)\s*CREDITS|NEEDS\s*:\s*(\d+(?:\.\d+)?)\s*CREDITS", re.I)
# NEEDS: X COURSES (no CREDITS) e.g. "NEEDS: 2 COURSES" or "NEEDS: 1 COURSE"
_ANCHOR_NEEDS_COURSES = re.compile(r"NEEDS\s*:\s*(\d+)\s*COURSES?", re.I)
_ANCHOR_NEEDS_TO = re.compile(r"\bNEEDS?\s+TO\b", re.I)  # "Needs to" / "Need to" for backward compat
_ANCHOR_SELECT_FROM = re.compile(r"SELECT\s+FROM\s*:", re.I)
# Status label only — do not create a requirement block from this
_IN_PROGRESS_CREDITS_LABEL = re.compile(r"IN[- ]?PROGRESS\s+\d+(?:\.\d+)?\s*CREDITS", re.I)

# --- Credits: global summary only; do NOT use EARNED: 3 COURSES inside blocks
_CREDITS_REMAINING_RE = re.compile(
    r"Credits\s+(?:remaining|needed)(?:\s+to\s+graduate)?\s*:\s*(\d+(?:\.\d+)?)",
    re.I
)
_CREDITS_EARNED_GLOBAL_ONLY = re.compile(
    r"^Credits\s+earned\s*:\s*(\d+(?:\.\d+)?)\s*$",
    re.I
)
_CREDITS_EARNED_RE = re.compile(
    r"Credits\s+earned\s*:\s*(\d+(?:\.\d+)?)",
    re.I
)
_CREDITS_REQUIRED_RE = re.compile(
    r"Credits\s+required\s*(?:\(total\))?\s*:\s*(\d+(?:\.\d+)?)",
    re.I
)
_CREDITS_REQUIRED_FALLBACK = re.compile(r"(?:Credits\s+)?(?:Total\s+)?Required\s*:\s*(\d+(?:\.\d+)?)", re.I)
# Current credits: sum of all numbers that follow "GPA CRED. EARNED" (or "GPA CRED EARNED") anywhere in the report
_GPA_CRED_EARNED_RE = re.compile(r"GPA\s+CRED\.?\s*EARNED\s*(\d+(?:\.\d+)?)", re.I)


def _parse_credits_earned(line: str) -> Optional[float]:
    """ONLY from global line matching 'Credits earned: X'. Never use EARNED: 3 COURSES or EARNED: 15.00 CREDITS."""
    m = _CREDITS_EARNED_GLOBAL_ONLY.match(line.strip())
    if m:
        return float(m.group(1))
    m = _CREDITS_EARNED_RE.search(line)
    if m and "EARNED:" not in line.upper().replace("CREDITS EARNED", ""):
        return float(m.group(1))
    return None


def _parse_credits_required_total(line: str) -> Optional[float]:
    """Extract total credits required from 'Credits required (total):' or 'Total Required:' / 'Required:'."""
    m = _CREDITS_REQUIRED_RE.search(line)
    if m:
        return float(m.group(1))
    m = _CREDITS_REQUIRED_FALLBACK.search(line)
    if m:
        return float(m.group(1))
    return None


def _parse_credits_remaining_explicit(line: str) -> Optional[float]:
    """Extract credits remaining/needed from line. Prefer number immediately after 'Credits remaining/needed (to graduate):'."""
    m = _CREDITS_REMAINING_RE.search(line)
    if m:
        return float(m.group(1))
    return None


def _parse_current_credits_from_gpa_cred_earned(line: str) -> list[float]:
    """Extract all numbers following 'GPA CRED. EARNED' (or 'GPA CRED EARNED') on this line. Return list to sum elsewhere."""
    return [float(m.group(1)) for m in _GPA_CRED_EARNED_RE.finditer(line)]


def _extract_title_and_credits_from_needs_line(line: str) -> Optional[tuple[str, float]]:
    """Extract (title, credits) from a line containing NEEDS: X CREDITS. Title = text before NEEDS (or before '-->')."""
    m = re.search(r"^\s*(.+?)\s*-->\s*NEEDS\s*:\s*(\d+(?:\.\d+)?)\s*CREDITS", line, re.I)
    if m:
        title = m.group(1).strip().rstrip("-").strip()
        if title and len(title) <= 120:
            return (title, float(m.group(2)))
    m = re.search(r"^\s*(.+?)\s+NEEDS\s*:\s*(\d+(?:\.\d+)?)\s*CREDITS", line, re.I)
    if m:
        title = m.group(1).strip().rstrip("-").strip()
        if title and len(title) <= 120:
            return (title, float(m.group(2)))
    return None


def _parse_block_credits_needed(line: str) -> Optional[float]:
    """Extract credits needed mentioned in a requirement block (e.g. '3 credits needed', 'credits needed: 3')."""
    m = re.search(r"(?:credits?|hours?)\s+(?:needed|required)\s*:\s*(\d+(?:\.\d+)?)", line, re.I)
    if m:
        return float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:credit|hr)s?\s+(?:needed|required)", line, re.I)
    if m:
        return float(m.group(1))
    return None


def _parse_block_courses_needed(line: str) -> Optional[int]:
    """Extract courses needed from a line (e.g. '3 courses needed', 'NEEDS: 2 COURSES', '6 CREDITS 2 COURSES')."""
    if not line:
        return None
    u = line.upper()
    # NEEDS: X COURSES (explicit phrase)
    m = re.search(r"NEEDS\s*:\s*(\d+)\s*COURSES?", line, re.I)
    if m:
        return int(m.group(1))
    # Number immediately before word COURSES (e.g. "6 CREDITS 2 COURSES" or "--> 2 COURSES")
    m = re.search(r"(\d+)\s*COURSES?\s*(?:needed|required|$)", line, re.I)
    if m:
        return int(m.group(1))
    # "X courses needed" or "X course needed"
    m = re.search(r"(\d+)\s*courses?\s+(?:needed|required|remaining)", line, re.I)
    if m:
        return int(m.group(1))
    # "courses needed: X" or "courses required: X"
    m = re.search(r"courses?\s+(?:needed|required)\s*:\s*(\d+)", line, re.I)
    if m:
        return int(m.group(1))
    # "need X courses" or "needs X courses"
    m = re.search(r"needs?\s+(\d+)\s*courses?", line, re.I)
    if m:
        return int(m.group(1))
    # Any "X courses" on a line that mentions NEED/COURSES (fallback)
    if "NEED" in u and "COURSE" in u:
        m = re.search(r"(\d+)\s*COURSES?", line, re.I)
        if m:
            return int(m.group(1))
    return None


def _extract_cs_major_subcategories(lines: list[str]) -> list[dict[str, Any]]:
    """
    Find the line containing 'Computer Science(s) major' (or 'NO Computer Sciences major') and collect
    bullet/list subcategory lines below it. Return list of { block_name, credits_needed }.
    """
    cs_major_start = -1
    for i, line in enumerate(lines):
        u = (line or "").upper()
        if "COMPUTER" in u and "SCIENCE" in u and "MAJOR" in u:
            cs_major_start = i + 1
            break
    if cs_major_start < 0:
        return []
    # Bullet patterns: --> , - , • , 1) 2) , or line containing "credits needed" / "NEEDS: X CREDITS"
    bullet_start_re = re.compile(
        r"^\s*(?:-->\s*|-|\•|\d+\))\s*",
        re.I,
    )
    stop_section_re = re.compile(
        r"^\s*(?:SENIOR\s+RESIDENCE|be\s+final|degree\s+can\s+be\s+awarded)",
        re.I,
    )
    out: list[dict[str, Any]] = []
    for i in range(cs_major_start, len(lines)):
        line = lines[i]
        if not line or len(line) > 200:
            continue
        u = line.upper()
        if stop_section_re.search(line):
            break
        # Treat as subcategory if: starts with bullet, or contains "credits needed" / "NEEDS: X CREDITS"
        is_bullet = bullet_start_re.match(line) is not None
        has_credits = "CREDITS NEEDED" in u or "NEEDS" in u and "CREDITS" in u
        if not is_bullet and not has_credits:
            continue
        cred = _parse_block_credits_needed(line)
        courses_needed = _parse_block_courses_needed(line)
        # Title: strip leading bullet and trailing " — X credits needed" / " NEEDS: X CREDITS"
        name = line.strip()
        name = bullet_start_re.sub("", name).strip()
        for pat in [
            r"\s*[—\-]\s*\d+(?:\.\d+)?\s*credits?\s+needed\s*$",
            r"\s*-->\s*[—\-]?\s*\d+(?:\.\d+)?\s*credits?\s+needed\s*$",
            r"\s+NEEDS\s*:\s*\d+(?:\.\d+)?\s*CREDITS\s*$",
        ]:
            name = re.sub(pat, "", name, flags=re.I).strip()
        if not name:
            name = line.strip()[:80]
        out.append({"block_name": name or "Requirement", "credits_needed": cred, "courses_needed": courses_needed})
    return out


def _extract_courses_from_line(line: str, context_subject: Optional[str] = None) -> list[str]:
    """Extract only valid course tokens (canonical SUBJECT NUMBER). Excludes term codes (F A25, Spring 2026, etc.)."""
    out = []
    propagated = parse_course_list_with_subject_propagation(line, context_subject)
    for c in propagated:
        if c and not is_term_code_token(c) and c not in out:
            out.append(c)
    # COMP SCI300 / COMPSCI 300 (no space before number)
    for m in re.finditer(r"\b(COMP\s*SCI)(\d{2,4})\b", line, re.I):
        canonical = normalize_course(f"{m.group(1)} {m.group(2)}")
        if canonical and canonical not in out:
            out.append(canonical)
    for m in re.finditer(r"\b(COUN\s*PSY)(\d{2,4})\b", line, re.I):
        canonical = normalize_course(f"{m.group(1)} {m.group(2)}")
        if canonical and canonical not in out:
            out.append(canonical)
    for m in re.finditer(r"\b([A-Z][A-Z\s&/]{0,14})\s*(\d{2,4})\b", line, re.I):
        subj, num = m.group(1).strip(), m.group(2)
        canonical = normalize_course(f"{subj} {num}")
        if canonical and not is_term_code_token(canonical) and canonical not in out:
            out.append(canonical)
    for m in re.finditer(r"\b([A-Z][A-Z\s&/]{0,14})\s*([A-Z]\d{2,4})\b", line, re.I):
        subj, num = m.group(1).strip(), m.group(2)
        canonical = normalize_course(f"{subj} {num}")
        if canonical and not is_term_code_token(canonical) and canonical not in out:
            out.append(canonical)
    return list(dict.fromkeys(out))


def _parse_course_row_permissive(line: str) -> list[tuple[str, str]]:
    """
    Parse a line that contains at least one SUBJECT NUMBER and a trailing grade (T = transfer, else completed).
    Returns list of (canonical_course, 'transfer'|'completed'). Handles COMP SCI300, MATH 222 5.00 T, etc.
    """
    line = (line or "").strip()
    if not line or _reject_phrase(line):
        return []
    parts = line.split()
    if len(parts) < 2:
        return []
    last_tok = (parts[-1] or "").strip().upper()
    if last_tok == "T" or last_tok == "TRANSFER":
        status = "transfer"
    elif re.match(r"^[A-D][+-]?$", last_tok) or last_tok in ("F", "P", "S", "CR", "AB", "BC", "CD"):
        status = "completed"
    else:
        return []
    courses = _extract_courses_from_line(line)
    if not courses:
        return []
    return [(c, status) for c in courses if c and not is_term_code_token(c)]


def _looks_like_status_token(tok: str) -> bool:
    """True if token is a grade/status (T, INP, IP, A, B+, TRANSFER, etc.), not credits."""
    if not tok:
        return False
    u = tok.upper().strip()
    if u in ("T", "INP", "IP", "TRANSFER", "AP", "F", "P", "S", "CR"):
        return True
    if re.match(r"^[A-D][+-]?$", u):
        return True
    if "PRE" in u or "EXISTING" in u or "TEST" in u or "CREDIT" in u:
        return True
    return False


# --- Course-history line: [term_code?] SUBJECT NUMBER [credits] STATUS (e.g. SP26 MATH 340 3.00 INP or SPANISH S03 TEST CREDIT)
def _find_course_number_index(parts: list[str], start: int) -> tuple[int, str]:
    """
    Return (index, number_str). Prefer rightmost token matching [A-Z]?\\d{2,4}.
    If that token is bare digits (e.g. 03) and previous token is single letter (e.g. S), merge to S03.
    """
    for j in range(len(parts) - 1, start - 1, -1):
        tok = parts[j]
        if re.match(r"^[A-Z]?\d{2,4}$", tok, re.I):
            if j > start and len(tok) <= 2 and tok.isdigit() and len(parts[j - 1]) == 1 and parts[j - 1].isalpha():
                merged = (parts[j - 1] + tok).upper()
                if re.match(r"^[A-Z]\d{2,4}$", merged):
                    return (j - 1, merged)
            return (j, tok)
    return (-1, "")


def _is_course_history_format_line(line: str) -> bool:
    """True if line looks like term-by-term course row: optional term then subject number and at least one status token."""
    line = (line or "").strip()
    parts = line.split()
    if len(parts) < 3:
        return False
    start = 0
    if parts and is_term_code_token(parts[0]):
        start = 1
    if len(parts) - start < 2:
        return False
    j, number = _find_course_number_index(parts, start)
    if j < start or j >= len(parts) - 1:
        return False  # must have at least one token after number (status/grade)
    subject = " ".join(parts[start:j]).strip()
    if not subject or not re.match(r"^[A-Z][A-Z\s&/]+$", subject, re.I):
        return False
    return True


def _parse_course_history_line(line: str) -> Optional[tuple[str, str]]:
    """
    If line is course-history format, return (canonical_course, 'transfer'|'in_progress'|'completed').
    Otherwise return None. Status: T -> transfer; INP/IP -> in_progress; else completed only if grade-like.
    """
    line = (line or "").strip()
    parts = line.split()
    if len(parts) < 3:
        return None
    start = 0
    if parts and is_term_code_token(parts[0]):
        start = 1
    j, number = _find_course_number_index(parts, start)
    if j < start or not number:
        return None
    subject = " ".join(parts[start:j]).strip()
    if not subject:
        return None
    # Status: tokens after the number (if number was merged from two tokens, e.g. S + 03, skip past both)
    end_num = j + (2 if re.match(r"^[A-Z]\d", number) and j + 1 < len(parts) and (parts[j + 1] or "").isdigit() else 1)
    status_tokens = parts[end_num:] if end_num < len(parts) else []
    status = " ".join(status_tokens).strip().upper() if status_tokens else ""
    status_for_class = (status_tokens[-1].upper() if status_tokens else "") or status
    canonical = normalize_course(f"{subject} {number}")
    if not canonical or is_term_code_token(canonical):
        return None
    if status == "T" or status == "TRANSFER" or "TRANSFER" in status:
        return (canonical, "transfer")
    if _line_has_pre_existing_marker(line):
        return (canonical, "transfer")
    if status_for_class in ("INP", "IP") or status in ("INP", "IP") or "INP" in status or "IP" in status:
        return (canonical, "in_progress")
    if _line_has_in_progress_marker(line):
        return (canonical, "in_progress")
    # Completed only when evidence of completion: letter grade (A-D, F, P, S, CR); use last token if multi-token (e.g. "3.00 A")
    if re.match(r"^[A-D][+-]?$", status_for_class) or status_for_class in ("F", "P", "S", "CR"):
        return (canonical, "completed")
    if re.match(r"^[A-D][+-]?$", status) or status in ("F", "P", "S", "CR"):
        return (canonical, "completed")
    return None


# --- Section detection: use DARS template headings only
def _is_completed_heading(line: str) -> bool:
    line_upper = line.upper()
    return bool(
        re.search(r"\bCOMPLETED\b", line_upper) or re.search(r"\bSATISFIED\b", line_upper)
        or re.search(r"\bDONE\b", line_upper)
    ) and not re.search(r"\bNEEDS?\s+TO\b", line_upper)


def _is_in_progress_heading(line: str) -> bool:
    line_upper = line.upper()
    return bool(
        re.search(r"\bIN[- ]?PROGRESS\b", line_upper) or re.search(r"\bIN\s+PROGRESS\b", line_upper)
        or re.search(r"\bCURRENTLY\s+ENROLLED\b", line_upper)
    )


def _is_needs_to_heading(line: str) -> bool:
    line_upper = line.upper()
    return bool(re.search(r"\bNEEDS?\s+TO\b", line_upper) or re.search(r"\bNOT\s+YET\b", line_upper))


def _is_select_from_heading(line: str) -> bool:
    return bool(re.search(r"\bSELECT\s+FROM\s*", line.upper()))


def _is_course_history_section_start(line: str) -> bool:
    """True if this line starts the transcript/coursework area (before requirement blocks)."""
    u = line.upper()
    if re.search(r"\bCOURSEWORK\b", u) or re.search(r"\bACADEMIC\s+HISTORY\b", u):
        return True
    if re.search(r"\b(?:FALL|SPRING|SUMMER)\s+20\d{2}\b", u) and not re.search(r"\bNEEDS?\s+TO\b", u):
        return True
    return False


def _line_has_pre_existing_marker(line: str) -> bool:
    """True if line indicates transfer/AP/test/retro credit (or explicit labels)."""
    u = line.upper()
    return bool(
        re.search(r"\bPRE[- ]?EXISTING\b", u) or re.search(r"\bTEST\s+CREDIT\b", u)
        or re.search(r"\bTRANSFER\b", u) or re.search(r"\bAP\b", u) or re.search(r"\bRETRO\b", u)
        or re.search(r"\bADVANCED\s+PLACEMENT\b", u)
    )


def _line_has_grade_t(line: str) -> bool:
    """True if course line has grade exactly 'T' (transfer). Template-specific: T = transfer course."""
    u = line.upper()
    if not re.search(r"\bT\b", u):
        return False
    if re.search(r"\bTHEATRE\b", u) or re.search(r"\bSTAT\b", u):
        return False
    return bool(re.search(r"\b[A-Z][A-Z\s&/]*\s*\d{2,4}\s+T\b", u) or re.search(r"\bT\s*$", u))


def _line_has_in_progress_marker(line: str) -> bool:
    """True if line has explicit IP/In-Progress for that course line."""
    u = line.upper()
    return bool(re.search(r"\bIP\b", u) or re.search(r"\bIN[- ]?PROGRESS\b", u))


def _line_has_completed_marker(line: str) -> bool:
    """True if line has grade or earned/completed (and not transfer T, pre-existing, or IP)."""
    u = line.upper()
    if _line_has_pre_existing_marker(line) or _line_has_in_progress_marker(line) or _line_has_grade_t(line):
        return False
    if re.search(r"\b[A-D][+-]?\b|\bF\b|\bP\b|\bS\b|\bCR\b", u):
        return True
    if re.search(r"\bEARNED\b", u) or re.search(r"\bCOMPLETED\b", u):
        return True
    return False


def _parse_in_progress_row(line: str) -> Optional[tuple[str, float]]:
    """
    Parse a row from "Courses currently in-progress" section only.
    Format: [TERM] [SUBJECT] [NUMBER] [CREDITS] INP ...
    Returns (canonical course, credits) e.g. (COMP SCI 252, 3.0) or None. Row MUST contain INP (or IP).
    Uses credits column (X.XX) to locate number; number can be SCI252, 340, etc.
    """
    u = (line or "").strip().upper()
    if "INP" not in u and " IP " not in u and not re.search(r"\bIP\b", u):
        return None
    parts = line.split()
    if len(parts) < 4:
        return None
    start = 0
    if parts and is_term_code_token(parts[0]):
        start = 1
    if len(parts) - start < 3:
        return None
    # Find credits column (X.XX); number is the token immediately before it
    cred_idx = -1
    for i in range(start, len(parts)):
        if re.match(r"^\d+\.\d+$", parts[i]):
            cred_idx = i
            break
    if cred_idx < start or cred_idx < 1:
        return None
    try:
        credits = float(parts[cred_idx])
    except (ValueError, IndexError):
        return None
    number = parts[cred_idx - 1]
    subject_tokens = parts[start : cred_idx - 1]
    # number: 2-4 digits, or optional letter + digits, or letters+digits (SCI252, PSY225)
    if not subject_tokens:
        return None
    if not re.match(r"^[A-Z]?\d{2,4}$", number, re.I) and not re.match(r"^[A-Z]+\d{2,4}$", number, re.I):
        return None
    subject = " ".join(subject_tokens)
    canonical = normalize_course(f"{subject} {number}")
    if not canonical or is_term_code_token(canonical) or _reject_phrase(canonical):
        return None
    return (canonical, credits)


def _is_grade_like(token: str) -> bool:
    """True if token looks like a grade: T, A-D+/-, F, P, S, CR, AB, BC, CD."""
    if not token:
        return False
    u = token.strip().upper()
    if u == "T":
        return True
    if re.match(r"^[A-D][+-]?$", u):
        return True
    if u in ("F", "P", "S", "CR", "AB", "BC", "CD"):
        return True
    return False


def _parse_ok_earned_course_row(line: str) -> Optional[tuple[str, str, Optional[float]]]:
    """
    Parse course row: FA25 MATH 221 5.00 T, FA25 COMP SCI240 3.00 BC, or with title:
    FA25 COMP SCI200 3.00 T Programming I, FA25 ECON 101 4.00 BC Principles-Microeconomics.
    Grade = rightmost token that looks like a grade; everything after it is title (ignored).
    Returns (canonical, 'transfer'|'completed', credits_float_or_None) or None.
    """
    line = (line or "").strip()
    if _reject_phrase(line):
        return None
    parts = line.split()
    if len(parts) < 4:
        return None
    start = 0
    if parts and is_term_code_token(parts[0]):
        start = 1
    if len(parts) - start < 3:
        return None
    # Find rightmost token that looks like a grade (so we ignore trailing course title)
    grade_idx = -1
    for i in range(len(parts) - 1, start - 1, -1):
        if _is_grade_like(parts[i]):
            grade_idx = i
            break
    if grade_idx < start:
        return None
    grade = (parts[grade_idx] or "").strip().upper()
    if grade == "T":
        status = "transfer"
    elif re.match(r"^[A-D][+-]?$", grade) or grade in ("F", "P", "S", "CR", "AB", "BC", "CD"):
        status = "completed"
    else:
        return None
    # Credits at grade_idx-1, course number at grade_idx-2 (or grade_idx-1 if no credits)
    cred_token = (parts[grade_idx - 1] or "").strip()
    has_credits = bool(re.match(r"^\d+\.\d+$", cred_token) or (cred_token.isdigit() and len(cred_token) <= 2))
    num_idx = grade_idx - 2 if has_credits else grade_idx - 1
    if num_idx < start:
        return None
    number = parts[num_idx]
    if not re.match(r"^[A-Z]?\d{2,4}$", number, re.I) and not re.match(r"^[A-Z]+\d{2,4}$", number, re.I):
        return None
    subject = " ".join(parts[start:num_idx]).strip()
    if not subject:
        return None
    canonical = normalize_course(f"{subject} {number}")
    if not canonical or is_term_code_token(canonical):
        return None
    credits_float: Optional[float] = None
    if has_credits and (re.match(r"^\d+\.\d+$", cred_token) or (cred_token.isdigit() and len(cred_token) <= 2)):
        try:
            credits_float = float(cred_token)
        except ValueError:
            pass
    return (canonical, status, credits_float)


def _extract_block_name_from_needs_to_line(line: str, block_index: int) -> str:
    """Extract a real block title from NEEDS TO line; fallback to Unnamed Requirement Block #n."""
    u = line.upper()
    before = line[: line.upper().find("NEEDS TO")].strip() if "NEEDS TO" in u else ""
    if before and len(before) > 1 and not re.match(r"^[\d\s]+$", before):
        return before[:80].strip()
    after = re.sub(r"^\s*NEEDS?\s+TO\s*", "", line, flags=re.I).strip()
    if after:
        before_course = re.split(r"\s+[A-Z][A-Z\s&/]*\s*\d{2,4}\b", after, maxsplit=1, flags=re.I)[0].strip()
        if before_course and len(before_course) > 1 and not is_term_code_token(before_course):
            return before_course[:80].strip()
    return f"Unnamed Requirement Block #{block_index + 1}"


def _find_block_title_from_previous_lines(lines: list[str], current_index: int) -> Optional[str]:
    """Look 1-3 lines above for a title (no NEEDS TO / SELECT FROM, not a course-history line)."""
    for j in range(1, 4):
        i = current_index - j
        if i < 0:
            break
        prev = (lines[i] or "").strip()
        if not prev:
            continue
        u = prev.upper()
        if re.search(r"\bNEEDS?\s+TO\b", u) or re.search(r"\bSELECT\s+FROM\b", u):
            continue
        if _is_course_history_format_line(prev):
            continue
        if len(prev) > 2 and len(prev) <= 80 and not re.match(r"^\d+$", prev):
            return prev
    return None


def _parse_dars_text(dars_text: str) -> dict[str, Any]:
    """Parse DARS in 3 phases: (A) In-progress table, (B) OK/EARNED blocks for completed/transfer, (C) NEEDS:/SELECT FROM for remaining."""
    text = dars_text or ""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    warnings: list[str] = []
    completed: list[str] = []
    in_progress: list[str] = []
    pre_existing_credits: list[str] = []
    remaining_blocks: list[dict] = []
    credits_earned: Optional[float] = None
    credits_required_total: Optional[float] = None
    credits_remaining: Optional[float] = None
    credits_in_progress: float = 0.0

    # --- Credits: current credits = "GPA CRED. EARNED" near degree summary (120 / Required), else first occurrence (avoid per-term 28.5)
    first_gpa_cred_earned: Optional[float] = None
    gpa_cred_earned_near_120: Optional[float] = None
    for i, line in enumerate(lines):
        vals = _parse_current_credits_from_gpa_cred_earned(line)
        if vals and first_gpa_cred_earned is None:
            first_gpa_cred_earned = vals[0]
        u = line.upper()
        if "120" in line or "CREDITS REQUIRED" in u or ("REQUIRED" in u and "CREDIT" in u):
            for j in range(i, min(i + 4, len(lines))):
                v = _parse_current_credits_from_gpa_cred_earned(lines[j])
                if v:
                    gpa_cred_earned_near_120 = v[0]
                    break
            if gpa_cred_earned_near_120 is not None:
                break
    if gpa_cred_earned_near_120 is not None:
        credits_earned = gpa_cred_earned_near_120
    elif first_gpa_cred_earned is not None:
        credits_earned = first_gpa_cred_earned
    for line in lines:
        if credits_earned is None:
            v = _parse_credits_earned(line)
            if v is not None:
                credits_earned = v
        v = _parse_credits_required_total(line)
        if v is not None:
            credits_required_total = v
    if credits_required_total is None and credits_earned is not None:
        credits_required_total = 120.0  # UW-Madison typical for undergrad
    if credits_earned is not None and credits_required_total is not None:
        credits_remaining = max(0.0, credits_required_total - credits_earned)
    if credits_remaining is None:
        for line in lines:
            vr = _parse_credits_remaining_explicit(line)
            if vr is not None:
                credits_remaining = vr
                break

    # --- Phase A: "Courses currently in-progress" section — list all courses on lines after the heading until dashed separator
    in_progress_start = -1
    in_progress_end = len(lines)
    for i, ln in enumerate(lines):
        if _ANCHOR_IN_PROGRESS.search(ln):
            in_progress_start = i + 1
            continue
        if in_progress_start >= 0 and _ANCHOR_DASHED_SEP.match(ln):
            in_progress_end = i
            break
    if in_progress_start >= 0:
        for i in range(in_progress_start, min(in_progress_end, len(lines))):
            line = lines[i]
            if "IP SPRING" in line.upper() or "IP FALL" in line.upper() or re.match(r"^IP\s+(?:Spring|Fall|Summer)", line, re.I):
                continue
            parsed = _parse_in_progress_row(line)
            if parsed:
                course, cred = parsed
                if course and course not in in_progress:
                    in_progress.append(course)
                credits_in_progress += cred

    # --- Phase B: Completed courses = all course rows that start with FA25 or F A25 (Fall 2025)
    credits_earned_from_rows: float = 0.0
    courses_credits_counted: set[str] = set()
    for line in lines:
        stripped = (line or "").strip()
        u = stripped.upper()
        if not (u.startswith("FA25") or u.startswith("F A25") or re.match(r"^F\s*A\s*25\b", u)):
            continue
        # Normalize "F A25" -> "FA25 " so parser sees single term token
        parse_line = re.sub(r"^(F\s*A\s*25)\b", "FA25", stripped, count=1, flags=re.I).strip()
        parsed = _parse_ok_earned_course_row(parse_line)
        if parsed:
            course, _, cred = parsed
            if course and course not in completed and course not in in_progress:
                completed.append(course)
            # Count credits only once per course ID (avoid double-counting duplicate lines)
            if cred is not None and course and course not in courses_credits_counted:
                credits_earned_from_rows += cred
                courses_credits_counted.add(course)
    if credits_earned_from_rows > 0:
        credits_earned = credits_earned_from_rows
        if credits_required_total is not None:
            credits_remaining = max(0.0, credits_required_total - credits_earned)

    # --- Phase C: Remaining requirements (--> NEEDS: X CREDITS, NEEDS: X CREDITS, SELECT FROM:)
    current_block: dict = {}
    current_select_group: dict = {}
    context_subject: Optional[str] = None
    requirement_block_index = 0

    def flush_block():
        nonlocal current_block, current_select_group
        if current_block.get("block_name") or current_block.get("needs_to_courses") or current_block.get("select_from_groups"):
            if current_select_group.get("options"):
                current_block.setdefault("select_from_groups", []).append(dict(current_select_group))
            remaining_blocks.append(current_block)
        current_block = {}
        current_select_group = {}

    for i, line in enumerate(lines):
        # Ignore status labels like "IN-PROGRESS 12 CREDITS" — not a requirement block
        if _IN_PROGRESS_CREDITS_LABEL.search(line):
            continue
        m_needs = _ANCHOR_NEEDS_CREDITS.search(line)
        if m_needs:
            if current_select_group.get("options"):
                current_block.setdefault("select_from_groups", []).append(dict(current_select_group))
                current_select_group = {}
            if current_block.get("block_name") or current_block.get("block_credits_needed") is not None or current_block.get("select_from_groups"):
                flush_block()
            requirement_block_index += 1
            cred = m_needs.group(1) or m_needs.group(2)
            courses_needed = _parse_block_courses_needed(line)
            title_credits = _extract_title_and_credits_from_needs_line(line)
            if title_credits:
                block_name, block_cred = title_credits
                current_block = {
                    "block_name": block_name,
                    "needs_to_courses": [],
                    "select_from_groups": [],
                    "block_credits_needed": block_cred,
                    "block_courses_needed": courses_needed,
                }
            else:
                current_block = {
                    "block_name": _find_block_title_from_previous_lines(lines, i) or f"Requirement Block #{requirement_block_index}",
                    "needs_to_courses": [],
                    "select_from_groups": [],
                    "block_credits_needed": float(cred) if cred else None,
                    "block_courses_needed": courses_needed,
                }
            continue
        # "NEEDS: X COURSES" or "NEEDS: 1 COURSE" (no CREDITS) — start block with courses_needed, name from previous line(s)
        m_needs_courses = _ANCHOR_NEEDS_COURSES.search(line)
        if m_needs_courses and not _ANCHOR_NEEDS_CREDITS.search(line):
            if current_select_group.get("options"):
                current_block.setdefault("select_from_groups", []).append(dict(current_select_group))
                current_select_group = {}
            if current_block.get("block_name") or current_block.get("block_credits_needed") is not None or current_block.get("select_from_groups"):
                flush_block()
            requirement_block_index += 1
            num_courses = int(m_needs_courses.group(1))
            current_block = {
                "block_name": _find_block_title_from_previous_lines(lines, i) or f"Requirement Block #{requirement_block_index}",
                "needs_to_courses": [],
                "select_from_groups": [],
                "block_credits_needed": None,
                "block_courses_needed": num_courses,
            }
            continue
        # "NEEDS TO" (backward compat): start block and add following lines as needs_to_courses
        if _ANCHOR_NEEDS_TO.search(line) and not _ANCHOR_NEEDS_CREDITS.search(line):
            if current_select_group.get("options"):
                current_block.setdefault("select_from_groups", []).append(dict(current_select_group))
                current_select_group = {}
            if current_block.get("block_name") or current_block.get("needs_to_courses") or current_block.get("select_from_groups"):
                flush_block()
            requirement_block_index += 1
            current_block = {
                "block_name": _extract_block_name_from_needs_to_line(line, requirement_block_index - 1),
                "needs_to_courses": [],
                "select_from_groups": [],
                "block_credits_needed": None,
            }
            current_block["needs_to_courses"].extend(_extract_courses_from_line(line, context_subject))
            continue
        if _ANCHOR_SELECT_FROM.search(line):
            if current_select_group.get("options"):
                current_block.setdefault("select_from_groups", []).append(dict(current_select_group))
            if not current_block:
                requirement_block_index += 1
                current_block = {"block_name": f"Requirement Block #{requirement_block_index}", "needs_to_courses": [], "select_from_groups": [], "block_credits_needed": None}
            current_select_group = {"group_name": "Electives", "options": []}
            opts = parse_course_list_with_subject_propagation(line, context_subject)
            current_select_group["options"] = list(opts)
            if opts and any("COMP" in o and "SCI" in o for o in opts):
                context_subject = "COMP SCI"
            continue
        if current_block and not _is_course_history_format_line(line):
            block_cred = _parse_block_credits_needed(line)
            if block_cred is not None:
                current_block["block_credits_needed"] = block_cred
            block_courses = _parse_block_courses_needed(line)
            if block_courses is not None:
                current_block["block_courses_needed"] = block_courses
            if current_select_group.get("options") is not None:
                more_opts = parse_course_list_with_subject_propagation(line, context_subject)
                current_select_group.setdefault("options", []).extend(more_opts)
            else:
                current_block.setdefault("needs_to_courses", []).extend(_extract_courses_from_line(line, context_subject))

    flush_block()

    cs_major_requirements = _extract_cs_major_subcategories(lines)

    def _collapse_placement_code(s: str) -> str:
        """Collapse 'SUBJECT S 03' to 'SUBJECT S03' for placement/test credit codes."""
        return re.sub(r"\s+S\s+(\d{2,4})\b", r" S\1", s, flags=re.I) if s else s

    completed = [_collapse_placement_code(c) for c in completed]
    in_progress = [_collapse_placement_code(c) for c in in_progress]
    pre_existing_credits = [_collapse_placement_code(c) for c in pre_existing_credits]
    # Normalize every course with normalize_course_id (canonical SUBJECT NUMBER), then dedupe and sort
    def _norm_list(lst: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for c in lst:
            n = normalize_course_id(c) if c else None
            if n and n not in seen:
                seen.add(n)
                out.append(n)
        return sorted(out)
    pre_existing_credits = _norm_list(pre_existing_credits)
    pre_set = set(pre_existing_credits)
    in_progress = _norm_list([c for c in in_progress if c not in pre_set])
    ip_set = set(in_progress)
    completed = _norm_list([c for c in completed if c not in pre_set and c not in ip_set])
    for b in remaining_blocks:
        needs = []
        for c in (b.get("needs_to_courses") or []):
            n = normalize_course_id(c) if c else None
            if n and not is_term_code_token(c):
                needs.append(n)
        b["needs_to_courses"] = sorted(set(needs))
        for g in b.get("select_from_groups") or []:
            opts = []
            for c in (g.get("options") or []):
                n = normalize_course_id(c) if c else None
                if n and not is_term_code_token(c):
                    opts.append(n)
            g["options"] = sorted(set(opts))

    # Credits remaining: only from explicit "Credits remaining/needed" line; do not compute from required - earned
    if credits_remaining is not None and credits_remaining < 0:
        credits_remaining = 0.0

    # Sanitize block names: hide noisy lines (IN-PROGRESS X CREDITS, EARNED: X CREDITS); mark policy/residency
    def _sanitize_block_name(name: str) -> str:
        if not name or not isinstance(name, str):
            return ""
        u = name.upper()
        if _IN_PROGRESS_CREDITS_LABEL.search(name) or re.match(r"^EARNED\s*:\s*[\d.]+\s*CREDITS", u):
            return ""
        return name.strip()

    def _is_policy_constraint_block(b: dict) -> bool:
        name = (b.get("block_name") or "").upper()
        return bool(
            "SENIOR" in name and "RESIDENCE" in name
            or "RESIDENCE" in name and "CREDITS" in name
            or re.search(r"SENIOR\s+RESIDENCE|RESIDENCE\s+AFTER", name)
        )

    # Full blocks for planner; summary for UI (block_name + credits_needed only)
    compat_blocks = []
    remaining_blocks_summary = []
    for b in remaining_blocks:
        raw_name = b.get("block_name", "")
        clean_name = _sanitize_block_name(raw_name)
        policy = _is_policy_constraint_block(b)
        compat_blocks.append({
            "block_name": clean_name or raw_name or "Requirement",
            "needs_to_courses": b.get("needs_to_courses", []),
            "block_credits_needed": b.get("block_credits_needed"),
            "block_courses_needed": b.get("block_courses_needed"),
            "select_from_groups": b.get("select_from_groups", []),
            "needed_courses": b.get("needs_to_courses", []),  # compat
            "policy_constraint": policy,
        })
        # Summary: skip blocks that are only noisy status; include policy blocks but mark them
        if clean_name or b.get("block_credits_needed") is not None or b.get("block_courses_needed") is not None:
            remaining_blocks_summary.append({
                "block_name": clean_name or raw_name or "Requirement",
                "credits_needed": b.get("block_credits_needed"),
                "courses_needed": b.get("block_courses_needed"),
                "policy_constraint": policy,
            })

    if not completed and not in_progress and not pre_existing_credits and not remaining_blocks:
        warnings.append("Could not detect DARS sections; no course history or requirement blocks found.")

    return {
        "completed_courses": completed,
        "in_progress_courses": in_progress,
        "pre_existing_credits": pre_existing_credits,
        "remaining_blocks": compat_blocks,
        "remaining_blocks_summary": remaining_blocks_summary,
        "cs_major_requirements": cs_major_requirements,
        "credits_earned": credits_earned,
        "credits_required_total": credits_required_total,
        "credits_remaining": credits_remaining,
        "credits_in_progress": credits_in_progress,
        "warnings": warnings,
    }


def parse_dars_pdf_or_text(pdf_path: Optional[str] = None, dars_text: Optional[str] = None) -> dict[str, Any]:
    """
    Parse DARS from PDF or text. Returns:
    {
      completed_courses: string[] (canonical "SUBJECT NUMBER"),
      in_progress_courses: string[],
      remaining_blocks: RemainingBlock[],
      credits_earned, credits_required_total, credits_remaining: number|null,
      credits_in_progress: number (sum of credits on INP lines),
      warnings: string[]
    }
    """
    if dars_text is not None and dars_text.strip():
        return _parse_dars_text(dars_text.strip())

    if pdf_path and os.path.isfile(pdf_path):
        try:
            import pdfplumber
            full_text = []
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    t = page.extract_text()
                    if t:
                        full_text.append(t)
            return _parse_dars_text("\n".join(full_text))
        except Exception as e:
            return {
                "completed_courses": [],
                "in_progress_courses": [],
                "pre_existing_credits": [],
                "remaining_blocks": [],
                "cs_major_requirements": [],
                "credits_earned": None,
                "credits_required_total": None,
                "credits_remaining": None,
                "credits_in_progress": 0.0,
                "warnings": [f"PDF parsing failed: {e}. Try pasting DARS text instead."],
            }

    sample = os.path.join(os.path.dirname(__file__), "..", "backend", "examples", "sample_dars.json")
    if os.path.isfile(sample):
        with open(sample, encoding="utf-8") as f:
            data = json.load(f)
        if "remaining_blocks" not in data and "needs_to" in data:
            data["remaining_blocks"] = [
                {"block_name": b.get("name", ""), "needs_to_courses": b.get("needed_courses", []), "select_from_groups": [], "needed_courses": b.get("needed_courses", [])}
                for b in data.get("needs_to", [])
            ]
        for b in data.get("remaining_blocks", []):
            if "needs_to_courses" not in b:
                b["needs_to_courses"] = b.get("needed_courses", [])
            if "block_name" not in b:
                b["block_name"] = b.get("name", "")
        if "pre_existing_credits" not in data:
            data["pre_existing_credits"] = []
        if "credits_in_progress" not in data:
            data["credits_in_progress"] = 0.0
        if "cs_major_requirements" not in data:
            data["cs_major_requirements"] = []
        return data
    return {
        "completed_courses": ["COMP SCI 200", "MATH 221"],
        "in_progress_courses": [],
        "pre_existing_credits": [],
        "remaining_blocks": [{"block_name": "CS Core", "needs_to_courses": ["COMP SCI 300", "COMP SCI 400", "COMP SCI 354"], "select_from_groups": [], "needed_courses": ["COMP SCI 300", "COMP SCI 400", "COMP SCI 354"]}],
        "cs_major_requirements": [],
        "credits_earned": None,
        "credits_required_total": None,
        "credits_remaining": None,
        "credits_in_progress": 0.0,
        "warnings": ["No DARS input provided; using sample data."],
    }
