#!/usr/bin/env python3
"""
Simple app for searching Biewer Terrier listings on Czech insertion portals.

Sources:
- Bazos.cz
- Sbazar.cz
"""

from __future__ import annotations

import argparse
import html
import json
import re
import textwrap
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Iterable, List
from urllib.parse import parse_qs, quote_plus, urlparse

import requests


USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

REQUEST_TIMEOUT = 20


@dataclass
class Listing:
    portal: str
    title: str
    url: str
    price: str
    location: str
    date: str
    snippet: str


def fetch_html(url: str) -> str:
    response = requests.get(
        url,
        timeout=REQUEST_TIMEOUT,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "cs-CZ,cs;q=0.9,en;q=0.8"},
    )
    response.raise_for_status()
    return response.text


def clean_text(value: str) -> str:
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
    value = re.sub(r"<[^>]+>", "", value)
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def normalize_bazos_url(href: str) -> str:
    if href.startswith("http://") or href.startswith("https://"):
        return href
    return f"https://zvirata.bazos.cz{href}"


def search_bazos(query: str) -> List[Listing]:
    url = f"https://zvirata.bazos.cz/?hledat={quote_plus(query)}"
    page = fetch_html(url)
    block_pattern = re.compile(r'<div class="inzeraty inzeratyflex">.*?</div>\s*</div>', flags=re.S)
    href_title_pattern = re.compile(r"<h2 class=nadpis><a href=\"(?P<href>[^\"]+)\">(?P<title>.*?)</a></h2>", flags=re.S)
    date_pattern = re.compile(r"<span class=velikost10>.*?\[(?P<date>[^\]]+)\]</span>", flags=re.S)
    desc_pattern = re.compile(r"<div class=popis>(?P<desc>.*?)</div>", flags=re.S)
    price_pattern = re.compile(r'<div class="inzeratycena"><b><span[^>]*>(?P<price>.*?)</span></b></div>', flags=re.S)
    location_pattern = re.compile(r'<div class="inzeratylok">(?P<location>.*?)</div>', flags=re.S)

    listings: List[Listing] = []
    for block_match in block_pattern.finditer(page):
        block = block_match.group(0)
        href_title_match = href_title_pattern.search(block)
        if not href_title_match:
            continue
        date_match = date_pattern.search(block)
        desc_match = desc_pattern.search(block)
        price_match = price_pattern.search(block)
        location_match = location_pattern.search(block)

        listings.append(
            Listing(
                portal="Bazos.cz",
                title=clean_text(href_title_match.group("title")),
                url=normalize_bazos_url(href_title_match.group("href")),
                price=clean_text(price_match.group("price")) if price_match else "",
                location=clean_text(location_match.group("location")) if location_match else "",
                date=clean_text(date_match.group("date")) if date_match else "",
                snippet=clean_text(desc_match.group("desc")) if desc_match else "",
            )
        )
    return listings


def normalize_sbazar_url(href: str) -> str:
    if href.startswith("http://") or href.startswith("https://"):
        return href
    return f"https://www.sbazar.cz{href}"


def search_sbazar(query: str) -> List[Listing]:
    url = f"https://www.sbazar.cz/hledej/{quote_plus(query)}"
    page = fetch_html(url)

    card_pattern = re.compile(
        r'<a href="(?P<href>/inzerat/[^"]+)"><div class="w-full h-full relative flex flex-col">'
        r"(?P<inner>.*?)</div></div></a>",
        flags=re.S,
    )
    title_pattern = re.compile(r'<div class="text-red[^"]*">(?P<title>.*?)</div>', flags=re.S)
    price_pattern = re.compile(r"<b[^>]*>(?P<price>.*?)</b>", flags=re.S)
    location_pattern = re.compile(
        r'<span class="whitespace-pre[^"]*">(?P<location>.*?)</span>',
        flags=re.S,
    )

    listings: List[Listing] = []
    seen_urls = set()

    for card_match in card_pattern.finditer(page):
        href = card_match.group("href")
        inner = card_match.group("inner")
        title_match = title_pattern.search(inner)
        price_match = price_pattern.search(inner)
        location_match = location_pattern.search(inner)

        if not title_match:
            continue

        listing_url = normalize_sbazar_url(href)
        if listing_url in seen_urls:
            continue
        seen_urls.add(listing_url)

        listings.append(
            Listing(
                portal="Sbazar.cz",
                title=clean_text(title_match.group("title")),
                url=listing_url,
                price=clean_text(price_match.group("price")) if price_match else "",
                location=clean_text(location_match.group("location")) if location_match else "",
                date="",
                snippet="",
            )
        )
    return listings


