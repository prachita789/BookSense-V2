from secrets import compare_digest
from unicodedata import category

from flask import (
    Blueprint,
    flash,
    redirect,
    request,
    session,
    url_for,
)

from MySQLdb import Error

from werkzeug.security import (
    check_password_hash,
    generate_password_hash,
)

from extensions import mysql
from routes.profile_routes import require_login

# ==========================================
# Account settings blueprint
# ==========================================

account_bp = Blueprint("account", __name__)


# Protect account settings routes
account_bp.before_request(require_login)

# ==========================================
# Change password
# ==========================================


@account_bp.post("/profile/password")
def change_password():

    def fail(message):
        flash(message, "danger")

        return redirect(url_for("profile.index", _anchor="account"), 303)

    # Validate form token
    token = request.form.get("token", "")

    if (
        not token
        or not token.isascii()
        or not compare_digest(token, session.get("_profile_token", ""))
    ):
        return fail("Please refresh your profile and try again.")

    # Retrieve passwords
    old = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password", "")

    # Validate inputs
    if not old:
        return fail("Enter your current password.")

        # Validate password length
    if not 8 <= len(new) <= 20:
        return fail("Use 8 to 20 characters.")

    # Prevent whitespace
    if any(c.isspace() for c in new):
        return fail("Spaces are not allowed.")

    # Require uppercase letter
    if not any(category(c) == "Lu" for c in new):
        return fail("Add at least one uppercase letter.")

    # Require number
    if not any(c.isdecimal() for c in new):
        return fail("Add at least one number.")

    # Require special character
    if not any(category(c)[0] in ("P", "S") for c in new):
        return fail("Add at least one special character.")

    if new != confirm:
        return fail("The new passwords don't match.")

    if old == new:
        return fail("Choose a different password.")

    user_id = session["user_id"]

    db = mysql.connection

    try:

        with db.cursor() as cur:

            # Retrieve stored password hash
            cur.execute(
                """
                SELECT password
                FROM booksense_v2.users
                WHERE id = %s
                """,
                (user_id,),
            )

            user = cur.fetchone()

            # Verify current password
            if not user or not check_password_hash(user["password"], old):
                db.rollback()

                return fail("Your current password is incorrect.")

            # Generate and save new password hash
            cur.execute(
                """
                UPDATE booksense_v2.users
                SET password = %s
                WHERE id = %s
                  AND password = %s
                """,
                (
                    generate_password_hash(new),
                    user_id,
                    user["password"],
                ),
            )

            if cur.rowcount != 1:
                db.rollback()

                return fail("Account details changed. Please try again.")

        db.commit()

    except Error as exc:

        db.rollback()

        if exc.args and isinstance(exc.args[0], int):
            print("PASSWORD UPDATE ERROR CODE:", exc.args[0])

        return fail("Could not change your password. Please try again.")

    # End current browser session
    session.clear()

    flash(
        "Password changed. Log in with your new password.",
        "success",
    )

    return redirect(url_for("auth.login"), 303)

# ==========================================
# Check account existence across devices
# ==========================================

@account_bp.before_app_request
def check_existing_account():

    user_id = session.get("user_id")

    if not user_id or request.endpoint in (
        "static", "auth.logout"
    ):
        return

    with mysql.connection.cursor() as cur:

        cur.execute(
            "SELECT 1 FROM booksense_v2.users WHERE id = %s",
            (user_id,),
        )

        if not cur.fetchone():

            session.clear()

            flash("Please log in again.", "warning")

            return redirect(url_for("auth.login"), 303)


# ==========================================
# Permanently delete account
# ==========================================

@account_bp.post("/profile/delete")
def delete_account():

    def fail(message):

        flash(message, "danger")

        return redirect(
            url_for("profile.index", _anchor="danger"),
            303
        )

    # Validate form token
    token = request.form.get("token", "")

    if (
        not token
        or not token.isascii()
        or not compare_digest(
            token,
            session.get("_profile_token", "")
        )
    ):
        return fail("Refresh your profile and try again.")

    # Validate confirmation
    if request.form.get("confirmation") != "DELETE":
        return fail("Type DELETE exactly to confirm.")

    # Retrieve current password
    password = request.form.get("current_password", "")

    if not password:
        return fail("Enter your current password.")

    user_id = session["user_id"]

    db = mysql.connection

    try:

        db.begin()

        with db.cursor() as cur:

            # Retrieve and lock account
            cur.execute(
                """
                SELECT password
                FROM booksense_v2.users
                WHERE id = %s
                FOR UPDATE
                """,
                (user_id,),
            )

            reader = cur.fetchone()

            # Verify current password
            if not reader or not check_password_hash(
                reader["password"], password
            ):
                db.rollback()

                return fail(
                    "Your current password is incorrect."
                )

            # Delete signed-in account
            cur.execute(
                """
                DELETE FROM booksense_v2.users
                WHERE id = %s
                """,
                (user_id,),
            )

            if cur.rowcount != 1:

                db.rollback()

                return fail(
                    "Account details changed. Please try again."
                )

        db.commit()

    except Error as exc:

        db.rollback()

        if exc.args and isinstance(exc.args[0], int):
            print("ACCOUNT DELETE ERROR CODE:", exc.args[0])

        return fail(
            "Could not confirm account deletion. Please try again."
        )

    # End current session
    session.clear()

    flash(
        "Your BookSense account has been deleted.",
        "success"
    )

    return redirect(url_for("books.home"), 303)
