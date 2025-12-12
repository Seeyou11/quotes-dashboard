import asyncio
from typing import List, Dict

import httpx
from bs4 import BeautifulSoup


BASE_URL = "https://quotes.toscrape.com"


async def fetch_page(client: httpx.AsyncClient, page: int) -> List[Dict[str, str]]:
    """Fetch a single page of quotes."""
    url = f"{BASE_URL}/page/{page}/"
    resp = await client.get(url, timeout=15.0)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    quotes: List[Dict[str, str]] = []

    for block in soup.select(".quote"):
        text_el = block.select_one(".text")
        author_el = block.select_one(".author")
        if not text_el or not author_el:
            continue
        quotes.append({"text": text_el.get_text(strip=True), "author": author_el.get_text(strip=True)})

    return quotes


async def fetch_all_quotes(max_pages: int = 10) -> List[Dict[str, str]]:
    """
    Scrape quotes across paginated pages.

    Args:
        max_pages: safety cap to avoid endless crawling.
    """
    all_quotes: List[Dict[str, str]] = []
    async with httpx.AsyncClient(headers={"User-Agent": "quotes-dashboard/1.0"}) as client:
        for page in range(1, max_pages + 1):
            try:
                quotes = await fetch_page(client, page)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404:
                    break
                raise
            except httpx.HTTPError:
                # network hiccup; stop to avoid hammering
                break

            if not quotes:
                break

            all_quotes.extend(quotes)

    # Deduplicate while preserving order
    seen = set()
    unique_quotes: List[Dict[str, str]] = []
    for q in all_quotes:
        key = (q["text"], q["author"])
        if key not in seen:
            seen.add(key)
            unique_quotes.append(q)

    return unique_quotes


if __name__ == "__main__":
    quotes = asyncio.run(fetch_all_quotes())
    for q in quotes[:5]:
        print(f"{q['text']} — {q['author']}")
    print(f"Fetched {len(quotes)} quotes.")

