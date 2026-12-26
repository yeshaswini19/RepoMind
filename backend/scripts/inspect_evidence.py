from backend.app.storage.database import get_connection


def main():
    connection = get_connection()

    rows = connection.execute(
        """
        SELECT evidence_id, source_type, source_id, content
        FROM evidence_fts
        ORDER BY source_type, source_id
        """
    ).fetchall()

    for index, row in enumerate(rows, start=1):
        print(f"\n{index}. Evidence ID: {row['evidence_id']}")
        print(f"   Source type: {row['source_type']}")
        print(f"   Source ID: {row['source_id']}")
        print(f"   Content: {row['content'][:120]}")

    connection.close()


if __name__ == "__main__":
    main()