
import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


EvidenceSource = Literal[
    "git_commit",
    "git_file_change",
    "github_pull_request",
    "github_issue",
    "github_pr_review_comment",
    "github_pr_comment",
    "github_issue_comment",
]


def generate_evidence_id(
    repository: str,
    source_type: EvidenceSource,
    source_id: str,
) -> str:
    """
    Generate a deterministic ID for an evidence record.

    The same repository, source type and source ID always
    produce the same evidence ID.
    """
    identity = json.dumps(
        [repository, source_type, source_id],
        ensure_ascii=False,
        separators=(",", ":"),
    )

    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()

    return f"ev_{digest}"


class EvidenceRecord(BaseModel):
    """
    Normalized representation of a historical repository
    evidence record.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    evidence_id: str = Field(min_length=1)
    repository: str = Field(min_length=1)
    source_type: EvidenceSource
    source_id: str = Field(min_length=1)
    content: str = Field(min_length=1)
    created_at: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_source(
        cls,
        repository: str,
        source_type: EvidenceSource,
        source_id: str,
        content: str,
        created_at: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> "EvidenceRecord":
        """Create a validated evidence record from source data."""

        evidence_id = generate_evidence_id(
            repository=repository,
            source_type=source_type,
            source_id=source_id,
        )

        return cls(
            evidence_id=evidence_id,
            repository=repository,
            source_type=source_type,
            source_id=source_id,
            content=content,
            created_at=created_at,
            metadata=metadata or {},
        )
