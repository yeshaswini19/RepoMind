
from collections import Counter
from pathlib import Path

from backend.app.processing.evidence_collector import (
    collect_repository_evidence,
)


def main():
    # Resolve the RepoMind project root.
    project_root = Path(__file__).resolve().parents[2]

    print("=" * 65)
    print("RE POMIND — REAL DATABASE EVIDENCE COLLECTION")
    print("=" * 65)

    print(f"\nRepository path: {project_root}")

    if not (project_root / ".git").exists():
        raise FileNotFoundError(
            f"Git repository not found at: {project_root}"
        )

    # Collect evidence from the actual SQLite database.
    evidence = collect_repository_evidence(
        repository_path=project_root,
        limit_per_source=500,
        include_github=True,
    )

    # Summarize evidence by source.
    source_counts = Counter(
        record.source_type for record in evidence
    )

    print("\n1. EVIDENCE COUNTS")
    print("-" * 65)

    print(f"Total evidence records: {len(evidence)}")

    for source_type, count in sorted(source_counts.items()):
        print(f"{source_type}: {count}")

    # Verify evidence IDs.
    evidence_ids = [
        record.evidence_id for record in evidence
    ]

    unique_ids = set(evidence_ids)

    print("\n2. EVIDENCE ID VALIDATION")
    print("-" * 65)

    print(f"Total IDs: {len(evidence_ids)}")
    print(f"Unique IDs: {len(unique_ids)}")
    print(f"Duplicate IDs: {len(evidence_ids) - len(unique_ids)}")

    # Validate evidence content.
    empty_content = [
        record for record in evidence
        if not record.content.strip()
    ]

    print("\n3. CONTENT VALIDATION")
    print("-" * 65)

    print(f"Empty content records: {len(empty_content)}")

    # Display representative records.
    print("\n4. SAMPLE EVIDENCE")
    print("-" * 65)

    displayed_sources = set()

    for record in evidence:
        if record.source_type in displayed_sources:
            continue

        displayed_sources.add(record.source_type)

        print(f"\nSource type: {record.source_type}")
        print(f"Repository: {record.repository}")
        print(f"Source ID: {record.source_id}")
        print(f"Evidence ID: {record.evidence_id}")
        print(f"Created at: {record.created_at}")
        print(f"Content: {record.content[:300]}")
        print(f"Metadata: {record.metadata}")

    # Final validation.
    print("\n5. FINAL VALIDATION")
    print("-" * 65)

    checks = {
        "Evidence collection completed": True,
        "Evidence IDs are unique": len(evidence_ids) == len(unique_ids),
        "No empty evidence content": len(empty_content) == 0,
        "At least one record collected": len(evidence) > 0,
    }

    for check, passed in checks.items():
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {check}")

    print("\n" + "=" * 65)

    if all(checks.values()):
        print("REAL DATABASE COLLECTION SUCCESSFUL!")
    else:
        print("REVIEW THE FAILED VALIDATION CHECKS.")

    print("=" * 65)


if __name__ == "__main__":
    main()
