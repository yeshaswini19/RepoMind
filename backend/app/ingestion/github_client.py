
import time
import httpx


class GitHubClient:
    """Client for retrieving public GitHub repository data."""

    BASE_URL = "https://api.github.com"

    MAX_RETRIES = 3

    RETRYABLE_STATUS_CODES = {
        429, 500, 502, 503, 504
    }

    BASE_RETRY_DELAY = 1
    MAX_RETRY_DELAY = 60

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

    def _send_with_retry(
        self,
        request: httpx.Request,
    ) -> httpx.Response:
        """Send an HTTP request with retry handling."""

        for attempt in range(self.MAX_RETRIES + 1):

            try:
                response = self.client.send(request)

            except (
                httpx.TimeoutException,
                httpx.NetworkError,
            ):
                if attempt == self.MAX_RETRIES:
                    raise

                delay = min(
                    self.BASE_RETRY_DELAY * (2 ** attempt),
                    self.MAX_RETRY_DELAY,
                )

                time.sleep(delay)
                continue

            status = response.status_code

            should_retry = (
                status in self.RETRYABLE_STATUS_CODES
            )

            if status == 403:
                should_retry = (
                    response.headers.get("Retry-After") is not None
                    or response.headers.get("X-RateLimit-Remaining") == "0"
                    or "secondary rate limit" in response.text.lower()
                )

            if not should_retry:
                response.raise_for_status()
                return response

            if attempt == self.MAX_RETRIES:
                response.raise_for_status()

            retry_after = response.headers.get("Retry-After")

            if retry_after is not None:
                try:
                    delay = float(retry_after)
                except ValueError:
                    delay = self.BASE_RETRY_DELAY * (2 ** attempt)

            elif response.headers.get("X-RateLimit-Remaining") == "0":
                reset_at = response.headers.get("X-RateLimit-Reset")

                try:
                    delay = max(0, float(reset_at) - time.time())
                except (TypeError, ValueError):
                    delay = self.BASE_RETRY_DELAY * (2 ** attempt)

            else:
                delay = self.BASE_RETRY_DELAY * (2 ** attempt)

            delay = min(max(delay, 0), self.MAX_RETRY_DELAY)

            time.sleep(delay)

        raise RuntimeError("Request failed after maximum retries.")

    def get_repository(self, owner: str, repo: str) -> dict:
        """Fetch repository metadata with retry handling."""

        request = self.client.build_request(
            "GET",
            f"/repos/{owner}/{repo}",
        )

        response = self._send_with_retry(request)

        return response.json()

    def get_paginated(self, endpoint: str) -> list[dict]:
        """
        Fetch all pages from a GitHub API endpoint.

        Follows GitHub's Link header and prevents pagination loops.
        Uses retry handling for every page.
        """

        results = []
        url = endpoint
        params = {"per_page": 100}
        visited_urls = set()

        while url:

            request = self.client.build_request(
                "GET",
                url,
                params=params,
            )

            request_url = str(request.url)

            if request_url in visited_urls:
                raise RuntimeError(
                    f"Pagination loop detected at: {request_url}"
                )

            visited_urls.add(request_url)

            response = self._send_with_retry(request)

            data = response.json()

            if not isinstance(data, list):
                raise ValueError(
                    "Expected a list response from GitHub API."
                )

            results.extend(data)

            url = response.links.get("next", {}).get("url")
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
