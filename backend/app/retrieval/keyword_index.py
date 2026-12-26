
import json
import re
from pathlib import Path
from typing import Any

from backend.app.processing.evidence import EvidenceRecord
from backend.app.processing.evidence_collector import (
    collect_repository_evidence,
)
from backend.app.storage.database import get_connection


def initialize_keyword_index() -> None:
    """Create the unified FTS5 evidence index if it does not exist."""

    with get_connection() as connection:
        connection.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS evidence_fts
            USING fts5(
                repository_id UNINDEXED,
                evidence_id UNINDEXED,
                source_type UNINDEXED,
                source_id UNINDEXED,
                content,
                search_context
            )
            """
        )


def _get_repository_id(repository_path: str | Path) -> int:
    """Resolve a registered local repository to its database ID."""

    path = Path(repository_path).expanduser().resolve()

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT repository_id
            FROM repositories
            WHERE local_path = ?
            """,
            (str(path),),
        ).fetchone()

    if row is None:
        raise ValueError(
            f"Repository is not registered: {path}"
        )

    return row["repository_id"]


def _build_search_context(
    evidence: EvidenceRecord,
) -> str:
    """Build searchable context from selected evidence metadata."""

    metadata = evidence.metadata
    context_parts: list[str] = []

    searchable_fields = (
        "author_name",
        "author_email",
        "author_login",
        "commit_message",
        "change_type",
        "old_path",
        "new_path",
        "path",
        "diff_hunk",
        "state",
        "pr_number",
        "issue_number",
    )

    for field in searchable_fields:
        value = metadata.get(field)

        if value is None:
            continue

        if isinstance(value, (str, int, float)):
            context_parts.append(f"{field}: {value}")

    return "\n".join(context_parts)


def _build_fts_query(query: str) -> str:
    """
    Convert natural-language input into a safe FTS5 query.

    Each extracted term is quoted independently and joined using OR.
    This prevents punctuation from being interpreted as FTS5 syntax.
    """

    tokens = re.findall(r"\w+", query, flags=re.UNICODE)

    if not tokens:
        return ""

    return " OR ".join(
        f'"{token.replace(chr(34), chr(34) * 2)}"'
        for token in tokens
    )


def rebuild_keyword_index(
    repository_path: str | Path,
    limit_per_source: int | None = 500,
    include_github: bool = True,
) -> int:
    """
    Rebuild the unified keyword index for one repository.

    Returns the number of indexed evidence records.
    """

    path = Path(repository_path).expanduser().resolve()

    if not path.is_dir():
        raise FileNotFoundError(
            f"Repository directory not found: {path}"
        )

    repository_id = _get_repository_id(path)

    evidence_records = collect_repository_evidence(
        repository_path=path,
        limit_per_source=limit_per_source,
        include_github=include_github,
    )

    initialize_keyword_index()

    with get_connection() as connection:
        connection.execute(
            """
            DELETE FROM evidence_fts
            WHERE repository_id = ?
            """,
            (repository_id,),
        )

        for evidence in evidence_records:
            connection.execute(
                """
                INSERT INTO evidence_fts (
                    repository_id,
                    evidence_id,
                    source_type,
                    source_id,
                    content,
                    search_context
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    repository_id,
                    evidence.evidence_id,
                    evidence.source_type,
                    evidence.source_id,
                    evidence.content,
                    _build_search_context(evidence),
                ),
            )

    return len(evidence_records)


def search_keyword_index(
    repository_path: str | Path,
    query: str,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """
    Search indexed repository evidence using SQLite FTS5.

    Natural-language terms are safely converted into an OR expression.
    Results are ordered by BM25 relevance.
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit <= 0
    ):
        raise ValueError("Limit must be a positive integer.")

    fts_query = _build_fts_query(query.strip())

    if not fts_query:
        return []

    repository_id = _get_repository_id(repository_path)

    initialize_keyword_index()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                evidence_id,
                source_type,
                source_id,
                content,
                search_context,
                bm25(evidence_fts, 0.0, 0.0, 0.0, 0.0, 1.0, 0.5)
                    AS relevance_score
            FROM evidence_fts
            WHERE evidence_fts MATCH ?
              AND repository_id = ?
            ORDER BY relevance_score ASC
            LIMIT ?
            """,
            (fts_query, repository_id, limit),
        ).fetchall()

    return [dict(row) for row in rows]
