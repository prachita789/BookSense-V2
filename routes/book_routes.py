from flask import Blueprint, render_template
from extensions import mysql
from utils.author_utils import format_authors

books = Blueprint("books", __name__)


# Home page
@books.get("/")
def home():

    with mysql.connection.cursor() as cur:

        cur.execute("""
            SELECT
                goodreads_id,
                title AS clean_title,
                authors,
                image AS cover_url,
                genres->>'$[0]' AS display_genre,
                goodreads_rating AS avg_rating,
                ratings_count
            FROM booksense_v2.goodreads_books
            WHERE goodreads_rating IS NOT NULL
              AND ratings_count > 0
            ORDER BY ratings_count DESC, goodreads_id
            LIMIT 12
        """)

        popular_books = cur.fetchall()

    for book in popular_books:
        book["author"] = format_authors(book["authors"])
        book["display_genre"] = book["display_genre"] or "General"

    return render_template(
        "home.html",
        popular_books=popular_books
    )