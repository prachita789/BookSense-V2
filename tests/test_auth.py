from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from flask import Flask

from routes import auth_routes
from routes.book_routes import books
from utils.validation import password_error


# Password validation

@pytest.mark.parametrize("password, expected", [
    ("123", "Use 8 to 20 characters."),
    ("Ab1!" + "x" * 17, "Use 8 to 20 characters."),
    ("Abcd 12!", "Spaces are not allowed."),
    ("abcdef1!", "Add at least one uppercase letter."),
    ("Abcdefg!", "Add at least one number."),
    ("Abcdef12", "Add at least one special character."),
    ("Abcdef1!", None),
    ("Ab1!" + "x" * 16, None),
])
def test_password_rules(password, expected):
    assert password_error(password) == expected


# Extract form input values

class FormInputs(HTMLParser):

    def __init__(self):
        super().__init__()
        self.values = {}

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)

        if tag == "input" and "id" in fields:
            self.values[fields["id"]] = fields.get("value", "")


# Failed login and registration

@pytest.mark.parametrize("mode, password, message", [
    ("register", "123", "Use 8 to 20 characters."),
    ("login", "WrongDemo!42", "Invalid email or password!"),
])
def test_failed_form(monkeypatch, mode, password, message):

    db = MagicMock()
    db.connection.cursor.return_value.fetchone.return_value = None

    monkeypatch.setattr(auth_routes, "mysql", db)

    root = Path(__file__).resolve().parents[1]

    app = Flask(
        __name__,
        template_folder=str(root / "templates")
    )

    app.config.update(
        TESTING=True,
        SECRET_KEY="test-only"
    )

    app.register_blueprint(auth_routes.auth)
    app.register_blueprint(books)

    data = {
        "email": "reader@example.com",
        "password": password
    }

    if mode == "register":
        data["name"] = "Alex"

    response = app.test_client().post(
        f"/{mode}",
        data=data
    )

    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert message in html

    form = FormInputs()
    form.feed(html)

    assert form.values[f"{mode}-email"] == data["email"]
    assert form.values[f"{mode}-password"] == ""

    if mode == "register":
        assert form.values["register-name"] == "Alex"
        db.connection.cursor.assert_not_called()

    db.connection.commit.assert_not_called()