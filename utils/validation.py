from unicodedata import category


def password_error(value):
    if not 8 <= len(value) <= 20:
        return "Use 8 to 20 characters."

    if any(c.isspace() for c in value):
        return "Spaces are not allowed."

    if not any(category(c) == "Lu" for c in value):
        return "Add at least one uppercase letter."

    if not any(c.isdecimal() for c in value):
        return "Add at least one number."

    if not any(category(c)[0] in ("P", "S") for c in value):
        return "Add at least one special character."

    return None