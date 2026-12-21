
import pytest
from pydantic import ValidationError

from backend.app.processing.evidence import (
    EvidenceRecord,
    generate_evidence_id,
)


def test_create_evidence_record():
    evidence = EvidenceRecord.from_source(
        repository="octocat/Hello-World",
        source_type="github_pull_request",
        source_id="12012",
        content="Add my first fork contribution",
        created_at="2026-12-21T10:00:00Z",
        metadata={"author": "rishabh-singh-developer"},
    )

    assert evidence.repository == "octocat/Hello-World"
    assert evidence.source_type == "github_pull_request"
    assert evidence.source_id == "12012"
    assert evidence.content == "Add my first fork contribution"
    assert evidence.metadata["author"] == "rishabh-singh-developer"


def test_evidence_id_is_deterministic():
    first_id = generate_evidence_id(
        "octocat/Hello-World",
        "github_pull_request",
        "12012",
    )

    second_id = generate_evidence_id(
        "octocat/Hello-World",
        "github_pull_request",
        "12012",
    )

    assert first_id == second_id


def test_different_sources_generate_different_ids():
    first_id = generate_evidence_id(
        "octocat/Hello-World",
        "github_pull_request",
        "12012",
    )

    second_id = generate_evidence_id(
        "octocat/Hello-World",
        "github_issue",
        "12012",
    )

    assert first_id != second_id


def test_different_repositories_generate_different_ids():
    first_id = generate_evidence_id(
        "octocat/Hello-World",
        "github_pull_request",
        "12012",
    )

    second_id = generate_evidence_id(
        "another-owner/another-repo",
        "github_pull_request",
        "12012",
    )

    assert first_id != second_id


def test_evidence_id_has_expected_prefix():
    evidence_id = generate_evidence_id(
        "octocat/Hello-World",
        "git_commit",
        "abc123",
    )

    assert evidence_id.startswith("ev_")


def test_empty_content_is_rejected():
    with pytest.raises(ValidationError):
        EvidenceRecord.from_source(
            repository="octocat/Hello-World",
            source_type="git_commit",
            source_id="abc123",
            content="",
        )


def test_invalid_source_type_is_rejected():
    with pytest.raises(ValidationError):
        EvidenceRecord.from_source(
            repository="octocat/Hello-World",
            source_type="invalid_source",
            source_id="123",
            content="Some evidence",
        )


def test_extra_fields_are_rejected():
    with pytest.raises(ValidationError):
        EvidenceRecord(
            evidence_id="ev_test",
            repository="octocat/Hello-World",
            source_type="git_commit",
            source_id="abc123",
            content="Initial commit",
            unexpected_field="not allowed",
        )


def test_evidence_record_is_immutable():
    evidence = EvidenceRecord.from_source(
        repository="octocat/Hello-World",
        source_type="git_commit",
        source_id="abc123",
        content="Initial commit",
    )

    with pytest.raises(ValidationError):
        evidence.content = "Modified content"


def test_metadata_defaults_to_empty_dictionary():
    evidence = EvidenceRecord.from_source(
        repository="octocat/Hello-World",
        source_type="git_commit",
        source_id="abc123",
        content="Initial commit",
    )

    assert evidence.metadata == {}
