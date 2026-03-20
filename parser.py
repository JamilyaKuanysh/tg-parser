import httpx
from bs4 import BeautifulSoup
import re
import time


HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}


def _parse_views(text):
    """Parse view count like '1.2K', '35K', '1.5M' to integer."""
    if not text:
        return 0
    text = text.strip().upper()
    try:
        if "M" in text:
            return int(float(text.replace("M", "")) * 1_000_000)
        elif "K" in text:
            return int(float(text.replace("K", "")) * 1_000)
        else:
            return int(re.sub(r"[^\d]", "", text) or 0)
    except (ValueError, TypeError):
        return 0


def parse_channel_web(channel_username, before_id=None):
    """Parse posts from a public Telegram channel via t.me web preview."""
    username = channel_username.lstrip("@").strip()
    if "/" in username:
        username = username.split("/")[-1]

    url = f"https://t.me/s/{username}"
    if before_id:
        url += f"?before={before_id}"

    try:
        resp = httpx.get(url, headers=HEADERS, timeout=15, follow_redirects=True)
        resp.raise_for_status()
    except Exception as e:
        return [], f"Ошибка загрузки @{username}: {e}"

    soup = BeautifulSoup(resp.text, "lxml")
    messages = soup.select(".tgme_widget_message_wrap")

    if not messages:
        return [], f"@{username}: нет постов или канал закрытый"

    posts = []
    for msg_wrap in messages:
        msg = msg_wrap.select_one(".tgme_widget_message")
        if not msg:
            continue

        # Message ID
        data_post = msg.get("data-post", "")
        msg_id = 0
        if "/" in data_post:
            try:
                msg_id = int(data_post.split("/")[-1])
            except ValueError:
                pass

        # Text
        text_el = msg.select_one(".tgme_widget_message_text")
        text = text_el.get_text(separator="\n").strip() if text_el else ""
        if not text:
            continue

        # Date
        date_el = msg.select_one("time")
        date = date_el.get("datetime", "") if date_el else ""

        # Views
        views_el = msg.select_one(".tgme_widget_message_views")
        views = _parse_views(views_el.text if views_el else "0")

        posts.append({
            "channel": username,
            "message_id": msg_id,
            "date": date,
            "text": text,
            "views": views,
            "forwards": 0,
            "reactions_count": 0,
            "replies_count": 0,
            "link": f"https://t.me/{username}/{msg_id}" if msg_id else "",
        })

    return posts, None


def parse_channel_deep(channel_username, max_posts=100):
    """Parse multiple pages of posts by scrolling back."""
    all_posts = []
    before_id = None
    seen_ids = set()

    while len(all_posts) < max_posts:
        posts, error = parse_channel_web(channel_username, before_id)
        if error and not posts:
            if all_posts:
                break
            return all_posts, error

        new_posts = [p for p in posts if p["message_id"] not in seen_ids]
        if not new_posts:
            break

        for p in new_posts:
            seen_ids.add(p["message_id"])
        all_posts.extend(new_posts)

        # Get the oldest message ID for next page
        min_id = min(p["message_id"] for p in new_posts if p["message_id"])
        if not min_id or min_id == before_id:
            break
        before_id = min_id

        time.sleep(0.5)

    return all_posts[:max_posts], None


def parse_multiple_channels(usernames, max_posts=200, progress_callback=None):
    """Parse posts from multiple channels."""
    all_posts = []
    for i, username in enumerate(usernames):
        posts, error = parse_channel_deep(username, max_posts)
        all_posts.extend(posts)

        if progress_callback:
            progress_callback(i + 1, len(usernames), username, error)

        if i < len(usernames) - 1:
            time.sleep(1)

    return all_posts


def calculate_engagement_score(post):
    return post.get("views", 0)