def search_all(query: str) -> List[Listing]:
    results: List[Listing] = []
    for fn in (search_bazos, search_sbazar):
        try:
            results.extend(fn(query))
        except Exception as exc:  # pragma: no cover - defensive at source level
            results.append(
                Listing(
                    portal=fn.__name__.replace("search_", "").capitalize(),
                    title=f"Source error: {exc}",
                    url="",
                    price="",
                    location="",
                    date="",
                    snippet="",
                )
            )
    return results


def filter_biewer_terrier(listings: Iterable[Listing]) -> List[Listing]:
    keywords = ("biewer", "teri", "terier", "terrier")
    out = []
    for item in listings:
        text = f"{item.title} {item.snippet}".lower()
        if "biewer" in text or ("terrier" in text and "york" in text):
            out.append(item)
            continue
        if any(keyword in text for keyword in keywords):
            out.append(item)
    return out


def print_cli_results(results: List[Listing]) -> None:
    if not results:
        print("No listings found.")
        return
    for index, listing in enumerate(results, start=1):
        print(f"{index}. {listing.portal} | {listing.title}")
        if listing.price:
            print(f"   Price: {listing.price}")
        if listing.location:
            print(f"   Location: {listing.location}")
        if listing.date:
            print(f"   Date: {listing.date}")
        if listing.url:
            print(f"   URL: {listing.url}")
        if listing.snippet:
            snippet = textwrap.shorten(listing.snippet, width=180, placeholder="...")
            print(f"   Snippet: {snippet}")
        print()


def render_html_page(query: str, results: List[Listing]) -> str:
    rows = []
    for item in results:
        rows.append(
            "<tr>"
            f"<td>{html.escape(item.portal)}</td>"
            f"<td><a href=\"{html.escape(item.url)}\" target=\"_blank\" rel=\"noopener noreferrer\">"
            f"{html.escape(item.title or item.url)}</a></td>"
            f"<td>{html.escape(item.price)}</td>"
            f"<td>{html.escape(item.location)}</td>"
            f"<td>{html.escape(item.date)}</td>"
            f"<td>{html.escape(item.snippet)}</td>"
            "</tr>"
        )
    body_rows = "".join(rows) if rows else "<tr><td colspan='6'>No results.</td></tr>"

    escaped_query = html.escape(query)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Biewer Terrier CZ Search</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 1.5rem; }}
    form {{ display: flex; gap: .5rem; margin-bottom: 1rem; flex-wrap: wrap; }}
    input[type=text] {{ min-width: 280px; padding: .5rem; }}
    button {{ padding: .5rem .8rem; }}
    table {{ border-collapse: collapse; width: 100%; font-size: .92rem; }}
    th, td {{ border: 1px solid #ddd; padding: .45rem; vertical-align: top; }}
    th {{ background: #f3f3f3; text-align: left; }}
    a {{ color: #0b60d0; }}
  </style>
</head>
<body>
  <h2>Biewer Terrier Search (CZ portals)</h2>
  <form method="GET" action="/">
    <input type="text" name="q" value="{escaped_query}" />
    <button type="submit">Search</button>
    <a href="/api/search?q={quote_plus(query)}">JSON API</a>
  </form>
  <table>
    <thead>
      <tr><th>Portal</th><th>Title</th><th>Price</th><th>Location</th><th>Date</th><th>Snippet</th></tr>
    </thead>
    <tbody>{body_rows}</tbody>
  </table>
</body>
</html>"""


class SearchHandler(BaseHTTPRequestHandler):
    def _write_response(self, status: int, body: str, content_type: str = "text/html; charset=utf-8") -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        query = params.get("q", ["biewer terrier"])[0].strip() or "biewer terrier"
        results = filter_biewer_terrier(search_all(query))

        if parsed.path == "/api/search":
            payload = json.dumps([asdict(item) for item in results], ensure_ascii=False, indent=2)
            self._write_response(200, payload, "application/json; charset=utf-8")
            return

        self._write_response(200, render_html_page(query, results))

    def log_message(self, fmt: str, *args) -> None:
        # Keep server output quiet; app users can rely on browser/API responses.
        _ = fmt, args


def run_server(host: str, port: int) -> None:
    server = HTTPServer((host, port), SearchHandler)
    print(f"Serving on http://{host}:{port}")
    server.serve_forever()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Search Biewer Terrier listings on Czech insertion portals."
    )
    parser.add_argument("-q", "--query", default="biewer terrier", help="Search query.")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print results as JSON for CLI usage.",
    )
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Run a tiny local web app instead of one-time CLI output.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host for --serve mode.")
    parser.add_argument("--port", type=int, default=8000, help="Port for --serve mode.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.serve:
        run_server(args.host, args.port)
        return

    results = filter_biewer_terrier(search_all(args.query))
    if args.json:
        print(json.dumps([asdict(item) for item in results], ensure_ascii=False, indent=2))
        return
    print_cli_results(results)


if __name__ == "__main__":
    main()
