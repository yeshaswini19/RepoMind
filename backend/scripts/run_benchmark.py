
from backend.app.retrieval.benchmark import (
    run_retrieval_benchmark,
    print_benchmark_report,
)


def main():
    repository_path = r"C:\Users\tyesh\RepoMind"

    report = run_retrieval_benchmark(
        repository_path=repository_path,
        k=5,
    )

    print_benchmark_report(report)


if __name__ == "__main__":
    main()
