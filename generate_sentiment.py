from textblob import TextBlob
from db_maintenance import maintenance_db

conn = maintenance_db("booksense_amazon")

cursor = conn.cursor(dictionary=True)

cursor.execute("""
SELECT review_id, review_text
FROM reviews
WHERE sentiment_score IS NULL
""")

reviews = cursor.fetchall()

print(f"Processing {len(reviews)} reviews...")

update_cursor = conn.cursor()

count = 0

for review in reviews:

    review_id = review["review_id"]
    review_text = review["review_text"] or ""

    try:
        polarity = TextBlob(
            review_text
        ).sentiment.polarity

    except Exception:
        polarity = 0.0

    update_cursor.execute("""
        UPDATE reviews
        SET sentiment_score = %s
        WHERE review_id = %s
    """, (
        polarity,
        review_id
    ))

    count += 1

    if count % 1000 == 0:
        conn.commit()
        print(f"{count} processed...")

conn.commit()

print("\nSentiment generation completed.")

update_cursor.close()
cursor.close()
conn.close()