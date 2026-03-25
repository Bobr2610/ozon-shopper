"""
Report generator — combine analysis results into a Markdown report.
Usage: python reporter.py --input results/ --output report.md

Input directory should contain JSON files from other scripts:
  - search.json (from ozon_search.py)
  - product_*.json (from ozon_product_page.py)
  - reviews_*.json (from ozon_reviews.py)
  - seller_*.json (from ozon_seller.py)
"""

import argparse
import json
import os
import sys
from pathlib import Path
from datetime import datetime


def load_json_files(directory):
    """Load all JSON files from a directory."""
    data = {}
    dirpath = Path(directory)
    if not dirpath.exists():
        print(f"[reporter] Directory not found: {directory}", file=sys.stderr)
        return data

    for f in sorted(dirpath.glob("*.json")):
        try:
            with open(f, "r", encoding="utf-8") as fh:
                data[f.stem] = json.load(fh)
        except Exception as e:
            print(f"[reporter] Failed to load {f}: {e}", file=sys.stderr)
    return data


def generate_report(data, query=""):
    """Generate Markdown report from loaded data."""
    lines = []
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines.append(f"# Отчёт анализа Ozon")
    lines.append(f"**Дата**: {now}")
    if query:
        lines.append(f"**Запрос**: {query}")
    lines.append("")

    # Find search results
    search_data = None
    products = {}
    reviews = {}
    sellers = {}

    for key, val in data.items():
        if key == "search" or key.startswith("results"):
            search_data = val if isinstance(val, list) else val.get("products", [])
        elif key.startswith("product_"):
            products[key] = val
        elif key.startswith("reviews_"):
            reviews[key] = val
        elif key.startswith("seller_"):
            sellers[key] = val

    # If we have individual analysis results, generate per-product reports
    if products:
        for idx, (key, product) in enumerate(products.items(), 1):
            lines.extend(_format_product_section(idx, product, reviews, sellers))
    elif search_data:
        # Just search results, no deep analysis
        lines.append("## Результаты поиска")
        lines.append("")
        for idx, item in enumerate(search_data, 1):
            lines.append(f"### {idx}. {item.get('title', 'Без названия')}")
            price = item.get('price', '?')
            lines.append(f"- **Цена**: {price} ₽")
            if item.get('rating'):
                lines.append(f"- **Рейтинг**: {item['rating']}")
            if item.get('reviews_count'):
                lines.append(f"- **Отзывы**: {item['reviews_count']}")
            if item.get('url'):
                lines.append(f"- **Ссылка**: {item['url']}")
            lines.append("")

    return "\n".join(lines)


def _format_product_section(idx, product, reviews, sellers):
    """Format a single product analysis section."""
    lines = []
    title = product.get("title", "Без названия")
    price = product.get("price", "?")
    rating = product.get("rating", "")

    # Determine verdict
    verdict = _determine_verdict(product, reviews, sellers)
    emoji = {"safe": "✅", "warning": "⚠️", "danger": "🔴"}.get(verdict["level"], "❓")

    lines.append(f"## {idx}. {title}")
    lines.append(f"**{price} ₽** {emoji} {verdict['label']}")
    lines.append(f"**Оценка доверия**: {verdict['score']}/10")
    lines.append("")

    # Seller info
    seller_data = _find_matching_seller(product, sellers)
    if seller_data:
        s_name = seller_data.get("seller_name", "Неизвестно")
        s_rating = seller_data.get("seller_rating", "?")
        s_age = seller_data.get("seller_age_months", "?")
        lines.append(f"- **Продавец**: {s_name} (рейтинг {s_rating}, {s_age})")
    elif product.get("seller_name"):
        lines.append(f"- **Продавец**: {product['seller_name']}")

    # Reviews summary
    rev_data = _find_matching_reviews(product, reviews)
    if rev_data:
        summary = rev_data.get("summary", {})
        total = summary.get("total", 0)
        positive_pct = summary.get("positive_pct", 0)
        avg_rating = summary.get("avg_rating", 0)
        lines.append(f"- **Отзывы**: {total} отзывов, {positive_pct}% положительных (средний {avg_rating})")

        bot_flags = summary.get("bot_flags", [])
        if bot_flags:
            lines.append(f"- **Признаки накрутки**: {', '.join(bot_flags)}")

    # Specs
    specs = product.get("specs", {})
    if specs:
        lines.append("- **Характеристики**:")
        for k, v in list(specs.items())[:8]:
            lines.append(f"  - {k}: {v}")

    # Flags
    all_flags = []
    if seller_data:
        all_flags.extend(seller_data.get("risk_signals", []))
    if rev_data:
        summary = rev_data.get("summary", {})
        all_flags.extend(summary.get("bot_flags", []))

    if all_flags:
        lines.append(f"- **Красные флаги**: {'; '.join(all_flags)}")
    else:
        lines.append("- **Красные флаги**: Нет")

    lines.append("")
    return lines


