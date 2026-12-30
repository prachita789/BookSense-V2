import json
import re
from ml.mood_recommender import MOOD_GENRES
from secrets import compare_digest, token_urlsafe
from flask import flash, redirect, url_for
from MySQLdb import Error
from functools import lru_cache
from flask import Blueprint, abort, current_app, render_template, request, session
from extensions import mysql
from ml.description_cleaner import format_description
from utils.author_utils import format_authors

catalogue = Blueprint("catalogue", __name__)


@catalogue.get("/api/catalogue")
def search_catalogue():
    return find_books(request.args)


def find_books(args, *, preview=False):
    q = args.get("q", args.get("search", "")).strip()
    language = args.get("language", "").strip()
    genre = args.get("genre", "").strip()

    # Validate numeric filters
    try:
        page = int(args.get("page", 1))
        rating = float(args.get("min_rating") or 0)
        pages = int(args.get("max_pages") or 0)

    except ValueError:
        return {"error": "Use numbers for page, min_rating and max_pages"}, 400

    if not 1 <= page <= 100000 or not 0 <= rating <= 5 or not 0 <= pages <= 100000:
        return {"error": "Invalid page, min_rating or max_pages"}, 400

    where = []
    params = []

    # Search by title or author
    if q:
        where.append("(LOCATE(%s, title) > 0 OR LOCATE(%s, authors) > 0)")
        params.extend([q, q])

    # Language filter
    if language:
        where.append("language = %s")
        params.append(language)

    # Genre filter
    if genre:
        where.append("JSON_CONTAINS(genres, JSON_QUOTE(%s))")
        params.append(genre)

    # Minimum rating
    if rating:
        where.append("goodreads_rating >= %s")
        params.append(rating)

    # Maximum pages
    if pages:
        where.append("pages BETWEEN 1 AND %s")
        params.append(pages)

    # Build database query
    sql = " FROM booksense_v2.goodreads_books"

    if where:
        sql += " WHERE " + " AND ".join(where)

    # Pagination
    size = 20

    with mysql.connection.cursor() as cur:

        cur.execute("SELECT COUNT(*) AS total" + sql, params)

        total = cur.fetchone()["total"]
        total_pages = (total + size - 1) // size
        page = max(1, min(page, total_pages))

        order = {
            "title": "title ASC",
            "rating": "goodreads_rating DESC, ratings_count DESC",
        }.get(args.get("sort"), "ratings_count DESC")

        extra = ", description" if preview else ""

        cur.execute(
            f"""
            SELECT
                goodreads_id,
                title,
                authors,
                language,
                genres,
                pages,
                image,
                CAST(goodreads_rating AS DOUBLE) AS rating,
                ratings_count{extra}
            {sql}
            ORDER BY {order}, goodreads_id
            LIMIT %s OFFSET %s
        """,
            params + [size, (page - 1) * size],
        )
        books = cur.fetchall()

    # Convert JSON genres into Python lists
    for book in books:

        book["genres"] = json.loads(book["genres"] or "[]")

        if preview:

            book["authors"] = format_authors(book["authors"])

            book["description"] = format_description(book["description"])

    return {
        "books": books,
        "total": total,
        "page": page,
        "total_pages": total_pages,
    }


@lru_cache(maxsize=1)
def filter_options():

    with mysql.connection.cursor() as cur:

        cur.execute("""
            SELECT DISTINCT language
            FROM booksense_v2.goodreads_books
            WHERE language IS NOT NULL
            ORDER BY language
        """)

        languages = [row["language"] for row in cur.fetchall()]

        cur.execute("""
            SELECT DISTINCT j.genre
            FROM booksense_v2.goodreads_books AS b
            CROSS JOIN JSON_TABLE(
                b.genres, '$[*]'
                COLUMNS (
                    genre VARCHAR(255) PATH '$'
                )
            ) AS j
            WHERE j.genre <> ''
            ORDER BY j.genre
        """)

        genres = [row["genre"] for row in cur.fetchall()]

    return {"genre": genres, "language": languages}


@catalogue.get("/browse")
def browse():

    # AI Book Finder mode
    if "finder" in request.args:

        query = request.args["finder"].strip()

        result = finder_results(query, preview=True) if query else {
            "books": [],
            "total": 0,
            "page": 1,
            "total_pages": 0,
        }

        if isinstance(result, tuple):

            error, status = result

            return (
                render_template(
                    "catalogue.html",
                    filters={"finder": query[:250]},
                    books=[],
                    total=0,
                    page=1,
                    total_pages=0,
                    saved_ids=set(),
                    finder_error=error["error"],
                ),
                status,
            )
    # Normal browse mode
    else:

        result = find_books(request.args, preview=True)

    if isinstance(result, tuple):
        abort(400, description=result[0]["error"])

    # Retrieve saved books for the current page
    saved_ids = set()

    if session.get("user_id") and result["books"]:

        book_ids = [book["goodreads_id"] for book in result["books"]]

        placeholders = ", ".join(["%s"] * len(book_ids))

        with mysql.connection.cursor() as cur:

            cur.execute(
                f"""
                SELECT goodreads_id
                FROM booksense_v2.user_books
                WHERE user_id = %s
                AND goodreads_id IN ({placeholders})
                """,
                [session["user_id"], *book_ids],
            )

            saved_ids = {row["goodreads_id"] for row in cur.fetchall()}

    return render_template(
        "catalogue.html",
        options={} if "finder" in request.args else filter_options(),
        filters=browse_filters(),
        saved_ids=saved_ids,
        **result,
    )


