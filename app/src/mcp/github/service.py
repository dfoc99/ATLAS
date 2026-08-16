"""GitHub API service."""

from __future__ import annotations

import os
from typing import Any
from src.config.config import config
import httpx

mcp_config = config.get("MCP")
github_config = mcp_config.get("GITHUB")

_ALLOWED_SORTS = {
    "best-match",
    "stars",
    "forks",
    "help-wanted-issues",
    "updated",
}


class GitHubError(Exception):
    """Base exception for GitHub service errors."""


class GitHubValidationError(GitHubError):
    """Raised when a GitHub request is invalid."""


class GitHubService:
    def __init__(
        self,
        token: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.token = token or config.get("GITHUB_TOKEN")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        return headers

    async def search(
        self,
        query: str,
        language: str | None = None,
        sort: str = "best-match",
        per_page: int = github_config.get("DEFAULT_PER_PAGE"),
        page: int = 1,
    ) -> list[dict[str, Any]]:
        """Search GitHub repositories."""

        query = query.strip()

        if not query:
            raise GitHubValidationError("query is required.")

        if per_page < 1 or per_page > github_config.get("MAX_PER_PAGE"):
            raise GitHubValidationError(
                f"per_page must be between 1 and {github_config.get("MAX_PER_PAGE")}."
            )

        if page < 1:
            raise GitHubValidationError(
                "page must be greater than or equal to 1."
            )

        if sort not in _ALLOWED_SORTS:
            raise GitHubValidationError(
                f"Unsupported sort value: {sort}."
            )

        if language:
            language = language.strip()

            if language:
                query = f"{query} language:{language}"

        params: dict[str, Any] = {
            "q": query,
            "per_page": per_page,
            "page": page,
        }

        # GitHub's "best-match" sort is represented by omitting
        # sort/order parameters.
        if sort != "best-match":
            params["sort"] = sort
            params["order"] = "desc"

        return await self._request(
            "GET",
            "/search/repositories",
            params=params,
        )

    async def get_file(
        self,
        owner: str,
        repo: str,
        path: str,
        ref: str | None = None,
    ) -> dict[str, Any] | list[dict[str, Any]]:
        """Retrieve a GitHub repository file or directory."""

        owner = owner.strip()
        repo = repo.strip()
        path = path.strip()

        if not owner:
            raise GitHubValidationError("owner is required.")

        if not repo:
            raise GitHubValidationError("repo is required.")

        if not path:
            raise GitHubValidationError("path is required.")

        endpoint = f"/repos/{owner}/{repo}/contents/{path}"

        params: dict[str, str] | None = None

        if ref:
            params = {"ref": ref.strip()}

        return await self._request(
            "GET",
            endpoint,
            params=params,
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{github_config.get("GITHUB_API_URL")}{path}"

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                headers=self._headers(),
            ) as client:
                response = await client.request(
                    method,
                    url,
                    params=params,
                )

        except httpx.TimeoutException as exc:
            raise GitHubError(
                "GitHub request timed out."
            ) from exc

        except httpx.HTTPError as exc:
            raise GitHubError(
                f"GitHub request failed: {exc}"
            ) from exc

        if response.status_code == 401:
            raise GitHubError("GitHub authentication failed.")

        if response.status_code == 403:
            message = _github_error_message(response)

            if "rate limit" in message.lower():
                raise GitHubError(
                    "GitHub API rate limit exceeded."
                )

            raise GitHubError(
                f"GitHub API request forbidden: {message}"
            )

        if response.status_code == 404:
            raise GitHubError("GitHub resource not found.")

        if response.status_code == 422:
            raise GitHubValidationError(
                _github_error_message(response)
            )

        if response.status_code >= 400:
            raise GitHubError(
                f"GitHub API returned HTTP {response.status_code}: "
                f"{_github_error_message(response)}"
            )

        try:
            return response.json()
        except ValueError as exc:
            raise GitHubError(
                "GitHub returned an invalid JSON response."
            ) from exc


def _github_error_message(response: httpx.Response) -> str:
    """Extract a useful error message from GitHub's response."""

    try:
        payload = response.json()
    except ValueError:
        return response.text.strip() or "Unknown GitHub error."

    if isinstance(payload, dict):
        message = payload.get("message")

        if message:
            return str(message)

    return "Unknown GitHub error."


_service = GitHubService()


async def search(
    query: str,
    language: str | None = None,
    sort: str = "best-match",
    per_page: int = github_config.get("DEFAULT_PER_PAGE"),
    page: int = 1,
) -> list[dict[str, Any]]:
    """Search GitHub repositories."""

    response = await _service.search(
        query=query,
        language=language,
        sort=sort,
        per_page=per_page,
        page=page,
    )

    # GitHub repository search returns:
    #
    # {
    #     "total_count": ...,
    #     "incomplete_results": ...,
    #     "items": [...]
    # }
    #
    # The MCP tool exposes the actual repository list because the
    # adapter already normalizes individual results.
    if isinstance(response, dict):
        items = response.get("items", [])

        if isinstance(items, list):
            return items

    if isinstance(response, list):
        return response

    raise GitHubError(
        "Unexpected response from GitHub repository search."
    )


async def get_file(
    owner: str,
    repo: str,
    path: str,
    ref: str | None = None,
) -> dict[str, Any] | list[dict[str, Any]]:
    """Retrieve a GitHub file or directory."""

    return await _service.get_file(
        owner=owner,
        repo=repo,
        path=path,
        ref=ref,
    )