from dataclasses import dataclass
from pydantic import BaseModel, Field
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator

BASE_URL = "https://gnews.io/api/v4"
DEFAULT_TIMEOUT = 30.0
MAX_ARTICLES = 100  # API hard limit (plan-dependent)

# --------------------------------------
# Arxiv
# --------------------------------------

@dataclass(frozen=True)
class ArxivPaper:
    arxiv_id:str|None; title:str|None; abstract:str|None; authors:list[str]; published:str|None; updated:str|None; arxiv_url:str|None; pdf_url:str|None; categories:list[str]


class ArxivSearchInput(BaseModel):
    query: str = Field(
        description="Search query. Supports field prefixes (ti:, au:, abs:, cat:, all:) and operators AND, OR, ANDNOT"
    )
    max_results: int = Field(
        default=5,
        description="Maximum number of results to return (1-50 recommended)",
        ge=1,
        le=50,
    )
    sort_by: str = Field(
        default="relevance",
        description="Sort by: relevance, lastUpdatedDate, or submittedDate",
    )
    sort_order: str = Field(
        default="descending",
        description="ascending or descending",
    )
# --------------------------------------
# Dev
# --------------------------------------

@dataclass(frozen=True)
class DevArticle:
 id:int|None; title:str|None; description:str|None; url:str|None; published_at:str|None; tags:list[str]; reading_time_minutes:int|None; reactions:int|None

# --------------------------------------
# Github
# --------------------------------------

@dataclass(frozen=True)
class GithubRepository:
 full_name:str|None; description:str|None; html_url:str|None; default_branch:str|None; language:str|None; stars:int; forks:int; updated_at:str|None

# --------------------------------------
# GNews
# --------------------------------------

@dataclass(frozen=True)
class GNewsArticle:
 id:str|None; title:str|None; description:str|None; content:str|None; url:str|None; published_at:str|None; source:dict[str,Any]



class Category(str, Enum):
    general = "general"
    world = "world"
    nation = "nation"
    business = "business"
    technology = "technology"
    entertainment = "entertainment"
    sports = "sports"
    science = "science"
    health = "health"


class SortBy(str, Enum):
    publishedAt = "publishedAt"
    relevance = "relevance"


class SearchNewsInput(BaseModel):
    """Parameters for the GNews search endpoint."""

    q: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description=(
            "Search query. Supports operators: AND, OR, NOT, and phrase search "
            'with quotes (e.g. \'"Apple iPhone" AND NOT Android\').'
        ),
    )
    lang: Optional[str] = Field(
        None,
        description="2-letter language code (e.g. en, es, fr, de). See GNews docs for full list.",
    )
    country: Optional[str] = Field(
        None,
        description="2-letter country code (e.g. us, gb, in). Filters by publication country.",
    )
    max: int = Field(
        10,
        ge=1,
        le=MAX_ARTICLES,
        description="Number of articles to return (1–100, plan-dependent).",
    )
    in_: Optional[str] = Field(
        None,
        alias="in",
        description=(
            "Comma-separated attributes to search in: title, description, content. "
            "Default is title,description."
        ),
    )
    from_: Optional[str] = Field(
        None,
        alias="from",
        description="ISO 8601 start date (inclusive), e.g. 2025-01-01T00:00:00Z.",
    )
    to: Optional[str] = Field(
        None,
        description="ISO 8601 end date (inclusive).",
    )
    sortby: SortBy = Field(
        SortBy.publishedAt,
        description="Sort order: publishedAt (newest first) or relevance.",
    )
    page: int = Field(
        1,
        ge=1,
        description="Page number for pagination (max ~1000 articles total).",
    )

    model_config = {"populate_by_name": True}

    @field_validator("lang", "country")
    @classmethod
    def lowercase_codes(cls, v: Optional[str]) -> Optional[str]:
        return v.lower() if v else v


class TopHeadlinesInput(BaseModel):
    """Parameters for the GNews top-headlines endpoint."""

    category: Category = Field(
        Category.general,
        description=(
            "News category: general, world, nation, business, technology, "
            "entertainment, sports, science, health."
        ),
    )
    lang: Optional[str] = Field(
        None,
        description="2-letter language code (e.g. en, es, fr).",
    )
    country: Optional[str] = Field(
        None,
        description="2-letter country code (e.g. us, gb, in).",
    )
    max: int = Field(
        10,
        ge=1,
        le=MAX_ARTICLES,
        description="Number of articles to return (1–100).",
    )
    q: Optional[str] = Field(
        None,
        max_length=200,
        description="Optional keyword filter applied on top of the category.",
    )
    from_: Optional[str] = Field(
        None,
        alias="from",
        description="ISO 8601 start date (inclusive).",
    )
    to: Optional[str] = Field(
        None,
        description="ISO 8601 end date (inclusive).",
    )
    page: int = Field(
        1,
        ge=1,
        description="Page number for pagination.",
    )

    model_config = {"populate_by_name": True}

    @field_validator("lang", "country")
    @classmethod
    def lowercase_codes(cls, v: Optional[str]) -> Optional[str]:
        return v.lower() if v else v

# --------------------------------------
# HackerNews
# -------------------------------------

@dataclass(frozen=True)
class HackerNewsItem:
 id:int; type:str|None; title:str|None; text:str|None; url:str|None; score:int|None; by:str|None; time:int|None; descendants:int|None

# --------------------------------------
# Reddit
# -------------------------------------

@dataclass(frozen=True)
class RedditPost:
 id:str|None; title:str|None; selftext:str|None; url:str|None; subreddit:str|None; score:int|None; num_comments:int|None; created_utc:float|None; permalink:str|None; author:str|None
