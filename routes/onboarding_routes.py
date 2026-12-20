from flask import Blueprint, render_template, request, redirect, session, url_for

from extensions import mysql
from utils.book_utils import prepare_books

onboarding_bp = Blueprint('onboarding', __name__)


# STEP 1 — pick books you've enjoyed
@onboarding_bp.route('/onboarding', methods=['GET', 'POST'])
def onboarding():
    if 'user_id' not in session:
        return redirect('/login')

    cur = mysql.connection.cursor()
    search = request.args.get('search', '')

    if search:
        cur.execute("""
            SELECT
                id,
                title,
                authors,
                image,
                categories
            FROM books
            WHERE title LIKE %s
               OR authors LIKE %s
            LIMIT 12
        """, (f"%{search}%", f"%{search}%"))
    else:
        cur.execute("""
            SELECT
                id,
                title,
                authors,
                image,
                categories
            FROM books
            ORDER BY RAND()
            LIMIT 12
        """)

    books = prepare_books(cur.fetchall())

    if request.method == 'POST':
        selected_books = request.form.getlist('selected_books')

        for book_id in selected_books:
            # Store onboarding selections in user_preferences so hybrid.py
            # can use them for cold-start content-based recommendations.
            cur.execute("""
                SELECT id FROM user_preferences
                WHERE user_id = %s
                  AND preference_type = 'preferred_book'
                  AND preference_value = %s
            """, (session['user_id'], str(book_id)))

            if not cur.fetchone():
                cur.execute("""
                    INSERT INTO user_preferences
                        (user_id, preference_type, preference_value)
                    VALUES (%s, %s, %s)
                """, (session['user_id'], 'preferred_book', str(book_id)))

        mysql.connection.commit()
        cur.close()
        return redirect(url_for('onboarding.preferences'))

    cur.close()
    return render_template('onboarding.html', books=books, search=search, step=1)


# STEP 2 — pick reading moods
@onboarding_bp.route('/onboarding/preferences', methods=['GET', 'POST'])
def preferences():
    if 'user_id' not in session:
        return redirect('/login')

    moods = [
        'Adventure', 'Romance', 'Fantasy', 'Mystery',
        'Self Help', 'Fiction', 'Dark', 'Inspirational', 'Thoughtful'
    ]

    if request.method == 'POST':
        selected_moods = request.form.getlist('moods')
        cur = mysql.connection.cursor()

        for mood in selected_moods:
            cur.execute("""
                INSERT INTO user_preferences
                    (user_id, preference_type, preference_value)
                VALUES (%s, %s, %s)
            """, (session['user_id'], 'mood', mood))

        mysql.connection.commit()
        cur.close()
        return redirect('/dashboard')

    return render_template('onboarding.html', moods=moods, step=2)
