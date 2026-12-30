import re
from utils.validation import password_error
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash

from extensions import mysql

auth = Blueprint("auth", __name__)


@auth.route("/register", methods=["GET", "POST"])
def register():

    # Prevent logged-in users from opening register page
    if session.get("user_id"):
        return redirect(url_for("recommendations.dashboard"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("Please fill in all required fields.", "danger")
            return redirect(url_for("auth.register"))
        if not re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", email):
            flash("Enter a valid email address.", "danger")
            return redirect(url_for("auth.register"))

        error = password_error(password)

        if error:
            flash(error, "danger")
            return redirect(url_for("auth.register"))
        hashed_password = generate_password_hash(password)
        cur = None

        try:
            cur = mysql.connection.cursor()

            # Create account in the V2 database
            cur.execute(
                """
                INSERT INTO booksense_v2.users
                (name, email, password)
                VALUES (%s, %s, %s)
            """,
                (name, email, hashed_password),
            )

            user_id = cur.lastrowid

            # Retrieve newly created user
            cur.execute(
                """
                SELECT id, name, email
                FROM booksense_v2.users
                WHERE id = %s
            """,
                (user_id,),
            )

            new_user = cur.fetchone()

            mysql.connection.commit()

            # Start authenticated session
            session.clear()
            session["user_id"] = new_user["id"]
            session["user_name"] = new_user["name"]
            session["user_email"] = new_user["email"]

            flash(f"Welcome {new_user['name']}!", "success")

            return redirect(url_for("onboarding.onboarding"))

        except Exception as e:
            mysql.connection.rollback()
            print("REGISTER ERROR:", repr(e))

            flash("Unable to create your account. Please try again.", "danger")
            return redirect(url_for("auth.register"))

        finally:
            if cur:
                cur.close()

    return render_template("register.html")


@auth.route("/login", methods=["GET", "POST"])
def login():

    if session.get("user_id"):
        return redirect(url_for("recommendations.dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        cur = None

        try:
            cur = mysql.connection.cursor()

            # Authenticate against the V2 users table
            cur.execute(
                """
                SELECT id, name, email, password
                FROM booksense_v2.users
                WHERE email = %s
            """,
                (email,),
            )

            user = cur.fetchone()

            if user and check_password_hash(user["password"], password):

                session.clear()
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]
                session["user_email"] = user["email"]

                flash(f"Welcome back {user['name']}!", "success")
                return redirect(url_for("recommendations.dashboard"))

            flash("Invalid email or password!", "danger")
            return redirect(url_for("auth.login"))

        except Exception:
            print("LOGIN ERROR: Unable to authenticate V2 user.")

            flash("Unable to log in right now. Please try again.", "danger")
            return redirect(url_for("auth.login"))

        finally:
            if cur:
                cur.close()

    return render_template("login.html")


@auth.route("/logout")
def logout():

    session.clear()
    flash("Logged out successfully!", "success")

    return redirect(url_for("books.home"))