def browse_filters():
    if "finder" in request.args:
        return {"finder": request.args["finder"].strip()}
    keys = ("q", "search", "genre", "language", "min_rating", "max_pages", "sort")

    return {key: request.args[key] for key in keys if request.args.get(key)}


def detail_filters():

    mood = request.args.get("mood", "").strip().capitalize()

    if mood in MOOD_GENRES:
        return {"mood": mood}

    source = request.args.get("source")

    if source in ("dashboard", "wishlist", "profile", "home"):
        return {"source": source}

    return browse_filters()


@catalogue.get("/catalogue/<int:goodreads_id>")
def book_detail(goodreads_id):

    with mysql.connection.cursor() as cur:

        cur.execute(
            """
            SELECT
                b.goodreads_id,
                b.title,
                b.authors,
                b.image,
                b.description,
                b.language,
                b.pages,
                b.genres,
                b.isbn13,
                b.goodreads_rating AS rating,
                b.ratings_count,
                w.status AS shelf_status,
                r.rating AS user_rating,

                (SELECT COUNT(*)
                 FROM booksense_v2.user_ratings u
                 WHERE u.goodreads_id = b.goodreads_id)
                 AS community_count,

                (SELECT AVG(u.rating)
                 FROM booksense_v2.user_ratings u
                 WHERE u.goodreads_id = b.goodreads_id)
                 AS community_average
            FROM booksense_v2.goodreads_books b

            LEFT JOIN booksense_v2.user_books w
                ON w.goodreads_id = b.goodreads_id
                AND w.user_id = %s

            LEFT JOIN booksense_v2.user_ratings r
                ON r.goodreads_id = b.goodreads_id
                AND r.user_id = %s

            WHERE b.goodreads_id = %s
        """,
            (session.get("user_id"), session.get("user_id"), goodreads_id),
        )

        book = cur.fetchone()
    if book is None:
        abort(404)

    book["genres"] = json.loads(book["genres"] or "[]") or []

    book["authors"] = format_authors(book["authors"])

    book["description"] = format_description(book["description"])

    page = request.args.get("page", 1, type=int)

    if not 1 <= page <= 100000:
        page = 1

    return render_template(
        "catalogue_detail.html",
        book=book,
        similar=similar_books(goodreads_id),
        page=page,
        filters=detail_filters(),
    )


def similar_books(goodreads_id):

    model = current_app.extensions.get("books")

    if model is None:
        return []

    # Get five recommended Goodreads IDs
    ids = model.recommend(goodreads_id, limit=5)

    if not ids:
        return []

    # Prepare parameterized SQL placeholders
    placeholders = ", ".join(["%s"] * len(ids))

    with mysql.connection.cursor() as cur:

        cur.execute(
            f"""
        SELECT
        b.goodreads_id,
        b.title,
        b.authors,
        b.image,
        b.goodreads_rating AS rating,
        w.status AS shelf_status

        FROM booksense_v2.goodreads_books b

        LEFT JOIN booksense_v2.user_books w
        ON w.goodreads_id = b.goodreads_id
        AND w.user_id = %s

        WHERE b.goodreads_id IN ({placeholders})
        """,
            (session.get("user_id"), *ids),
        )

        by_id = {row["goodreads_id"]: row for row in cur.fetchall()}

        # Attach an explanation to each recommended book
    results = []

    for gid in ids:

        if gid not in by_id:
            continue

        item = by_id[gid]
        item["authors"] = format_authors(item["authors"])

        item["reason"] = model.explain(goodreads_id, gid)

        results.append(item)

    return results


@catalogue.app_template_global()
def rating_token():

    if "_rating_token" not in session:
        session["_rating_token"] = token_urlsafe(32)

    return session["_rating_token"]


