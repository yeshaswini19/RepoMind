
from backend.app.ingestion.github_client import GitHubClient

from backend.app.storage.github_store import (
    save_github_repository,
    save_pull_requests,
    save_issues,
    save_pr_commits,
    save_pr_review_comments,
    save_pr_comments,
    save_issue_comments,
)


def ingest_github_repository(
    owner: str,
    repo: str,
    token: str | None = None,
) -> dict:
    """
    Fetch and persist GitHub repository data.

    Ingests:
    - Repository metadata
    - Pull requests
    - Issues
    - PR-associated commits
    - PR review comments
    - PR conversation comments
    - Issue comments

    Each ingestion stage is handled independently so that
    a failure in one stage does not discard successful data
    from other stages.
    """

    result = {
        "repository": f"{owner}/{repo}",
        "repository_saved": False,
        "pull_requests_saved": 0,
        "issues_saved": 0,
        "pr_commits_saved": 0,
        "pr_review_comments_saved": 0,
        "pr_comments_saved": 0,
        "issue_comments_saved": 0,
        "failed_prs": [],
        "failed_issues": [],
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
            issues = client.list_issues(
                owner,
                repo,
            )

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

        # 4. Fetch commits and discussions for each PR.
        for pr in pull_requests:

            pr_number = pr["number"]

            # 4A. Fetch PR-associated commits.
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
                    "stage": "commits",
                    "error": str(exc),
                })

            # 4B. Fetch inline PR review comments.
            try:
                review_comments = client.get_paginated(
                    f"/repos/{owner}/{repo}/pulls/{pr_number}/comments"
                )

                result["pr_review_comments_saved"] += (
                    save_pr_review_comments(
                        github_id,
                        pr_number,
                        review_comments,
                    )
                )

            except Exception as exc:
                result["failed_prs"].append({
                    "pr_number": pr_number,
                    "stage": "review_comments",
                    "error": str(exc),
                })

            # 4C. Fetch general PR conversation comments.
            try:
                pr_comments = client.get_paginated(
                    f"/repos/{owner}/{repo}/issues/{pr_number}/comments"
                )

                result["pr_comments_saved"] += save_pr_comments(
                    github_id,
                    pr_number,
                    pr_comments,
                )

            except Exception as exc:
                result["failed_prs"].append({
                    "pr_number": pr_number,
                    "stage": "pr_comments",
                    "error": str(exc),
                })

        # 5. Fetch comments for regular issues.
        for issue in issues:

            issue_number = issue["number"]

            try:
                issue_comments = client.get_paginated(
                    f"/repos/{owner}/{repo}/issues/{issue_number}/comments"
                )

                result["issue_comments_saved"] += (
                    save_issue_comments(
                        github_id,
                        issue_number,
                        issue_comments,
                    )
                )

            except Exception as exc:
                result["failed_issues"].append({
                    "issue_number": issue_number,
                    "error": str(exc),
                })

    return result
