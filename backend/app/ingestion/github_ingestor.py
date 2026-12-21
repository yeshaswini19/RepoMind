
from backend.app.ingestion.github_client import GitHubClient
from backend.app.storage.github_store import (
    save_github_repository,
    save_pull_requests,
    save_issues,
    save_pr_commits,
)


def ingest_github_repository(
    owner: str,
    repo: str,
    token: str | None = None,
) -> dict:
    """
    Fetch and persist GitHub repository data.

    Repository metadata, pull requests, issues and PR commits
    are stored independently so successful ingestion stages
    are not discarded when a later stage fails.
    """

    result = {
        "repository": f"{owner}/{repo}",
        "repository_saved": False,
        "pull_requests_saved": 0,
        "issues_saved": 0,
        "pr_commits_saved": 0,
        "failed_prs": [],
        "errors": [],
    }

    with GitHubClient(token=token) as client:

        # 1. Fetch and save repository metadata.
        try:
            repository = client.get_repository(owner, repo)
            github_id = save_github_repository(repository)
            result["repository_saved"] = True

        except Exception as exc:
            result["errors"].append({
                "stage": "repository",
                "error": str(exc),
            })
            return result

        # 2. Fetch and save pull requests.
        try:
            pull_requests = client.list_pull_requests(
                owner,
                repo,
            )

            result["pull_requests_saved"] = save_pull_requests(
                github_id,
                pull_requests,
            )

        except Exception as exc:
            result["errors"].append({
                "stage": "pull_requests",
                "error": str(exc),
            })
            pull_requests = []

        # 3. Fetch and save issues.
        try:
            issues = client.list_issues(owner, repo)

            result["issues_saved"] = save_issues(
                github_id,
                issues,
            )

        except Exception as exc:
            result["errors"].append({
                "stage": "issues",
                "error": str(exc),
            })
            issues = []

        # 4. Fetch commits associated with each PR.
        for pr in pull_requests:
            pr_number = pr["number"]

            try:
                commits = client.get_paginated(
                    f"/repos/{owner}/{repo}/pulls/{pr_number}/commits"
                )

                result["pr_commits_saved"] += save_pr_commits(
                    github_id,
                    pr_number,
                    commits,
                )

            except Exception as exc:
                result["failed_prs"].append({
                    "pr_number": pr_number,
                    "error": str(exc),
                })

    return result