@catalogue.post("/catalogue/<int:goodreads_id>/rating")
def change_rating(goodreads_id):

    user_id = session.get("user_id")

    if not user_id:
        return redirect(url_for("auth.login"), 303)

    # Validate form token
    token = request.form.get("token", "")
    expected = session.get("_rating_token", "")

    if not expected or not token.isascii() or not compare_digest(token, expected):
        abort(403)

    if not 0 < goodreads_id < 2**63:
        abort(404)

    action = request.form.get("action")
    rating = request.form.get("rating", "").strip()

    if action not in ("save", "remove"):
        abort(400)

    # Allow ratings from 1 to 5 in half-star increments
    if action == "save" and not re.fullmatch(r"[1-4](?:\.[05])?|5(?:\.0)?", rating):
        abort(400)

    db = mysql.connection

    try:

        with db.cursor() as cur:

            # Verify book exists
            cur.execute(
                """
                SELECT 1
                FROM booksense_v2.goodreads_books
                WHERE goodreads_id = %s
            """,
                (goodreads_id,),
            )

            if cur.fetchone() is None:
                db.rollback()
                abort(404)

            if action == "save":

                cur.execute(
                    """
                    INSERT INTO booksense_v2.user_ratings
                        (user_id, goodreads_id, rating)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE rating = %s
                """,
                    (user_id, goodreads_id, rating, rating),
                )

                message = "Your rating has been saved."

            else:

                cur.execute(
                    """
                    DELETE FROM booksense_v2.user_ratings
                    WHERE user_id = %s
                    AND goodreads_id = %s
                """,
                    (user_id, goodreads_id),
                )

                message = "Your rating has been removed."

        db.commit()
        flash(message, "success")

    except Error:

        db.rollback()

        flash("Could not change your rating. Please try again.", "danger")

    return redirect(
        url_for(
            "catalogue.book_detail",
            goodreads_id=goodreads_id,
            page=request.args.get("page", 1, type=int),
            **detail_filters(),
        ),
        303,
    )


# ==========================================
# AI Book Finder API
# ==========================================


@catalogue.get("/api/finder")
def book_finder():

    return finder_results(request.args.get("q", "").strip())


# ==========================================
# Shared AI search logic
# ==========================================

def rated_language_ids(query, max_books):

    text = " ".join(query.casefold().split())

    text = re.sub(
        r"\b(?:top|highest|best)[ -]rated\b",
        "top",
        text,
    )
    # Normalize language-based requests
    text = re.sub(
        r"\b(hindi|english) (books?)\b(?=[.!?]?$)",
        r"\2 in \1",
        text,
    )
    match = re.fullmatch(
        r"(?:please )?(?:give me |show me |find |recommend )?"
        r"(?:the )?(?:top (\d+)(?: rated)?|(\d+) top) "
        r"books? in ([\w -]+)[.!?]?",
        text,
    )

    if not match:
        return None

    count = int(match[1] or match[2])

    if count < 1:
        raise ValueError("Please request at least one book.")

    language = match[3].strip()

    names = {
        "hindi": ("hindi", "hi", "hin", "हिन्दी", "हिंदी"),
        "english": ("english", "en", "eng"),
    }.get(language, (language,))

    marks = ", ".join(["%s"] * len(names))

    with mysql.connection.cursor() as cur:

        cur.execute(
            f"""
            SELECT goodreads_id

            FROM booksense_v2.goodreads_books

            WHERE LOWER(TRIM(language)) IN ({marks})
              AND goodreads_rating IS NOT NULL
              AND ratings_count > 0

            ORDER BY
                goodreads_rating DESC,
                ratings_count DESC,
                goodreads_id

            LIMIT %s
            """,
            (*names, min(count, max_books)),
        )

        return [
            row["goodreads_id"]
            for row in cur.fetchall()
        ]

def finder_results(query, *, preview=False):

    if not 1 <= len(query) <= 250:

        return {"error": "Enter 1 to 250 characters."}, 400

    model = current_app.extensions.get("books")

    if model is None:

        return {"error": "The catalogue is unavailable."}, 503

    try:

        # Handle top-rated books by language
        ranked = rated_language_ids(
            query,
            len(model.ids),
        )

        # Continue normal ML search
        if ranked is None:

            ranked = model.find_books(
                query,
                limit=len(model.ids),
            )

    except ValueError as exc:

        return {"error": str(exc)}, 400

    # Pagination
    size = 12

    total = len(ranked)

    pages = (total + size - 1) // size

    page = request.args.get("page", 1, type=int)

    page = max(1, min(page, pages))

    start = (page - 1) * size

    # Fetch only the current page
    ids = ranked[start:start + size]

    paging = {
        "total": total,
        "page": page,
        "total_pages": pages,
        "first": start + 1 if total else 0,
        "last": start + len(ids),
    }

    if not ids:

        return {"books": [], **paging}

    # Additional information for preview modal
    extra = ", language, genres, description" if preview else ""

    marks = ", ".join(["%s"] * len(ids))

    with mysql.connection.cursor() as cur:

        cur.execute(
            f"""
            SELECT
                goodreads_id,
                title,
                authors,
                image,
                pages,
                CAST(goodreads_rating AS DOUBLE) AS rating
                {extra}

            FROM booksense_v2.goodreads_books

            WHERE goodreads_id IN ({marks})
            """,
            tuple(ids),
        )

        rows = {row["goodreads_id"]: row for row in cur.fetchall()}

    # Preserve recommendation ranking
    books = [rows[gid] for gid in ids if gid in rows]

    for book in books:

        book["authors"] = format_authors(book["authors"])

        if preview:

            book["genres"] = json.loads(book["genres"] or "[]") or []

            book["description"] = format_description(book["description"])

    return {"books": books, **paging}
