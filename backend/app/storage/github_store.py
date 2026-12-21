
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
                github_id,
                full_name,
                owner,
                name,
                description,
                default_branch,
                html_url,
                api_updated_at,
                raw_json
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
                    github_id,
                    pr_number,
                    github_pr_id,
                    title,
                    body,
                    state,
                    author_login,
                    html_url,
                    created_at,
                    updated_at,
                    closed_at,
                    merged_at,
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
    """Insert or update GitHub issues."""

    with get_connection() as connection:
        for issue in issues:

            # GitHub's issues endpoint can also return pull requests.
            if "pull_request" in issue:
                continue

            connection.execute(
                """
                INSERT INTO github_issues (
                    github_id,
                    issue_number,
                    github_issue_id,
                    title,
                    body,
                    state,
                    author_login,
                    html_url,
                    created_at,
                    updated_at,
                    closed_at,
                    raw_json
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

    return len(pull_requests := [
        issue for issue in issues
        if "pull_request" not in issue
    ])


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
                    github_id,
                    pr_number,
                    commit_sha,
                    commit_position,
                    association_source,
                    association_confidence,
                    raw_json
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
