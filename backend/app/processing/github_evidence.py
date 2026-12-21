
from typing import Any

from backend.app.processing.evidence import EvidenceRecord


def _get_required_value(
    record: dict[str, Any],
    field: str,
) -> str:
    """Validate and return a required non-empty string field."""

    value = record.get(field)

    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Record must contain a valid {field}.")

    return value.strip()


def _get_optional_text(
    record: dict[str, Any],
    field: str,
) -> str | None:
    """Return an optional text field."""

    value = record.get(field)

    if value is None:
        return None

    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string or None.")

    return value.strip() or None


def pull_request_to_evidence(
    repository: str,
    pull_request: dict[str, Any],
) -> EvidenceRecord:
    """Convert a stored GitHub pull request into evidence."""

    pr_number = pull_request.get("pr_number")

    if not isinstance(pr_number, int) or isinstance(pr_number, bool):
        raise ValueError("Pull request must contain a valid pr_number.")

    title = _get_required_value(pull_request, "title")
    body = _get_optional_text(pull_request, "body")

    content = title

    if body:
        content = f"{title}\n\n{body}"

    return EvidenceRecord.from_source(
        repository=repository,
        source_type="github_pull_request",
        source_id=f"pr:{pr_number}",
        content=content,
        created_at=pull_request.get("created_at"),
        metadata={
            "pr_number": pr_number,
            "github_pr_id": pull_request.get("github_pr_id"),
            "state": pull_request.get("state"),
            "author_login": pull_request.get("author_login"),
            "html_url": pull_request.get("html_url"),
            "merged_at": pull_request.get("merged_at"),
            "closed_at": pull_request.get("closed_at"),
        },
    )


def issue_to_evidence(
    repository: str,
    issue: dict[str, Any],
) -> EvidenceRecord:
    """Convert a stored GitHub issue into evidence."""

    issue_number = issue.get("issue_number")

    if not isinstance(issue_number, int) or isinstance(issue_number, bool):
        raise ValueError("Issue must contain a valid issue_number.")

    title = _get_required_value(issue, "title")
    body = _get_optional_text(issue, "body")

    content = title

    if body:
        content = f"{title}\n\n{body}"

    return EvidenceRecord.from_source(
        repository=repository,
        source_type="github_issue",
        source_id=f"issue:{issue_number}",
        content=content,
        created_at=issue.get("created_at"),
        metadata={
            "issue_number": issue_number,
            "github_issue_id": issue.get("github_issue_id"),
            "state": issue.get("state"),
            "author_login": issue.get("author_login"),
            "html_url": issue.get("html_url"),
            "closed_at": issue.get("closed_at"),
        },
    )


def pr_review_comment_to_evidence(
    repository: str,
    comment: dict[str, Any],
) -> EvidenceRecord:
    """Convert an inline pull request review comment into evidence."""

    comment_id = comment.get("github_comment_id")

    if not isinstance(comment_id, int) or isinstance(comment_id, bool):
        raise ValueError("Review comment must contain a valid github_comment_id.")

    body = _get_required_value(comment, "body")

    return EvidenceRecord.from_source(
        repository=repository,
        source_type="github_pr_review_comment",
        source_id=f"review_comment:{comment_id}",
        content=body,
        created_at=comment.get("created_at"),
        metadata={
            "pr_number": comment.get("pr_number"),
            "author_login": comment.get("author_login"),
            "path": comment.get("path"),
            "diff_hunk": comment.get("diff_hunk"),
            "line": comment.get("line"),
            "original_line": comment.get("original_line"),
            "commit_id": comment.get("commit_id"),
            "in_reply_to_id": comment.get("in_reply_to_id"),
            "html_url": comment.get("html_url"),
        },
    )


def pr_comment_to_evidence(
    repository: str,
    comment: dict[str, Any],
) -> EvidenceRecord:
    """Convert a general pull request conversation comment into evidence."""

    comment_id = comment.get("github_comment_id")

    if not isinstance(comment_id, int) or isinstance(comment_id, bool):
        raise ValueError("PR comment must contain a valid github_comment_id.")

    body = _get_required_value(comment, "body")

    return EvidenceRecord.from_source(
        repository=repository,
        source_type="github_pr_comment",
        source_id=f"pr_comment:{comment_id}",
        content=body,
        created_at=comment.get("created_at"),
        metadata={
            "pr_number": comment.get("pr_number"),
            "author_login": comment.get("author_login"),
            "html_url": comment.get("html_url"),
        },
    )


def issue_comment_to_evidence(
    repository: str,
    comment: dict[str, Any],
) -> EvidenceRecord:
    """Convert a GitHub issue discussion comment into evidence."""

    comment_id = comment.get("github_comment_id")

    if not isinstance(comment_id, int) or isinstance(comment_id, bool):
        raise ValueError("Issue comment must contain a valid github_comment_id.")

    body = _get_required_value(comment, "body")

    return EvidenceRecord.from_source(
        repository=repository,
        source_type="github_issue_comment",
        source_id=f"issue_comment:{comment_id}",
        content=body,
        created_at=comment.get("created_at"),
        metadata={
            "issue_number": comment.get("issue_number"),
            "author_login": comment.get("author_login"),
            "html_url": comment.get("html_url"),
        },
    )
