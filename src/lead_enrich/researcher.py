"""Web research module — fetches and cleans company website content."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# Paths to try on a company website
_ABOUT_PATHS = ["/about", "/about-us", "/company"]

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; lead-enrich/0.1; +https://github.com/dom-ran/lead-enrich)"
    ),
    "Accept": "text/html,application/xhtml+xml",
}

_DOMAIN_SUFFIXES = [".com", ".io", ".co", ".dev", ".ai", ".org", ".net"]


@dataclass
class ScrapedContent:
    """Raw scraped text from a company website."""

    domain: str
    homepage_text: str
    about_text: str | None = None
    source: str = "website"


def _clean_html(html: str, max_chars: int = 12_000) -> str:
    """Strip HTML tags, scripts, styles and collapse whitespace."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    # collapse whitespace
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip()
    return text[:max_chars]


def resolve_domain(name_or_domain: str) -> list[str]:
    """Return candidate domains for a company name or passthrough a domain.

    If the input already looks like a domain (contains a dot), return it as-is.
    Otherwise generate plausible domain candidates from the company name.
    """
    cleaned = name_or_domain.strip().lower()
    if "." in cleaned:
        # Already a domain — normalise
        if cleaned.startswith("http"):
            return [cleaned]
        return [cleaned]
    # Generate candidates from name
    slug = re.sub(r"[^a-z0-9]+", "", cleaned)
    return [f"{slug}{suffix}" for suffix in _DOMAIN_SUFFIXES]


async def _fetch(client: httpx.AsyncClient, url: str) -> str | None:
    """Fetch a URL, returning body text or None on failure."""
    try:
        resp = await client.get(url, follow_redirects=True, timeout=15)
        if resp.status_code == 200 and "text/html" in resp.headers.get("content-type", ""):
            return resp.text
    except (httpx.HTTPError, httpx.InvalidURL, Exception) as exc:
        logger.debug("Failed to fetch %s: %s", url, exc)
    return None


async def scrape_company(name_or_domain: str) -> ScrapedContent | None:
    """Scrape a company's website and return cleaned text content.

    Tries the homepage and common about pages. Returns None if no content
    can be fetched.
    """
    candidates = resolve_domain(name_or_domain)
    async with httpx.AsyncClient(headers=_HEADERS) as client:
        for domain in candidates:
            base = f"https://{domain}" if not domain.startswith("http") else domain
            homepage_html = await _fetch(client, base)
            if homepage_html is None:
                continue
            homepage_text = _clean_html(homepage_html)
            if len(homepage_text) < 50:
                continue

            # Try about page
            about_text: str | None = None
            for path in _ABOUT_PATHS:
                about_html = await _fetch(client, f"{base}{path}")
                if about_html:
                    about_text = _clean_html(about_html)
                    if len(about_text) > 50:
                        break
                    about_text = None

            return ScrapedContent(
                domain=domain,
                homepage_text=homepage_text,
                about_text=about_text,
            )
    return None


async def scrape_many(
    inputs: list[str],
    concurrency: int = 5,
) -> list[ScrapedContent | None]:
    """Scrape multiple companies with bounded concurrency."""
    sem = asyncio.Semaphore(concurrency)

    async def _limited(name: str) -> ScrapedContent | None:
        async with sem:
            return await scrape_company(name)

    return await asyncio.gather(*[_limited(n) for n in inputs])
