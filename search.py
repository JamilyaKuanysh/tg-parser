import json
import os
import httpx
from bs4 import BeautifulSoup

CURATED_PATH = os.path.join(os.path.dirname(__file__), "channels_curated.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}


def load_curated_channels():
    if not os.path.exists(CURATED_PATH):
        return []
    with open(CURATED_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_curated_by_category(category=None):
    channels = load_curated_channels()
    if category and category != "Все":
        channels = [c for c in channels if c.get("category") == category]
    return channels


def get_curated_categories():
    channels = load_curated_channels()
    categories = sorted(set(c.get("category", "Другое") for c in channels))
    return ["Все"] + categories


def search_channels_tgstat(query, limit=20):
    """Search channels via TGStat website (no API key needed)."""
    url = f"https://tgstat.ru/channels/search"
    params = {"q": query}
    try:
        resp = httpx.get(url, params=params, headers=HEADERS, timeout=15, follow_redirects=True)
        resp.raise_for_status()
    except Exception:
        return []

    soup = BeautifulSoup(resp.text, "lxml")
    results = []

    cards = soup.select(".card-body .peer-item, .channels-list .peer-item, [class*='channel']")
    if not cards:
        cards = soup.select("a[href*='/channel/']")

    for card in cards[:limit]:
        link = card.get("href", "") if card.name == "a" else ""
        if not link:
            link_el = card.select_one("a[href*='/channel/']")
            link = link_el.get("href", "") if link_el else ""

        username = ""
        if "@" in card.get_text():
            import re
            m = re.search(r"@(\w+)", card.get_text())
            if m:
                username = m.group(1)
        elif "/channel/" in link:
            username = link.split("/channel/")[-1].split("/")[0].strip("@")

        title_el = card.select_one(".peer-item-name, .font-16, h5, strong")
        title = title_el.get_text(strip=True) if title_el else ""

        if username or title:
            results.append({
                "username": username or title,
                "title": title or username,
                "subscribers": 0,
            })

    return results


def search_channels_web(query):
    """Search for Telegram channels via Google."""
    url = "https://www.google.com/search"
    params = {"q": f"site:t.me {query} telegram канал", "num": 20}
    try:
        resp = httpx.get(url, params=params, headers=HEADERS, timeout=15, follow_redirects=True)
    except Exception:
        return []

    soup = BeautifulSoup(resp.text, "lxml")
    results = []
    seen = set()

    for link in soup.find_all("a", href=True):
        href = link["href"]
        if "t.me/" in href and "/s/" not in href:
            import re
            m = re.search(r"t\.me/(\w+)", href)
            if m:
                username = m.group(1)
                if username not in seen and username not in ("share", "proxy", "socks", "joinchat", "addstickers"):
                    seen.add(username)
                    results.append({
                        "username": username,
                        "title": f"@{username}",
                        "subscribers": 0,
                    })
    return results[:20]


def search_channels(query, limit=20):
    """Try TGStat first, fallback to Google."""
    results = search_channels_tgstat(query, limit)
    if not results:
        results = search_channels_web(query)
    return results


def parse_channel_input(text):
    usernames = []
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        if "t.me/" in line:
            username = line.split("t.me/")[-1].split("/")[0].split("?")[0]
        else:
            username = line.lstrip("@")
        if username:
            usernames.append(username)
    return usernames
