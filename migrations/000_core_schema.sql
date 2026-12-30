-- BookSense V2 core tables
-- Run after the Goodreads import and before 001_reading_intelligence.sql.

USE booksense_v2;

-- User accounts

CREATE TABLE IF NOT EXISTS users (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL,
    password VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_users_email (email)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


-- Wishlist and reading status

CREATE TABLE IF NOT EXISTS user_books (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    goodreads_id BIGINT NOT NULL,

    status ENUM(
        'Want to Read',
        'Currently Reading',
        'Read',
        'Abandoned'
    ) NOT NULL DEFAULT 'Want to Read',

    started_at DATETIME DEFAULT NULL,
    completed_at DATETIME DEFAULT NULL,
    added_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uq_user_book (user_id, goodreads_id),

    KEY idx_user_status (user_id, status),
    KEY fk_user_books_book (goodreads_id),

    CONSTRAINT fk_user_books_book
        FOREIGN KEY (goodreads_id)
        REFERENCES goodreads_books (goodreads_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_user_books_user
        FOREIGN KEY (user_id)
        REFERENCES users (id)
        ON DELETE CASCADE

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


-- Reading preferences

CREATE TABLE IF NOT EXISTS user_preferences (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    preference_type VARCHAR(50) NOT NULL,
    preference_value VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uq_user_preference (
        user_id,
        preference_type,
        preference_value
    ),

    CONSTRAINT fk_user_preferences_user
        FOREIGN KEY (user_id)
        REFERENCES users (id)
        ON DELETE CASCADE

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;


-- User ratings

CREATE TABLE IF NOT EXISTS user_ratings (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    goodreads_id BIGINT NOT NULL,
    rating DECIMAL(2,1) NOT NULL,

    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uq_user_rating (user_id, goodreads_id),

    KEY idx_rating_book (goodreads_id),

    CONSTRAINT fk_user_ratings_book
        FOREIGN KEY (goodreads_id)
        REFERENCES goodreads_books (goodreads_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_user_ratings_user
        FOREIGN KEY (user_id)
        REFERENCES users (id)
        ON DELETE CASCADE,

    CONSTRAINT chk_user_rating
        CHECK (
            rating IN (
                1.0, 1.5, 2.0, 2.5, 3.0,
                3.5, 4.0, 4.5, 5.0
            )
        )

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;