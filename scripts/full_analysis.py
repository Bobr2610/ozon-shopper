"""
Fast full analysis — extracts product info + specs + reviews + seller.
Single browser session, saves after each product.
"""

import sys
import os
import re
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "scripts"))
from helpers.playwright_utils import (
    launch_browser, safe_goto, scroll_down,
    random_delay, save_json,
)
from bs4 import BeautifulSoup

URLS = [
    ("ASUS Vivobook 16 i5-13420H", "https://www.ozon.ru/product/asus-vivobook-16-noutbuk-16-intel-core-i5-13420h-ram-16-gb-ssd-512-gb-bez-sistemy-90nb10n2-3001132675/"),
    ("ASUS Vivobook 16 Ryzen AI 5", "https://www.ozon.ru/product/asus-vivobook-16-noutbuk-16-amd-ryzen-ai-5-330-ram-16-gb-ssd-1024-gb-amd-radeon-bez-sistemy-90nb15f1-3255371424/"),
    ("ASUS Zenbook 14 Ultra 5", "https://www.ozon.ru/product/asus-zenbook-14-noutbuk-14-intel-core-ultra-5-225h-ram-16-gb-ssd-1024-gb-bez-sistemy-90nb14w4-3001132727/"),
    ("ASUS Vivobook 16 RTX 4050", "https://www.ozon.ru/product/asus-vivobook-16-v3607vu-noutbuk-16-intel-core-5-210h-ram-16-gb-ssd-1024-gb-nvidia-geforce-rtx-1861056796/"),
    ("Tecno 16 i5 1TB", "https://www.ozon.ru/product/tecno-noutbuk-16-intel-core-i5-13420h-ram-16-gb-ssd-1024-gb-intel-uhd-graphics-windows-home-3541655033/"),
    ("Tecno 15 i5 512GB", "https://www.ozon.ru/product/tecno-noutbuk-15-intel-core-i5-13420h-ram-16-gb-ssd-512-gb-intel-uhd-graphics-windows-home-3541654960/"),
]


def extract_price_from_page(driver):
    """Extract price using JS — more reliable than regex on text."""
    try:
        data = driver.execute_script("""
            const result = {price: '', oldPrice: '', ozonCard: ''};
            const text = document.body.innerText;
            // Find price patterns near ₽ symbol
            const matches = text.match(/(\\d[\\d\\s]*\\d)\\s*₽/g);
            if (matches && matches.length > 0) {
                // First significant price (>= 4 digits) is likely the main price
                for (const m of matches) {
                    const digits = m.replace(/[^\\d]/g, '');
                    if (digits.length >= 4) {
                        if (!result.price) result.price = digits;
                        else if (!result.oldPrice) result.oldPrice = digits;
                        break;
                    }
                }
            }
            return result;
        """)
        return data.get("price", ""), data.get("oldPrice", "")
    except Exception:
        return "", ""


