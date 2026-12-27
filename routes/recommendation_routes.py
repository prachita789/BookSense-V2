from flask import Blueprint, redirect, render_template, session, url_for

from extensions import mysql
from utils.author_utils import format_authors

recommendations = Blueprint("recommendations", __name__)


@recommendations.get("/dashboard")
def dashboard():
    user_id = session.get("user_id")

    if not user_id:
        return redirect(url_for("auth.login"))

    with mysql.connection.cursor() as cur:

        # Reading statistics
        cur.execute("""
            SELECT
                (SELECT COUNT(*) FROM booksense_v2.user_ratings
                 WHERE user_id = %s) AS ratings_count,

                (SELECT COUNT(*) FROM booksense_v2.user_books
                 WHERE user_id = %s) AS wishlist_count
        """, (user_id, user_id))

        stats = cur.fetchone()

        # Popular books excluding saved and rated books
        cur.execute("""
            SELECT
                b.goodreads_id,
                b.title,
                b.authors,
                b.image,
                b.goodreads_rating AS rating,
                b.genres->>'$[0]' AS genre
            FROM booksense_v2.goodreads_books b
            WHERE b.goodreads_rating IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM booksense_v2.user_books w
                  WHERE w.user_id = %s
                  AND w.goodreads_id = b.goodreads_id
              )
              AND NOT EXISTS (
                  SELECT 1 FROM booksense_v2.user_ratings r
                  WHERE r.user_id = %s
                  AND r.goodreads_id = b.goodreads_id
              )
            ORDER BY b.ratings_count DESC, b.goodreads_id
            LIMIT 8
        """, (user_id, user_id))

        books = cur.fetchall()

    for book in books:
        book["authors"] = format_authors(book["authors"])

    return render_template(
        "dashboard.html",
        recommended_books=books,
        **stats
    )