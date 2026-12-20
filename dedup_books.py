"""
One-off cleanup: remove EXACT duplicate book records.

A duplicate is defined strictly as two rows that share the same
normalized title (case-insensitive) AND the same authors AND the same
image. Books that merely share a title (e.g. the many different
"Selected Poems" volumes by different authors) are NOT touched.

For each duplicate group the lowest id is kept; any reviews / ratings /
wishlist rows pointing at the removed copies are repointed to the kept
id first so no user data is orphaned.
"""

from db_maintenance import maintenance_db

conn = maintenance_db("booksense_amazon")
cur = conn.cursor(dictionary=True)

# Identify exact-duplicate groups and the id we keep (the lowest one).
cur.execute("""
    SELECT MIN(id) AS keep_id, LOWER(title) AS t, authors, image
    FROM books
    GROUP BY LOWER(title), authors, image
    HAVING COUNT(*) > 1
""")
groups = cur.fetchall()

removed = 0
repointed = 0

for g in groups:
    keep_id = g["keep_id"]

    cur.execute("""
        SELECT id FROM books
        WHERE LOWER(title) = %s
          AND authors <=> %s
          AND image   <=> %s
          AND id <> %s
    """, (g["t"], g["authors"], g["image"], keep_id))

    dup_ids = [r["id"] for r in cur.fetchall()]

    for dup_id in dup_ids:
        # Repoint dependent rows to the kept copy.
        for table in ("reviews", "ratings", "wishlist"):
            cur.execute(
                f"UPDATE {table} SET book_id = %s WHERE book_id = %s",
                (keep_id, dup_id),
            )
            repointed += cur.rowcount

        cur.execute("DELETE FROM books WHERE id = %s", (dup_id,))
        removed += cur.rowcount

conn.commit()

print(f"Duplicate groups processed : {len(groups)}")
print(f"Dependent rows repointed   : {repointed}")
print(f"Duplicate books removed    : {removed}")

cur.close()
conn.close()
