from flask import Flask
from config import Config
from extensions import mysql
import extensions
from ml.content_based import ContentBasedRecommender
from ml.goodreads_recommender import GoodreadsRecommender
from routes.onboarding_routes import onboarding_bp
import os
import sys

if getattr(sys, "frozen", False):
    base_path = sys._MEIPASS
else:
    base_path = os.path.abspath(".")

app = Flask(
    __name__,
    template_folder=os.path.join(base_path, "templates"),
    static_folder=os.path.join(base_path, "static"),
)
app.config.from_object(Config)
app.config["SESSION_COOKIE_NAME"] = "booksense_v2_session"

mysql.init_app(app)

# LOAD CONTENT RECOMMENDER ONCE

with app.app_context():

    cur = mysql.connection.cursor()

    cur.execute("""
        SELECT
            id,
            title,
            authors,
            categories,
            description,
            image
        FROM books
    """)

    all_books = cur.fetchall()

    cur.close()

    extensions.content_recommender = ContentBasedRecommender(all_books)
        # Load Goodreads books for content-based recommendations
    with mysql.connection.cursor() as cur:

        cur.execute("""
            SELECT
                goodreads_id,
                title,
                authors,
                description,
                genres
            FROM booksense_v2.goodreads_books
            ORDER BY goodreads_id
        """)

        rows = cur.fetchall()

    # Initialize the Goodreads recommendation engine
    app.extensions["goodreads"] = (
        GoodreadsRecommender(rows) if rows else None
    )

    del rows


from routes.auth_routes import auth
from routes.book_routes import books
from routes.recommendation_routes import recommendations
from routes.mood_routes import mood_bp
from routes.wishlist_routes import wishlist_bp
from routes.catalogue_routes import catalogue

app.register_blueprint(auth)
app.register_blueprint(books)
app.register_blueprint(recommendations)
app.register_blueprint(mood_bp)
app.register_blueprint(wishlist_bp)
app.register_blueprint(onboarding_bp)
app.register_blueprint(catalogue)
if __name__ == "__main__":
    app.run(debug=False)