def analyze_one(driver, label, url):
    """Analyze a single product."""
    print(f"\n{'='*50}", file=sys.stderr)
    print(f"[{label}]", file=sys.stderr)

    safe_goto(driver, url)
    scroll_down(driver, times=3)
    random_delay(1, 2)

    soup = BeautifulSoup(driver.page_source, "html.parser")
    full_text = soup.get_text(" ", strip=True)

    result = {"label": label, "url": url}

    # Title
    h1 = soup.find("h1")
    result["title"] = h1.get_text(strip=True) if h1 else ""

    # Price — use JS extraction
    price, old_price = extract_price_from_page(driver)
    result["price"] = price
    result["old_price"] = old_price
    print(f"  Price: {price}₽ (old: {old_price}₽)", file=sys.stderr)

    # Rating
    r_match = re.search(r"\b([1-5][,.]\d)\b", full_text)
    result["rating"] = r_match.group(1).replace(",", ".") if r_match else ""

    # Reviews count
    rev_match = re.search(r"(\d+)\s*отзыв", full_text)
    result["reviews_count"] = rev_match.group(1) if rev_match else "0"

    # Brand
    brand_link = soup.find("a", href=re.compile(r"/brand/"))
    result["brand"] = brand_link.get_text(strip=True) if brand_link else ""

    # Seller
    seller_link = soup.find("a", href=re.compile(r"/seller/"))
    if seller_link:
        result["seller_name"] = seller_link.get_text(strip=True)
        result["seller_url"] = "https://www.ozon.ru" + seller_link["href"]
    elif brand_link:
        result["seller_name"] = brand_link.get_text(strip=True)
        result["seller_url"] = ""
    else:
        result["seller_name"] = ""
        result["seller_url"] = ""

    # Specs
    specs = {}
    for row in soup.find_all("tr"):
        cells = row.find_all("td")
        if len(cells) == 2:
            k = cells[0].get_text(strip=True)
            v = cells[1].get_text(strip=True)
            if k and v and len(k) < 80:
                specs[k] = v
    result["specs"] = specs
    print(f"  Specs: {len(specs)} items", file=sys.stderr)

    # Reviews (scroll to reviews section, extract up to 10)
    reviews = []
    try:
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight * 0.8)")
        random_delay(1, 1)
        scroll_down(driver, times=2)
        random_delay(1, 1)
        soup2 = BeautifulSoup(driver.page_source, "html.parser")
        review_blocks = soup2.find_all(class_=re.compile(r"review|comment", re.I))
        seen = set()
        for block in review_blocks[:15]:
            text = block.get_text(" ", strip=True)
            if len(text) < 30 or text[:40] in seen:
                continue
            seen.add(text[:40])
            rm = re.search(r"\b([1-5][,.]\d)\b", text)
            rating = rm.group(1) if rm else ""
            reviews.append({"text": text[:200], "rating": rating})
    except Exception:
        pass
    result["reviews"] = reviews[:10]
    print(f"  Reviews: {len(reviews)}", file=sys.stderr)

    # Seller page check
    result["seller_rating"] = ""
    if result["seller_url"]:
        try:
            safe_goto(driver, result["seller_url"])
            random_delay(1, 2)
            st = BeautifulSoup(driver.page_source, "html.parser").get_text(" ", strip=True)
            sr = re.search(r"(\d[,.]\d)\s", st)
            result["seller_rating"] = sr.group(1) if sr else ""
            print(f"  Seller rating: {result['seller_rating']}", file=sys.stderr)
        except Exception:
            pass

    # Trust scoring
    score = 7
    flags = []
    p = int(price) if price else 0

    if result["brand"].lower() in ["asus", "acer", "lenovo", "hp", "dell"]:
        flags.append("✅ Официальный бренд")
        score += 1
    if "оригинал" in full_text.lower() or "официальный" in full_text.lower():
        flags.append("✅ Оригинальный товар")
        score += 1

    if old_price:
        try:
            op = int(old_price)
            if op > p * 3 and p > 0:
                flags.append(f"🔴 Скидка {round((1-p/op)*100)}% — неправдоподобно")
                score -= 2
        except ValueError:
            pass

    rev_count = int(result["reviews_count"]) if result["reviews_count"] else 0
    if rev_count == 0:
        flags.append("🟡 Нет отзывов")
        score -= 1

    if reviews:
        texts = [r["text"][:40] for r in reviews]
        if len(set(texts)) / len(texts) < 0.4:
            flags.append("🔴 Похожие тексты — накрутка")
            score -= 2

    result["trust_score"] = min(10, max(1, score))
    result["flags"] = flags

    return result


def main():
    print(f"Analyzing {len(URLS)} products...", file=sys.stderr)
    driver = launch_browser(headless=False)

    results = []
    try:
        for i, (label, url) in enumerate(URLS, 1):
            print(f"\n>>> [{i}/{len(URLS)}] {label}", file=sys.stderr)
            try:
                r = analyze_one(driver, label, url)
                results.append(r)
                # Save after each product
                save_json(results, "evals/full_analysis.json")
                print(f"  ✓ Saved ({len(results)} total)", file=sys.stderr)
            except Exception as e:
                print(f"  ✗ ERROR: {e}", file=sys.stderr)
                results.append({"label": label, "url": url, "error": str(e)})
    finally:
        driver.quit()

    # Print final summary
    print("\n" + "=" * 60)
    print("ПОЛНЫЙ АНАЛИЗ: Ноутбуки 50000-90000₽")
    print("=" * 60)

    for r in sorted(results, key=lambda x: x.get("trust_score", 0), reverse=True):
        if "error" in r:
            print(f"\n🔴 ОШИБКА: {r['label']}")
            continue
        t = r["trust_score"]
        emoji = "✅" if t >= 7 else "⚠️" if t >= 5 else "🔴"
        print(f"\n{emoji} {r['label']} — {r['price']}₽ (оценка: {t}/10)")
        print(f"   Название: {r['title'][:90]}")
        print(f"   Бренд: {r.get('brand', '?')} | Продавец: {r.get('seller_name', '?')} (рейтинг: {r.get('seller_rating', '?')})")
        print(f"   Рейтинг: {r.get('rating', '?')} | Отзывов: {r.get('reviews_count', '0')}")
        if r.get("flags"):
            for f in r["flags"]:
                print(f"   {f}")
        if r.get("specs"):
            key_specs = {k: v for k, v in r["specs"].items()
                        if any(w in k.lower() for w in ["процессор", "виде", "оператив", "накопитель", "экран", "систем", "тип"])}
            for k, v in list(key_specs.items())[:6]:
                print(f"   {k}: {v}")


if __name__ == "__main__":
    main()
