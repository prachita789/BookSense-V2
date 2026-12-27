import json

from flask import Blueprint, render_template, request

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

            cur.execute("""
                SELECT
                    goodreads_id,
                    title,
                    authors,
                    image,
                    description,
                    genres,
                    ratings_count,
                    goodreads_rating AS rating

                FROM booksense_v2.goodreads_books

                WHERE JSON_OVERLAPS(genres, %s)

                ORDER BY ratings_count DESC, goodreads_id

                LIMIT 200
            """, (json.dumps(tags),))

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