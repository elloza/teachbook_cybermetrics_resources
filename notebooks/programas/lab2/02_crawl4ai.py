import asyncio
import json
import os
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter
from urllib.parse import urljoin, urlsplit

import pandas as pd
from bs4 import BeautifulSoup
from IPython.display import display

HOST = "www.footballsquads.co.uk"
ARCHIVE = f"https://{HOST}/archive.htm"
INDEX = urljoin(ARCHIVE, "eng/2025-2026/engprem.htm")
CLUB_PREFIX = urljoin(INDEX, "engprem/")
FIELDS = {"Number":"number", "Name":"name", "Previous Club":"previous_club"}
COLUMNS = ["league", "season", "club", "number", "name", "previous_club", "url"]
DEPARTURES = {"players no longer at this club", "new club"}
OUTPUT = Path("private_resources/football_lab2")


def check_page(url, status, headers, html):
    headers = {key.lower(): value for key, value in (headers or {}).items()}
    if status != 200 or headers.get("cf-mitigated") == "challenge":
        retry = headers.get("retry-after")
        notice = f" | Retry-After: {retry}" if retry else ""
        raise RuntimeError(f"Stop at {url}: HTTP {status}{notice}")
    if not html or "text/html" not in headers.get("content-type", "").lower():
        raise RuntimeError(f"Expected HTML at {url}")


async def discover_clubs(open_page):
    archive, _ = await open_page(ARCHIVE)
    links = BeautifulSoup(archive, "html.parser").select("a[href]")
    index = next((urljoin(ARCHIVE, a["href"]) for a in links
                  if urljoin(ARCHIVE, a["href"]) == INDEX), None)
    if index is None:
        raise ValueError("The season index was not found in the archive")
    document, _ = await open_page(index)
    clubs = {}
    for link in BeautifulSoup(document, "html.parser").select("h5 a[href]"):
        url = urljoin(index, link["href"])
        if url.startswith(CLUB_PREFIX) and url.endswith(".htm"):
            clubs[url] = {"league":"Premier League", "season":"2025/26",
                          "club":link.get_text(" ", strip=True), "url":url}
    if not clubs:
        raise ValueError("No clubs were found at the expected index")
    return list(clubs.values())


def from_dom(html):
    def cells(row):
        return [cell.get_text(" ", strip=True) for cell in row.find_all(["td","th"], recursive=False)]

    for table in BeautifulSoup(html, "html.parser").select("table"):
        rows = [cells(tr) for tr in table.select(":scope > tr, :scope > tbody > tr, :scope > thead > tr")]
        for line, header in enumerate(rows):
            if FIELDS.keys() <= set(header):
                positions = {field:header.index(label) for label,field in FIELDS.items()}
                players = []
                for values in rows[line+1:]:
                    if any(value.casefold() in DEPARTURES for value in values):
                        break
                    if len(values) == len(header) and values[positions["name"]]:
                        players.append({field:values[position] for field,position in positions.items()})
                return players
    raise ValueError("The squad table was not found")


async def read_clubs(open_page, targets):
    clubs = []
    players = []
    for target in targets:
        html, extracted = await open_page(target["url"], squad=True)
        title = BeautifulSoup(html, "html.parser").title
        if not title or "2025/2026" not in title.get_text():
            raise ValueError(f"Check the season at {target['url']}")
        items = from_dom(html) if extracted is None else extracted
        if not items:
            raise ValueError(f"Empty squad at {target['url']}")
        clubs.append({**target, "players":len(items)})
        players.extend({**target, **item} for item in items)
    return clubs, pd.DataFrame(players, columns=COLUMNS)


async def scrape(open_page, limit):
    frontier = await discover_clubs(open_page)
    clubs, rows = await read_clubs(open_page, frontier[:limit])
    return frontier, clubs, rows


def save_run(method, started, result):
    frontier, clubs, rows = result
    folder = OUTPUT / method
    folder.mkdir(parents=True, exist_ok=True)
    rows.to_csv(folder/"squads.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(frontier).to_csv(folder/"frontier.csv", index=False)
    pd.DataFrame(clubs).to_csv(folder/"coverage.csv", index=False)
    return {"method":method, "links":len(frontier), "clubs":len(clubs),
            "players":len(rows), "seconds":round(perf_counter()-started, 2),
            "csv":str(folder/"squads.csv")}


def row_counts(frame, club_count):
    selected = frame["url"].drop_duplicates().head(club_count)
    return Counter(frame.loc[frame["url"].isin(selected), COLUMNS].itertuples(index=False, name=None))

CSS_SCHEMA = {
    "name": "FootballSquads",
    "baseSelector": "table tr",
    "fields": [
        {"name": "number", "selector": "td:nth-child(1)", "type": "text"},
        {"name": "name", "selector": "td:nth-child(2)", "type": "text"},
        {"name": "previous_club", "selector": "td:nth-child(9)", "type": "text"},
    ],
}


def crawl4ai_players(extracted_content):
    rows = []
    for row in json.loads(extracted_content or "[]"):
        number = row.get("number") or ""
        previous = row.get("previous_club") or ""
        if number.casefold() in DEPARTURES or previous.casefold() in DEPARTURES:
            break
        if number != "Number" and row.get("name"):
            rows.append({"number":number, "name":row["name"], "previous_club":previous})
    return rows


async def with_crawl4ai(limit):
    os.environ.setdefault("CRAWL4AI_NO_CLOUD_NOTICE", "1")
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig, JsonCssExtractionStrategy

    browser = BrowserConfig(headless=True, text_mode=True, headers={"Cache-Control":"no-cache"},
                            extra_args=["--disable-http2"], verbose=False)
    config = CrawlerRunConfig(cache_mode=CacheMode.DISABLED, wait_until="domcontentloaded",
                              delay_before_return_html=0, page_timeout=15000, verbose=False)
    squad_config = config.clone(extraction_strategy=JsonCssExtractionStrategy(CSS_SCHEMA))
    async with AsyncWebCrawler(config=browser) as crawler:
        async def open_page(url, squad=False):
            page = await crawler.arun(url=url, config=squad_config if squad else config)
            check_page(url, page.status_code, page.response_headers, page.html)
            if not page.success or (page.redirected_url and page.redirected_url != url):
                raise RuntimeError(f"Unexpected navigation at {url}: {page.error_message or page.redirected_url}")
            await asyncio.sleep(0.7)
            return page.html, crawl4ai_players(page.extracted_content) if squad else None

        return await scrape(open_page, limit)


async def main():
    import argparse
    parser = argparse.ArgumentParser(description="Crawl4AI: archive to Premier League squads")
    parser.add_argument("--clubs", type=int, choices=[1,20], default=1)
    args = parser.parse_args()
    start = perf_counter()
    result = await with_crawl4ai(args.clubs)
    print(save_run('Crawl4AI', start, result))


if __name__ == "__main__":
    asyncio.run(main())
