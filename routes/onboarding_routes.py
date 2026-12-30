
from flask import Blueprint, render_template, request, redirect, session, url_for, flash

from extensions import mysql
from utils.book_utils import prepare_books

onboarding_bp = Blueprint('onboarding', __name__)

def _replace_preferences(cur, kind, values):
    user_id = session['user_id']
    mysql.connection.begin()

    cur.execute("""
        SELECT id FROM booksense_v2.users
        WHERE id = %s FOR UPDATE
    """, (user_id,))

    if not cur.fetchone():
        raise ValueError("Reader not found")

    cur.execute("""
        DELETE FROM booksense_v2.user_preferences
        WHERE user_id = %s AND preference_type = %s
    """, (user_id, kind))

    cur.executemany("""
        INSERT INTO booksense_v2.user_preferences
        (user_id, preference_type, preference_value)
        VALUES (%s, %s, %s)
    """, [(user_id, kind, value) for value in values])


# STEP 1 — Choose books the user has enjoyed
@onboarding_bp.route('/onboarding', methods=['GET', 'POST'])
def onboarding():

    if 'user_id' not in session:
        return redirect('/login')

    cur = None

    try:
        cur = mysql.connection.cursor()

        if request.method == 'POST':

            selected_books = request.form.getlist('selected_books')

            if not 3 <= len(selected_books) <= 5:
                flash('Please select between 3 and 5 books.', 'warning')
                return redirect(url_for('onboarding.onboarding'))

            # Validate Goodreads IDs
            if not all(book_id.isdigit() for book_id in selected_books):
                flash('Invalid book selection.', 'danger')
                return redirect(url_for('onboarding.onboarding'))

            selected_books = list(dict.fromkeys(selected_books))

            if not 3 <= len(selected_books) <= 5:
                flash('Please select between 3 and 5 different books.', 'warning')
                return redirect(url_for('onboarding.onboarding'))

            placeholders = ','.join(['%s'] * len(selected_books))

            cur.execute(f"""
                SELECT goodreads_id
                FROM booksense_v2.goodreads_books
                WHERE goodreads_id IN ({placeholders})
            """, tuple(selected_books))

            valid_ids = {
                str(row['goodreads_id'])
                for row in cur.fetchall()
            }

            if len(valid_ids) != len(selected_books):
                flash('One or more selected books could not be found.', 'danger')
                return redirect(url_for('onboarding.onboarding'))

            _replace_preferences(cur, 'preferred_book', selected_books)

            mysql.connection.commit()

            return redirect(url_for('onboarding.preferences'))

        # GET — display Goodreads catalogue
        search = request.args.get('search', '').strip()

        if search:
            cur.execute("""
                SELECT
                    goodreads_id,
                    title,
                    authors,
                    image,
                    genres
                FROM booksense_v2.goodreads_books
                WHERE language = 'English'
                  AND (
                      title LIKE %s
                      OR authors LIKE %s
                  )
                ORDER BY ratings_count DESC, goodreads_rating DESC
                LIMIT 12
            """, (f"%{search}%", f"%{search}%"))

        else:
            # Select from a popular pool instead of the entire catalogue
            cur.execute("""
                SELECT
                    goodreads_id,
                    title,
                    authors,
                    image,
                    genres
                FROM (
                    SELECT
                        goodreads_id,
                        title,
                        authors,
                        image,
                        genres,
                        ratings_count,
                        goodreads_rating
                    FROM booksense_v2.goodreads_books
                    WHERE language = 'English'
                    ORDER BY ratings_count DESC
                    LIMIT 100
                ) AS popular_books
                ORDER BY RAND()
                LIMIT 12
            """)

        books = prepare_books(cur.fetchall())

        return render_template(
            'onboarding.html',
            books=books,
            search=search,
            step=1
        )

    except Exception as e:

        if request.method == 'GET':
            raise

        mysql.connection.rollback()

        print("ONBOARDING STEP 1 ERROR:", repr(e))

        flash(
            'Unable to load or save your book preferences.',
            'danger'
        )

        return redirect(url_for('onboarding.onboarding'))
    finally:
        if cur:
            cur.close()


# STEP 2 — Choose reading moods
@onboarding_bp.route('/onboarding/preferences', methods=['GET', 'POST'])
def preferences():

    if 'user_id' not in session:
        return redirect('/login')

    moods = [
        'Adventure',
        'Romance',
        'Fantasy',
        'Mystery',
        'Self Help',
        'Fiction',
        'Dark',
        'Inspirational',
        'Thoughtful'
    ]

    if request.method == 'POST':

        selected_moods = request.form.getlist('moods')

        selected_moods = list(dict.fromkeys(selected_moods))

        if not 2 <= len(selected_moods) <= 3:
            flash('Please select between 2 and 3 reading moods.', 'warning')
            return redirect(url_for('onboarding.preferences'))

        if not all(mood in moods for mood in selected_moods):
            flash('Invalid mood selection.', 'danger')
            return redirect(url_for('onboarding.preferences'))

        cur = None

        try:
            cur = mysql.connection.cursor()

            _replace_preferences(cur, 'mood', selected_moods)

            mysql.connection.commit()

            # Show personalized recommendations after onboarding
            return redirect(url_for('recommendations.dashboard'))

        except Exception as e:
            mysql.connection.rollback()
            print("ONBOARDING STEP 2 ERROR:", repr(e))
            flash('Unable to save your reading preferences.', 'danger')
            return redirect(url_for('onboarding.preferences'))

        finally:
            if cur:
                cur.close()

    return render_template(
        'onboarding.html',
        moods=moods,
        step=2
    )
