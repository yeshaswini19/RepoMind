
from typing import Any

from backend.app.processing.evidence import EvidenceRecord


def commit_to_evidence(
    repository: str,
    commit: dict[str, Any],
) -> EvidenceRecord:
    """
    Convert a Git ingestor commit dictionary into a normalized
    EvidenceRecord.
    """

    commit_sha = commit.get("commit_sha")

    if not isinstance(commit_sha, str) or not commit_sha.strip():
        raise ValueError("Commit must contain a valid commit_sha.")

    message = commit.get("message", "")

    if not isinstance(message, str):
        raise ValueError("Commit message must be a string.")

    message = message.strip()

    if not message:
        message = f"Commit {commit_sha} has no commit message."

    author_name = commit.get("author_name")
    author_email = commit.get("author_email")
    parent_shas = commit.get("parent_shas", [])
    file_changes = commit.get("file_changes", [])

    if not isinstance(parent_shas, list):
        raise ValueError("parent_shas must be a list.")

    if not isinstance(file_changes, list):
        raise ValueError("file_changes must be a list.")

    change_summaries = []

    for change in file_changes:
        if not isinstance(change, dict):
            raise ValueError("Each file change must be a dictionary.")

        change_summaries.append({
            "change_type": change.get("change_type"),
            "old_path": change.get("old_path"),
            "new_path": change.get("new_path"),
            "is_binary": change.get("is_binary", False),
        })

    return EvidenceRecord.from_source(
        repository=repository,
        source_type="git_commit",
        source_id=commit_sha,
        content=message,
        created_at=commit.get("committed_at"),
        metadata={
            "author_name": author_name,
            "author_email": author_email,
            "parent_shas": parent_shas,
            "file_changes": change_summaries,
            "file_change_count": len(change_summaries),
        },
    )
