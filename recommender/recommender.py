"""
Collaborative-filtering style recommender: find users with similar interest ratings,
then recommend courses those users ranked highly that the current user hasn't rated.
"""
import csv
import os
from collections import defaultdict
from pathlib import Path

import numpy as np

# Default path: project data/interest_ratings.csv
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RATINGS_PATH = ROOT / "data" / "interest_ratings.csv"


def load_ratings(path: str | Path | None = None) -> list[tuple[str, str, int]]:
    """Load (user_id, course_id, rating) from CSV. Returns list of (user_id, course_id, rating)."""
    p = Path(path or DEFAULT_RATINGS_PATH)
    if not p.is_absolute():
        p = ROOT / p
    if not p.exists():
        return []
    out = []
    with open(p, encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        for row in r:
            try:
                uid = (row.get("user_id") or "").strip()
                cid = (row.get("course_id") or "").strip()
                rating = int(row.get("rating", 0))
                if uid and cid and 1 <= rating <= 5:
                    out.append((uid, cid, rating))
            except (ValueError, TypeError):
                continue
    return out


def _user_course_matrix(rows: list[tuple[str, str, int]]) -> tuple[dict, dict, np.ndarray]:
    """Build user index, course index, and dense matrix (users x courses). Missing = 0."""
    users = sorted({r[0] for r in rows})
    courses = sorted({r[1] for r in rows})
    u2i = {u: i for i, u in enumerate(users)}
    c2j = {c: j for j, c in enumerate(courses)}
    matrix = np.zeros((len(users), len(courses)))
    for uid, cid, rating in rows:
        i, j = u2i[uid], c2j[cid]
        matrix[i, j] = rating
    return u2i, c2j, matrix


def _cosine_similarity(u_vec: np.ndarray, M: np.ndarray) -> np.ndarray:
    """For each row in M, compute cosine similarity with u_vec (only over nonzero in u_vec)."""
    # Only consider columns where u_vec is nonzero (overlap)
    mask = u_vec != 0
    if mask.sum() == 0:
        return np.zeros(M.shape[0])
    u = u_vec[mask]
    # M_other: (n_users, n_overlap)
    M_overlap = M[:, mask]
    norms_other = np.linalg.norm(M_overlap, axis=1)
    norms_other[norms_other == 0] = 1
    dot = M_overlap @ u
    sim = dot / (np.linalg.norm(u) * norms_other)
    return np.clip(sim, -1, 1)


def recommend(
    user_ratings: dict[str, int],
    ratings_path: str | Path | None = None,
    top_k: int = 10,
    n_similar_users: int = 50,
    min_overlap: int = 2,
) -> list[tuple[str, float]]:
    """
    Recommend courses for a user given their course interest ratings (course_id -> 1-5).

    Uses user-user similarity: find users who rated the same courses similarly,
    then aggregate top-rated courses from those users that the current user hasn't rated.

    Returns list of (course_id, score) sorted by score descending.
    """
    rows = load_ratings(ratings_path)
    if not rows:
        return []

    u2i, c2j, matrix = _user_course_matrix(rows)
    users = list(u2i.keys())
    courses = list(c2j.keys())
    j2c = {j: c for c, j in c2j.items()}

    # Build current user vector in same course space (may have courses not in training)
    current = np.zeros(len(courses))
    for cid, r in user_ratings.items():
        if cid in c2j:
            current[c2j[cid]] = r

    # Similarity of each training user to current user (over overlapping courses)
    sim = _cosine_similarity(current, matrix)
    # Require minimum overlap
    overlap = (matrix > 0) & (current != 0)
    overlap_count = overlap.sum(axis=1)
    sim[overlap_count < min_overlap] = -2

    # Top similar users (excluding "self" if current user were in training)
    top_users_idx = np.argsort(sim)[::-1][:n_similar_users]

    # For each course the current user has NOT rated, score = weighted sum of (rating * similarity) from similar users
    current_rated = set(cid for cid, r in user_ratings.items() if r and cid in c2j)
    course_scores: dict[int, list[float]] = defaultdict(list)
    for ui in top_users_idx:
        if sim[ui] <= 0:
            continue
        for j in range(len(courses)):
            if current[j] != 0:
                continue
            if matrix[ui, j] > 0:
                course_scores[j].append(matrix[ui, j] * sim[ui])

    # Aggregate: mean of (rating * sim) for each course, then sort
    out: list[tuple[str, float]] = []
    for j, score_list in course_scores.items():
        if not score_list:
            continue
        cid = j2c[j]
        if cid in current_rated:
            continue
        # Weighted average by similarity (already weighted in score_list)
        agg = sum(score_list) / len(score_list)
        out.append((cid, round(agg, 4)))
    out.sort(key=lambda x: -x[1])
    return out[:top_k]
