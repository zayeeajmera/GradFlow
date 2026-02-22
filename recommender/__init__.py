"""
Interest-based course recommender: recommend courses using ratings from similar users.
"""
from .recommender import load_ratings, recommend

__all__ = ["load_ratings", "recommend"]
