from getpass import getpass

import mysql.connector


def maintenance_db(database=None):
    user = input("MySQL maintenance username: ").strip()

    if not user or user == "booksense_user":
        raise ValueError(
            "Enter a separate MySQL maintenance account."
        )

    db = mysql.connector.connect(
        host="127.0.0.1",
        port=3306,
        user=user,
        password=getpass("MySQL password: "),
        database=database,
        charset="utf8mb4",
        ssl_disabled=False,
    )

    try:
        with db.cursor() as cur:
            cur.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
            row = cur.fetchone()

            if not row or not row[1]:
                raise RuntimeError(
                    "MySQL connection is not encrypted."
                )

    except Exception:
        db.close()
        raise

    return db