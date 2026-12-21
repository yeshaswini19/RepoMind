
import pytest

from backend.app.processing.evidence import EvidenceRecord
from backend.app.processing.git_evidence import commit_to_evidence


@pytest.fixture
def sample_commit():
    return {
        "commit_sha": "abc123def456",
        "author_name": "Yeshaswini",
        "author_email": "yeshaswini@example.com",
        "message": "feat: add authentication",
        "committed_at": "2026-12-21T10:30:00+05:30",
        "parent_shas": ["parent123"],
        "file_changes": [
            {
                "change_type": "added",
                "old_path": None,
                "new_path": "backend/auth.py",
                "is_binary": False,
                "patch": "@@ -0,0 +1 @@",
            },
            {
                "change_type": "modified",
                "old_path": "backend/app.py",
                "new_path": "backend/app.py",
                "is_binary": False,
                "patch": "@@ -1 +1 @@",
            },
        ],
    }


def test_commit_converts_to_evidence_record(sample_commit):
    evidence = commit_to_evidence(
        "octocat/Hello-World",
        sample_commit,
    )

    assert isinstance(evidence, EvidenceRecord)
    assert evidence.repository == "octocat/Hello-World"
    assert evidence.source_type == "git_commit"
    assert evidence.source_id == "abc123def456"
    assert evidence.content == "feat: add authentication"


def test_commit_metadata_is_preserved(sample_commit):
    evidence = commit_to_evidence(
        "octocat/Hello-World",
        sample_commit,
    )

    assert evidence.metadata["author_name"] == "Yeshaswini"
    assert evidence.metadata["author_email"] == "yeshaswini@example.com"
    assert evidence.metadata["parent_shas"] == ["parent123"]


def test_file_change_summaries_are_preserved(sample_commit):
    evidence = commit_to_evidence(
        "octocat/Hello-World",
        sample_commit,
    )

    changes = evidence.metadata["file_changes"]

    assert len(changes) == 2
    assert changes[0]["change_type"] == "added"
    assert changes[0]["new_path"] == "backend/auth.py"
    assert changes[1]["change_type"] == "modified"


def test_file_change_count_is_correct(sample_commit):
    evidence = commit_to_evidence(
        "octocat/Hello-World",
        sample_commit,
    )

    assert evidence.metadata["file_change_count"] == 2


def test_empty_commit_message_uses_fallback(sample_commit):
    sample_commit["message"] = ""

    evidence = commit_to_evidence(
        "octocat/Hello-World",
        sample_commit,
    )

    assert evidence.content == (
        "Commit abc123def456 has no commit message."
    )


def test_missing_commit_sha_is_rejected(sample_commit):
    sample_commit.pop("commit_sha")

    with pytest.raises(ValueError, match="commit_sha"):
        commit_to_evidence(
            "octocat/Hello-World",
            sample_commit,
        )


def test_invalid_parent_shas_are_rejected(sample_commit):
    sample_commit["parent_shas"] = "not-a-list"

    with pytest.raises(ValueError, match="parent_shas"):
        commit_to_evidence(
            "octocat/Hello-World",
            sample_commit,
        )


def test_invalid_file_changes_are_rejected(sample_commit):
    sample_commit["file_changes"] = "not-a-list"

    with pytest.raises(ValueError, match="file_changes"):
        commit_to_evidence(
            "octocat/Hello-World",
            sample_commit,
        )


def test_binary_file_metadata_is_preserved(sample_commit):
    sample_commit["file_changes"][0]["is_binary"] = True

    evidence = commit_to_evidence(
        "octocat/Hello-World",
        sample_commit,
    )

    assert evidence.metadata["file_changes"][0]["is_binary"] is True


def test_evidence_id_is_stable(sample_commit):
    first = commit_to_evidence(
        "octocat/Hello-World",
        sample_commit,
    )

    second = commit_to_evidence(
        "octocat/Hello-World",
        sample_commit,
    )

    assert first.evidence_id == second.evidence_id
