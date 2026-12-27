from flask import current_app


def get_personalized_books(cur, user_id, limit=8):

    model = current_app.extensions.get("books")

    if model is None or limit <= 0:
        return []

    # Load reading preferences
    cur.execute("""
        SELECT preference_type, preference_value
        FROM booksense_v2.user_preferences
        WHERE user_id = %s
          AND preference_type IN ('preferred_book', 'mood')
    """, (user_id,))

    preferred_ids = set()
    moods = set()

    for row in cur.fetchall():

        value = row["preference_value"].strip()

        if row["preference_type"] == "preferred_book":

            if value.isdecimal():
                preferred_ids.add(int(value))

        elif value:
            moods.add(value)

    # Load user ratings
    cur.execute("""
        SELECT goodreads_id, rating
        FROM booksense_v2.user_ratings
        WHERE user_id = %s
    """, (user_id,))

    ratings = {
        row["goodreads_id"]: row["rating"]
        for row in cur.fetchall()
    }

    # Load saved books
    cur.execute("""
        SELECT goodreads_id
        FROM booksense_v2.user_books
        WHERE user_id = %s
    """, (user_id,))

    saved_ids = {
        row["goodreads_id"]
        for row in cur.fetchall()
    }

    # Generate personalized recommendations
    ids = model.recommend_for_user(
        preferred_ids,
        ratings,
        moods,
        saved_ids,
        limit=limit
    )

    if not ids:
        return []

    placeholders = ", ".join(["%s"] * len(ids))

    cur.execute(f"""
        SELECT
            goodreads_id,
            title,
            authors,
            image,
            goodreads_rating AS rating,
            genres->>'$[0]' AS genre
        FROM booksense_v2.goodreads_books
        WHERE goodreads_id IN ({placeholders})
    """, tuple(ids))

    # Preserve recommendation ranking
    by_id = {
        row["goodreads_id"]: row
        for row in cur.fetchall()
    }

    return [
        by_id[gid]
        for gid in ids
        if gid in by_id
    ]