def _determine_verdict(product, reviews, sellers):
    """Determine trust verdict from available data."""
    score = 7  # Start neutral
    flags = []

    # Price check
    try:
        price = int(product.get("price", "0") or "0")
        if price > 0 and price < 5000 and "ноутбук" in product.get("title", "").lower():
            score -= 3
            flags.append("price_too_low")
    except ValueError:
        pass

    # Seller check
    seller = _find_matching_seller(product, sellers)
    if seller:
        risk = seller.get("risk_signals", [])
        score -= len(risk)
        if seller.get("is_official_store"):
            score += 2
    else:
        if not product.get("seller_name"):
            score -= 1
            flags.append("no_seller_info")

    # Reviews check
    rev = _find_matching_reviews(product, reviews)
    if rev:
        summary = rev.get("summary", {})
        bot_flags = summary.get("bot_flags", [])
        score -= len(bot_flags) * 2
        if summary.get("positive_pct", 0) > 95 and summary.get("total", 0) > 10:
            score -= 1
            flags.append("suspiciously_perfect_reviews")
    else:
        if product.get("reviews_count", "0"):
            try:
                rc = int(product["reviews_count"])
                if rc < 5:
                    score -= 1
                    flags.append("few_reviews")
            except ValueError:
                pass

    score = max(0, min(10, score))

    if score >= 7:
        level = "safe"
        label = "Рекомендация"
    elif score >= 4:
        level = "warning"
        label = "Исследовать подробнее"
    else:
        level = "danger"
        label = "Высокий риск скама"

    return {"score": score, "level": level, "label": label, "flags": flags}


def _find_matching_reviews(product, reviews):
    """Find reviews matching a product."""
    url = product.get("url", "")
    for key, val in reviews.items():
        if val.get("product_url") == url or key in url:
            return val
    # Return first available if no exact match
    if reviews:
        return list(reviews.values())[0]
    return None


def _find_matching_seller(product, sellers):
    """Find seller matching a product."""
    url = product.get("url", "")
    for key, val in sellers.items():
        if val.get("product_url") == url or key in url:
            return val
    if sellers:
        return list(sellers.values())[0]
    return None


def main():
    parser = argparse.ArgumentParser(description="Generate Markdown report from analysis data")
    parser.add_argument("--input", required=True, help="Directory with JSON files or single JSON file")
    parser.add_argument("--output", help="Output Markdown file path")
    parser.add_argument("--query", default="", help="Search query for report header")
    args = parser.parse_args()

    if os.path.isdir(args.input):
        data = load_json_files(args.input)
    else:
        with open(args.input, "r", encoding="utf-8") as f:
            data = {"single": json.load(f)}

    report = generate_report(data, args.query)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"[reporter] Report saved to {args.output}", file=sys.stderr)
    else:
        print(report)


if __name__ == "__main__":
    main()
