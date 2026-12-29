from secrets import compare_digest, token_urlsafe

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from MySQLdb import Error

from extensions import mysql
from utils.author_utils import format_authors

wishlist_bp = Blueprint("wishlist", __name__)

STATUSES = ("Want to Read", "Currently Reading", "Read", "Abandoned")


@wishlist_bp.app_template_global()
def wishlist_token():

    if "_wishlist_token" not in session:
        session["_wishlist_token"] = token_urlsafe(32)

    return session["_wishlist_token"]


@wishlist_bp.before_request
def protect_wishlist():

    if not session.get("user_id"):
        return redirect(url_for("auth.login"))

    if request.method == "POST":

        token = request.form.get("token", "")

        if (
            not token
            or not token.isascii()
            or not compare_digest(token, session.get("_wishlist_token", ""))
        ):
            abort(403)


@wishlist_bp.get("/wishlist")
def wishlist():

    with mysql.connection.cursor() as cur:

        cur.execute(
            """
            SELECT
                b.goodreads_id,
                b.title,
                b.authors,
                b.image,
                b.pages,
                b.goodreads_rating AS rating,
                w.status
            FROM booksense_v2.user_books w
            JOIN booksense_v2.goodreads_books b
                ON b.goodreads_id = w.goodreads_id
            WHERE w.user_id = %s
            ORDER BY w.added_at DESC, w.id DESC
        """,
            (session["user_id"],),
        )

        books = cur.fetchall()

    for book in books:
        book["authors"] = format_authors(book["authors"])

    return render_template("wishlist.html", books=books, statuses=STATUSES)


@wishlist_bp.post("/wishlist/<int:goodreads_id>")
def change(goodreads_id):

    action = request.form.get("action")
    status = request.form.get("status")

    if action not in ("save", "update", "remove"):
        abort(400)

    if action == "update" and status not in STATUSES:
        abort(400)

    if not 0 < goodreads_id < 2**63:
        abort(404)

    key = (session["user_id"], goodreads_id)
    db = mysql.connection

    try:

        db.begin()

        with db.cursor() as cur:

            if action == "save":

                cur.execute(
                    """
                    INSERT INTO booksense_v2.user_books
                        (user_id, goodreads_id)
                    SELECT %s, goodreads_id
                    FROM booksense_v2.goodreads_books
                    WHERE goodreads_id = %s
                """,
                    key,
                )

                if not cur.rowcount:
                    db.rollback()
                    abort(404)

                message = "Saved to your wishlist."

            elif action == "remove":

                cur.execute(
                    """
                    DELETE FROM booksense_v2.user_books
                    WHERE user_id = %s
                      AND goodreads_id = %s
                """,
                    key,
                )

                message = "Book removed." if cur.rowcount else "Already removed."

            else:

                # Update reading status
                cur.execute(
                    """
                    UPDATE booksense_v2.user_books

                    SET started_at = CASE

                        WHEN %s = 'Want to Read'
                            THEN NULL

                        WHEN %s = 'Currently Reading'
                            AND (
                                status = 'Read'
                                OR started_at IS NULL
                            )
                            THEN NOW()

                        WHEN status = 'Read'
                            THEN NULL

                        ELSE started_at

                    END,

                    completed_at = CASE

                        WHEN %s = 'Read'
                            THEN NOW()

                        ELSE NULL

                    END,

                    status = %s

                    WHERE user_id = %s
                        AND goodreads_id = %s
                        AND status <> %s
                    """,
                    (
                        status,
                        status,
                        status,
                        status,
                        *key,
                        status,
                    ),
                )

                changed = cur.rowcount > 0

                # Record completed books
                if changed and status == "Read":

                    cur.execute(
                        """
                        INSERT INTO booksense_v2.reading_history
                        (
                            user_id,
                            goodreads_id,
                            started_at,
                            completed_at
                        )

                        SELECT
                            user_id,
                            goodreads_id,
                            started_at,
                            completed_at

                        FROM booksense_v2.user_books

                        WHERE user_id = %s
                            AND goodreads_id = %s
                        """,
                        key,
                    )

                message = (
                    "Status updated."
                    if changed
                    else "No change."
                )
        db.commit()
        flash(message, "success")

    except Error as exc:

        db.rollback()

        if action == "save" and exc.args[0] == 1062:

            flash("Already in your wishlist.", "success")

        else:

            current_app.logger.error("Wishlist database error %s", exc.args[0])

            flash("Could not save this change. Please try again.", "danger")

            return redirect(
                url_for("catalogue.book_detail", goodreads_id=goodreads_id), 303
            )

    # Return to Dashboard after marking a book as read
    if (
        action == "update"
        and status == "Read"
        and request.form.get("source") == "dashboard"
    ):
        return redirect(url_for("recommendations.dashboard"), 303)

    return redirect(url_for("wishlist.wishlist"), 303)
