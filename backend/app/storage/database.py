
import sqlite3
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATABASE_PATH = PROJECT_ROOT / "data" / "repomind.db"


SCHEMA = """
-- =====================================================
-- LOCAL GIT REPOSITORIES
-- =====================================================

CREATE TABLE IF NOT EXISTS repositories (
    repository_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    local_path TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);


-- =====================================================
-- GIT COMMITS
-- =====================================================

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


-- =====================================================
-- GIT FILE CHANGES
-- =====================================================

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


-- =====================================================
-- FULL-TEXT SEARCH (FTS5)
-- =====================================================

CREATE VIRTUAL TABLE IF NOT EXISTS commits_fts
USING fts5(
    repository_id UNINDEXED,
    commit_sha UNINDEXED,
    message,
    author_name
);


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


CREATE TRIGGER IF NOT EXISTS commits_ad
AFTER DELETE ON commits
BEGIN
    DELETE FROM commits_fts
    WHERE rowid = old.rowid;
END;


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


INSERT INTO commits_fts(
    rowid, repository_id, commit_sha, message, author_name
)
SELECT
    c.rowid,
    c.repository_id,
    c.commit_sha,
    c.message,
    c.author_name
FROM commits AS c
WHERE NOT EXISTS (
    SELECT 1
    FROM commits_fts AS f
    WHERE f.rowid = c.rowid
);


-- =====================================================
-- GITHUB REPOSITORIES
-- =====================================================

CREATE TABLE IF NOT EXISTS github_repositories (
    github_id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL UNIQUE,
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    default_branch TEXT,
    html_url TEXT,
    api_updated_at TEXT,
    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    raw_json TEXT NOT NULL,

    CHECK (json_valid(raw_json))
);


-- =====================================================
-- GITHUB PULL REQUESTS
-- =====================================================

CREATE TABLE IF NOT EXISTS github_pull_requests (
    github_id INTEGER NOT NULL,
    pr_number INTEGER NOT NULL,
    github_pr_id INTEGER NOT NULL UNIQUE,
    title TEXT NOT NULL,
    body TEXT,
    state TEXT NOT NULL,
    author_login TEXT,
    html_url TEXT,
    created_at TEXT,
    updated_at TEXT,
    closed_at TEXT,
    merged_at TEXT,
    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    raw_json TEXT NOT NULL,

    PRIMARY KEY (github_id, pr_number),

    FOREIGN KEY (github_id)
        REFERENCES github_repositories(github_id)
        ON DELETE CASCADE,

    CHECK (json_valid(raw_json))
);


-- =====================================================
-- GITHUB ISSUES
-- Pull requests are excluded from this table.
-- =====================================================

CREATE TABLE IF NOT EXISTS github_issues (
    github_id INTEGER NOT NULL,
    issue_number INTEGER NOT NULL,
    github_issue_id INTEGER NOT NULL UNIQUE,
    title TEXT NOT NULL,
    body TEXT,
    state TEXT NOT NULL,
    author_login TEXT,
    html_url TEXT,
    created_at TEXT,
    updated_at TEXT,
    closed_at TEXT,
    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    raw_json TEXT NOT NULL,

    PRIMARY KEY (github_id, issue_number),

    FOREIGN KEY (github_id)
        REFERENCES github_repositories(github_id)
        ON DELETE CASCADE,

    CHECK (json_valid(raw_json))
);


-- =====================================================
-- PULL REQUEST TO COMMIT RELATIONSHIPS
-- =====================================================

CREATE TABLE IF NOT EXISTS github_pr_commits (
    github_id INTEGER NOT NULL,
    pr_number INTEGER NOT NULL,
    commit_sha TEXT NOT NULL,
    commit_position INTEGER,
    association_source TEXT NOT NULL,
    association_confidence REAL,
    raw_json TEXT NOT NULL,

    PRIMARY KEY (github_id, pr_number, commit_sha),

    FOREIGN KEY (github_id, pr_number)
        REFERENCES github_pull_requests(github_id, pr_number)
        ON DELETE CASCADE,

    CHECK (
        association_confidence IS NULL
        OR association_confidence BETWEEN 0 AND 1
    ),

    CHECK (json_valid(raw_json))
);


-- =====================================================
-- GITHUB PR REVIEW COMMENTS
-- Inline comments attached to code diffs.
-- =====================================================

CREATE TABLE IF NOT EXISTS github_pr_review_comments (
    github_comment_id INTEGER PRIMARY KEY,
    github_id INTEGER NOT NULL,
    pr_number INTEGER NOT NULL,
    review_id INTEGER,
    in_reply_to_id INTEGER,

    author_login TEXT,
    body TEXT NOT NULL,

    commit_id TEXT,
    original_commit_id TEXT,

    path TEXT,
    diff_hunk TEXT,

    position INTEGER,
    original_position INTEGER,

    line INTEGER,
    original_line INTEGER,
    side TEXT,

    start_line INTEGER,
    original_start_line INTEGER,
    start_side TEXT,

    created_at TEXT,
    updated_at TEXT,
    html_url TEXT,

    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    raw_json TEXT NOT NULL,

    FOREIGN KEY (github_id, pr_number)
        REFERENCES github_pull_requests(github_id, pr_number)
        ON DELETE CASCADE,

    CHECK (json_valid(raw_json))
);


-- =====================================================
-- GITHUB PR CONVERSATION COMMENTS
-- General discussion comments on pull requests.
-- =====================================================

CREATE TABLE IF NOT EXISTS github_pr_comments (
    github_comment_id INTEGER PRIMARY KEY,
    github_id INTEGER NOT NULL,
    pr_number INTEGER NOT NULL,

    author_login TEXT,
    body TEXT NOT NULL,

    created_at TEXT,
    updated_at TEXT,
    html_url TEXT,

    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    raw_json TEXT NOT NULL,

    FOREIGN KEY (github_id, pr_number)
        REFERENCES github_pull_requests(github_id, pr_number)
        ON DELETE CASCADE,

    CHECK (json_valid(raw_json))
);


-- =====================================================
-- GITHUB ISSUE COMMENTS
-- General discussion comments on issues.
-- =====================================================

CREATE TABLE IF NOT EXISTS github_issue_comments (
    github_comment_id INTEGER PRIMARY KEY,
    github_id INTEGER NOT NULL,
    issue_number INTEGER NOT NULL,

    author_login TEXT,
    body TEXT NOT NULL,

    created_at TEXT,
    updated_at TEXT,
    html_url TEXT,

    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    raw_json TEXT NOT NULL,

    FOREIGN KEY (github_id, issue_number)
        REFERENCES github_issues(github_id, issue_number)
        ON DELETE CASCADE,

    CHECK (json_valid(raw_json))
);


-- =====================================================
-- REMOTE REPOSITORY TO LOCAL CLONE MAPPING
-- =====================================================

CREATE TABLE IF NOT EXISTS github_repository_clones (
    github_id INTEGER NOT NULL,
    repository_id INTEGER NOT NULL,

    PRIMARY KEY (github_id, repository_id),

    FOREIGN KEY (github_id)
        REFERENCES github_repositories(github_id)
        ON DELETE CASCADE,

    FOREIGN KEY (repository_id)
        REFERENCES repositories(repository_id)
        ON DELETE CASCADE
);


-- =====================================================
-- GITHUB LOOKUP INDEXES
-- =====================================================

CREATE INDEX IF NOT EXISTS idx_github_prs_repository
ON github_pull_requests(github_id);

CREATE INDEX IF NOT EXISTS idx_github_prs_state
ON github_pull_requests(github_id, state);

CREATE INDEX IF NOT EXISTS idx_github_issues_repository
ON github_issues(github_id);

CREATE INDEX IF NOT EXISTS idx_github_issues_state
ON github_issues(github_id, state);

CREATE INDEX IF NOT EXISTS idx_github_pr_commits_sha
ON github_pr_commits(commit_sha);


-- =====================================================
-- DISCUSSION LOOKUP INDEXES
-- =====================================================

CREATE INDEX IF NOT EXISTS idx_pr_review_comments_parent
ON github_pr_review_comments(github_id, pr_number);

CREATE INDEX IF NOT EXISTS idx_pr_review_comments_author
ON github_pr_review_comments(author_login);

CREATE INDEX IF NOT EXISTS idx_pr_review_comments_path
ON github_pr_review_comments(github_id, pr_number, path);

CREATE INDEX IF NOT EXISTS idx_pr_comments_parent
ON github_pr_comments(github_id, pr_number);

CREATE INDEX IF NOT EXISTS idx_pr_comments_author
ON github_pr_comments(author_login);

CREATE INDEX IF NOT EXISTS idx_issue_comments_parent
ON github_issue_comments(github_id, issue_number);

CREATE INDEX IF NOT EXISTS idx_issue_comments_author
ON github_issue_comments(author_login);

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
