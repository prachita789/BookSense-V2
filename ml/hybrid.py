from collections import defaultdict

from extensions import mysql
import extensions

W_CONTENT    = 0.40
W_MOOD       = 0.20
W_RATING     = 0.20
W_POPULARITY = 0.20

POPULARITY_FLOOR = 10  # lower floor for Amazon dataset (fewer reviews per book)

# Subquery reused across all book fetches
_RATINGS_JOIN = """
    LEFT JOIN (
        SELECT book_id,
               AVG(rating)      AS avg_rating,
               COUNT(review_id) AS ratings_count
        FROM reviews
        GROUP BY book_id
    ) ra ON ra.book_id = b.id
"""


def _normalize_rating(r):
    if not r:
        return 0.0
    return min(max(float(r) / 5.0, 0.0), 1.0)


def _normalize_popularity(count):
    if not count or count < POPULARITY_FLOOR:
        return 0.0
    import math
    return min(math.log10(count) / 6.0, 1.0)


def _normalize_content(score, max_score):
    if not max_score:
        return 0.0
    return min(score / max_score, 1.0)


def _get_user_moods(cur, user_id):
    cur.execute("""
        SELECT preference_value
        FROM user_preferences
        WHERE user_id = %s AND preference_type = 'mood'
    """, (user_id,))
    return {row["preference_value"].lower() for row in cur.fetchall()}


def _mood_score(book, user_moods):
    """Return 1.0 if any user mood appears in the book's categories, else 0.0."""
    if not user_moods:
        return 0.0
    cats = (book.get("categories") or "").lower()
    return 1.0 if any(m in cats for m in user_moods) else 0.0


def _cold_start(cur, user_moods, top_n):
    """User has no ratings. Recommend by mood-matching categories + quality."""
    if not user_moods:
        return []

    conditions = " OR ".join(["LOWER(b.categories) LIKE %s"] * len(user_moods))
    mood_params = [f"%{m}%" for m in user_moods]

    cur.execute(f"""
        SELECT
            b.id, b.title, b.authors, b.categories, b.image,
            COALESCE(ra.avg_rating, 0)    AS avg_rating,
            COALESCE(ra.ratings_count, 0) AS ratings_count
        FROM books b
        {_RATINGS_JOIN}
        WHERE ({conditions})
          AND ra.avg_rating IS NOT NULL
        ORDER BY ra.avg_rating DESC, ra.ratings_count DESC
        LIMIT 200
    """, tuple(mood_params))

    candidates = cur.fetchall()

    seen, unique = set(), []
    for b in candidates:
        key = (b["title"] or "").split(":")[0].strip().lower()
        if key and key not in seen:
            seen.add(key)
            unique.append(b)

    for b in unique:
        rating_n = _normalize_rating(b.get("avg_rating"))
        pop_n    = _normalize_popularity(b.get("ratings_count"))
        b["hybrid_score"] = round(0.7 * rating_n + 0.3 * pop_n, 4)

    unique.sort(key=lambda x: x["hybrid_score"], reverse=True)
    return unique[:top_n]


def _fetch_books_by_ids(cur, ids):
    placeholders = ", ".join(["%s"] * len(ids))
    cur.execute(f"""
        SELECT
            b.id, b.title, b.authors, b.categories, b.image,
            COALESCE(ra.avg_rating, 0)    AS avg_rating,
            COALESCE(ra.ratings_count, 0) AS ratings_count
        FROM books b
        {_RATINGS_JOIN}
        WHERE b.id IN ({placeholders})
    """, tuple(ids))
    return {row["id"]: row for row in cur.fetchall()}


def get_hybrid_recommendations(user_id, top_n=8):
    cur = mysql.connection.cursor()

    user_moods = _get_user_moods(cur, user_id)

    cur.execute("""
        SELECT book_id, rating
        FROM ratings
        WHERE user_id = %s 
    """, (user_id,))
    rated_books = cur.fetchall()

    # ── COLD START ──────────────────────────────────────────────────────────
    if not rated_books:
        # Use onboarding book selections (stored in user_preferences)
        cur.execute("""
            SELECT preference_value AS book_id
            FROM user_preferences
            WHERE user_id = %s AND preference_type = 'preferred_book'
        """, (user_id,))
        selected_rows = cur.fetchall()

        if not selected_rows:
            result = _cold_start(cur, user_moods, top_n)
            cur.close()
            return result

        raw_scores = defaultdict(float)
        for row in selected_rows:
            try:
                bid = int(row["book_id"])
            except (ValueError, TypeError):
                continue
            for rec in extensions.content_recommender.recommend(bid, top_n=15):
                raw_scores[rec["id"]] += rec["score"]

        selected_ids = set()
        for row in selected_rows:
            try:
                selected_ids.add(int(row["book_id"]))
            except (ValueError, TypeError):
                pass

        candidates = [
            {"book_id": bid, "raw_content": s}
            for bid, s in raw_scores.items()
            if bid not in selected_ids
        ]

        if not candidates:
            result = _cold_start(cur, user_moods, top_n)
            cur.close()
            return result

        candidates.sort(key=lambda x: x["raw_content"], reverse=True)
        candidates = candidates[: top_n * 3]
        max_content = candidates[0]["raw_content"] or 1.0

        by_id = _fetch_books_by_ids(cur, [c["book_id"] for c in candidates])

        final = []
        for c in candidates:
            book = by_id.get(c["book_id"])
            if not book:
                continue

            content_n = _normalize_content(c["raw_content"], max_content)
            rating_n  = _normalize_rating(book.get("avg_rating"))
            pop_n     = _normalize_popularity(book.get("ratings_count"))
            mood_n    = _mood_score(book, user_moods)

            score = (W_CONTENT * content_n + W_MOOD * mood_n +
                     W_RATING * rating_n  + W_POPULARITY * pop_n)
            book["hybrid_score"] = round(score, 4)
            final.append(book)

        final.sort(key=lambda x: x["hybrid_score"], reverse=True)
        cur.close()
        return final[:top_n]

    # ── WARM USER ────────────────────────────────────────────────────────────
    raw_scores = defaultdict(float)
    for item in rated_books:
        for rec in extensions.content_recommender.recommend(item["book_id"], top_n=15):
            raw_scores[rec["id"]] += rec["score"] * item["rating"]

    rated_ids = {item["book_id"] for item in rated_books}
    candidates = [
        {"book_id": bid, "raw_content": s}
        for bid, s in raw_scores.items()
        if bid not in rated_ids
    ]

    if not candidates:
        cur.close()
        return _cold_start(cur, user_moods, top_n)

    candidates.sort(key=lambda x: x["raw_content"], reverse=True)
    candidates   = candidates[: top_n * 3]
    max_content  = candidates[0]["raw_content"] or 1.0

    by_id = _fetch_books_by_ids(cur, [c["book_id"] for c in candidates])

    final = []
    for c in candidates:
        book = by_id.get(c["book_id"])
        if not book:
            continue

        content_n = _normalize_content(c["raw_content"], max_content)
        rating_n  = _normalize_rating(book.get("avg_rating"))
        pop_n     = _normalize_popularity(book.get("ratings_count"))
        mood_n    = _mood_score(book, user_moods)

        score = (W_CONTENT * content_n + W_MOOD * mood_n +
                 W_RATING * rating_n  + W_POPULARITY * pop_n)
        book["hybrid_score"] = round(score, 4)
        final.append(book)

    final.sort(key=lambda x: x["hybrid_score"], reverse=True)
    cur.close()
    return final[:top_n]
