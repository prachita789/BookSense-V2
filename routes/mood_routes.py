import json

from flask import Blueprint, render_template, request, session

from extensions import mysql
from ml.mood_recommender import MOOD_GENRES, rank_mood_books

mood_bp = Blueprint("mood", __name__)


@mood_bp.get("/mood")
def mood():

    selected = request.args.get("mood", "").strip().capitalize()

    tags = MOOD_GENRES.get(selected)
    books = []

    if tags:

        with mysql.connection.cursor() as cur:

            cur.execute(
                """
                SELECT
                    b.goodreads_id,
                    b.title,
                    b.authors,
                    b.image,
                    b.description,
                    b.genres,
                    b.ratings_count,
                    b.goodreads_rating AS rating,
                    w.status AS shelf_status

                FROM booksense_v2.goodreads_books b

                LEFT JOIN booksense_v2.user_books w
                    ON w.goodreads_id = b.goodreads_id
                    AND w.user_id = %s

                WHERE JSON_OVERLAPS(b.genres, %s)

                ORDER BY b.ratings_count DESC, b.goodreads_id

                LIMIT 200
                """,
                (session.get("user_id"), json.dumps(tags)),
            )

            books = rank_mood_books(
                cur.fetchall(),
                selected,
                limit=20
            )

    return render_template(
        "mood.html",
        moods=MOOD_GENRES,
        selected=selected,
        books=books
    )