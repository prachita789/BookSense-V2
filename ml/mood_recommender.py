import json
from collections import Counter

from ml.book_recommender import COLLECTION, SERIES_BUNDLE
from utils.author_utils import author_key, format_authors


MOOD_GENRES = {
    "Adventurous": (
        "Adventure", "Travel", "Survival"
    ),
    "Romantic": (
        "Romance", "Contemporary Romance", "Historical Romance"
    ),
    "Suspenseful": (
        "Mystery", "Thriller", "Suspense"
    ),
    "Imaginative": (
        "Fantasy", "Magic", "Science Fiction"
    ),
    "Lighthearted": (
        "Humor", "Comedy", "Comic Fantasy"
    ),
    "Thoughtful": (
        "Philosophy", "Psychology", "Literary Fiction"
    ),
    "Inspirational": (
        "Inspirational", "Self Help", "Personal Development"
    ),
    "Dark": (
        "Dark", "Horror", "Dark Fantasy", "Gothic"
    ),
}


def rank_mood_books(books, mood, limit=20):

    tags = MOOD_GENRES.get(mood)

    if not tags or limit <= 0:
        return []

    candidates = []

    for book in books:

        # Exclude collections and bundles
        if COLLECTION.search(book["title"]):
            continue

        if SERIES_BUNDLE.search(book.get("description") or ""):
            continue

        genres = set(
            json.loads(book["genres"] or "[]") or []
        )

        matches = [
            tag for tag in tags
            if tag in genres
        ]

        if matches:
            candidates.append({
                **book,
                "matched_genres": matches
            })

    # Rank by genre relevance and popularity
    candidates.sort(key=lambda b: (
        -len(b["matched_genres"]),
        -b["ratings_count"],
        b["goodreads_id"],
    ))

    seen = set()
    counts = Counter()
    results = []

    for book in candidates:

        author = author_key(book["authors"])
        key = (book["title"].strip().casefold(), author)

        if key in seen or (author and counts[author] >= 2):
            continue

        seen.add(key)
        counts[author] += 1

        book["authors"] = format_authors(book["authors"])

        results.append(book)

        if len(results) == limit:
            break

    return results