
from pathlib import Path

import pytest

from backend.app.processing.evidence import EvidenceRecord
from backend.app.processing import evidence_collector as collector


@pytest.fixture
def repository_path(tmp_path):
    path = tmp_path / "RepoMind"
    path.mkdir()
    return path


def make_evidence(repository, source_type, source_id):
    return EvidenceRecord.from_source(
        repository=repository,
        source_type=source_type,
        source_id=source_id,
        content=f"Test evidence: {source_id}",
    )


def test_collect_git_only(repository_path, monkeypatch):
    monkeypatch.setattr(
        collector.evidence_queries,
        "get_git_commit_evidence",
        lambda path, limit: [
            {
                "commit_sha": "abc123",
                "message": "Add authentication",
                "author_name": "Alice",
                "author_email": "alice@example.com",
                "committed_at": "2026-01-01",
                "parent_shas": [],
                "file_changes": [],
            }
        ],
    )

    monkeypatch.setattr(
        collector.evidence_queries,
        "get_git_file_change_evidence",
        lambda path, limit: [],
    )

    monkeypatch.setattr(
        collector,
        "commit_to_evidence",
        lambda repository, commit: make_evidence(
            repository, "git_commit", commit["commit_sha"]
        ),
    )

    result = collector.collect_repository_evidence(
        repository_path,
        include_github=False,
    )

    assert len(result) == 1
    assert result[0].source_type == "git_commit"
    assert result[0].source_id == "abc123"
    assert result[0].repository == str(repository_path.resolve())


def test_collect_git_file_changes(repository_path, monkeypatch):
    monkeypatch.setattr(
        collector.evidence_queries,
        "get_git_commit_evidence",
        lambda path, limit: [],
    )

    monkeypatch.setattr(
        collector.evidence_queries,
        "get_git_file_change_evidence",
        lambda path, limit: [
            {
                "change_id": 1,
                "commit_sha": "abc123",
                "change_type": "added",
                "old_path": None,
                "new_path": "auth.py",
                "is_binary": False,
                "patch": "+def authenticate(): pass",
                "message": "Add authentication",
                "author_name": "Alice",
                "committed_at": "2026-01-01",
            }
        ],
    )

    result = collector.collect_repository_evidence(
        repository_path,
        include_github=False,
    )

    assert len(result) == 1
    assert result[0].source_type == "git_file_change"
    assert "auth.py" in result[0].content
    assert "authenticate" in result[0].content


def test_github_evidence_uses_canonical_repository_identity(
    repository_path,
    monkeypatch,
):
    monkeypatch.setattr(
        collector.evidence_queries,
        "get_git_commit_evidence",
        lambda path, limit: [],
    )

    monkeypatch.setattr(
        collector.evidence_queries,
        "get_git_file_change_evidence",
        lambda path, limit: [],
    )

    monkeypatch.setattr(
        collector,
        "_get_local_repository_id",
        lambda path: 1,
    )

    monkeypatch.setattr(
        collector,
        "get_linked_github_repositories",
        lambda repository_id: [
            {
                "github_id": 101,
                "full_name": "alice/project-a",
            },
            {
                "github_id": 102,
                "full_name": "alice/project-b",
            },
        ],
    )

    github_queries = [
        "get_pull_request_evidence",
        "get_issue_evidence",
        "get_pr_review_comment_evidence",
        "get_pr_comment_evidence",
        "get_issue_comment_evidence",
    ]

    for query_name in github_queries:
        monkeypatch.setattr(
            collector.evidence_queries,
            query_name,
            lambda path, limit: [],
        )

    monkeypatch.setattr(
        collector.evidence_queries,
        "get_pull_request_evidence",
        lambda path, limit: [
            {
                "github_id": 101,
                "pr_number": 12,
                "title": "First PR",
            },
            {
                "github_id": 102,
                "pr_number": 12,
                "title": "Second PR",
            },
        ],
    )

    monkeypatch.setattr(
        collector,
        "pull_request_to_evidence",
        lambda repository, pull_request: make_evidence(
            repository,
            "github_pull_request",
            f"pr:{pull_request['pr_number']}",
        ),
    )

    result = collector.collect_repository_evidence(repository_path)

    assert len(result) == 2

    repositories = {record.repository for record in result}

    assert repositories == {
        "alice/project-a",
        "alice/project-b",
    }

    assert result[0].evidence_id != result[1].evidence_id


def test_include_github_false_skips_github_queries(
    repository_path,
    monkeypatch,
):
    monkeypatch.setattr(
        collector.evidence_queries,
        "get_git_commit_evidence",
        lambda path, limit: [],
    )

    monkeypatch.setattr(
        collector.evidence_queries,
        "get_git_file_change_evidence",
        lambda path, limit: [],
    )

    def should_not_be_called(*args, **kwargs):
        raise AssertionError("GitHub retrieval should have been skipped.")

    monkeypatch.setattr(
        collector,
        "_get_local_repository_id",
        should_not_be_called,
    )

    result = collector.collect_repository_evidence(
        repository_path,
        include_github=False,
    )

    assert result == []


def test_invalid_limit_raises_error(repository_path):
    with pytest.raises(ValueError):
        collector.collect_repository_evidence(
            repository_path,
            limit_per_source=0,
        )


def test_missing_repository_raises_error(tmp_path):
    missing_path = tmp_path / "missing"

    with pytest.raises(FileNotFoundError):
        collector.collect_repository_evidence(missing_path)
