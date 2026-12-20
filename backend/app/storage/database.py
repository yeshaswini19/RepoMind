
import sqlite3
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATABASE_PATH = PROJECT_ROOT / "data" / "repomind.db"


SCHEMA = """
CREATE TABLE IF NOT EXISTS repositories (
    repository_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    local_path TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS commits (
    repository_id INTEGER NOT NULL,
    commit_sha TEXT NOT NULL,
    author_name TEXT,
    author_email TEXT,
    message TEXT NOT NULL,
    committed_at TEXT NOT NULL,
    parent_shas TEXT NOT NULL DEFAULT '[]',

    PRIMARY KEY (repository_id, commit_sha),

    FOREIGN KEY (repository_id)
        REFERENCES repositories(repository_id)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS file_changes (
    change_id INTEGER PRIMARY KEY AUTOINCREMENT,
    repository_id INTEGER NOT NULL,
    commit_sha TEXT NOT NULL,
    change_type TEXT NOT NULL,
    old_path TEXT,
    new_path TEXT,
    is_binary INTEGER NOT NULL DEFAULT 0,
    patch TEXT,

    FOREIGN KEY (repository_id, commit_sha)
        REFERENCES commits(repository_id, commit_sha)
        ON DELETE CASCADE
);

-- Full-text search index for commit messages and authors.
CREATE VIRTUAL TABLE IF NOT EXISTS commits_fts
USING fts5(
    repository_id UNINDEXED,
    commit_sha UNINDEXED,
    message,
    author_name
);

-- Automatically index newly inserted commits.
CREATE TRIGGER IF NOT EXISTS commits_ai
AFTER INSERT ON commits
BEGIN
    INSERT INTO commits_fts(
        rowid, repository_id, commit_sha, message, author_name
    )
    VALUES (
        new.rowid,
        new.repository_id,
        new.commit_sha,
        new.message,
        new.author_name
    );
END;

-- Remove deleted commits from the full-text index.
CREATE TRIGGER IF NOT EXISTS commits_ad
AFTER DELETE ON commits
BEGIN
    DELETE FROM commits_fts
    WHERE rowid = old.rowid;
END;

-- Keep the full-text index synchronized when commits are updated.
CREATE TRIGGER IF NOT EXISTS commits_au
AFTER UPDATE ON commits
BEGIN
    DELETE FROM commits_fts
    WHERE rowid = old.rowid;

    INSERT INTO commits_fts(
        rowid, repository_id, commit_sha, message, author_name
    )
    VALUES (
        new.rowid,
        new.repository_id,
        new.commit_sha,
        new.message,
        new.author_name
    );
END;

-- Index commits that were already stored before FTS5 was introduced.
INSERT INTO commits_fts(
    rowid, repository_id, commit_sha, message, author_name
)
SELECT
    c.rowid, c.repository_id, c.commit_sha, c.message, c.author_name
FROM commits AS c
WHERE NOT EXISTS (
    SELECT 1
    FROM commits_fts AS f
    WHERE f.rowid = c.rowid
);
"""


def get_connection() -> sqlite3.Connection:
    """Create a SQLite connection with foreign-key enforcement."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize_database() -> None:
    """Create RepoMind's database tables if they do not exist."""
    with get_connection() as connection:
        connection.executescript(SCHEMA)
