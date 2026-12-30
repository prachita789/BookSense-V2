import os
import sys
from itertools import chain

from flask import Flask
from MySQLdb.cursors import SSDictCursor

from config import Config
from extensions import mysql
from ml.book_recommender import BookRecommender

from routes.auth_routes import auth
from routes.book_routes import books
from routes.recommendation_routes import recommendations
from routes.mood_routes import mood_bp
from routes.wishlist_routes import wishlist_bp
from routes.onboarding_routes import onboarding_bp
from routes.catalogue_routes import catalogue
from routes.profile_routes import profile_bp
from routes.account_settings_routes import account_bp


# Application directory
if getattr(sys, "frozen", False):
    base_path = sys._MEIPASS
else:
    base_path = os.path.abspath(".")


# Initialize Flask
app = Flask(
    __name__,
    template_folder=os.path.join(base_path, "templates"),
    static_folder=os.path.join(base_path, "static"),
)

app.config.from_object(Config)
app.config["SESSION_COOKIE_NAME"] = "booksense_v2_session"

mysql.init_app(app)


# Build the recommendation model once at startup
with app.app_context():

    with mysql.connection.cursor(SSDictCursor) as cur:

        cur.execute("""
            SELECT
                goodreads_id,
                title,
                authors,
                description,
                genres,
                pages,
                goodreads_rating
            FROM booksense_v2.goodreads_books
            ORDER BY goodreads_id
        """)

        first = cur.fetchone()

        app.extensions["books"] = (
            BookRecommender(chain([first], cur))
            if first is not None else None
        )


# Register application routes
app.register_blueprint(auth)
app.register_blueprint(books)
app.register_blueprint(recommendations)
app.register_blueprint(mood_bp)
app.register_blueprint(wishlist_bp)
app.register_blueprint(onboarding_bp)
app.register_blueprint(catalogue)
app.register_blueprint(profile_bp)
app.register_blueprint(account_bp)

# Start application
if __name__ == "__main__":
    app.run(debug=False)