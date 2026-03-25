"""
Browser utilities for Ozon scraping.
Uses undetected_chromedriver to bypass Ozon anti-bot.
"""

import random
import time
import json
import sys
import os
from pathlib import Path


def random_delay(min_sec=2.0, max_sec=5.0):
    """Random delay between actions to avoid detection."""
    time.sleep(random.uniform(min_sec, max_sec))


def launch_browser(headless=True):
    """
    Launch Chrome via undetected_chromedriver.
    Returns: driver instance
    """
    import undetected_chromedriver as uc

    options = uc.ChromeOptions()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--lang=ru-RU")

    driver = uc.Chrome(options=options, version_main=146)
    driver.set_window_size(1920, 1080)
    return driver


def safe_goto(driver, url, timeout=30):
    """Navigate to URL with human-like behavior."""
    random_delay(1, 2)
    driver.get(url)
    random_delay(3, 6)


def safe_screenshot(driver, path="debug.png"):
    """Take screenshot, ignoring errors."""
    try:
        driver.save_screenshot(path)
    except Exception:
        pass


def scroll_down(driver, times=3):
    """Scroll down the page with human-like behavior."""
    for _ in range(times):
        distance = random.randint(300, 800)
        driver.execute_script(f"window.scrollBy(0, {distance})")
        random_delay(0.5, 1.5)


def is_blocked(driver):
    """Check if the page shows a block/captcha."""
    try:
        title = driver.title
        if any(w in title.lower() for w in ["ограничен", "blocked", "captcha", "antibot", "challenge"]):
            return True
        src = driver.page_source
        if "Доступ ограничен" in src or "Antibot Challenge" in src:
            return True
    except Exception:
        pass
    return False


def save_json(data, output_path):
    """Save data to JSON file."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def print_json(data):
    """Print JSON to stdout."""
    print(json.dumps(data, ensure_ascii=False, indent=2))
