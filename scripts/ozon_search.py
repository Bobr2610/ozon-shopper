"""
Ozon search — collect product cards from search results.
Uses undetected_chromedriver to bypass anti-bot.
Usage: python ozon_search.py --query "ноутбук ASUS" --max-results 10 --output results.json
"""

import argparse
import sys
import os
import re
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from helpers.playwright_utils import (
    launch_browser, safe_goto, scroll_down,
    random_delay, save_json, print_json, safe_screenshot, is_blocked,
)

from bs4 import BeautifulSoup

OZON_SEARCH_URL = "https://www.ozon.ru/search/?text={query}&from_global=true"


def extract_product_cards(driver, max_results=10):
    """Extract product cards from Ozon search results page."""
    products = []

    scroll_down(driver, times=3)
    random_delay(1, 2)

    if is_blocked(driver):
        safe_screenshot(driver, "ozon_blocked.png")
        print("[ozon-search] BLOCKED by Ozon anti-bot!", file=sys.stderr)
        return products

    soup = BeautifulSoup(driver.page_source, "html.parser")

    # Find tile-root containers (Ozon's product card class)
    tiles = soup.find_all(class_=re.compile(r"tile-root", re.I))

    # Fallback: find product links and walk up to tile
    if not tiles:
        product_links = soup.find_all("a", href=re.compile(r"/product/"))
        seen_parents = set()
        for link in product_links:
            parent = link.find_parent(class_=re.compile(r"tile|card", re.I))
            if parent and id(parent) not in seen_parents:
                tiles.append(parent)
                seen_parents.add(id(parent))

    seen_urls = set()
    for tile in tiles:
        if len(products) >= max_results:
            break

        # Find product URL
        link = tile.find("a", href=re.compile(r"/product/"))
        if not link:
            continue
        href = link.get("href", "").split("?")[0]
        full_url = "https://www.ozon.ru" + href if href.startswith("/") else href
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)

        # Get full text of the tile
        full_text = tile.get_text(" ", strip=True)

        # Extract title — the product name line (usually after price section)
        title = _extract_title(tile, full_text)

        # Extract price (first price found — current price)
        price = _extract_price(full_text)

        # Extract old price (second price if discount)
        old_price = _extract_old_price(full_text)

        # Extract discount
        discount = ""
        disc_match = re.search(r"−(\d+)%", full_text)
        if disc_match:
            discount = disc_match.group(1)

        # Extract rating
        rating = ""
        rating_match = re.search(r"\b([4-5][,.]\d)\b", full_text)
        if rating_match:
            rating = rating_match.group(1).replace(",", ".")

        # Extract reviews count
        reviews_count = ""
        rev_match = re.search(r"(\d+)\s*отзыв", full_text)
        if rev_match:
            reviews_count = rev_match.group(1)

        # Extract image
        image = ""
        img = tile.find("img")
        if img:
            image = img.get("src") or img.get("data-src") or ""

        # Extract delivery date
        delivery = ""
        deliv_match = re.search(r"(\d+\s+(?:марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря))", full_text)
        if deliv_match:
            delivery = deliv_match.group(1)

        if title:
            products.append({
                "title": title[:200],
                "price": price,
                "old_price": old_price,
                "discount_pct": discount,
                "url": full_url,
                "rating": rating,
                "reviews_count": reviews_count,
                "image": image,
                "delivery": delivery,
            })

    return products[:max_results]


def _extract_title(tile, full_text):
    """Extract product title from tile."""
    # Try to find a span with tsBody class (Ozon's title class)
    title_el = tile.find("span", class_=re.compile(r"tsBody", re.I))
    if title_el:
        text = title_el.get_text(strip=True)
        if len(text) > 10:
            return text

    # Try link text
    link = tile.find("a", href=re.compile(r"/product/"))
    if link:
        text = link.get_text(strip=True)
        if len(text) > 10:
            return text

    # Extract from full text: look for text after price section
    # Title is usually the longest descriptive line
    lines = full_text.split("  ")
    candidates = []
    for line in lines:
        line = line.strip()
        if len(line) > 20 and not re.match(r"^[\d\s]+₽", line) and "отзыв" not in line:
            candidates.append(line)

    if candidates:
        return max(candidates, key=len)

    return ""


def _extract_price(text):
    """Extract current price from text."""
    matches = re.findall(r"(\d[\d\s]*)\s*₽", text)
    if matches:
        # First price is usually the current price
        return matches[0].replace(" ", "")
    return ""


def _extract_old_price(text):
    """Extract old/crossed-out price (second price if discount exists)."""
    matches = re.findall(r"(\d[\d\s]*)\s*₽", text)
    if len(matches) >= 2:
        return matches[1].replace(" ", "")
    return ""


def search_ozon(query, max_results=10, headless=True):
    """Search Ozon and return product cards."""
    driver = launch_browser(headless=headless)
    try:
        url = OZON_SEARCH_URL.format(query=query.replace(" ", "+"))
        print(f"[ozon-search] Searching: {url}", file=sys.stderr)
        safe_goto(driver, url)

        products = extract_product_cards(driver, max_results)

        if not products:
            safe_screenshot(driver, "ozon_search_debug.png")
            print(f"[ozon-search] Page title: {driver.title}", file=sys.stderr)
            print("[ozon-search] WARNING: No products found. Debug screenshot saved.", file=sys.stderr)

        return products
    finally:
        driver.quit()


def main():
    parser = argparse.ArgumentParser(description="Search Ozon for products")
    parser.add_argument("--query", required=True, help="Search query")
    parser.add_argument("--max-results", type=int, default=10, help="Max products to return")
    parser.add_argument("--output", help="Output JSON file path")
    parser.add_argument("--headless", action="store_true", default=True, help="Run headless")
    parser.add_argument("--no-headless", action="store_true", help="Show browser window")
    args = parser.parse_args()

    headless = not args.no_headless
    products = search_ozon(args.query, args.max_results, headless=headless)

    if args.output:
        save_json(products, args.output)
        print(f"[ozon-search] Saved {len(products)} products to {args.output}", file=sys.stderr)
    else:
        print_json(products)


if __name__ == "__main__":
    main()
