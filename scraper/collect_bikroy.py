"""
collect_bikroy.py - collects used-phone listings from Bikroy for the PhoneWorth BD project.

How it works (two stages):
  Stage 1 (list pages):   open bikroy.com/mobile-phones?page=N and read the ad links on it.
  Stage 2 (detail pages): open each ad and read its structured fields
                          (brand, model, RAM, storage, condition, price, ...).

Rules we follow (see README "Data collection ethics"):
  * Only pages that robots.txt allows (ad and listing pages are allowed).
  * Slow: one request every DELAY seconds, so we never overload the site.
  * No personal data: we do NOT save seller names, phone numbers or user ids.
  * Coursework use only.

Usage (run from the project folder, with the virtual environment active):
  python scraper/collect_bikroy.py --test            # 2 list pages + 5 ads, to check it works
  python scraper/collect_bikroy.py --pages 60        # full run (about 1,400 ads)
The script can be stopped (Ctrl+C) and started again: it skips ads it already saved.
"""

import argparse
import csv
import json
import re
import time
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://bikroy.com"
LIST_URL = BASE_URL + "/mobile-phones?page={page}"
DELAY = 3.0  # seconds between requests
HEADERS = {
    "User-Agent": "PhoneWorthBD-student-project/1.0 (East Delta University coursework)",
    "Accept-Language": "en",
}

PROJECT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_DIR / "data" / "raw"
LINKS_FILE = RAW_DIR / "ad_links.txt"
OUTPUT_FILE = RAW_DIR / "bikroy_listings.csv"

# Columns we save. Attribute names come from the "key" labels on the ad page.
COLUMNS = [
    "ad_id", "url", "title", "price_bdt", "negotiable", "market_price_text",
    "brand", "model", "condition", "physical_condition", "storage", "ram",
    "network", "chipset", "operating_system", "screen_size", "display_type",
    "color", "exchange_possible", "location", "posted_date", "description",
    "collected_on",
]
ATTRIBUTE_MAP = {  # label on the page (lower case) -> our column name
    "brand": "brand", "model": "model", "condition": "condition",
    "physical condition": "physical_condition", "internal storage": "storage",
    "ram": "ram", "network": "network", "chipset": "chipset",
    "operating system": "operating_system", "screen size": "screen_size",
    "display type": "display_type", "color": "color",
    "exchange possible": "exchange_possible",
}

AD_LINK_PATTERN = re.compile(r"/[a-z0-9-]+/mobile-phones/[a-z0-9-]+-[A-Za-z0-9]{16,30}\.html")


class BlockedError(Exception):
    """Raised when the site stops returning normal pages (blocked or rate-limited)."""


def fetch(session, url):
    """Download one page and return its HTML. Raises BlockedError on 403/429/5xx."""
    response = session.get(url, headers=HEADERS, timeout=30)
    if response.status_code in (403, 429) or response.status_code >= 500:
        raise BlockedError(f"HTTP {response.status_code} for {url}")
    response.raise_for_status()
    return response.text


# ---------------------------------------------------------------- Stage 1: list pages
def links_from_nuxt_data(html):
    """
    The list page stores its ads in a <script id="__NUXT_DATA__"> JSON array.
    In that array, objects hold *indexes* into the same array instead of values,
    e.g. {"url": 57} means "the url is arr[57]". We look for objects that have
    both a 'guid' and a 'url' key (those are ads) and read the url through the index.
    """
    soup = BeautifulSoup(html, "html.parser")
    script = soup.find("script", id="__NUXT_DATA__")
    if script is None or not script.string:
        return []
    data = json.loads(script.string)
    links = []
    for item in data:
        if isinstance(item, dict) and "guid" in item and "url" in item:
            url_value = item["url"]
            if isinstance(url_value, int):          # an index -> look it up
                url_value = data[url_value]
            if isinstance(url_value, str) and "/mobile-phones/" in url_value:
                links.append(url_value.split("?")[0])
    return links


def links_from_html(html):
    """Backup method: find ad links anywhere in the page text with a regular expression."""
    return AD_LINK_PATTERN.findall(html)


def collect_links(session, pages):
    """Stage 1: visit list pages 1..pages and save unique ad links to ad_links.txt."""
    known = set(LINKS_FILE.read_text(encoding="utf-8").split()) if LINKS_FILE.exists() else set()
    for page in range(1, pages + 1):
        html = fetch(session, LIST_URL.format(page=page))
        found = links_from_nuxt_data(html) or links_from_html(html)
        new = [link for link in dict.fromkeys(found) if link not in known]
        known.update(new)
        with LINKS_FILE.open("a", encoding="utf-8") as f:
            for link in new:
                f.write(link + "\n")
        print(f"list page {page}: {len(found)} links found, {len(new)} new (total {len(known)})")
        if not found:
            print("  ! no ads found on this page - the site may be blocking us; stopping stage 1")
            break
        time.sleep(DELAY)
    return [line for line in LINKS_FILE.read_text(encoding="utf-8").split() if line]


