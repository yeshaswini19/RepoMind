
import json

from backend.app.storage.database import get_connection


def _serialize(data: dict) -> str:
    """Convert API data into JSON for raw evidence storage."""
    return json.dumps(data, ensure_ascii=False)


def save_github_repository(repository: dict) -> int:
    """Insert or update GitHub repository metadata."""

    owner = repository["owner"]["login"]

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO github_repositories (
                github_id, full_name, owner, name, description,
                default_branch, html_url, api_updated_at, raw_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(github_id)
            DO UPDATE SET
                full_name = excluded.full_name,
                owner = excluded.owner,
                name = excluded.name,
                description = excluded.description,
                default_branch = excluded.default_branch,
                html_url = excluded.html_url,
                api_updated_at = excluded.api_updated_at,
                fetched_at = CURRENT_TIMESTAMP,
                raw_json = excluded.raw_json
            """,
            (
                repository["id"],
                repository["full_name"],
                owner,
                repository["name"],
                repository.get("description"),
                repository.get("default_branch"),
                repository.get("html_url"),
                repository.get("updated_at"),
                _serialize(repository),
            ),
        )

    return repository["id"]


def save_pull_requests(
    github_id: int,
    pull_requests: list[dict],
) -> int:
    """Insert or update GitHub pull requests."""

    with get_connection() as connection:
        for pr in pull_requests:
            connection.execute(
                """
                INSERT INTO github_pull_requests (
                    github_id, pr_number, github_pr_id, title,
                    body, state, author_login, html_url,
                    created_at, updated_at, closed_at, merged_at,
                    raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(github_id, pr_number)
                DO UPDATE SET
                    github_pr_id = excluded.github_pr_id,
                    title = excluded.title,
                    body = excluded.body,
                    state = excluded.state,
                    author_login = excluded.author_login,
                    html_url = excluded.html_url,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at,
                    closed_at = excluded.closed_at,
                    merged_at = excluded.merged_at,
                    fetched_at = CURRENT_TIMESTAMP,
                    raw_json = excluded.raw_json
                """,
                (
                    github_id,
                    pr["number"],
                    pr["id"],
                    pr["title"],
                    pr.get("body"),
                    pr["state"],
                    (pr.get("user") or {}).get("login"),
                    pr.get("html_url"),
                    pr.get("created_at"),
                    pr.get("updated_at"),
                    pr.get("closed_at"),
                    pr.get("merged_at"),
                    _serialize(pr),
                ),
            )

    return len(pull_requests)


def save_issues(
    github_id: int,
    issues: list[dict],
) -> int:
    """Insert or update GitHub issues, excluding pull requests."""

    saved_issues = [
        issue for issue in issues
        if "pull_request" not in issue
    ]

    with get_connection() as connection:
        for issue in saved_issues:
            connection.execute(
                """
                INSERT INTO github_issues (
                    github_id, issue_number, github_issue_id,
                    title, body, state, author_login, html_url,
                    created_at, updated_at, closed_at, raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(github_id, issue_number)
                DO UPDATE SET
                    github_issue_id = excluded.github_issue_id,
                    title = excluded.title,
                    body = excluded.body,
                    state = excluded.state,
                    author_login = excluded.author_login,
                    html_url = excluded.html_url,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at,
                    closed_at = excluded.closed_at,
                    fetched_at = CURRENT_TIMESTAMP,
                    raw_json = excluded.raw_json
                """,
                (
                    github_id,
                    issue["number"],
                    issue["id"],
                    issue["title"],
                    issue.get("body"),
                    issue["state"],
                    (issue.get("user") or {}).get("login"),
                    issue.get("html_url"),
                    issue.get("created_at"),
                    issue.get("updated_at"),
                    issue.get("closed_at"),
                    _serialize(issue),
                ),
            )

    return len(saved_issues)


def save_pr_commits(
    github_id: int,
    pr_number: int,
    commits: list[dict],
) -> int:
    """Store commits associated with a GitHub pull request."""

    with get_connection() as connection:
        for position, commit in enumerate(commits, start=1):
            connection.execute(
                """
                INSERT INTO github_pr_commits (
                    github_id, pr_number, commit_sha,
                    commit_position, association_source,
                    association_confidence, raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(github_id, pr_number, commit_sha)
                DO UPDATE SET
                    commit_position = excluded.commit_position,
                    association_source = excluded.association_source,
                    association_confidence = excluded.association_confidence,
                    raw_json = excluded.raw_json
                """,
                (
                    github_id,
                    pr_number,
                    commit["sha"],
                    position,
                    "github_api",
                    None,
                    _serialize(commit),
                ),
            )

    return len(commits)


# =====================================================
# PULL REQUEST REVIEW COMMENTS
# =====================================================

def save_pr_review_comments(
    github_id: int,
    pr_number: int,
    comments: list[dict],
) -> int:
    """Insert or update inline pull request review comments."""

    with get_connection() as connection:
        for comment in comments:
            connection.execute(
                """
                INSERT INTO github_pr_review_comments (
                    github_comment_id,
                    github_id,
                    pr_number,
                    review_id,
                    in_reply_to_id,
                    author_login,
                    body,
                    commit_id,
                    original_commit_id,
                    path,
                    diff_hunk,
                    position,
                    original_position,
                    line,
                    original_line,
                    side,
                    start_line,
                    original_start_line,
                    start_side,
                    created_at,
                    updated_at,
                    html_url,
                    raw_json
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )

                ON CONFLICT(github_comment_id)
                DO UPDATE SET
                    review_id = excluded.review_id,
                    in_reply_to_id = excluded.in_reply_to_id,
                    author_login = excluded.author_login,
                    body = excluded.body,
                    commit_id = excluded.commit_id,
                    original_commit_id = excluded.original_commit_id,
                    path = excluded.path,
                    diff_hunk = excluded.diff_hunk,
                    position = excluded.position,
                    original_position = excluded.original_position,
                    line = excluded.line,
                    original_line = excluded.original_line,
                    side = excluded.side,
                    start_line = excluded.start_line,
                    original_start_line = excluded.original_start_line,
                    start_side = excluded.start_side,
                    updated_at = excluded.updated_at,
                    html_url = excluded.html_url,
                    fetched_at = CURRENT_TIMESTAMP,
                    raw_json = excluded.raw_json
                """,
                (
                    comment["id"],
                    github_id,
                    pr_number,
                    comment.get("pull_request_review_id"),
                    comment.get("in_reply_to_id"),
                    (comment.get("user") or {}).get("login"),
                    comment.get("body") or "",
                    comment.get("commit_id"),
                    comment.get("original_commit_id"),
                    comment.get("path"),
                    comment.get("diff_hunk"),
                    comment.get("position"),
                    comment.get("original_position"),
                    comment.get("line"),
                    comment.get("original_line"),
                    comment.get("side"),
                    comment.get("start_line"),
                    comment.get("original_start_line"),
                    comment.get("start_side"),
                    comment.get("created_at"),
                    comment.get("updated_at"),
                    comment.get("html_url"),
                    _serialize(comment),
                ),
            )

    return len(comments)


# =====================================================
# PULL REQUEST CONVERSATION COMMENTS
# =====================================================

def save_pr_comments(
    github_id: int,
    pr_number: int,
    comments: list[dict],
) -> int:
    """Insert or update general pull request conversation comments."""

    with get_connection() as connection:
        for comment in comments:
            connection.execute(
                """
                INSERT INTO github_pr_comments (
                    github_comment_id,
                    github_id,
                    pr_number,
                    author_login,
                    body,
                    created_at,
                    updated_at,
                    html_url,
                    raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(github_comment_id)
                DO UPDATE SET
                    author_login = excluded.author_login,
                    body = excluded.body,
                    updated_at = excluded.updated_at,
                    html_url = excluded.html_url,
                    fetched_at = CURRENT_TIMESTAMP,
                    raw_json = excluded.raw_json
                """,
                (
                    comment["id"],
                    github_id,
                    pr_number,
                    (comment.get("user") or {}).get("login"),
                    comment.get("body") or "",
                    comment.get("created_at"),
                    comment.get("updated_at"),
                    comment.get("html_url"),
                    _serialize(comment),
                ),
            )

    return len(comments)


# =====================================================
# ISSUE COMMENTS
# =====================================================

def save_issue_comments(
    github_id: int,
    issue_number: int,
    comments: list[dict],
) -> int:
    """Insert or update GitHub issue discussion comments."""

    with get_connection() as connection:
        for comment in comments:
            connection.execute(
                """
                INSERT INTO github_issue_comments (
                    github_comment_id,
                    github_id,
                    issue_number,
                    author_login,
                    body,
                    created_at,
                    updated_at,
                    html_url,
                    raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(github_comment_id)
                DO UPDATE SET
                    author_login = excluded.author_login,
                    body = excluded.body,
                    updated_at = excluded.updated_at,
                    html_url = excluded.html_url,
                    fetched_at = CURRENT_TIMESTAMP,
                    raw_json = excluded.raw_json
                """,
                (
                    comment["id"],
                    github_id,
                    issue_number,
                    (comment.get("user") or {}).get("login"),
                    comment.get("body") or "",
                    comment.get("created_at"),
                    comment.get("updated_at"),
                    comment.get("html_url"),
                    _serialize(comment),
                ),
            )

    return len(comments)


# =====================================================
# LOCAL REPOSITORY TO GITHUB REPOSITORY MAPPING
# =====================================================

def link_repository_clone(
    repository_id: int,
    github_id: int,
) -> bool:
    """
    Link a local repository to a GitHub repository.

    Multiple GitHub repositories can be linked to one
    local repository.

    Returns True if a new mapping was created.
    Returns False if the mapping already existed.
    """

    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO github_repository_clones (
                github_id,
                repository_id
            )
            VALUES (?, ?)
            ON CONFLICT(github_id, repository_id) DO NOTHING
            """,
            (github_id, repository_id),
        )

        return cursor.rowcount == 1


def get_linked_github_repositories(
    repository_id: int,
) -> list[dict]:
    """
    Retrieve all GitHub repositories linked to a local repository.
    """

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                gr.github_id,
                gr.full_name,
                gr.owner,
                gr.name,
                gr.description,
                gr.default_branch,
                gr.html_url
            FROM github_repository_clones AS gc
            JOIN github_repositories AS gr
                ON gc.github_id = gr.github_id
            WHERE gc.repository_id = ?
            ORDER BY gr.full_name
            """,
            (repository_id,),
        ).fetchall()

    return [dict(row) for row in rows]
