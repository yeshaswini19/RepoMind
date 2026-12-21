
from pathlib import Path

from backend.app.storage.database import get_connection


DEFAULT_EVIDENCE_LIMIT = 500


def _validate_limit(limit: int | None) -> None:
    """Validate an optional evidence retrieval limit."""

    if limit is not None:
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValueError("Limit must be a positive integer or None.")

        if limit <= 0:
            raise ValueError("Limit must be greater than zero or None.")


def get_git_commit_evidence(
    repository_path: str | Path,
    limit: int | None = DEFAULT_EVIDENCE_LIMIT,
) -> list[dict]:
    """Retrieve Git commit records for a local repository."""

    _validate_limit(limit)

    path = Path(repository_path).expanduser().resolve()

    query = """
        SELECT
            c.commit_sha,
            c.author_name,
            c.author_email,
            c.message,
            c.committed_at,
            c.parent_shas
        FROM commits AS c
        JOIN repositories AS r
            ON c.repository_id = r.repository_id
        WHERE r.local_path = ?
        ORDER BY c.committed_at DESC, c.commit_sha DESC
    """

    params = [str(path)]

    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)

    with get_connection() as connection:
        rows = connection.execute(query, params).fetchall()

    return [dict(row) for row in rows]


def get_git_file_change_evidence(
    repository_path: str | Path,
    limit: int | None = DEFAULT_EVIDENCE_LIMIT,
) -> list[dict]:
    """Retrieve Git file changes and their associated commit metadata."""

    _validate_limit(limit)

    path = Path(repository_path).expanduser().resolve()

    query = """
        SELECT
            fc.change_id,
            fc.commit_sha,
            fc.change_type,
            fc.old_path,
            fc.new_path,
            fc.is_binary,
            fc.patch,
            c.message,
            c.author_name,
            c.committed_at
        FROM file_changes AS fc
        JOIN commits AS c
            ON fc.repository_id = c.repository_id
            AND fc.commit_sha = c.commit_sha
        JOIN repositories AS r
            ON fc.repository_id = r.repository_id
        WHERE r.local_path = ?
        ORDER BY c.committed_at DESC, fc.change_id DESC
    """

    params = [str(path)]

    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)

    with get_connection() as connection:
        rows = connection.execute(query, params).fetchall()

    return [dict(row) for row in rows]


def _get_linked_github_ids(repository_path: str | Path) -> list[int]:
    """Retrieve GitHub repository IDs linked to a local repository."""

    path = Path(repository_path).expanduser().resolve()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT gc.github_id
            FROM github_repository_clones AS gc
            JOIN repositories AS r
                ON gc.repository_id = r.repository_id
            WHERE r.local_path = ?
            ORDER BY gc.github_id
            """,
            (str(path),),
        ).fetchall()

    return [row["github_id"] for row in rows]


def _get_github_evidence(
    repository_path: str | Path,
    table: str,
    id_column: str,
    limit: int | None,
) -> list[dict]:
    """Retrieve evidence from a GitHub table for linked repositories."""

    _validate_limit(limit)

    github_ids = _get_linked_github_ids(repository_path)

    if not github_ids:
        return []

    placeholders = ", ".join("?" for _ in github_ids)

    query = f"""
        SELECT *
        FROM {table}
        WHERE github_id IN ({placeholders})
        ORDER BY created_at DESC, {id_column} DESC
    """

    params = list(github_ids)

    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)

    with get_connection() as connection:
        rows = connection.execute(query, params).fetchall()

    return [dict(row) for row in rows]


def get_pull_request_evidence(
    repository_path: str | Path,
    limit: int | None = DEFAULT_EVIDENCE_LIMIT,
) -> list[dict]:
    """Retrieve pull requests from linked GitHub repositories."""

    return _get_github_evidence(
        repository_path,
        "github_pull_requests",
        "pr_number",
        limit,
    )


def get_issue_evidence(
    repository_path: str | Path,
    limit: int | None = DEFAULT_EVIDENCE_LIMIT,
) -> list[dict]:
    """Retrieve issues from linked GitHub repositories."""

    return _get_github_evidence(
        repository_path,
        "github_issues",
        "issue_number",
        limit,
    )


def get_pr_review_comment_evidence(
    repository_path: str | Path,
    limit: int | None = DEFAULT_EVIDENCE_LIMIT,
) -> list[dict]:
    """Retrieve inline pull request review comments."""

    return _get_github_evidence(
        repository_path,
        "github_pr_review_comments",
        "github_comment_id",
        limit,
    )


def get_pr_comment_evidence(
    repository_path: str | Path,
    limit: int | None = DEFAULT_EVIDENCE_LIMIT,
) -> list[dict]:
    """Retrieve pull request conversation comments."""

    return _get_github_evidence(
        repository_path,
        "github_pr_comments",
        "github_comment_id",
        limit,
    )


def get_issue_comment_evidence(
    repository_path: str | Path,
    limit: int | None = DEFAULT_EVIDENCE_LIMIT,
) -> list[dict]:
    """Retrieve issue discussion comments."""

    return _get_github_evidence(
        repository_path,
        "github_issue_comments",
        "github_comment_id",
        limit,
    )
