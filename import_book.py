import pandas as pd
from db_maintenance import maintenance_db

df = pd.read_csv("dataset/books_data.csv")

# Development sample
df = df.head(50000)

conn = maintenance_db(database="booksense_amazon")

cursor = conn.cursor()

for _, row in df.iterrows():

    cursor.execute(
        """
        INSERT INTO books
        (
            title,
            description,
            authors,
            categories,
            publisher,
            published_date,
            image,
            preview_link,
            info_link
        )
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """,
        (
            str(row["Title"]),
            str(row["description"]),
            str(row["authors"]),
            str(row["categories"]),
            str(row["publisher"]),
            str(row["publishedDate"]),
            str(row["image"]),
            str(row["previewLink"]),
            str(row["infoLink"]),
        ),
    )

conn.commit()
print("Books Imported")
