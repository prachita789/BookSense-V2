from flask import Blueprint, render_template, request

from utils.book_utils import prepare_books, clean_genre

mood_bp = Blueprint('mood', __name__)

# Curated category-based moods that map well to Amazon Books categories
MOOD_CATEGORIES = [
    'Fiction',
    'Romance',
    'Mystery',
    'Fantasy',
    'Science Fiction',
    'Self Help',
    'Biography',
    'History',
    'Comics',
    'Business',
]


@mood_bp.route('/mood')
def mood():
    from extensions import mysql

    selected_mood = request.args.get('mood', '').strip().lower()

    cur = mysql.connection.cursor()
    books_list = []

    if selected_mood:
        cur.execute("""
            SELECT
                b.id,
                b.title AS display_title,
                b.authors,
                b.image,
                b.categories,
                COALESCE(ra.avg_rating, 0) AS avg_rating
            FROM books b
            LEFT JOIN (
                SELECT book_id, AVG(rating) AS avg_rating
                FROM reviews GROUP BY book_id
            ) ra ON ra.book_id = b.id
            WHERE LOWER(b.categories) LIKE %s
            ORDER BY ra.avg_rating DESC
            LIMIT 20
        """, (f"%{selected_mood}%",))

        books_list = cur.fetchall()

        for b in books_list:
            b['display_genre'] = clean_genre(b.get('categories', ''))

        books_list = prepare_books(books_list)

    cur.close()

    return render_template(
        'mood.html',
        moods=MOOD_CATEGORIES,
        selected_mood=selected_mood,
        books=books_list
    )
