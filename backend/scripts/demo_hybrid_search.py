
from pathlib import Path

from backend.app.retrieval.hybrid_search import (
    search_hybrid_index,
)


def main():
    repository_path = Path(__file__).resolve().parents[2]

    query = "How was Git commit ingestion implemented?"

    print("=" * 70)
    print("REPOMIND - REAL HYBRID RETRIEVAL")
    print("=" * 70)

    print(f"\nRepository: {repository_path}")
    print(f"Query: {query}")

    results = search_hybrid_index(
        repository_path=repository_path,
        query=query,
        limit=5,
    )

    print(f"\nRetrieved evidence: {len(results)}")

    for rank, result in enumerate(results, start=1):
        print("\n" + "-" * 70)
        print(f"RANK: {rank}")
        print(f"Evidence ID: {result['evidence_id']}")
        print(f"Source type: {result['source_type']}")
        print(f"Source ID: {result['source_id']}")
        print(f"RRF score: {result['rrf_score']:.6f}")
        print(f"Keyword rank: {result['keyword_rank']}")
        print(f"Semantic rank: {result['semantic_rank']}")
        print(f"Keyword score: {result['keyword_score']}")
        print(f"Similarity score: {result['similarity_score']}")
        print(f"\nContent:\n{result['content'][:500]}")

    print("\n" + "=" * 70)
    print("HYBRID RETRIEVAL COMPLETED")
    print("=" * 70)


if __name__ == "__main__":
    main()
