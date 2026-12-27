import json

from functools import lru_cache
from flask import (
    Blueprint, abort, current_app,
    render_template, request, session
)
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
        return {
            "error": "Use numbers for page, min_rating and max_pages"
        }, 400

    if (
        not 1 <= page <= 100000
        or not 0 <= rating <= 5
        or not 0 <= pages <= 100000
    ):
        return {
            "error": "Invalid page, min_rating or max_pages"
        }, 400

    where = []
    params = []

    # Search by title or author
    if q:
        where.append(
            "(LOCATE(%s, title) > 0 OR LOCATE(%s, authors) > 0)"
        )
        params.extend([q, q])

    # Language filter
    if language:
        where.append("language = %s")
        params.append(language)

    # Genre filter
    if genre:
        where.append(
            "JSON_CONTAINS(genres, JSON_QUOTE(%s))"
        )
        params.append(genre)

    # Minimum rating
    if rating:
        where.append("goodreads_rating >= %s")
        params.append(rating)

    # Maximum pages
    if pages:
        where.append("pages <= %s")
        params.append(pages)

    # Build database query
    sql = " FROM booksense_v2.goodreads_books"

    if where:
        sql += " WHERE " + " AND ".join(where)

    # Pagination
    size = 20

    with mysql.connection.cursor() as cur:

        cur.execute(
            "SELECT COUNT(*) AS total" + sql,
            params
        )

        total = cur.fetchone()["total"]

        order = {
            "title": "title ASC",
            "rating": "goodreads_rating DESC, ratings_count DESC",
        }.get(args.get("sort"), "ratings_count DESC")

        extra = ", description" if preview else ""

        cur.execute(f"""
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
        """, params + [size, (page - 1) * size])
        books = cur.fetchall()

    # Convert JSON genres into Python lists
    for book in books:

        book["genres"] = json.loads(
            book["genres"] or "[]"
        )

        if preview:

            book["authors"] = format_authors(
                book["authors"]
            )

            book["description"] = format_description(
                book["description"]
            )

    return {
        "books": books,
        "total": total,
        "page": page,
        "total_pages": (total + size - 1) // size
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

        languages = [
            row["language"] for row in cur.fetchall()
        ]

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

        genres = [
            row["genre"] for row in cur.fetchall()
        ]

    return {
        "genre": genres,
        "language": languages
    }


@catalogue.get("/browse")
def browse():

    result = find_books(request.args, preview=True)

    if isinstance(result, tuple):
        abort(400, description=result[0]["error"])

    return render_template(
        "catalogue.html",
        options=filter_options(),
        filters=browse_filters(),
        **result
    )


def browse_filters():
    keys = (
        "q", "search", "genre", "language",
        "min_rating", "max_pages", "sort"
    )

    return {
        key: request.args[key]
        for key in keys
        if request.args.get(key)
    }


@catalogue.get("/catalogue/<int:goodreads_id>")
def book_detail(goodreads_id):

    with mysql.connection.cursor() as cur:

        cur.execute("""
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
                w.status AS shelf_status
            FROM booksense_v2.goodreads_books b
            LEFT JOIN booksense_v2.user_books w
                ON w.goodreads_id = b.goodreads_id
                AND w.user_id = %s
            WHERE b.goodreads_id = %s
        """, (session.get("user_id"), goodreads_id))

        book = cur.fetchone()
    if book is None:
        abort(404)

    book["genres"] = json.loads(
        book["genres"] or "[]"
    ) or []

    book["authors"] = format_authors(
        book["authors"]
    )

    book["description"] = format_description(
        book["description"]
    )

    page = request.args.get("page", 1, type=int)

    if not 1 <= page <= 100000:
        page = 1

    return render_template(
        "catalogue_detail.html",
        book=book,
        similar=similar_books(goodreads_id),
        page=page,
        filters=browse_filters()
    )

def similar_books(goodreads_id):

    model = current_app.extensions.get("goodreads")

    if model is None:
        return []

    # Get five recommended Goodreads IDs
    ids = model.recommend(goodreads_id, limit=5)

    if not ids:
        return []

    # Prepare parameterized SQL placeholders
    placeholders = ", ".join(["%s"] * len(ids))

    with mysql.connection.cursor() as cur:

        cur.execute(f"""
            SELECT
                goodreads_id,
                title,
                authors,
                image,
                goodreads_rating AS rating
            FROM booksense_v2.goodreads_books
            WHERE goodreads_id IN ({placeholders})
        """, tuple(ids))

        by_id = {
            row["goodreads_id"]: row
            for row in cur.fetchall()
        }

        # Attach an explanation to each recommended book
    results = []

    for gid in ids:

        if gid not in by_id:
            continue

        item = by_id[gid]
        item["authors"] = format_authors(
            item["authors"]
        )

        item["reason"] = model.explain(
            goodreads_id,
            gid
        )

        results.append(item)

    return results