
from backend.app.retrieval.benchmark_dataset import BENCHMARK_DATASET
from backend.app.retrieval.keyword_index import search_keyword_index
from backend.app.retrieval.semantic_search import search_semantic_index
from backend.app.retrieval.hybrid_search import search_hybrid_index


def main():
    repository_path = r"C:\Users\tyesh\RepoMind"

    strategies = {
        "KEYWORD": search_keyword_index,
        "SEMANTIC": search_semantic_index,
        "HYBRID": search_hybrid_index,
    }

    for item in BENCHMARK_DATASET:
        question = item["question"]
        relevant_ids = set(item["relevant_evidence_ids"])

        print("\n" + "=" * 90)
        print(f"QUESTION: {question}")
        print("=" * 90)

        for strategy_name, search_function in strategies.items():
            results = search_function(
                repository_path,
                question,
                limit=5,
            )

            print(f"\n--- {strategy_name} ---")

            for rank, result in enumerate(results, start=1):
                evidence_id = result["evidence_id"]
                marker = (
                    "RELEVANT"
                    if evidence_id in relevant_ids
                    else "NOT LABELLED"
                )

                print(f"\nRank: {rank} | {marker}")
                print(f"ID: {evidence_id}")
                print(f"Type: {result['source_type']}")
                print(f"Content: {result['content'][:250]}")


if __name__ == "__main__":
    main()
