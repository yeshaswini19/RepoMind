from pathlib import Path

from backend.app.storage.database import get_connection


def get_repository_commits(
    repository_path: str | Path,
    limit: int = 50,
) -> list[dict]:
    """Retrieve the latest commits stored for a repository."""

    if limit <= 0:
        raise ValueError("Limit must be greater than zero.")

    path = Path(repository_path).expanduser().resolve()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                c.commit_sha,
                c.author_name,
                c.author_email,
                c.message,
                c.committed_at,
                c.parent_shas
            FROM commits AS c
            JOIN repositories AS r
                ON c.repository_id = r.repository_id
            WHERE r.local_path = ?
            ORDER BY c.committed_at DESC, c.commit_sha DESC
            LIMIT ?
            """,
            (str(path), limit),
        ).fetchall()

    return [dict(row) for row in rows]
def search_commits(
    repository_path: str | Path,
    keyword: str,
    limit: int = 20,
) -> list[dict]:
    """Search stored commits by keyword in their messages."""

    if not keyword.strip():
        raise ValueError("Search keyword cannot be empty.")

    if limit <= 0:
        raise ValueError("Limit must be greater than zero.")

    path = Path(repository_path).expanduser().resolve()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                c.commit_sha,
                c.author_name,
                c.author_email,
                c.message,
                c.committed_at
            FROM commits AS c
            JOIN repositories AS r
                ON c.repository_id = r.repository_id
            WHERE r.local_path = ?
              AND c.message LIKE ? COLLATE NOCASE
            ORDER BY c.committed_at DESC, c.commit_sha DESC
            LIMIT ?
            """,
            (str(path), f"%{keyword}%", limit),
        ).fetchall()

    return [dict(row) for row in rows]
def get_file_history(
    repository_path: str | Path,
    file_path: str,
    limit: int = 50,
) -> list[dict]:
    """Retrieve commits that changed a particular file."""

    if not file_path.strip():
        raise ValueError("File path cannot be empty.")

    if limit <= 0:
        raise ValueError("Limit must be greater than zero.")

    path = Path(repository_path).expanduser().resolve()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                c.commit_sha,
                c.message,
                c.author_name,
                c.committed_at,
                fc.change_type,
                fc.old_path,
                fc.new_path
            FROM file_changes AS fc
            JOIN commits AS c
                ON fc.repository_id = c.repository_id
                AND fc.commit_sha = c.commit_sha
            JOIN repositories AS r
                ON c.repository_id = r.repository_id
            WHERE r.local_path = ?
              AND (fc.old_path = ? OR fc.new_path = ?)
            ORDER BY c.committed_at DESC, c.commit_sha DESC
            LIMIT ?
            """,
            (str(path), file_path, file_path, limit),
        ).fetchall()

    return [dict(row) for row in rows]
def search_commits_fts(
    repository_path: str | Path,
    query: str,
    limit: int = 20,
) -> list[dict]:
    """Search commits using SQLite FTS5 and relevance ranking."""

    if not query.strip():
        raise ValueError("Search query cannot be empty.")

    if limit <= 0:
        raise ValueError("Limit must be greater than zero.")

    path = Path(repository_path).expanduser().resolve()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                c.commit_sha,
                c.author_name,
                c.message,
                c.committed_at,
                bm25(commits_fts, 0.0, 0.0, 1.0, 0.5)
                    AS relevance_score
            FROM commits_fts
            JOIN commits AS c
                ON commits_fts.commit_sha = c.commit_sha
                AND commits_fts.repository_id = c.repository_id
            JOIN repositories AS r
                ON c.repository_id = r.repository_id
            WHERE commits_fts MATCH ?
              AND r.local_path = ?
            ORDER BY relevance_score ASC
            LIMIT ?
            """,
            (query, str(path), limit),
        ).fetchall()

    return [dict(row) for row in rows]