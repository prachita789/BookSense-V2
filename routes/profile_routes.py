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


profile_bp = Blueprint("profile", __name__)


# ==========================================
# Protect profile routes
# ==========================================

@profile_bp.before_request
def require_login():
    if not session.get("user_id"):
        return redirect(url_for("auth.login"))


# ==========================================
# Display user profile
# ==========================================

@profile_bp.get("/profile")
def index():

    user_id = session["user_id"]

    with mysql.connection.cursor() as cur:

        # Retrieve account information
        cur.execute(
            """
            SELECT name, email
            FROM booksense_v2.users
            WHERE id = %s
            """,
            (user_id,),
        )

        reader = cur.fetchone()

        if not reader:
            session.clear()
            return redirect(url_for("auth.login"))

        # Retrieve selected reading moods
        cur.execute(
            """
            SELECT preference_value AS mood
            FROM booksense_v2.user_preferences
            WHERE user_id = %s
              AND preference_type = 'mood'
            ORDER BY preference_value
            """,
            (user_id,),
        )

        moods = cur.fetchall()

        # Retrieve favourite books
        cur.execute(
            """
            SELECT b.goodreads_id, b.title, b.authors, b.image
            FROM booksense_v2.user_preferences p
            JOIN booksense_v2.goodreads_books b
              ON b.goodreads_id =
                 CAST(p.preference_value AS UNSIGNED)
            WHERE p.user_id = %s
              AND p.preference_type = 'preferred_book'
            ORDER BY b.title
            """,
            (user_id,),
        )

        books = cur.fetchall()

    # Generate form protection token
    if "_profile_token" not in session:
        session["_profile_token"] = token_urlsafe(32)

    return render_template(
        "profile.html",
        reader=reader,
        books=books,
        moods=moods,
        mood_options=MOOD_OPTIONS,
        token=session["_profile_token"],
    )


# ==========================================
# Update full name
# ==========================================

@profile_bp.post("/profile")
def update_name():

    token = request.form.get("token", "")

    # Validate form token
    if (
        not token
        or not token.isascii()
        or not compare_digest(
            token,
            session.get("_profile_token", "")
        )
    ):
        flash(
            "Please try again using the refreshed form.",
            "warning",
        )
        return redirect(url_for("profile.index"), 303)

    # Remove unnecessary whitespace
    name = " ".join(
        request.form.get("name", "").split()
    )

    # Validate name
    if not 1 <= len(name) <= 100:
        flash(
            "Enter a name between 1 and 100 characters.",
            "warning",
        )
        return redirect(url_for("profile.index"), 303)

    db = mysql.connection

    try:

        with db.cursor() as cur:

            cur.execute(
                """
                UPDATE booksense_v2.users
                SET name = %s
                WHERE id = %s
                """,
                (name, session["user_id"]),
            )

        db.commit()

    except Error as exc:
        db.rollback()

        code = exc.args[0] if exc.args else None

        if not isinstance(code, int):
            code = type(exc).__name__

        print("PROFILE UPDATE ERROR CODE:", code)

        flash(
            "Could not save your name. Please try again.",
            "danger",
        )

    else:
        session["user_name"] = name

        flash(
            "Your profile has been updated.",
            "success",
        )

    return redirect(url_for("profile.index"), 303)

# ==========================================
# Available reading moods
# ==========================================

MOOD_OPTIONS = (
    "Adventure",
    "Romance",
    "Fantasy",
    "Mystery",
    "Self Help",
    "Fiction",
    "Dark",
    "Inspirational",
    "Thoughtful",
)


# ==========================================
# Save reading preferences
# ==========================================

@profile_bp.post("/profile/preferences")
def save_preferences():

    user_id = session["user_id"]

    target = url_for(
        "profile.index",
        _anchor="preferences"
    )

    def fail(message):
        flash(message, "danger")
        return redirect(target, 303)

    # Validate form token
    token = request.form.get("token", "")

    if (
        not token
        or not token.isascii()
        or not compare_digest(
            token,
            session.get("_profile_token", "")
        )
    ):
        return fail("Please reopen the editor and try again.")

    # Retrieve selected preferences
    raw = request.form.get("book_ids", "")

    ids = [] if raw == "skip" else raw.split(",")

    moods = request.form.getlist("moods")

    # Validate number of books
    if ids and not 3 <= len(ids) <= 5:
        return fail(
            "Choose 3 to 5 favourite books or clear them all."
        )

    # Validate Goodreads IDs
    if len(set(ids)) != len(ids) or any(
        not (
            s.isascii()
            and s.isdecimal()
            and 1 <= len(s) <= 19
            and 0 < int(s) < 2**63
        )
        for s in ids
    ):
        return fail(
            "Please select different books from the catalogue."
        )

    # Validate reading moods
    if (
        not 2 <= len(moods) <= 3
        or len(set(moods)) != len(moods)
        or not set(moods).issubset(MOOD_OPTIONS)
    ):
        return fail("Choose 2 or 3 different reading moods.")

    # Prepare new preferences
    wanted = {
        ("preferred_book", book_id)
        for book_id in ids
    }

    wanted.update(
        ("mood", mood)
        for mood in moods
    )

    db = mysql.connection

    try:

        db.begin()

        with db.cursor() as cur:

            # Confirm selected books exist
            if ids:

                marks = ",".join(["%s"] * len(ids))

                cur.execute(
                    f"""
                    SELECT goodreads_id
                    FROM booksense_v2.goodreads_books
                    WHERE goodreads_id IN ({marks})
                    """,
                    tuple(map(int, ids)),
                )

                valid_ids = {
                    str(row["goodreads_id"])
                    for row in cur.fetchall()
                }

                if valid_ids != set(ids):
                    db.rollback()
                    return fail(
                        "A selected book is unavailable. Please choose again."
                    )

            # Retrieve existing preferences
            cur.execute(
                """
                SELECT preference_type, preference_value
                FROM booksense_v2.user_preferences
                WHERE user_id = %s
                  AND preference_type IN (
                      'preferred_book',
                      'mood'
                  )
                FOR UPDATE
                """,
                (user_id,),
            )

            saved = {
                (row["preference_type"], row["preference_value"])
                for row in cur.fetchall()
            }

            # Remove deselected preferences
            for kind, value in saved - wanted:

                cur.execute(
                    """
                    DELETE FROM booksense_v2.user_preferences
                    WHERE user_id = %s
                      AND preference_type = %s
                      AND preference_value = %s
                    """,
                    (user_id, kind, value),
                )

            # Insert newly selected preferences
            for kind, value in wanted - saved:

                cur.execute(
                    """
                    INSERT INTO booksense_v2.user_preferences
                    (user_id, preference_type, preference_value)
                    VALUES (%s, %s, %s)
                    """,
                    (user_id, kind, value),
                )

        db.commit()

    except Error as exc:

        db.rollback()

        code = exc.args[0] if exc.args else None

        print(
            "PREFERENCE SAVE ERROR:",
            code if isinstance(code, int) else "unknown"
        )

        return fail(
            "Could not save your preferences. Please try again."
        )

    flash("Reading preferences updated.", "success")

    return redirect(target, 303)