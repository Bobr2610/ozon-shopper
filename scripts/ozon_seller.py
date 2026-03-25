"""
Ozon seller info — extract seller details from a product page.
Uses undetected_chromedriver.
Usage: python ozon_seller.py --url "https://www.ozon.ru/product/..." --output seller.json
"""

import argparse
import sys
import os
import re

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from helpers.playwright_utils import (
    launch_browser, safe_goto, random_delay,
    save_json, print_json,
)

from bs4 import BeautifulSoup


def parse_seller_info(driver, product_url):
    """Extract seller information from a product page."""
    safe_goto(driver, product_url)
    random_delay(1, 2)

    soup = BeautifulSoup(driver.page_source, "html.parser")
    full_text = soup.get_text(" ", strip=True)

    seller = {
        "product_url": product_url,
        "seller_name": "",
        "seller_url": "",
        "seller_rating": "",
        "is_official_store": False,
        "trust_signals": [],
        "risk_signals": [],
    }

    # Seller name and link
    seller_link = soup.find("a", href=re.compile(r"/seller/"))
    if seller_link:
        seller["seller_name"] = seller_link.get_text(strip=True)
        seller["seller_url"] = "https://www.ozon.ru" + seller_link["href"]

    # Official store check
    brand_link = soup.find("a", href=re.compile(r"/brand/"))
    if brand_link:
        seller["is_official_store"] = True
        if not seller["seller_name"]:
            seller["seller_name"] = brand_link.get_text(strip=True)

    # Rating
    rating_match = re.search(r"рейтинг[^\d]*(\d[,.]\d)", full_text, re.I)
    if rating_match:
        seller["seller_rating"] = rating_match.group(1).replace(",", ".")

    # Navigate to seller page for more details
    if seller["seller_url"]:
        try:
            safe_goto(driver, seller["seller_url"])
            random_delay(1, 2)
            seller_soup = BeautifulSoup(driver.page_source, "html.parser")
            seller_text = seller_soup.get_text(" ", strip=True)

            # Rating from seller page
            r_match = re.search(r"(\d[,.]\d)\s*рейтинг", seller_text, re.I)
            if r_match:
                seller["seller_rating"] = r_match.group(1).replace(",", ".")

            # Age
            age_match = re.search(r"(\d+)\s*(?:месяц|год|лет)\s*на\s*ozon", seller_text, re.I)
            if age_match:
                seller["seller_age_months"] = age_match.group(0)
        except Exception:
            pass

    # Evaluate signals
    if seller["is_official_store"]:
        seller["trust_signals"].append("Официальный магазин бренда")

    try:
        rating = float(seller.get("seller_rating", "0") or "0")
        if rating >= 4.5:
            seller["trust_signals"].append(f"Высокий рейтинг ({rating})")
        elif 0 < rating < 3.5:
            seller["risk_signals"].append(f"Низкий рейтинг ({rating})")
    except ValueError:
        pass

    if not seller["seller_name"]:
        seller["risk_signals"].append("Не удалось определить продавца")

    return seller


def main():
    parser = argparse.ArgumentParser(description="Parse Ozon seller info")
    parser.add_argument("--url", required=True, help="Product URL")
    parser.add_argument("--output", help="Output JSON file path")
    parser.add_argument("--headless", action="store_true", default=True)
    parser.add_argument("--no-headless", action="store_true", help="Show browser window")
    args = parser.parse_args()

    headless = not args.no_headless
    driver = launch_browser(headless=headless)
    try:
        print(f"[ozon-seller] Parsing seller: {args.url}", file=sys.stderr)
        seller = parse_seller_info(driver, args.url)

        if args.output:
            save_json(seller, args.output)
            print(f"[ozon-seller] Saved to {args.output}", file=sys.stderr)
        else:
            print_json(seller)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
