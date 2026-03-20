import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "tg_parser.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            title TEXT,
            description TEXT,
            subscribers INTEGER DEFAULT 0,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel TEXT NOT NULL,
            message_id INTEGER NOT NULL,
            date TIMESTAMP,
            text TEXT,
            views INTEGER DEFAULT 0,
            forwards INTEGER DEFAULT 0,
            reactions_count INTEGER DEFAULT 0,
            replies_count INTEGER DEFAULT 0,
            link TEXT,
            parsed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(channel, message_id)
        );

        CREATE INDEX IF NOT EXISTS idx_posts_channel ON posts(channel);
        CREATE INDEX IF NOT EXISTS idx_posts_views ON posts(views DESC);
        CREATE INDEX IF NOT EXISTS idx_posts_date ON posts(date DESC);
    """)
    conn.commit()
    conn.close()


def save_channel(username, title="", description="", subscribers=0):
    conn = get_connection()
    conn.execute(
        """INSERT INTO channels (username, title, description, subscribers)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(username) DO UPDATE SET
             title=excluded.title,
             description=excluded.description,
             subscribers=excluded.subscribers""",
        (username, title, description, subscribers),
    )
    conn.commit()
    conn.close()


def get_channels():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM channels ORDER BY added_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def remove_channel(username):
    conn = get_connection()
    conn.execute("DELETE FROM channels WHERE username = ?", (username,))
    conn.execute("DELETE FROM posts WHERE channel = ?", (username,))
    conn.commit()
    conn.close()


def save_posts(posts):
    if not posts:
        return
    conn = get_connection()
    conn.executemany(
        """INSERT INTO posts (channel, message_id, date, text, views, forwards,
                              reactions_count, replies_count, link)
           VALUES (:channel, :message_id, :date, :text, :views, :forwards,
                   :reactions_count, :replies_count, :link)
           ON CONFLICT(channel, message_id) DO UPDATE SET
             views=excluded.views,
             forwards=excluded.forwards,
             reactions_count=excluded.reactions_count,
             replies_count=excluded.replies_count,
             parsed_at=CURRENT_TIMESTAMP""",
        posts,
    )
    conn.commit()
    conn.close()


def get_posts(channel_filter=None, sort_by="views", limit=200, min_views=0):
    conn = get_connection()
    query = "SELECT * FROM posts WHERE text IS NOT NULL AND text != ''"
    params = []

    if channel_filter:
        placeholders = ",".join("?" for _ in channel_filter)
        query += f" AND channel IN ({placeholders})"
        params.extend(channel_filter)

    if min_views > 0:
        query += " AND views >= ?"
        params.append(min_views)

    allowed_sorts = {
        "views": "views DESC",
        "forwards": "forwards DESC",
        "reactions": "reactions_count DESC",
        "replies": "replies_count DESC",
        "date": "date DESC",
        "score": "(views + forwards * 10 + reactions_count * 5 + replies_count * 3) DESC",
    }
    query += f" ORDER BY {allowed_sorts.get(sort_by, 'views DESC')}"
    query += " LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_post_count():
    conn = get_connection()
    count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    conn.close()
    return count
