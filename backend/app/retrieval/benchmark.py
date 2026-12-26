
"""Run and compare RepoMind retrieval strategies and RRF configurations."""

from statistics import mean

from backend.app.retrieval.benchmark_dataset import BENCHMARK_DATASET
from backend.app.retrieval.evaluation import (
    recall_at_k,
    precision_at_k,
    mean_reciprocal_rank,
)
from backend.app.retrieval.keyword_index import search_keyword_index
from backend.app.retrieval.semantic_search import search_semantic_index
from backend.app.retrieval.hybrid_search import search_hybrid_index


DEFAULT_WEIGHT_CONFIGURATIONS = {
    "standard_rrf": (1.0, 1.0),
    "keyword_1.5": (1.5, 1.0),
    "semantic_1.5": (1.0, 1.5),
    "keyword_2.0": (2.0, 1.0),
    "semantic_2.0": (1.0, 2.0),
}


def _evaluate_strategy(
    search_function,
    repository_path,
    dataset,
    k,
    model_name=None,
    search_kwargs=None,
):
    query_metrics = []
    search_kwargs = search_kwargs or {}

    for item in dataset:
        question = item["question"]
        relevant_ids = item["relevant_evidence_ids"]

        kwargs = {
            "repository_path": repository_path,
            "query": question,
            "limit": k,
            **search_kwargs,
        }

        if model_name is not None:
            kwargs["model_name"] = model_name

        results = search_function(**kwargs)

        query_metrics.append(
            {
                "question": question,
                "recall": recall_at_k(results, relevant_ids, k),
                "precision": precision_at_k(results, relevant_ids, k),
                "mrr": mean_reciprocal_rank(results, relevant_ids),
                "result_count": len(results),
            }
        )

    return {
        "recall_at_k": mean(item["recall"] for item in query_metrics),
        "precision_at_k": mean(item["precision"] for item in query_metrics),
        "mrr": mean(item["mrr"] for item in query_metrics),
        "per_query": query_metrics,
    }


def run_retrieval_benchmark(
    repository_path,
    dataset=None,
    k=5,
    model_name=None,
    weight_configurations=None,
):
    """
    Evaluate keyword, semantic, standard RRF, and weighted RRF.

    Each configuration is evaluated on the same dataset and cutoff.
    """

    if not isinstance(k, int) or isinstance(k, bool) or k <= 0:
        raise ValueError("k must be a positive integer.")

    if dataset is None:
        dataset = BENCHMARK_DATASET

    if not dataset:
        raise ValueError("Benchmark dataset cannot be empty.")

    if weight_configurations is None:
        weight_configurations = DEFAULT_WEIGHT_CONFIGURATIONS

    if not isinstance(weight_configurations, dict) or not weight_configurations:
        raise ValueError("Weight configurations must be a non-empty dictionary.")

    report = {
        "question_count": len(dataset),
        "k": k,
        "strategies": {},
    }

    report["strategies"]["keyword"] = _evaluate_strategy(
        search_function=search_keyword_index,
        repository_path=repository_path,
        dataset=dataset,
        k=k,
    )

    report["strategies"]["semantic"] = _evaluate_strategy(
        search_function=search_semantic_index,
        repository_path=repository_path,
        dataset=dataset,
        k=k,
        model_name=model_name,
    )

    for configuration_name, weights in weight_configurations.items():
        if (
            not isinstance(weights, (tuple, list))
            or len(weights) != 2
        ):
            raise ValueError(
                f"Configuration '{configuration_name}' must contain "
                "keyword and semantic weights."
            )

        keyword_weight, semantic_weight = weights

        metrics = _evaluate_strategy(
            search_function=search_hybrid_index,
            repository_path=repository_path,
            dataset=dataset,
            k=k,
            model_name=model_name,
            search_kwargs={
                "keyword_weight": keyword_weight,
                "semantic_weight": semantic_weight,
            },
        )

        metrics["keyword_weight"] = keyword_weight
        metrics["semantic_weight"] = semantic_weight

        report["strategies"][configuration_name] = metrics

    return report


def print_benchmark_report(report):
    """Print aggregate and per-question benchmark results."""

    print("\n" + "=" * 85)
    print("REPOMIND RETRIEVAL BENCHMARK")
    print("=" * 85)

    print(f"Questions evaluated: {report['question_count']}")
    print(f"Evaluation cutoff:   {report['k']}")

    print("\nAGGREGATE RESULTS")
    print("-" * 85)

    print(
        f"{'Strategy':<20}"
        f"{'Recall@k':>13}"
        f"{'Precision@k':>16}"
        f"{'MRR':>12}"
    )

    print("-" * 85)

    for name, metrics in report["strategies"].items():
        print(
            f"{name:<20}"
            f"{metrics['recall_at_k']:>13.4f}"
            f"{metrics['precision_at_k']:>16.4f}"
            f"{metrics['mrr']:>12.4f}"
        )

    print("\nWEIGHT CONFIGURATIONS")
    print("-" * 85)

    for name, metrics in report["strategies"].items():
        if "keyword_weight" in metrics:
            print(
                f"{name}: "
                f"keyword={metrics['keyword_weight']}, "
                f"semantic={metrics['semantic_weight']}"
            )

    print("\nPER-QUESTION RESULTS")
    print("-" * 85)

    for name, metrics in report["strategies"].items():
        print(f"\n{name.upper()}")

        for item in metrics["per_query"]:
            print(f"  Question: {item['question']}")
            print(
                f"  Recall: {item['recall']:.4f} | "
                f"Precision: {item['precision']:.4f} | "
                f"MRR: {item['mrr']:.4f} | "
                f"Retrieved: {item['result_count']}"
            )

    print("\n" + "=" * 85)
