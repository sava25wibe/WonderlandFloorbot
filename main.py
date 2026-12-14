# main.py

import asyncio
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.enums import ParseMode

from config import BOT_TOKEN, SUBSCRIPTION_PRICE, SUBSCRIPTION_DAYS, DAILY_LIMIT, BOT_USERNAME
from database import (
    init_db, create_user, is_subscribed, 
    set_subscription, can_make_request, 
    add_request, get_requests_left, get_user
)
from payments import create_invoice, get_invoices

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


# ==================== КЛАВИАТУРЫ ====================

def main_keyboard(subscribed: bool = False):
    buttons = []
    if not subscribed:
        buttons.append([InlineKeyboardButton(text="💳 Купить подписку (3 USDT)", callback_data="buy")])
    else:
        buttons.append([InlineKeyboardButton(text="🔍 Поиск ниже рынка", callback_data="search")])
        buttons.append([InlineKeyboardButton(text="🎨 Монохромные NFT", callback_data="mono")])
    
    buttons.append([InlineKeyboardButton(text="📊 Мой статус", callback_data="status")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ==================== ХЕНДЛЕРЫ ====================

@dp.message(CommandStart())
async def cmd_start(message: Message):
    user_id = message.from_user.id
    await create_user(user_id)
    
    subscribed = await is_subscribed(user_id)
    
    text = (
        f"👋 Привет, <b>{message.from_user.first_name}</b>!\n\n"
        f"Я бот для поиска выгодных NFT-подарков на <b>MRKT</b>.\n\n"
        f"🔹 Поиск лотов ниже рыночной цены\n"
        f"🔹 Поиск монохромных NFT\n\n"
        f"💰 Подписка: <b>{SUBSCRIPTION_PRICE} USDT</b> / 30 дней\n"
        f"📊 Лимит: <b>{DAILY_LIMIT}</b> запросов в сутки\n"
    )
    
    if subscribed:
        left = await get_requests_left(user_id)
        text += f"\n✅ Подписка активна\nОсталось запросов сегодня: <b>{left}</b>"
    else:
        text += "\n❌ Подписка не активна"
    
    await message.answer(text, reply_markup=main_keyboard(subscribed), parse_mode=ParseMode.HTML)


@dp.callback_query(F.data == "buy")
async def callback_buy(callback: CallbackQuery):
    user_id = callback.from_user.id
    await create_user(user_id)
    
    # Создаём счёт
    result = await create_invoice(user_id)
    
    if not result.get("ok"):
        await callback.message.answer("❌ Ошибка при создании счёта. Попробуй позже.")
        await callback.answer()
        return
    
    invoice = result["result"]
    pay_url = invoice["pay_url"]
    invoice_id = invoice["invoice_id"]
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Оплатить 3 USDT", url=pay_url)],
        [InlineKeyboardButton(text="✅ Я оплатил", callback_data=f"check_{invoice_id}")]
    ])
    
    await callback.message.answer(
        f"💳 <b>Счёт на оплату подписки</b>\n\n"
        f"Сумма: <b>{SUBSCRIPTION_PRICE} USDT</b>\n"
        f"Срок: <b>{SUBSCRIPTION_DAYS} дней</b>\n\n"
        f"1. Нажми кнопку «Оплатить»\n"
        f"2. Оплати через CryptoBot\n"
        f"3. После оплаты нажми «Я оплатил»",
        reply_markup=keyboard,
        parse_mode=ParseMode.HTML
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("check_"))
async def callback_check_payment(callback: CallbackQuery):
    user_id = callback.from_user.id
    invoice_id = int(callback.data.split("_")[1])
    
    # Проверяем статус счетов
    data = await get_invoices(status="paid", count=50)
    
    if not data.get("ok"):
        await callback.answer("Ошибка проверки. Попробуй ещё раз.", show_alert=True)
        return
    
    invoices = data["result"]["items"]
    paid = False
    
    for inv in invoices:
        if inv["invoice_id"] == invoice_id and inv["status"] == "paid":
            # Проверяем, что payload совпадает с user_id
            if str(inv.get("payload")) == str(user_id):
                paid = True
                break
    
    if paid:
        await set_subscription(user_id, SUBSCRIPTION_DAYS)
        await callback.message.answer(
            f"✅ <b>Оплата прошла успешно!</b>\n\n"
            f"Подписка активирована на <b>{SUBSCRIPTION_DAYS} дней</b>.\n"
            f"Теперь тебе доступен поиск.",
            parse_mode=ParseMode.HTML,
            reply_markup=main_keyboard(True)
        )
    else:
        await callback.answer(
            "Оплата ещё не найдена.\nПодожди 10-30 секунд и нажми снова.",
            show_alert=True
        )


@dp.callback_query(F.data == "status")
async def callback_status(callback: CallbackQuery):
    user_id = callback.from_user.id
    await create_user(user_id)
    
    subscribed = await is_subscribed(user_id)
    user = await get_user(user_id)
    
    if subscribed:
        left = await get_requests_left(user_id)
        until = user["subscription_until"][:10] if user and user["subscription_until"] else "—"
        text = (
            f"📊 <b>Твой статус</b>\n\n"
            f"✅ Подписка активна до: <b>{until}</b>\n"
            f"🔢 Осталось запросов сегодня: <b>{left}</b> / {DAILY_LIMIT}"
        )
    else:
        text = (
            f"📊 <b>Твой статус</b>\n\n"
            f"❌ Подписка не активна\n\n"
            f"Нажми «Купить подписку», чтобы получить доступ."
        )
    
    await callback.message.answer(text, parse_mode=ParseMode.HTML, reply_markup=main_keyboard(subscribed))
    await callback.answer()


@dp.callback_query(F.data == "search")
async def callback_search(callback: CallbackQuery):
    user_id = callback.from_user.id
    
    if not await is_subscribed(user_id):
        await callback.answer("Сначала нужно купить подписку", show_alert=True)
        return
    
    if not await can_make_request(user_id):
        await callback.answer("Лимит запросов на сегодня исчерпан (50/50)", show_alert=True)
        return
    
    await add_request(user_id)
    
    await callback.message.answer(
        "🔍 <b>Поиск выгодных лотов</b>\n\n"
        "Функция поиска ниже рынка находится в разработке.\n"
        "Скоро здесь будут появляться ссылки на выгодные NFT с MRKT.",
        parse_mode=ParseMode.HTML
    )
    await callback.answer()


@dp.callback_query(F.data == "mono")
async def callback_mono(callback: CallbackQuery):
    user_id = callback.from_user.id
    
    if not await is_subscribed(user_id):
        await callback.answer("Сначала нужно купить подписку", show_alert=True)
        return
    
    if not await can_make_request(user_id):
        await callback.answer("Лимит запросов на сегодня исчерпан (50/50)", show_alert=True)
        return
    
    await add_request(user_id)
    
    await callback.message.answer(
        "🎨 <b>Поиск монохромных NFT</b>\n\n"
        "Функция поиска монохромных NFT через ИИ находится в разработке.\n"
        "Скоро здесь будут появляться результаты.",
        parse_mode=ParseMode.HTML
    )
    await callback.answer()


@dp.message(Command("status"))
async def cmd_status(message: Message):
    # Просто вызываем тот же код, что и в кнопке
    class FakeCallback:
        def __init__(self, message):
            self.from_user = message.from_user
            self.message = message
            self.data = "status"
        async def answer(self, *args, **kwargs):
            pass
    
    await callback_status(FakeCallback(message))


# ==================== ЗАПУСК ====================

async def main():
    await init_db()
    logger.info("База данных инициализирована")
    logger.info("Бот запускается...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
