# payments.py

import aiohttp
from config import CRYPTO_PAY_TOKEN, SUBSCRIPTION_PRICE, BOT_USERNAME

CRYPTO_PAY_API = "https://pay.crypt.bot/api"

headers = {
    "Crypto-Pay-API-Token": CRYPTO_PAY_TOKEN
}

async def create_invoice(user_id: int) -> dict:
    """Создаёт счёт на 3 USDT"""
    payload = {
        "asset": "USDT",
        "amount": str(SUBSCRIPTION_PRICE),
        "description": f"Подписка на 30 дней | ID: {user_id}",
        "payload": str(user_id),
        "paid_btn_name": "openBot",
        "paid_btn_url": f"https://t.me/{BOT_USERNAME}",
        "allow_comments": False,
        "allow_anonymous": False
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(
            f"{CRYPTO_PAY_API}/createInvoice",
            json=payload,
            headers=headers
        ) as resp:
            data = await resp.json()
            return data


async def get_invoices(status: str = "paid", count: int = 100) -> dict:
    """Получает список счетов (для проверки оплаты)"""
    params = {
        "status": status,
        "count": count
    }
    async with aiohttp.ClientSession() as session:
        async with session.get(
            f"{CRYPTO_PAY_API}/getInvoices",
            params=params,
            headers=headers
        ) as resp:
            data = await resp.json()
            return data
