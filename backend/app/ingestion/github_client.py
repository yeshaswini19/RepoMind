
import httpx


class GitHubClient:
    """Client for retrieving public GitHub repository data."""

    BASE_URL = "https://api.github.com"

    def __init__(self, token: str | None = None):
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "RepoMind",
        }

        if token:
            headers["Authorization"] = f"Bearer {token}"

        self.client = httpx.Client(
            base_url=self.BASE_URL,
            headers=headers,
            timeout=30.0,
            follow_redirects=True,
        )

    def get_repository(self, owner: str, repo: str) -> dict:
        """Fetch repository metadata."""
        response = self.client.get(f"/repos/{owner}/{repo}")
        response.raise_for_status()
        return response.json()

    def get_paginated(self, endpoint: str) -> list[dict]:
        """
        Fetch all pages from a GitHub API endpoint.

        Follows GitHub's Link header and prevents pagination loops.
        """
        results = []
        url = endpoint
        params = {"per_page": 100}
        visited_urls = set()

        while url:
            # Build the request and resolve its complete URL.
            request = self.client.build_request(
                "GET",
                url,
                params=params,
            )

            request_url = str(request.url)

            # Prevent repeated requests and infinite pagination loops.
            if request_url in visited_urls:
                raise RuntimeError(
                    f"Pagination loop detected at: {request_url}"
                )

            visited_urls.add(request_url)

            response = self.client.send(request)
            response.raise_for_status()

            data = response.json()

            if not isinstance(data, list):
                raise ValueError(
                    "Expected a list response from GitHub API."
                )

            results.extend(data)

            # Follow GitHub's next-page URL.
            url = response.links.get("next", {}).get("url")

            # Next-page URLs already contain their query parameters.
            params = None

        return results

    def list_pull_requests(
        self,
        owner: str,
        repo: str,
        state: str = "all",
    ) -> list[dict]:
        """Fetch pull requests."""
        return self.get_paginated(
            f"/repos/{owner}/{repo}/pulls?state={state}"
        )

    def list_issues(
        self,
        owner: str,
        repo: str,
        state: str = "all",
    ) -> list[dict]:
        """Fetch issues, excluding pull requests."""
        issues = self.get_paginated(
            f"/repos/{owner}/{repo}/issues?state={state}"
        )

        return [
            issue for issue in issues
            if "pull_request" not in issue
        ]

    def close(self):
        """Close the HTTP connection."""
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
