"""
Load UW-Madison course data from https://static.uwcourses.com/
Cache to data/uw_courses.json. Build prerequisite graph from global_graph + course files.
"""
import json
import os
import re
import urllib.request
from typing import Any

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
CACHE_PATH = os.path.join(DATA_DIR, "uw_courses.json")
UW_BASE = "https://static.uwcourses.com"

# Department allowlist: CS prereqs and common DARS departments (reduces "unknown course" warnings)
# COMP SCI, MATH, STAT, PHYSICS, ECON, ECE, I SY (ISYE)
DEPARTMENT_ALLOWLIST = ("COMPSCI", "MATH", "STAT", "PHYSICS", "ECE", "ECON", "THEATRE", "COUNPSY", "ISYE")


def _normalize_course_id(raw: str) -> str:
    """Normalize 'COMPSCI 300' or 'COMPSCI/ECE 354' -> 'CS300', 'CS354'. Leave MATH222 as-is."""
    raw = (raw or "").strip().upper()
    # COMPSCI 300 -> CS300, COMPSCI/ECE 354 -> CS354
    m = re.match(r"(?:COMPSCI|COMP\s*SCI)(?:/[A-Z&]+)?\s*(\d+)", raw, re.I)
    if m:
        return "CS" + m.group(1)
    # ECE 252 -> ECE252, MATH 222 -> MATH222
    m = re.match(r"([A-Z&]+)\s*(\d+)", raw)
    if m:
        return m.group(1).replace(" ", "").replace("&", "&") + m.group(2)
    return raw.replace(" ", "")


def _fetch_json(url: str) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "DARS-Planner/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def _get_terms_offered(term_data: dict) -> list[str]:
    """Infer Fall/Spring/Summer from term_data keys. 12x2=Fall, 12x4=Spring, 1266=Summer."""
    terms = set()
    # terms.json: 1252=Fall 2024, 1254=Spring 2025, 1264=2026 Sprng, 1266=2026 Summr
    for key in (term_data or {}).keys():
        try:
            n = int(key)
            if n % 10 == 2:
                terms.add("Fall")
            elif n % 10 == 4:
                terms.add("Spring")
            elif n % 10 == 6:
                terms.add("Summer")
        except ValueError:
            pass
    # Check enrollment_data.typically_offered if present
    for v in (term_data or {}).values():
        if isinstance(v, dict) and "enrollment_data" in v:
            ed = v["enrollment_data"]
            if ed and isinstance(ed.get("typically_offered"), str):
                for t in ("Fall", "Spring", "Summer"):
                    if t in ed["typically_offered"]:
                        terms.add(t)
                break
    if not terms:
        return ["Fall", "Spring"]  # default
    return sorted(terms)


def _get_credits(course_obj: dict) -> int:
    """Extract credit count from course JSON. Default 3."""
    for v in (course_obj.get("term_data") or {}).values():
        if isinstance(v, dict) and "enrollment_data" in v:
            ed = v.get("enrollment_data") or {}
            cc = ed.get("credit_count")
            if cc and isinstance(cc, list) and len(cc) > 0:
                return int(cc[0])
            if cc is not None and isinstance(cc, (int, float)):
                return int(cc)
    return 3


def _graph_id_to_file_id(node_id: str) -> str | None:
    """'COMPSCI 300' -> 'COMPSCI_300'. 'MATH 222' -> 'MATH_222'."""
    if not node_id or " " not in node_id:
        return None
    subject, _, num = node_id.partition(" ")
    subject = subject.split("/")[0].strip()
    num = num.strip()
    if subject and num.isdigit():
        return f"{subject}_{num}"
    return None


def _node_subject_in_allowlist(node_id: str) -> bool:
    """True if node_id's subject (e.g. COMPSCI, MATH) is in DEPARTMENT_ALLOWLIST."""
    if not node_id or " " not in node_id:
        return False
    subject = node_id.partition(" ")[0].split("/")[0].strip().upper()
    return subject in DEPARTMENT_ALLOWLIST


def _get_gen_ed_attributes(course_obj: dict) -> dict:
    """Extract gen_ed / breadth from term_data enrollment_data. Cached in course record."""
    attrs = {}
    for v in (course_obj.get("term_data") or {}).values():
        if isinstance(v, dict) and "enrollment_data" in v:
            ed = v.get("enrollment_data") or {}
            if ed.get("general_education") is True:
                attrs["general_education"] = True
            if ed.get("ethnics_studies") is True:
                attrs["ethnic_studies"] = True
            break
    return attrs


