import pandas as pd
from db_maintenance import maintenance_db

# Database Connection
conn = maintenance_db("booksense_amazon")

cursor = conn.cursor()

# Create Title -> Book ID Map
cursor.execute("SELECT id, title FROM books")

book_map = {}

for row in cursor.fetchall():
    book_id = row[0]
    title = row[1]

    if title:
        book_map[title.strip()] = book_id

print(f"Loaded {len(book_map)} books")

# Load Reviews Dataset
reviews = pd.read_csv(
    "dataset/Books_rating.csv"
)

# Remove rows with missing User_id
reviews = reviews.dropna(subset=["User_id"])

# Development sample
reviews = reviews.head(50000)

print(f"Processing {len(reviews)} reviews...")

# Import Reviews
inserted = 0
skipped = 0

for _, row in reviews.iterrows():

    title = str(row["Title"]).strip()

    book_id = book_map.get(title)

    if not book_id:
        skipped += 1
        continue

    try:
        cursor.execute("""
            INSERT INTO reviews
            (
                book_id,
                user_id,
                rating,
                review_summary,
                review_text,
                sentiment_score
            )
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            book_id,
            str(row["User_id"]),
            float(row["review/score"]),
            str(row["review/summary"]),
            str(row["review/text"]),
            None
        ))

        inserted += 1

        if inserted % 5000 == 0:
            conn.commit()
            print(f"{inserted} reviews imported...")

    except Exception as e:
        print("Error:", e)
        skipped += 1

# Final Commit
conn.commit()

print("\nImport Completed")
print(f"Inserted: {inserted}")
print(f"Skipped : {skipped}")

cursor.close()
conn.close()
