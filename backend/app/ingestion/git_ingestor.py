
from pathlib import Path
from typing import Any

from git import Repo, NULL_TREE
from git.exc import InvalidGitRepositoryError, NoSuchPathError


def _decode_patch(patch: bytes) -> str:
    """Decode a Git patch without failing on unusual characters."""
    return patch.decode("utf-8", errors="replace")



def _extract_file_changes(commit: Any) -> list[dict]:
    """
    Extract file changes relative to the first parent.

    Root commits are compared against Git's empty tree.
    Merge commits use their first parent for this initial version.
    """
    if commit.parents:
        diffs = commit.parents[0].diff(
    commit,
    create_patch=True,
    find_renames=True,
)
    else:
        diffs = commit.diff(NULL_TREE, create_patch=True)

    changes = []

    for diff in diffs:
        raw_patch = diff.diff or b""
        patch = _decode_patch(raw_patch)

        # Detect binary changes using Git's diff output.
        is_binary = (
            b"Binary files " in raw_patch
            or b"GIT binary patch" in raw_patch
        )

        if diff.renamed_file:
            change_type = "renamed"
        elif diff.new_file:
            change_type = "added"
        elif diff.deleted_file:
            change_type = "deleted"
        else:
            change_type = "modified"

        changes.append({
    "change_type": change_type,
    "old_path": None if diff.new_file else diff.a_path,
    "new_path": None if diff.deleted_file else diff.b_path,
    "is_binary": is_binary,
    "patch": patch,
})

    return changes



def extract_commits(
    repository_path: str | Path,
    max_count: int | None = None,
) -> list[dict]:
    """
    Extract commit metadata and file changes from a local Git repository.

    Traverses first-parent history, newest commit first.
    """
    path = Path(repository_path).expanduser().resolve()

    if not path.exists():
        raise FileNotFoundError(f"Repository path does not exist: {path}")

    try:
        repo = Repo(path, search_parent_directories=False)
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        raise ValueError(f"Not a valid Git repository: {path}") from exc

    if repo.bare:
        raise ValueError("Bare repositories are not supported.")

    commits = []

    for commit in repo.iter_commits("HEAD", max_count=max_count, first_parent=True):
        commits.append({
            "commit_sha": commit.hexsha,
            "author_name": commit.author.name,
            "author_email": commit.author.email,
            "message": commit.message.strip(),
            "committed_at": commit.committed_datetime.isoformat(),
            "parent_shas": [parent.hexsha for parent in commit.parents],
            "file_changes": _extract_file_changes(commit),
        })

    return commits
