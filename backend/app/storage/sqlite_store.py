import json
from pathlib import Path

from backend.app.storage.database import get_connection


def save_commits(
    repository_path: str | Path,
    commits: list[dict],
) -> int:
    """
    Save extracted Git commits and file changes into SQLite.

    Returns the number of commits processed.
    """
    path = Path(repository_path).expanduser().resolve()

    if not path.is_dir():
        raise FileNotFoundError(f"Repository directory not found: {path}")

    with get_connection() as connection:

        # Register the repository if it does not already exist.
        connection.execute(
            """
            INSERT INTO repositories (name, local_path)
            VALUES (?, ?)
            ON CONFLICT(local_path) DO UPDATE SET
                name = excluded.name
            """,
            (path.name, str(path)),
        )

        repository = connection.execute(
            """
            SELECT repository_id
            FROM repositories
            WHERE local_path = ?
            """,
            (str(path),),
        ).fetchone()

        repository_id = repository["repository_id"]

        for commit in commits:

            # Insert or update commit metadata.
            connection.execute(
                """
                INSERT INTO commits (
                    repository_id,
                    commit_sha,
                    author_name,
                    author_email,
                    message,
                    committed_at,
                    parent_shas
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(repository_id, commit_sha)
                DO UPDATE SET
                    author_name = excluded.author_name,
                    author_email = excluded.author_email,
                    message = excluded.message,
                    committed_at = excluded.committed_at,
                    parent_shas = excluded.parent_shas
                """,
                (
                    repository_id,
                    commit["commit_sha"],
                    commit["author_name"],
                    commit["author_email"],
                    commit["message"],
                    commit["committed_at"],
                    json.dumps(commit["parent_shas"]),
                ),
            )

            # Refresh file changes for this commit.
            connection.execute(
                """
                DELETE FROM file_changes
                WHERE repository_id = ? AND commit_sha = ?
                """,
                (repository_id, commit["commit_sha"]),
            )

            for change in commit["file_changes"]:
                connection.execute(
                    """
                    INSERT INTO file_changes (
                        repository_id,
                        commit_sha,
                        change_type,
                        old_path,
                        new_path,
                        is_binary,
                        patch
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        repository_id,
                        commit["commit_sha"],
                        change["change_type"],
                        change["old_path"],
                        change["new_path"],
                        int(change["is_binary"]),
                        change["patch"],
                    ),
                )

    return len(commits)