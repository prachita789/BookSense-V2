import json

import pytest

from ml.book_recommender import BookRecommender


@pytest.fixture(scope="module")
def model():

    # ID, description, genres, pages, rating
    rows = [
        (1, "dragons magic", ["Fantasy"], 200, 4.0),
        (2, "dragons magic castle", ["Fantasy"], 300, 4.5),
        (3, "dragons ghosts", ["Fantasy", "Horror"], 250, 3.5),
        (4, "detective clues", ["Mystery"], 180, 4.2),
        (5, "detective clues theft", ["Mystery"], 220, 4.6),
        (6, "forest fairies", ["Fantasy"], None, 4.3),
    ]

    return BookRecommender([
        {
            "goodreads_id": gid,
            "title": f"Book {gid}",
            "authors": f"Author {gid}",
            "description": text,
            "genres": json.dumps(genres),
            "pages": pages,
            "goodreads_rating": rating,
        }
        for gid, text, genres, pages, rating in rows
    ])


def test_similar_books(model):

    results = model.recommend(1)

    assert results[0] == 2
    assert 1 not in results
    assert model.recommend(1, limit=1) == [2]


def test_unknown_book(model):

    assert model.recommend(999) == []


def test_exclude_known_books(model):

    results = model.recommend_for_user(
        preferred_ids=[1],
        ratings={2: 5},
        moods=[],
        saved_ids={3}
    )

    assert results == [6]


def test_rating_changes_recommendations(model):

    liked = model.recommend_for_user(
        [4], {1: 5}, [], set()
    )

    disliked = model.recommend_for_user(
        [4], {1: 1}, [], set()
    )

    assert 2 in liked
    assert 2 not in disliked
    assert 5 in disliked


def test_mood_only(model):

    results = model.recommend_for_user(
        [], {}, ["Mystery"], set()
    )

    assert sorted(results) == [4, 5]


@pytest.mark.parametrize("query, expected", [
    ("fantasy under 300 pages", [1, 3]),
    ("fantasy up to 300 pages", [1, 2, 3]),
    ("fantasy rated at least 4", [1, 2, 6]),
    ("fantasy rated above 4", [2, 6]),
    ("fantasy involving dragons without horror", [1, 2]),
])
def test_finder_filters(model, query, expected):

    assert sorted(model.find_books(query)) == expected