# ---------------------------------------------------------------- Stage 2: ad pages
def parse_price(text):
    """'BDT 31,200' -> 31200 (int). Returns None if there are no digits."""
    digits = re.sub(r"[^0-9]", "", text or "")
    return int(digits) if digits else None


def text_of(soup, css):
    element = soup.select_one(css)
    return element.get_text(" ", strip=True) if element else ""


def parse_ad(html, url):
    """Stage 2: read one ad page and return a dict with our COLUMNS."""
    soup = BeautifulSoup(html, "html.parser")
    row = {column: "" for column in COLUMNS}
    row["url"] = url
    row["ad_id"] = url.rsplit("-", 1)[-1].replace(".html", "")
    row["title"] = text_of(soup, ".qa-advert-title")
    row["price_bdt"] = parse_price(text_of(soup, ".qa-advert-price-view-value"))
    row["negotiable"] = "negotiable" in text_of(soup, ".qa-advert-price-view-type").lower()
    row["market_price_text"] = text_of(soup, ".b-price-info__price-valuation-button")
    row["description"] = text_of(soup, ".qa-description-text").replace("\n", " ")

    # Attribute boxes: <div class="b-advert-attribute"> value ... key </div>
    for box in soup.select(".b-advert-attribute"):
        key = text_of(box, ".b-advert-attribute__key").lower()
        value = text_of(box, ".b-advert-attribute__value")
        if key in ATTRIBUTE_MAP:
            row[ATTRIBUTE_MAP[key]] = value

    # "Dhaka, Mohammadpur, 26/11" -> location "Dhaka, Mohammadpur", posted_date 2026-11-26
    region = text_of(soup, ".b-advert-info-statistics--region")
    match = re.search(r"(.*),\s*(\d{1,2})/(\d{1,2})\s*$", region)
    if match:
        row["location"] = match.group(1).strip()
        row["posted_date"] = guess_posted_date(int(match.group(2)), int(match.group(3)))
    else:
        row["location"] = region
    row["collected_on"] = date.today().isoformat()
    return row


def guess_posted_date(day, month, today=None):
    """The site shows only day/month. If that date is later than today, it was last year."""
    today = today or date.today()
    year = today.year if (month, day) <= (today.month, today.day) else today.year - 1
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def already_saved_ids():
    if not OUTPUT_FILE.exists():
        return set()
    with OUTPUT_FILE.open(encoding="utf-8", newline="") as f:
        return {row["ad_id"] for row in csv.DictReader(f)}


def collect_ads(session, links, limit=None):
    saved = already_saved_ids()
    todo = [link for link in links if link.rsplit("-", 1)[-1].replace(".html", "") not in saved]
    if limit:
        todo = todo[:limit]
    new_file = not OUTPUT_FILE.exists()
    failures_in_a_row = 0
    with OUTPUT_FILE.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        if new_file:
            writer.writeheader()
        for number, link in enumerate(todo, start=1):
            url = BASE_URL + link
            try:
                row = parse_ad(fetch(session, url), link)
                if not row["title"] or row["price_bdt"] is None:
                    raise ValueError("page had no title/price (ad removed or page changed)")
                writer.writerow(row)
                f.flush()
                failures_in_a_row = 0
                print(f"[{number}/{len(todo)}] {row['title']} - BDT {row['price_bdt']}")
            except BlockedError as error:
                print(f"  ! {error} - stopping. Wait a few hours and run again; it will resume.")
                break
            except (requests.RequestException, ValueError) as error:
                failures_in_a_row += 1
                print(f"[{number}/{len(todo)}] skipped {link}: {error}")
                if failures_in_a_row >= 5:
                    print("  ! 5 failures in a row - stopping so we don't hammer the site.")
                    break
            time.sleep(DELAY)


def main():
    parser = argparse.ArgumentParser(description="Collect Bikroy used-phone listings.")
    parser.add_argument("--pages", type=int, default=60, help="number of list pages (24 ads each)")
    parser.add_argument("--test", action="store_true", help="small test: 2 list pages, 5 ads")
    parser.add_argument("--skip-links", action="store_true", help="reuse ad_links.txt, skip stage 1")
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    try:
        if args.skip_links and LINKS_FILE.exists():
            links = LINKS_FILE.read_text(encoding="utf-8").split()
        else:
            links = collect_links(session, 2 if args.test else args.pages)
        print(f"\n{len(links)} ad links ready. Stage 2: reading ad pages...\n")
        collect_ads(session, links, limit=5 if args.test else None)
    except BlockedError as error:
        print(f"Stopped: {error}")
    except KeyboardInterrupt:
        print("\nStopped by you. Run the same command again to continue where it left off.")
    print(f"\nSaved rows are in {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
