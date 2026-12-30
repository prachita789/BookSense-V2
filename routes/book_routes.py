from flask import Blueprint, render_template, session
from extensions import mysql
from utils.author_utils import format_authors

books = Blueprint("books", __name__)


@books.get("/")
def home():

    with mysql.connection.cursor() as cur:

        # Popular books and wishlist status
        cur.execute("""
            SELECT
                b.goodreads_id,
                b.title AS clean_title,
                b.authors,
                b.image AS cover_url,
                b.goodreads_rating AS avg_rating,

                EXISTS (
                    SELECT 1
                    FROM booksense_v2.user_books w
                    WHERE w.user_id = %s
                    AND w.goodreads_id = b.goodreads_id
                ) AS saved

                       FROM (
                SELECT
                    goodreads_id,
                    title,
                    authors,
                    image,
                    goodreads_rating

                FROM booksense_v2.goodreads_books

                WHERE goodreads_rating IS NOT NULL
                  AND ratings_count > 0

                ORDER BY ratings_count DESC, goodreads_id

                LIMIT 240 OFFSET 20

            ) AS b

            ORDER BY
                CRC32(CONCAT(CURDATE(), ':', b.goodreads_id)),
                b.goodreads_id

            LIMIT 12
        """, (session.get("user_id"),))

        popular_books = cur.fetchall()

        # Total available books
        cur.execute("""
            SELECT COUNT(*) AS total
            FROM booksense_v2.goodreads_books
        """)

        book_count = cur.fetchone()["total"]

    for book in popular_books:
        book["author"] = format_authors(book["authors"])

    return render_template(
        "home.html",
        popular_books=popular_books,
        book_count=book_count
    )