"""
Ozon reviews parser — extract and analyze product reviews.
Uses undetected_chromedriver.
Usage: python ozon_reviews.py --url "https://www.ozon.ru/product/..." --max-reviews 30 --output reviews.json
"""

import argparse
import sys
import os
import re
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from helpers.playwright_utils import (
    launch_browser, safe_goto, scroll_down,
    random_delay, save_json, print_json,
)

from bs4 import BeautifulSoup


def parse_reviews(driver, product_url, max_reviews=30):
    """Parse reviews from a product page."""
    safe_goto(driver, product_url)
    random_delay(1, 2)

    # Click on reviews section
    try:
        review_link = driver.find_element("xpath", "//*[contains(text(), 'Отзыв')]")
        review_link.click()
        random_delay(2, 3)
    except Exception:
        pass

    reviews = []
    seen_texts = set()
    scroll_attempts = 0

    while len(reviews) < max_reviews and scroll_attempts < 10:
        soup = BeautifulSoup(driver.page_source, "html.parser")
        full_text = soup.get_text(" ", strip=True)

        # Extract review-like blocks
        # Look for patterns: name + rating + text
        blocks = soup.find_all(class_=re.compile(r"review|comment|feedback", re.I))

        if not blocks:
            # Fallback: find text blocks with ratings
            blocks = soup.find_all("div", string=re.compile(r"\d.*отзыв", re.I))

        for block in blocks:
            if len(reviews) >= max_reviews:
                break
            text = block.get_text(" ", strip=True)
            if len(text) < 20 or text in seen_texts:
                continue
            seen_texts.add(text)

            # Extract rating
            rating = ""
            r_match = re.search(r"\b([1-5][,.]\d)\b", text)
            if r_match:
                rating = r_match.group(1)

            # Extract date
            date = ""
            d_match = re.search(r"(\d+\s+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+\d{4})", text)
            if not d_match:
                d_match = re.search(r"(\d{1,2}[./]\d{1,2}[./]\d{2,4})", text)
            if d_match:
                date = d_match.group(1)

            reviews.append({
                "text": text[:500],
                "rating": rating,
                "date": date,
            })

        # Scroll to load more
        scroll_down(driver, times=2)
        random_delay(1, 2)
        scroll_attempts += 1

    # Compute summary
    ratings = []
    for r in reviews:
        try:
            val = float(r["rating"].replace(",", "."))
            if 1 <= val <= 5:
                ratings.append(val)
        except (ValueError, TypeError):
            pass

    avg = sum(ratings) / len(ratings) if ratings else 0
    positive = sum(1 for r in ratings if r >= 4)

    summary = {
        "total": len(reviews),
        "avg_rating": round(avg, 2),
        "positive_pct": round(positive / len(ratings) * 100, 1) if ratings else 0,
    }

    return {
        "product_url": product_url,
        "total_extracted": len(reviews),
        "summary": summary,
        "reviews": reviews,
        "extracted_at": datetime.now().isoformat(),
    }


def main():
    parser = argparse.ArgumentParser(description="Parse Ozon product reviews")
    parser.add_argument("--url", required=True, help="Product URL")
    parser.add_argument("--max-reviews", type=int, default=30, help="Max reviews to extract")
    parser.add_argument("--output", help="Output JSON file path")
    parser.add_argument("--headless", action="store_true", default=True)
    parser.add_argument("--no-headless", action="store_true", help="Show browser window")
    args = parser.parse_args()

    headless = not args.no_headless
    driver = launch_browser(headless=headless)
    try:
        print(f"[ozon-reviews] Parsing reviews: {args.url}", file=sys.stderr)
        result = parse_reviews(driver, args.url, args.max_reviews)

        if args.output:
            save_json(result, args.output)
            print(f"[ozon-reviews] Saved {result['total_extracted']} reviews to {args.output}", file=sys.stderr)
        else:
            print_json(result)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
