"""
Ozon product page parser — extract full product details.
Uses undetected_chromedriver.
Usage: python ozon_product_page.py --url "https://www.ozon.ru/product/..." --output product.json
"""

import argparse
import sys
import os
import re

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from helpers.playwright_utils import (
    launch_browser, safe_goto, scroll_down,
    random_delay, save_json, print_json, safe_screenshot,
)

from bs4 import BeautifulSoup


def parse_product_page(driver, url):
    """Parse a single Ozon product page and extract details."""
    safe_goto(driver, url)
    scroll_down(driver, times=3)
    random_delay(1, 2)

    soup = BeautifulSoup(driver.page_source, "html.parser")

    product = {
        "url": url,
        "title": "",
        "brand": "",
        "price": "",
        "old_price": "",
        "currency": "RUB",
        "rating": "",
        "reviews_count": "",
        "seller_name": "",
        "seller_url": "",
        "specs": {},
        "breadcrumbs": [],
    }

    # Title
    h1 = soup.find("h1")
    if h1:
        product["title"] = h1.get_text(strip=True)

    # Price from page text
    full_text = soup.get_text(" ", strip=True)
    price_matches = re.findall(r"(\d[\d\s]*)\s*₽", full_text)
    if price_matches:
        product["price"] = price_matches[0].replace(" ", "")
        if len(price_matches) >= 2:
            product["old_price"] = price_matches[1].replace(" ", "")

    # Rating
    rating_match = re.search(r"\b([1-5][,.]\d)\b", full_text)
    if rating_match:
        product["rating"] = rating_match.group(1).replace(",", ".")

    # Reviews count
    rev_match = re.search(r"(\d+)\s*отзыв", full_text)
    if rev_match:
        product["reviews_count"] = rev_match.group(1)

    # Brand
    brand_link = soup.find("a", href=re.compile(r"/brand/"))
    if brand_link:
        product["brand"] = brand_link.get_text(strip=True)

    # Seller
    seller_link = soup.find("a", href=re.compile(r"/seller/"))
    if seller_link:
        product["seller_name"] = seller_link.get_text(strip=True)
        product["seller_url"] = "https://www.ozon.ru" + seller_link["href"]

    # Breadcrumbs
    for link in soup.find_all("a", href=re.compile(r"/category/")):
        text = link.get_text(strip=True)
        if text and text not in product["breadcrumbs"]:
            product["breadcrumbs"].append(text)

    # Specs - try to expand and extract
    try:
        expand_btn = driver.find_element("xpath", "//*[contains(text(), 'Все характеристики')]")
        expand_btn.click()
        random_delay(1, 2)
        soup = BeautifulSoup(driver.page_source, "html.parser")
    except Exception:
        pass

    specs = {}
    # Table rows
    for row in soup.find_all("tr"):
        cells = row.find_all("td")
        if len(cells) == 2:
            key = cells[0].get_text(strip=True)
            val = cells[1].get_text(strip=True)
            if key and val:
                specs[key] = val

    # dl/dt/dd
    for dl_div in soup.find_all("div"):
        dt = dl_div.find("dt")
        dd = dl_div.find("dd")
        if dt and dd:
            key = dt.get_text(strip=True)
            val = dd.get_text(strip=True)
            if key and val:
                specs[key] = val

    product["specs"] = specs

    return product


def main():
    parser = argparse.ArgumentParser(description="Parse Ozon product page")
    parser.add_argument("--url", required=True, help="Product URL")
    parser.add_argument("--output", help="Output JSON file path")
    parser.add_argument("--headless", action="store_true", default=True)
    parser.add_argument("--no-headless", action="store_true", help="Show browser window")
    args = parser.parse_args()

    headless = not args.no_headless
    driver = launch_browser(headless=headless)
    try:
        print(f"[ozon-product] Parsing: {args.url}", file=sys.stderr)
        product = parse_product_page(driver, args.url)

        if args.output:
            save_json(product, args.output)
            print(f"[ozon-product] Saved to {args.output}", file=sys.stderr)
        else:
            print_json(product)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
