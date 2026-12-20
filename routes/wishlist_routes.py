from flask import Blueprint, render_template, redirect, url_for, flash, session

from extensions import mysql
from utils.book_utils import prepare_books

wishlist_bp = Blueprint('wishlist', __name__)


# ADD TO WISHLIST

@wishlist_bp.route("/wishlist/add/<int:book_id>", methods=["POST"])
def add_to_wishlist(book_id):
    if "user_id" not in session:
        flash("Please login first.", "warning")
        return redirect(url_for("auth.login"))

    user_id = session["user_id"]
    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT id FROM wishlist
        WHERE user_id = %s AND book_id = %s
    """, (user_id, book_id))

    if cur.fetchone():
        flash("Book already in wishlist.", "info")
    else:
        cur.execute("""
            INSERT INTO wishlist (user_id, book_id)
            VALUES (%s, %s)
        """, (user_id, book_id))
        mysql.connection.commit()
        flash("Added to wishlist successfully!", "success")

    cur.close()
    return redirect(url_for("books.book_detail", book_id=book_id))


# WISHLIST PAGE

@wishlist_bp.route("/wishlist")
def wishlist():
    if "user_id" not in session:
        flash("Please login first.", "warning")
        return redirect(url_for("auth.login"))

    user_id = session["user_id"]
    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT
            b.id,
            b.title AS display_title,
            b.authors,
            b.image,
            b.categories,
            COALESCE(ra.avg_rating, 0) AS avg_rating
        FROM wishlist w
        JOIN books b ON w.book_id = b.id
        LEFT JOIN (
            SELECT book_id, AVG(rating) AS avg_rating
            FROM reviews GROUP BY book_id
        ) ra ON ra.book_id = b.id
        WHERE w.user_id = %s
        ORDER BY w.id DESC
    """, (user_id,))

    wishlist_books = prepare_books(cur.fetchall())
    cur.close()

    return render_template("wishlist.html", wishlist_books=wishlist_books)


# REMOVE FROM WISHLIST

@wishlist_bp.route("/wishlist/remove/<int:book_id>", methods=["POST"])
def remove_from_wishlist(book_id):
    if "user_id" not in session:
        flash("Please login first.", "warning")
        return redirect(url_for("auth.login"))

    user_id = session["user_id"]
    cur = mysql.connection.cursor()

    cur.execute("""
        DELETE FROM wishlist
        WHERE user_id = %s AND book_id = %s
    """, (user_id, book_id))

    mysql.connection.commit()
    cur.close()

    flash("Book removed from wishlist.", "success")
    return redirect(url_for("wishlist.wishlist"))
