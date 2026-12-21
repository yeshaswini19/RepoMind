
import json
from pathlib import Path
from typing import Any

from backend.app.processing.evidence import EvidenceRecord
from backend.app.processing.git_evidence import commit_to_evidence
from backend.app.processing.github_evidence import (
    pull_request_to_evidence,
    issue_to_evidence,
    pr_review_comment_to_evidence,
    pr_comment_to_evidence,
    issue_comment_to_evidence,
)
from backend.app.storage import evidence_queries
from backend.app.storage.github_store import get_linked_github_repositories


def _decode_parent_shas(commit: dict[str, Any]) -> dict[str, Any]:
    """Convert stored JSON parent SHAs into a Python list."""

    normalized = dict(commit)
    parent_shas = normalized.get("parent_shas", [])

    if isinstance(parent_shas, str):
        try:
            parent_shas = json.loads(parent_shas)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Invalid parent_shas JSON for commit "
                f"{normalized.get('commit_sha')}: {exc}"
            ) from exc

    if not isinstance(parent_shas, list):
        raise ValueError(
            f"parent_shas must decode to a list for commit "
            f"{normalized.get('commit_sha')}."
        )

    normalized["parent_shas"] = parent_shas
    return normalized


def _file_change_to_evidence(
    repository: str,
    change: dict[str, Any],
) -> EvidenceRecord:
    """Convert a stored Git file change into standardized evidence."""

    commit_sha = change.get("commit_sha")

    if not isinstance(commit_sha, str) or not commit_sha.strip():
        raise ValueError("File change must contain a valid commit_sha.")

    change_type = change.get("change_type", "modified")
    old_path = change.get("old_path")
    new_path = change.get("new_path")
    is_binary = bool(change.get("is_binary", False))
    patch = change.get("patch") or ""

    path_description = (
        f"from {old_path} to {new_path}"
        if old_path and new_path and old_path != new_path
        else f"at {new_path or old_path or 'unknown path'}"
    )

    content = (
        f"File {change_type} {path_description} "
        f"in commit {commit_sha}."
    )

    if patch and not is_binary:
        content += f"\n\nPatch:\n{patch}"

    source_id = (
        f"{commit_sha}:{change_type}:"
        f"{old_path or ''}:{new_path or ''}"
    )

    return EvidenceRecord.from_source(
        repository=repository,
        source_type="git_file_change",
        source_id=source_id,
        content=content,
        created_at=change.get("committed_at"),
        metadata={
            "commit_sha": commit_sha,
            "commit_message": change.get("message"),
            "author_name": change.get("author_name"),
            "change_type": change_type,
            "old_path": old_path,
            "new_path": new_path,
            "is_binary": is_binary,
            "change_id": change.get("change_id"),
        },
    )


def _convert_github_record(
    converter,
    repository: str,
    record: dict[str, Any],
) -> EvidenceRecord:
    """Call a GitHub converter with its expected argument name."""

    if converter is pull_request_to_evidence:
        return converter(repository, record)

    if converter is issue_to_evidence:
        return converter(repository, record)

    return converter(repository, record)


def _get_local_repository_id(repository_path: Path) -> int:
    """Resolve a local repository path to its database ID."""

    from backend.app.storage.database import get_connection

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT repository_id
            FROM repositories
            WHERE local_path = ?
            """,
            (str(repository_path),),
        ).fetchone()

    if row is None:
        raise ValueError(
            f"Repository has not been registered in the database: "
            f"{repository_path}"
        )

    return row["repository_id"]


def collect_repository_evidence(
    repository_path: str | Path,
    limit_per_source: int | None = 500,
    include_github: bool = True,
) -> list[EvidenceRecord]:
    """
    Collect and normalize stored Git and GitHub evidence.

    Git evidence uses the local repository path as its identity.
    GitHub evidence uses its canonical full_name.
    """

    path = Path(repository_path).expanduser().resolve()

    if not path.is_dir():
        raise FileNotFoundError(
            f"Repository directory not found: {path}"
        )

    if (
        limit_per_source is not None
        and (
            isinstance(limit_per_source, bool)
            or not isinstance(limit_per_source, int)
            or limit_per_source <= 0
        )
    ):
        raise ValueError(
            "limit_per_source must be a positive integer or None."
        )

    repository = str(path)
    evidence: list[EvidenceRecord] = []

    # 1. Retrieve and normalize Git commits.
    commits = evidence_queries.get_git_commit_evidence(
        path,
        limit=limit_per_source,
    )

    for commit in commits:
        normalized_commit = _decode_parent_shas(commit)

        evidence.append(
            commit_to_evidence(
                repository=repository,
                commit=normalized_commit,
            )
        )

    # 2. Retrieve and normalize individual file changes.
    file_changes = evidence_queries.get_git_file_change_evidence(
        path,
        limit=limit_per_source,
    )

    for change in file_changes:
        evidence.append(
            _file_change_to_evidence(
                repository=repository,
                change=change,
            )
        )

    if not include_github:
        return evidence

    # 3. Resolve linked GitHub repositories.
    repository_id = _get_local_repository_id(path)

    linked_repositories = get_linked_github_repositories(
        repository_id
    )

    github_names = {
        item["github_id"]: item["full_name"]
        for item in linked_repositories
    }

    # 4. Retrieve and normalize GitHub evidence.
    github_sources = [
        (
            evidence_queries.get_pull_request_evidence,
            pull_request_to_evidence,
        ),
        (
            evidence_queries.get_issue_evidence,
            issue_to_evidence,
        ),
        (
            evidence_queries.get_pr_review_comment_evidence,
            pr_review_comment_to_evidence,
        ),
        (
            evidence_queries.get_pr_comment_evidence,
            pr_comment_to_evidence,
        ),
        (
            evidence_queries.get_issue_comment_evidence,
            issue_comment_to_evidence,
        ),
    ]

    for query_function, converter in github_sources:
        records = query_function(
            path,
            limit=limit_per_source,
        )

        for record in records:
            github_repository = github_names.get(
                record.get("github_id")
            )

            if not github_repository:
                continue

            evidence.append(
                _convert_github_record(
                    converter=converter,
                    repository=github_repository,
                    record=record,
                )
            )

    # 5. Return deterministic newest-first evidence.
    evidence.sort(
        key=lambda item: (
            item.created_at or "",
            item.source_type,
            item.source_id,
        ),
        reverse=True,
    )

    return evidence
