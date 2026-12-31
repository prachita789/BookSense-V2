import argparse
import ast
import csv
import io
import json
import re
from contextlib import ExitStack
from pathlib import Path
from zipfile import BadZipFile, ZipFile

parser = argparse.ArgumentParser(
    description="Validate the Goodreads catalogue or load it into MySQL.",
    allow_abbrev=False,
)

parser.add_argument(
    "--dataset",
    type=Path,
    default=Path.home() / "Downloads" / "dataset.zip",
    help="Goodreads ZIP or CSV path (default: ~/Downloads/dataset.zip)",
)

parser.add_argument(
    "--load",
    action="store_true",
    help="Import into MySQL after validation. Default is a dry run.",
)

args = parser.parse_args()
path = args.dataset.expanduser()
books = {}

if not path.is_file():
    parser.error(
        f"File not found: {path}. Use --dataset to specify a ZIP or CSV."
    )

try:
    with ExitStack() as stack:

        if path.suffix.lower() == ".zip":

            archive = stack.enter_context(ZipFile(path))

            files = [
                f for f in archive.infolist()
                if f.filename.lower().endswith(".csv")
                and not f.filename.startswith("__MACOSX/")
            ]

            matches = [
                f for f in files
                if Path(f.filename).name == "books_1.Best_Books_Ever.csv"
            ]

            choices = matches or files

            if len(choices) != 1:
                parser.error(
                    "Cannot identify a single books CSV. Pass the CSV directly."
                )

            raw = stack.enter_context(archive.open(choices[0]))

        elif path.suffix.lower() == ".csv":
            raw = stack.enter_context(path.open("rb"))

        else:
            parser.error("Expected a .zip or .csv file.")

        stream = stack.enter_context(
            io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
        )

        rows = csv.DictReader(stream)

        required = {
            "bookId", "title", "author", "language",
            "description", "genres", "coverImg",
            "isbn", "pages", "rating", "numRatings",
        }

        missing = required.difference(rows.fieldnames or [])

        if missing:
            parser.error("Missing columns: " + ", ".join(sorted(missing)))

        for n, r in enumerate(rows, 1):

            if any(r[key] is None for key in required):
                parser.error(
                    f"Incomplete record at CSV line {rows.line_num}."
                )
     

            # Extract numeric Goodreads ID
            gid = int(re.split(r"[.-]", r["bookId"])[0])

            # Clean author names
            authors = (
                r["author"]
                .replace(" (Goodreads Author)", "")
                .strip()
            )

            # Convert genres into a Python list
            genres = ast.literal_eval(r["genres"])

            # Process rating information
            votes = int(r["numRatings"])

            # Clean page count
            pages = r["pages"].replace("1 page", "1").strip()

            # Validate ISBN-13
            isbn = r["isbn"].strip()

            if not re.fullmatch(r"97[89]\d{10}", isbn) or sum(
                int(d) * (1 if i % 2 == 0 else 3)
                for i, d in enumerate(isbn)
            ) % 10:
                isbn = None

            # Prepare cleaned book record
            row = (
                gid,
                r["title"].strip(),
                authors,
                r["language"].strip() or None,
                r["description"].strip() or None,
                json.dumps(genres),
                r["coverImg"].strip() or None,
                isbn,
                int(pages or 0) or None,
                r["rating"] if votes else None,
                votes
            )

            # Detect conflicting duplicate records
            if gid in books and books[gid] != row:
                raise ValueError(
                    f"Conflicting Goodreads ID {gid}"
                )

            books[gid] = row
except (OSError, BadZipFile, csv.Error, ValueError, SyntaxError, RuntimeError) as exc:
    parser.error(f"Cannot read {path.name}: {exc}")

if not books:
    parser.error("The CSV contains no books.")


# ==========================================
# STEP 3: Display dataset statistics
# ==========================================

print("CSV rows:", n)

print("Unique books:", len(books))

print("Duplicates removed:", n - len(books))

print(
    "English:",
    sum(b[3] == "English" for b in books.values())
)

print(
    "Valid ISBN-13:",
    sum(b[7] is not None for b in books.values())
)


# ==========================================
# STEP 4: Import into a separate database
# Runs only when --load is provided
# ==========================================

if args.load:

    from db_maintenance import maintenance_db

    with maintenance_db() as db:

        with db.cursor() as cur:

            # Create separate V2 database
            cur.execute("""
                CREATE DATABASE IF NOT EXISTS
                booksense_v2
                CHARACTER SET utf8mb4
            """)

            # Create Goodreads catalogue table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS
                booksense_v2.goodreads_books (
                    goodreads_id BIGINT PRIMARY KEY,
                    title VARCHAR(500) NOT NULL,
                    authors TEXT NOT NULL,
                    language VARCHAR(80),
                    description LONGTEXT,
                    genres JSON,
                    image TEXT,
                    isbn13 CHAR(13),
                    pages INT,
                    goodreads_rating DECIMAL(3,2),
                    ratings_count INT NOT NULL
                )
                ENGINE=InnoDB
                DEFAULT CHARSET=utf8mb4
            """)

            # Prevent repeated imports
            cur.execute("""
                SELECT COUNT(*)
                FROM booksense_v2.goodreads_books
            """)

            if cur.fetchone()[0]:
                raise SystemExit(
                    "Table already has data. Import stopped."
                )

            data = list(books.values())

            # Insert 250 books per batch
            for i in range(0, len(data), 250):

                cur.executemany("""
                    INSERT INTO booksense_v2.goodreads_books
                    (
                        goodreads_id,
                        title,
                        authors,
                        language,
                        description,
                        genres,
                        image,
                        isbn13,
                        pages,
                        goodreads_rating,
                        ratings_count
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s
                    )
                """, data[i:i+250])

            # Verify imported records
            cur.execute("""
                SELECT COUNT(*)
                FROM booksense_v2.goodreads_books
            """)

            total = cur.fetchone()[0]

            if total != len(data):
                raise RuntimeError(
                    "Count mismatch. Import cancelled."
                )

            db.commit()

            print("Imported:", total)