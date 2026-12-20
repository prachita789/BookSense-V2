from pathlib import Path
from dotenv import dotenv_values

# Load local environment configuration
env = dotenv_values(
    Path(__file__).with_name(".env"),
    interpolate=False
)


class Config:

    SECRET_KEY = env["SECRET_KEY"]

    MYSQL_HOST = env["MYSQL_HOST"]
    MYSQL_USER = env["MYSQL_USER"]
    MYSQL_PASSWORD = env["MYSQL_PASSWORD"]
    MYSQL_DB = env["MYSQL_DB"]

    MYSQL_CURSORCLASS = "DictCursor"
    MYSQL_CHARSET = "utf8mb4"

    MYSQL_CUSTOM_OPTIONS = {
        "ssl_mode": "REQUIRED"
    }