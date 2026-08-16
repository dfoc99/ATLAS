from .base import BaseSearchAdapter
from .arxiv import ArxivSearchAdapter
from .github import GithubSearchAdapter
from .reddit import RedditSearchAdapter
from .hackernews import HackerNewsSearchAdapter
from .gnews import GoogleNewsSearchAdapter
from .dev import DevSearchAdapter

SOURCE_ADAPTERS: dict[str, type[BaseSearchAdapter]] = {
    "arxiv": ArxivSearchAdapter,
    "github": GithubSearchAdapter,
    "reddit": RedditSearchAdapter,
    "hackernews": HackerNewsSearchAdapter,
    "gnews": GoogleNewsSearchAdapter,
    "dev": DevSearchAdapter,
}

__all__ = [
    "BaseSearchAdapter",
    "ArxivSearchAdapter",
    "GithubSearchAdapter",
    "RedditSearchAdapter",
    "HackerNewsSearchAdapter",
    "GoogleNewsSearchAdapter",
    "DevSearchAdapter",
    "SOURCE_ADAPTERS",
]
