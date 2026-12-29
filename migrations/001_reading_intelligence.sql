-- BookSense V2
-- Migration 001: Reading Intelligence
-- Run after the existing V2 tables have been created.

USE booksense_v2;

-- Reading history

CREATE TABLE IF NOT EXISTS reading_history (

    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    user_id BIGINT UNSIGNED NOT NULL,

    goodreads_id BIGINT NOT NULL,

    started_at DATETIME NULL,

    completed_at DATETIME NOT NULL,

    CONSTRAINT fk_history_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE CASCADE,

    CONSTRAINT fk_history_book
        FOREIGN KEY (goodreads_id)
        REFERENCES goodreads_books(goodreads_id)
        ON DELETE RESTRICT,

    INDEX idx_history_user_date (
        user_id, completed_at
    ),

    INDEX idx_history_user_book (
        user_id, goodreads_id
    )

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- Annual reading goals

CREATE TABLE IF NOT EXISTS reading_goals (

    user_id BIGINT UNSIGNED NOT NULL,

    goal_year SMALLINT UNSIGNED NOT NULL,

    target_books SMALLINT UNSIGNED NOT NULL,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (user_id, goal_year),

    CONSTRAINT fk_goal_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE CASCADE,

    CONSTRAINT chk_goal_target
        CHECK (target_books > 0)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- Import existing completed books

INSERT INTO reading_history (
    user_id,
    goodreads_id,
    started_at,
    completed_at
)

SELECT
    w.user_id,
    w.goodreads_id,
    w.started_at,
    w.completed_at

FROM user_books AS w

LEFT JOIN reading_history AS h
    ON h.user_id = w.user_id
    AND h.goodreads_id = w.goodreads_id
    AND h.completed_at = w.completed_at

WHERE w.status = 'Read'
    AND w.completed_at IS NOT NULL
    AND h.id IS NULL;