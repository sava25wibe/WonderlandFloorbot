# database.py

import aiosqlite
from datetime import datetime, timedelta

DB_NAME = "bot.db"

async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                subscription_until TEXT,
                requests_today INTEGER DEFAULT 0,
                last_request_date TEXT
            )
        """)
        await db.commit()

async def get_user(user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return {
                    "user_id": row[0],
                    "subscription_until": row[1],
                    "requests_today": row[2],
                    "last_request_date": row[3]
                }
            return None

async def create_user(user_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
            (user_id,)
        )
        await db.commit()

async def set_subscription(user_id: int, days: int = 30):
    until = (datetime.now() + timedelta(days=days)).isoformat()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "UPDATE users SET subscription_until = ? WHERE user_id = ?",
            (until, user_id)
        )
        await db.commit()

async def is_subscribed(user_id: int) -> bool:
    user = await get_user(user_id)
    if not user or not user["subscription_until"]:
        return False
    try:
        return datetime.fromisoformat(user["subscription_until"]) > datetime.now()
    except:
        return False

async def can_make_request(user_id: int) -> bool:
    user = await get_user(user_id)
    if not user:
        return False

    today = datetime.now().date().isoformat()

    # Сброс счётчика, если новый день
    if user["last_request_date"] != today:
        async with aiosqlite.connect(DB_NAME) as db:
            await db.execute(
                "UPDATE users SET requests_today = 0, last_request_date = ? WHERE user_id = ?",
                (today, user_id)
            )
            await db.commit()
        return True

    return user["requests_today"] < 50

async def add_request(user_id: int):
    today = datetime.now().date().isoformat()
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
            UPDATE users 
            SET requests_today = requests_today + 1,
                last_request_date = ?
            WHERE user_id = ?
        """, (today, user_id))
        await db.commit()

async def get_requests_left(user_id: int) -> int:
    user = await get_user(user_id)
    if not user:
        return 0

    today = datetime.now().date().isoformat()
    if user["last_request_date"] != today:
        return 50

    return max(0, 50 - user["requests_today"])
