import re


def clean_genre(genre_string):
    if not genre_string or str(genre_string).lower() == "nan":
        return "General"

    genre_string = (
        str(genre_string)
        .replace("[", "")
        .replace("]", "")
        .replace("'", "")
    )

    ignored = {"art", "books", "nonfiction", "fiction"}

    genres = [g.strip().lower() for g in genre_string.split(",")]

    for genre in genres:
        if genre and genre not in ignored:
            return genre.title()

    return genres[0].title() if genres else "General"


def clean_title(title):

    if not title:
        return "Untitled"

    return re.sub(
        r"\s*\(.*?\)",
        "",
        title
    ).strip()


def clean_author(authors):
    from ast import literal_eval

    text = str(authors).strip()
    names = [text]

    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = literal_eval(text)
            if isinstance(parsed, list):
                names = parsed
        except (ValueError, SyntaxError):
            pass

    missing = {"", "nan", "none", "null"}

    return ", ".join(
        name.strip() for name in names
        if isinstance(name, str)
        and name.strip().lower() not in missing
    ) or "Unknown author"

def clean_cover(image):

    if not image:
        return None

    cover = str(image).strip()

    # Reject placeholder / missing values coming from the CSV import,
    # where empty cells were stored as the literal string "nan".
    if cover.lower() in {"nan", "none", "null", ""}:
        return None

    return cover

    


def prepare_book(book):

    if not book:
        return None

    # ORIGINAL TITLE PRIORITY
    title = (
    book.get('display_title')
    or book.get('title')
    or "Untitled"
  )

    book['clean_title'] = clean_title(
        title
    )

    book['author'] = clean_author(
    book.get('authors')
  )

    book['cover_url'] = clean_cover(
        book.get('image')
    )

    return book

def prepare_books(books):

    return [
        prepare_book(book)
        for book in books
    ]