from utils.book_utils import prepare_book, clean_genre


def format_book_data(book):
    if not book:
        return None

    return {
        "id": book.get("id"),

        "title": book.get("title") or "Untitled",

        "author": book.get("authors") or "Unknown Author",

        "genre": clean_genre(book.get("categories", "")),

        "description": book.get("description") or "",

        "cover_url": book.get("image") or None,

        "avg_rating": float(book.get("avg_rating", 0) or 0),

        "display_rating": round(float(book.get("avg_rating", 0) or 0), 1),

        "ratings_count": int(book.get("ratings_count", 0) or 0),
    }


def prepare_books(books):
    return [prepare_book(book) for book in books]
