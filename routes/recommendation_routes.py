from flask import Blueprint, render_template, session, redirect, url_for

from extensions import mysql
from ml.hybrid import get_hybrid_recommendations
from utils.book_utils import prepare_books, clean_genre


recommendations = Blueprint("recommendations", __name__)


@recommendations.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("auth.login"))

    user_id = session["user_id"]
    cur = mysql.connection.cursor()

    # --- STATS ---
    cur.execute("""
        SELECT COUNT(*) AS total
        FROM ratings
        WHERE user_id = %s 
    """, (user_id,))
    ratings_count = cur.fetchone()["total"]

    cur.execute("""
        SELECT COUNT(*) AS total
        FROM booksense_v2.user_books
        WHERE user_id = %s
    """, (user_id,))
    wishlist_count = cur.fetchone()["total"]

    # --- HYBRID RECOMMENDATIONS ---
    recommended_books = get_hybrid_recommendations(user_id)

    if not recommended_books:
        cur.execute("""
            SELECT
                b.id,
                b.title AS display_title,
                b.authors,
                b.image,
                b.categories,
                COALESCE(ra.avg_rating, 0)    AS avg_rating,
                COALESCE(ra.ratings_count, 0) AS ratings_count
            FROM books b
            LEFT JOIN (
                SELECT book_id, AVG(rating) AS avg_rating, COUNT(review_id) AS ratings_count
                FROM reviews GROUP BY book_id
            ) ra ON ra.book_id = b.id
            WHERE ra.avg_rating IS NOT NULL
            ORDER BY ra.avg_rating DESC, ra.ratings_count DESC
            LIMIT 8
        """)
        recommended_books = cur.fetchall()

    recommended_books = prepare_books(recommended_books)

    for b in recommended_books:
        b["display_genre"]  = clean_genre(b.get("categories", ""))
        b["display_rating"] = round(float(b.get("avg_rating") or 0), 1)

    cur.close()

    return render_template(
        "dashboard.html",
        ratings_count=ratings_count,
        wishlist_count=wishlist_count,
        recommended_books=recommended_books,
    )
