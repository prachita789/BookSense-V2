from textblob import TextBlob
import extensions
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from utils.book_utils import prepare_book, prepare_books, clean_genre

books = Blueprint('books', __name__)

RATINGS_SUBQUERY = """
    LEFT JOIN (
        SELECT book_id,
               AVG(rating)      AS avg_rating,
               COUNT(review_id) AS ratings_count
        FROM reviews
        GROUP BY book_id
    ) ra ON ra.book_id = b.id
"""


# HOME PAGE

@books.route('/')
def home():
    from extensions import mysql

    cur = mysql.connection.cursor()

    cur.execute(f"""
        SELECT
            b.id,
            b.title AS display_title,
            b.authors,
            b.image,
            b.categories,
            COALESCE(ra.avg_rating, 0)      AS avg_rating,
            COALESCE(ra.ratings_count, 0)   AS ratings_count
        FROM books b
        {RATINGS_SUBQUERY}
        ORDER BY ra.ratings_count DESC
        LIMIT 12
    """)

    popular_books = cur.fetchall()

    for book in popular_books:
        book['display_genre'] = clean_genre(book.get('categories', ''))

    popular_books = prepare_books(popular_books)

    cur.close()

    return render_template('home.html', popular_books=popular_books)


# BROWSE PAGE

@books.route('/browse/amazon')
def browse():
    from extensions import mysql

    page   = request.args.get('page', 1, type=int)
    search = request.args.get('search', '').strip()
    genre  = request.args.get('genre',  '').strip()
    sort   = request.args.get('sort',   '').strip()

    per_page = 20
    offset   = (page - 1) * per_page

    cur = mysql.connection.cursor()

    base_query = f"""
        FROM books b
        {RATINGS_SUBQUERY}
        WHERE 1=1
    """

    params = []

    if search:
        base_query += """
            AND (
                LOWER(b.title)   LIKE %s
                OR LOWER(b.authors) LIKE %s
            )
        """
        search_term = f"%{search.lower()}%"
        params.extend([search_term, search_term])

    if genre:
        base_query += " AND LOWER(b.categories) LIKE %s "
        params.append(f"%{genre.lower()}%")

    order_clause = " ORDER BY ra.ratings_count DESC "
    if sort == "rating":
        order_clause = " ORDER BY ra.avg_rating DESC "
    elif sort == "title":
        order_clause = " ORDER BY b.title ASC "
    elif sort == "popular":
        order_clause = " ORDER BY ra.ratings_count DESC "

    books_query = f"""
        SELECT
            b.id,
            b.title AS display_title,
            b.authors,
            b.image,
            b.categories,
            COALESCE(ra.avg_rating, 0)    AS avg_rating,
            COALESCE(ra.ratings_count, 0) AS ratings_count
        {base_query}
        {order_clause}
        LIMIT %s OFFSET %s
    """

    cur.execute(books_query, params + [per_page, offset])
    books_list = cur.fetchall()

    for book in books_list:
        book['display_genre'] = clean_genre(book.get('categories', ''))

    books_list = prepare_books(books_list)

    count_query = f"SELECT COUNT(*) AS total {base_query}"
    cur.execute(count_query, params)
    total = cur.fetchone()['total']

    cur.close()

    total_pages = (total + per_page - 1) // per_page

    return render_template(
        'browse.html',
        books=books_list,
        page=page,
        total_pages=total_pages,
        total=total,
        search=search,
        genre=genre,
        sort=sort
    )


# BOOK DETAIL PAGE

@books.route('/book/<int:book_id>')
def book_detail(book_id):
    from extensions import mysql

    cur = mysql.connection.cursor()

    cur.execute(f"""
        SELECT
            b.id,
            b.title AS display_title,
            b.authors,
            b.image,
            b.description,
            b.categories,
            b.publisher,
            b.published_date,
            COALESCE(ra.avg_rating, 0)    AS avg_rating,
            COALESCE(ra.ratings_count, 0) AS ratings_count
        FROM books b
        {RATINGS_SUBQUERY}
        WHERE b.id = %s
    """, (book_id,))

    book = cur.fetchone()

    if not book:
        cur.close()
        return "Book not found", 404

    book['display_genre'] = clean_genre(book.get('categories', ''))
    book = prepare_book(book)

    sentiment_label    = "Neutral"
    sentiment_positive = 50
    sentiment_negative = 50
    recommended_books  = []

    if (
    book.get('description')
    and str(book['description']).lower() != 'nan'
    ):
        blob     = TextBlob(book['description'])
        polarity = blob.sentiment.polarity

        sentiment_positive = round(((polarity + 1) / 2) * 100)
        sentiment_negative = 100 - sentiment_positive

        if polarity > 0.1:
            sentiment_label = "Positive"
        elif polarity < -0.1:
            sentiment_label = "Negative"

    recommended_books = extensions.content_recommender.recommend(book_id)
    recommended_books = prepare_books(recommended_books)

    # SIMILAR BOOKS by category
    categories_value = book.get('display_genre', '').lower()

    cur.execute(f"""
        SELECT
            b.id,
            b.title AS display_title,
            b.authors,
            b.image,
            b.categories,
            COALESCE(ra.avg_rating, 0) AS avg_rating
        FROM books b
        {RATINGS_SUBQUERY}
        WHERE b.id != %s
          AND LOWER(b.categories) LIKE %s
        ORDER BY
            ra.ratings_count DESC,
            ra.avg_rating DESC
        LIMIT 4
    """, (book_id, f"%{categories_value}%"))

    similar_books = cur.fetchall()
    for b in similar_books:
        b['display_genre'] = clean_genre(b.get('categories', ''))
    similar_books = prepare_books(similar_books)

    cur.close()

    return render_template(
        'book_detail.html',
        book=book,
        similar_books=similar_books,
        recommended_books=recommended_books,
        sentiment_label=sentiment_label,
        sentiment_positive=sentiment_positive,
        sentiment_negative=sentiment_negative,
    )


# RATE BOOK

@books.route("/rate-book/<int:book_id>", methods=["POST"])
def rate_book(book_id):
    from extensions import mysql

    if "user_id" not in session:
        flash("Please login to rate books.", "warning")
        return redirect(url_for("auth.login"))

    user_id = session["user_id"]
    rating  = request.form.get("rating")

    if not rating or int(rating) not in [1, 2, 3, 4, 5]:
        flash("Invalid rating.", "danger")
        return redirect(url_for("books.book_detail", book_id=book_id))

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT id FROM ratings
        WHERE user_id = %s AND book_id = %s
    """, (user_id, book_id))

    existing = cur.fetchone()

    if existing:
        cur.execute("""
            UPDATE ratings SET rating = %s
            WHERE user_id = %s AND book_id = %s
        """, (rating, user_id, book_id))
    else:
        cur.execute("""
            INSERT INTO ratings (user_id, book_id, rating)
            VALUES (%s, %s, %s)
        """, (user_id, book_id, rating))

    mysql.connection.commit()
    cur.close()

    flash("Rating saved successfully!", "success")
    return redirect(url_for("books.book_detail", book_id=book_id))