def build_and_cache_uw_courses(force_refresh: bool = False) -> dict:
    """
    Fetch from static.uwcourses.com, build course list + prereq graph for allowlist departments.
    Saves to data/uw_courses.json. Includes COMPSCI, MATH, STAT, PHYSICS, ECE, etc.
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    if not force_refresh and os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)

    print("Fetching global_graph.json from static.uwcourses.com ...")
    graph = _fetch_json(f"{UW_BASE}/global_graph.json")

    # Collect course nodes for all allowlist departments
    node_ids = set()
    edges = []
    for item in graph:
        d = item.get("data") or {}
        if "id" in d and "source" not in d:
            nid = d["id"]
            if _node_subject_in_allowlist(nid):
                node_ids.add(nid)
        if "source" in d and "target" in d:
            edges.append((d["source"], d["target"]))

    # Prereq map: target -> [sources] for any target we're loading (so we get prereqs)
    prereq_map = {}
    for src, tgt in edges:
        if tgt in node_ids:
            prereq_map.setdefault(tgt, []).append(src)

    courses_out = []
    seen_short = set()

    for node_id in sorted(node_ids):
        file_id = _graph_id_to_file_id(node_id)
        if not file_id:
            continue
        short_id = _normalize_course_id(node_id)
        if short_id in seen_short:
            continue
        seen_short.add(short_id)

        try:
            url = f"{UW_BASE}/course/{file_id}.json"
            course_obj = _fetch_json(url)
        except Exception as e:
            print(f"  Skip {file_id}: {e}")
            course_obj = {}

        ref = course_obj.get("course_reference") or {}
        subjects = ref.get("subjects") or []
        subj_upper = [s.upper() for s in subjects]
        if not any(s in DEPARTMENT_ALLOWLIST for s in subj_upper) and not _node_subject_in_allowlist(node_id):
            continue

        credits = _get_credits(course_obj)
        term_data = course_obj.get("term_data") or {}
        terms = _get_terms_offered(term_data)
        gen_ed_attrs = _get_gen_ed_attributes(course_obj)

        prereqs = list(prereq_map.get(node_id, []))
        opt = course_obj.get("optimized_prerequisites") or []
        for p in opt:
            subj = (p.get("subjects") or ["COMPSCI"])[0]
            num = p.get("course_number")
            if num is not None:
                prereqs.append(f"{subj} {num}")

        prereq_short = []
        for p in prereqs:
            if isinstance(p, str):
                prereq_short.append(_normalize_course_id(p))
            else:
                prereq_short.append(_normalize_course_id(str(p)))
        prereq_short = list(dict.fromkeys(prereq_short))

        rec = {
            "id": short_id,
            "graph_id": node_id,
            "credits": credits,
            "prerequisites": prereq_short,
            "terms": terms,
            "title": course_obj.get("course_title") or "",
        }
        if gen_ed_attrs:
            rec["attributes"] = gen_ed_attrs
        courses_out.append(rec)

    out = {
        "courses": courses_out,
        "prereq_edges": [],
    }
    for tgt, srcs in prereq_map.items():
        tgt_short = _normalize_course_id(tgt)
        if not any(c["id"] == tgt_short for c in courses_out):
            continue
        for s in srcs:
            out["prereq_edges"].append([_normalize_course_id(s), tgt_short])

    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"Cached {len(courses_out)} courses to {CACHE_PATH}")
    return out


def load_uw_courses(force_refresh: bool = False) -> dict:
    """Load from cache, building cache from static.uwcourses.com if needed. Attaches catalog_index (canonical id -> record)."""
    data = build_and_cache_uw_courses(force_refresh=force_refresh)
    data["catalog_index"] = build_catalog_index(data)
    return data


def build_catalog_index(course_data: dict) -> dict[str, dict]:
    """Build mapping from canonical 'SUBJECT NUMBER' -> course record. Uses parser normalizer for CS/COMP SCI etc."""
    from .dars_parser import normalize_course_id
    index: dict[str, dict] = {}
    for c in course_data.get("courses") or []:
        for raw in (c.get("graph_id"), c.get("id")):
            if not raw:
                continue
            canonical = normalize_course_id(str(raw))
            if canonical and canonical not in index:
                index[canonical] = c
    return index


def get_course_by_id(data: dict, course_id: str) -> dict | None:
    """Resolve course_id (canonical COMP SCI 300 or short CS300) to course record."""
    from .dars_parser import normalize_course_id
    canonical = normalize_course_id(course_id)
    if canonical:
        index = data.get("catalog_index")
        if index and canonical in index:
            return index[canonical]
    cid = _normalize_course_id(course_id)
    for c in data.get("courses") or []:
        if c.get("id") == cid:
            return c
    return None


def get_credits(data: dict, course_id: str) -> int:
    c = get_course_by_id(data, course_id)
    return (c.get("credits") or 3) if c else 3


def get_prerequisites(data: dict, course_id: str) -> list[str]:
    c = get_course_by_id(data, course_id)
    if c:
        return list(c.get("prerequisites") or [])
    # Fallback: prereq_edges where target = course_id
    cid = _normalize_course_id(course_id)
    out = []
    for s, t in data.get("prereq_edges") or []:
        if t == cid:
            out.append(s)
    return out


def get_terms(data: dict, course_id: str) -> list[str]:
    c = get_course_by_id(data, course_id)
    return (c.get("terms") or ["Fall", "Spring"]) if c else ["Fall", "Spring"]


def get_course_attributes(data: dict, course_id: str) -> dict:
    """Gen Ed / breadth attributes (e.g. general_education, ethnic_studies). Empty dict if none."""
    c = get_course_by_id(data, course_id)
    return dict(c.get("attributes") or {}) if c else {}
