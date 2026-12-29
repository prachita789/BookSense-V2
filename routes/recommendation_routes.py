from secrets import compare_digest, token_urlsafe

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from MySQLdb import Error

from extensions import mysql
from ml.hybrid import get_personalized_books
from utils.author_utils import format_authors

recommendations = Blueprint("recommendations", __name__)


def get_popular_books(cur, user_id):

    cur.execute(
        """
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

          AND NOT EXISTS (
              SELECT 1 FROM booksense_v2.user_preferences p
              WHERE p.user_id = %s
              AND p.preference_type = 'preferred_book'
              AND p.preference_value = CAST(b.goodreads_id AS CHAR)
          )

        ORDER BY b.ratings_count DESC, b.goodreads_id
        LIMIT 8
    """,
        (user_id, user_id, user_id),
    )

    return cur.fetchall()


@recommendations.get("/dashboard")
def dashboard():

    user_id = session.get("user_id")

    if not user_id:
        return redirect(url_for("auth.login"))

    with mysql.connection.cursor() as cur:

        # Dashboard statistics
        cur.execute(
            """
            SELECT

                (SELECT COUNT(*)
                 FROM booksense_v2.user_ratings
                 WHERE user_id = %s
                ) AS ratings_count,

                (SELECT COUNT(*)
                 FROM booksense_v2.user_books
                 WHERE user_id = %s
                ) AS wishlist_count,

                YEAR(CURDATE()) AS goal_year,

                (SELECT target_books
                 FROM booksense_v2.reading_goals
                 WHERE user_id = %s
                   AND goal_year = YEAR(CURDATE())
                ) AS target_books,

                (SELECT COUNT(*)
                 FROM booksense_v2.reading_history
                 WHERE user_id = %s
                   AND completed_at >= MAKEDATE(
                       YEAR(CURDATE()), 1
                   )
                   AND completed_at < MAKEDATE(
                       YEAR(CURDATE()) + 1, 1
                   )
                ) AS finished

            """,
            (user_id,) * 4,
        )

        stats = cur.fetchone()

        # Generate goal form protection token
        if "_goal_token" not in session:
            session["_goal_token"] = token_urlsafe(32)

        # Calculate reading progress
        target = stats["target_books"]

        if target:

            stats["remaining"] = max(0, target - stats["finished"])

            stats["percent"] = min(100, stats["finished"] * 100 // target)
        # Currently reading books
        cur.execute(
            """
            SELECT
                b.goodreads_id,
                b.title,
                b.authors,
                b.image,
                w.started_at

            FROM booksense_v2.user_books w

            JOIN booksense_v2.goodreads_books b
                ON b.goodreads_id = w.goodreads_id

            WHERE w.user_id = %s
              AND w.status = 'Currently Reading'

            ORDER BY w.started_at DESC, w.id DESC
        """,
            (user_id,),
        )

        reading = cur.fetchall()

        for book in reading:
            book["authors"] = format_authors(book["authors"])

        # Personalized recommendations
        books = get_personalized_books(cur, user_id)

        personalized = bool(books)

        # Fallback for readers without sufficient preferences
        if not personalized:
            books = get_popular_books(cur, user_id)

    for book in books:
        book["authors"] = format_authors(book["authors"])

    return render_template(
        "dashboard.html",
        reading=reading,
        recommended_books=books,
        personalized=personalized,
        **stats,
    )


# ==========================================
# Create or update annual reading goal
# ==========================================


@recommendations.post("/dashboard/goal")
def save_goal():

    user_id = session.get("user_id")

    if not user_id:
        return redirect(url_for("auth.login"), 303)

    def back(message, category="danger"):

        flash(message, category)

        return redirect(url_for("recommendations.dashboard", _anchor="goal"), 303)

    # Validate form token
    token = request.form.get("token", "")

    if (
        not token
        or not token.isascii()
        or not compare_digest(token, session.get("_goal_token", ""))
    ):
        return back("Refresh the Dashboard and try again.")

    # Retrieve reading target
    raw = request.form.get("target_books", "").strip()

    # Validate target
    if not (
        raw.isascii() and raw.isdigit() and len(raw) <= 5 and 1 <= int(raw) <= 65535
    ):
        return back("Enter a whole number from 1 to 65,535.")

    target = int(raw)

    db = mysql.connection

    try:

        with db.cursor() as cur:

            # Retrieve current year
            cur.execute("SELECT YEAR(CURDATE()) AS goal_year")

            year = cur.fetchone()["goal_year"]

            # Prevent outdated forms saving next year's goal
            if request.form.get("goal_year") != str(year):

                return back("The year has changed. Set your new goal.", "warning")

            # Create or update goal
            cur.execute(
                """
                INSERT INTO booksense_v2.reading_goals
                    (user_id, goal_year, target_books)
                VALUES (%s, %s, %s)

                ON DUPLICATE KEY UPDATE
                    target_books = %s
                """,
                (user_id, year, target, target),
            )

        db.commit()

    except Error:

        db.rollback()

        return back("Could not save your reading goal. Please try again.")

    return back(f"Your {year} reading goal is saved.", "success")
