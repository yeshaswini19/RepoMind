
import pytest
from git import Repo

from backend.app.ingestion.git_ingestor import extract_commits


@pytest.fixture
def git_repo(tmp_path):
    """Create a temporary Git repository for testing."""
    repo = Repo.init(tmp_path)

    with repo.config_writer() as config:
        config.set_value("user", "name", "RepoMind Test")
        config.set_value("user", "email", "test@repomind.local")

    return repo


def make_commit(repo, filename, content, message):
    """Create a file and commit it."""
    file_path = repo.working_tree_dir + "/" + filename

    with open(file_path, "w", encoding="utf-8") as file:
        file.write(content)

    repo.index.add([filename])
    return repo.index.commit(message)


def test_extract_root_commit(git_repo):
    make_commit(
        git_repo,
        "hello.py",
        "print('hello')\n",
        "add hello file",
    )

    commits = extract_commits(git_repo.working_tree_dir)

    assert len(commits) == 1
    assert commits[0]["message"] == "add hello file"
    assert commits[0]["parent_shas"] == []
    assert commits[0]["file_changes"][0]["change_type"] == "added"
    assert commits[0]["file_changes"][0]["old_path"] is None
    assert commits[0]["file_changes"][0]["new_path"] == "hello.py"


def test_extract_modified_file(git_repo):
    make_commit(git_repo, "app.py", "version = 1\n", "initial version")
    make_commit(git_repo, "app.py", "version = 2\n", "update version")

    commits = extract_commits(git_repo.working_tree_dir)

    latest = commits[0]
    change = latest["file_changes"][0]

    assert change["change_type"] == "modified"
    assert change["old_path"] == "app.py"
    assert change["new_path"] == "app.py"
    assert "version = 2" in change["patch"]


def test_extract_deleted_file(git_repo):
    make_commit(git_repo, "old.py", "print('old')\n", "add old file")

    (tmp_path := __import__("pathlib").Path(git_repo.working_tree_dir) / "old.py").unlink()
    git_repo.index.remove(["old.py"])
    git_repo.index.commit("delete old file")

    commits = extract_commits(git_repo.working_tree_dir)

    change = commits[0]["file_changes"][0]

    assert change["change_type"] == "deleted"
    assert change["old_path"] == "old.py"
    assert change["new_path"] is None


def test_invalid_repository_path(tmp_path):
    with pytest.raises(ValueError, match="Not a valid Git repository"):
        extract_commits(tmp_path)


def test_missing_repository_path(tmp_path):
    missing_path = tmp_path / "does-not-exist"

    with pytest.raises(FileNotFoundError):
        extract_commits(missing_path)

def test_extract_renamed_file(git_repo):
    from pathlib import Path

    make_commit(
        git_repo,
        "old_name.py",
        "def greet():\n    return 'hello'\n",
        "add original file",
    )

    repo_path = Path(git_repo.working_tree_dir)
    old_file = repo_path / "old_name.py"
    new_file = repo_path / "new_name.py"

    old_file.rename(new_file)

    git_repo.index.remove(["old_name.py"])
    git_repo.index.add(["new_name.py"])
    git_repo.index.commit("rename file")

    commits = extract_commits(git_repo.working_tree_dir)

    change = commits[0]["file_changes"][0]

    assert change["change_type"] == "renamed"
    assert change["old_path"] == "old_name.py"
    assert change["new_path"] == "new_name.py"
