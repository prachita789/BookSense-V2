import json

from flask import Blueprint, request
from extensions import mysql

catalogue = Blueprint("catalogue", __name__)


@catalogue.get("/api/catalogue")
def search_catalogue():

    args = request.args

    q = args.get("q", "").strip()
    language = args.get("language", "").strip()
    genre = args.get("genre", "").strip()

    # Validate numeric filters
    try:
        page = int(args.get("page", 1))
        rating = float(args.get("min_rating", 0))
        pages = int(args.get("max_pages", 0))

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

        cur.execute("""
            SELECT
                goodreads_id,
                title,
                authors,
                language,
                genres,
                pages,
                image,
                CAST(goodreads_rating AS DOUBLE) AS rating,
                ratings_count
        """ + sql + """
            ORDER BY ratings_count DESC, goodreads_id
            LIMIT %s OFFSET %s
        """, params + [size, (page - 1) * size])

        books = cur.fetchall()

    # Convert JSON genres into Python lists
    for book in books:
        book["genres"] = json.loads(
            book["genres"] or "[]"
        )

    return {
        "books": books,
        "total": total,
        "page": page,
        "total_pages": (total + size - 1) // size
    }