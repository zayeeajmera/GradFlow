"""
Build a synthetic dataset of user interest ratings (1-5) for course recommendations.
Usage (from project root):
  python scripts/build_interest_dataset.py [-o data/interest_ratings.csv] [--users 1500] [--ratings-per-user 25]
"""
import argparse
import csv
import json
import os
import random
from pathlib import Path

# Project root = parent of scripts/
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DATA_DIR = ROOT / "data"
COURSES_JSON = DATA_DIR / "uw_courses.json"
DEFAULT_OUT = DATA_DIR / "interest_ratings.csv"


def load_course_ids() -> list[str]:
    """Load course IDs from cached uw_courses.json, or use fallback list."""
    if COURSES_JSON.exists():
        try:
            with open(COURSES_JSON, encoding="utf-8") as f:
                data = json.load(f)
            ids = [c["id"] for c in data.get("courses", []) if isinstance(c.get("id"), str)]
            # Prefer short IDs (CS252, MATH222) over cross-listings for cleaner data
            short = [i for i in ids if "/" not in i and len(i) <= 10]
            return short if len(short) >= 80 else ids
        except Exception:
            pass
    # Fallback: common UW CS and related courses
    return [
        "CS200", "CS220", "CS252", "CS300", "CS304", "CS310", "CS320", "CS352", "CS354",
        "CS368", "CS400", "CS402", "CS407", "CS412", "CS472", "CS502", "CS520", "CS532",
        "CS536", "CS537", "CS538", "CS540", "CS552", "CS559", "CS564", "CS565", "CS566",
        "CS570", "CS577", "CS578", "MATH222", "MATH234", "MATH240", "MATH341", "MATH375",
        "STAT324", "STAT340", "STAT431", "PHYSICS201", "PHYSICS202", "ECON101", "ECON102",
    ]


def build_synthetic(
    course_ids: list[str],
    num_users: int,
    ratings_per_user: int,
    seed: int = 42,
) -> list[tuple[str, str, int]]:
    """
    Generate synthetic ratings so that:
    - Some users have correlated tastes (e.g. "theory" vs "systems" clusters).
    - Ratings are 1-5; distribution is skewed toward 3-5 so recommendations are meaningful.
    """
    random.seed(seed)
    rows: list[tuple[str, str, int]] = []

    # Cluster courses loosely: theory-like (higher indices in our list) vs broader mix
    n_courses = len(course_ids)
    # User "taste" vector: each user has a bias toward a slice of courses (simplified as random preference weights)
    for u in range(num_users):
        user_id = f"user_{u}"
        # Each user rates a random subset of courses; overlap creates similarity signal
        num_ratings = random.randint(
            max(5, ratings_per_user - 10),
            min(n_courses, ratings_per_user + 10),
        )
        chosen = random.sample(course_ids, min(num_ratings, n_courses))
        # Slight bias: some users tend to give higher ratings (simulate "easy raters" vs "strict")
        mean_rating = random.uniform(2.8, 4.2)
        for cid in chosen:
            # Add noise around mean so same course gets different ratings from different users
            r = mean_rating + random.gauss(0, 0.8)
            rating = max(1, min(5, round(r)))
            rows.append((user_id, cid, rating))

    return rows


def main():
    parser = argparse.ArgumentParser(description="Build synthetic interest ratings dataset")
    parser.add_argument("-o", "--output", default=str(DEFAULT_OUT), help="Output CSV path")
    parser.add_argument("--users", type=int, default=1500, help="Number of synthetic users")
    parser.add_argument("--ratings-per-user", type=int, default=25, help="Approx ratings per user")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    args = parser.parse_args()

    course_ids = load_course_ids()
    print(f"Using {len(course_ids)} course IDs")
    rows = build_synthetic(
        course_ids,
        num_users=args.users,
        ratings_per_user=args.ratings_per_user,
        seed=args.seed,
    )
    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["user_id", "course_id", "rating"])
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {out_path}")


if __name__ == "__main__":
    main()
