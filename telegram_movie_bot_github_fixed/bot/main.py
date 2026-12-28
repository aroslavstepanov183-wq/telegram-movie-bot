import asyncio
import aiohttp
import time
from collections import defaultdict
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from config import BOT_TOKEN, ADMIN_IDS
import db
from keyboards import main_menu, film_list, film_actions, admin_menu, text_keys

BOT_USERNAME = "interesting_watch_bot"
CHANNEL_LINK = "https://t.me/+vnwsX8SSUVA4ODA9"
CAPTCHA_CODE = "W68HP"
CAPTCHA_FILE_ID = "AgACAgUAAxkBAAFZ3WFrMhQUFXK8Grsej40NDEel7GgDcQACBxZrG1xUkVW7KwXE9vWs-QEAAwIAA3gAAz0E"

CRYPTO_TOKEN = "710913:AAFbX6qjLYbPe8IF2N2Qo8XXpyphzg166Qf"
CRYPTO_API = "https://pay.crypt.bot/api"
USD_TO_STARS = 100

user_messages = defaultdict(list)
user_frozen_until = {}
user_frozen_msg = {}
support_reply_map = {}


class AdminFlow(StatesGroup):
    edit_text = State()
    film_title = State()
    film_description = State()
    film_price = State()
    film_file = State()


class TopupFlow(StatesGroup):
    amount = State()


class CaptchaFlow(StatesGroup):
    code = State()


class CryptoFlow(StatesGroup):
    amount = State()


class SupportFlow(StatesGroup):
    waiting = State()


def is_admin(user_id):
    return user_id in ADMIN_IDS


def is_flooding(user_id: int) -> bool:
    now = time.time()
    if user_id in user_frozen_until:
        if now < user_frozen_until[user_id]:
            return True
        else:
            del user_frozen_until[user_id]
    user_messages[user_id] = [t for t in user_messages[user_id] if now - t < 10]
    user_messages[user_id].append(now)
    if len(user_messages[user_id]) > 10:
        user_frozen_until[user_id] = now + 30
        user_messages[user_id].clear()
        return True
    return False


async def send_frozen_countdown(bot: Bot, user_id: int, chat_id: int, msg_id: int | None):
    while True:
        now = time.time()
        left = user_frozen_until.get(user_id, 0) - now
        if left <= 0:
            try:
                if msg_id:
                    await bot.edit_message_text(
                        chat_id=chat_id, message_id=msg_id,
                        text="✅ Можешь продолжать."
                    )
            except Exception:
                pass
            user_frozen_until.pop(user_id, None)
            user_frozen_msg.pop(user_id, None)
            return
        try:
            if msg_id:
                await bot.edit_message_text(
                    chat_id=chat_id, message_id=msg_id,
                    text=f"⏳ Подожди {int(left)} сек..."
                )
        except Exception:
            pass
        await asyncio.sleep(1)


async def require_captcha(message: Message, state: FSMContext):
    await state.set_state(CaptchaFlow.code)
    await message.answer_photo(
        CAPTCHA_FILE_ID,
        caption="🔒 Введи код с картинки, чтобы продолжить:"
    )


async def create_crypto_invoice(amount_usd: float, user_id: int) -> dict:
    headers = {"Crypto-Pay-API-Token": CRYPTO_TOKEN}
    payload = f"crypto:{user_id}:{amount_usd}"
    data = {
        "currency_type": "fiat",
        "fiat": "USD",
        "amount": str(amount_usd),
        "accepted_assets": "USDT,TON,BTC,ETH,LTC,BNB,TRX,USDC",
        "description": f"Пополнение баланса на {amount_usd} USD",
        "payload": payload,
        "expires_in": 3600,
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(f"{CRYPTO_API}/createInvoice", json=data, headers=headers) as resp:
            return await resp.json()


async def get_invoice(invoice_id: int) -> dict | None:
    headers = {"Crypto-Pay-API-Token": CRYPTO_TOKEN}
    params = {"invoice_ids": str(invoice_id)}
    async with aiohttp.ClientSession() as session:
        async with session.get(f"{CRYPTO_API}/getInvoices", params=params, headers=headers) as resp:
            data = await resp.json()
            if data.get("ok") and data.get("result", {}).get("items"):
                return data["result"]["items"][0]
    return None


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Укажи BOT_TOKEN в .env")
    db.init_db()
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher()

    @dp.message.middleware()
    async def flood_middleware(handler, event: Message, data):
        user_id = event.from_user.id
        if is_flooding(user_id):
            if user_id not in user_frozen_msg:
                msg = await event.answer("⏳ Слишком много сообщений. Подожди 30 секунд.")
                user_frozen_msg[user_id] = msg.message_id
                asyncio.create_task(send_frozen_countdown(bot, user_id, event.chat.id, msg.message_id))
            return
        return await handler(event, data)

    @dp.callback_query.middleware()
    async def flood_callback_middleware(handler, event: CallbackQuery, data):
        user_id = event.from_user.id
        if is_flooding(user_id):
            await event.answer("⏳ Слишком много нажатий. Подожди 30 секунд.", show_alert=True)
            return
        return await handler(event, data)

    @dp.message(CommandStart())
    async def start(message: Message, state: FSMContext):
        db.ensure_user(message.from_user.id)
        if not db.is_verified(message.from_user.id):
            await require_captcha(message, state)
            return
        parts = message.text.split()
        if len(parts) > 1 and parts[1].startswith("ref_"):
            code = parts[1].replace("ref_", "")
            referrer_id = db.get_user_by_ref_code(code)
            if referrer_id and referrer_id != message.from_user.id:
                db.add_ref(message.from_user.id, referrer_id)
        await message.answer(
            f"👋 Добро пожаловать!\n\n"
            f"📢 Ссылки на актуальных ботов и новости — тут: {CHANNEL_LINK}\n\n"
            f"💳 Твой баланс: {db.balance(message.from_user.id)} ⭐\n\n"
            f"Нажми кнопку ниже, чтобы начать 👇",
            reply_markup=main_menu()
        )

    @dp.message(CaptchaFlow.code)
    async def captcha_input(message: Message, state: FSMContext):
        if (message.text or "").strip().upper() == CAPTCHA_CODE.upper():
            db.mark_verified(message.from_user.id)
            await state.clear()
            await message.answer(
                f"👋 Добро пожаловать!\n\n"
                f"📢 Ссылки на актуальных ботов и новости — тут: {CHANNEL_LINK}\n\n"
                f"💳 Твой баланс: {db.balance(message.from_user.id)} ⭐\n\n"
                f"Нажми кнопку ниже, чтобы начать 👇",
                reply_markup=main_menu()
            )
        else:
            await message.answer("❌ Неверно. Попробуй ещё раз:")

    @dp.message(Command("admin"))
    async def admin(message: Message):
        if not is_admin(message.from_user.id):
            return
        await message.answer("Админ-панель", reply_markup=admin_menu())

    @dp.message(Command("commands"))
    async def commands_list(message: Message):
        if not is_admin(message.from_user.id):
            return
        await message.answer(
            "Админские команды:\n\n"
            "/admin — открыть админ-панель\n"
            "/commands — этот список\n"
            "/broadcast <текст> — рассылка всем пользователям\n"
            "/stats — статистика бота\n\n"
            "Кнопки в /admin:\n"
            "Изменить тексты\n"
            "Добавить видео\n"
            "Список видео\n"
            "Статистика"
        )

    @dp.message(Command("stats"))
    async def stats_cmd(message: Message):
        if not is_admin(message.from_user.id):
            return
        import sqlite3
        from config import DB_PATH
        with sqlite3.connect(DB_PATH) as c:
            users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            sales = c.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]
        await message.answer(f"Пользователей: {users}\nПокупок: {sales}")

    @dp.message(Command("help"))
    async def help_command(message: Message, state: FSMContext):
        if not db.is_verified(message.from_user.id):
            await message.answer("Сначала пройди капчу — /start")
            return
        await state.set_state(SupportFlow.waiting)
        await message.answer("✉️ Напиши свой вопрос — он уйдёт в поддержку.")

    @dp.message(SupportFlow.waiting)
    async def support_message(message: Message, state: FSMContext):
        await state.clear()
        for admin_id in ADMIN_IDS:
            try:
                sent = await bot.forward_message(admin_id, message.chat.id, message.message_id)
                support_reply_map[sent.message_id] = message.from_user.id
                await bot.send_message(
                    admin_id,
                    f"👤 Пользователь: {message.from_user.first_name} (ID: {message.from_user.id})\n"
                    f"Ответь reply на это сообщение, чтобы ответить пользователю."
                )
            except Exception:
                pass
        await message.answer("✅ Сообщение отправлено в поддержку. Ожидай ответа.")

    @dp.message(F.reply_to_message)
    async def handle_admin_reply(message: Message):
        if not is_admin(message.from_user.id):
            return
        replied = message.reply_to_message
        user_id = support_reply_map.get(replied.message_id)
        if user_id:
            try:
                await bot.send_message(user_id, f"💬 Ответ поддержки:\n\n{message.text}")
                await message.answer("✅ Ответ отправлен пользователю.")
            except Exception:
                await message.answer("❌ Не удалось отправить ответ пользователю.")
        else:
            await message.answer("❌ Не найден пользователь для ответа.")

    @dp.message(Command("broadcast"))
    async def broadcast(message: Message):
        if not is_admin(message.from_user.id):
            return
        text = message.text.replace("/broadcast", "").strip()
        if not text:
            await message.answer("Использование: /broadcast <текст>")
            return
        import sqlite3
        from config import DB_PATH
        with sqlite3.connect(DB_PATH) as c:
            users = [row[0] for row in c.execute("SELECT user_id FROM users").fetchall()]
        sent = 0
        failed = 0
        for uid in users:
            try:
                await bot.send_message(uid, text)
                sent += 1
                await asyncio.sleep(0.05)
            except Exception:
                failed += 1
        await message.answer(f"✅ Рассылка завершена.\nОтправлено: {sent}\nОшибок: {failed}")

    @dp.message(F.text == "🎁 Аkции")
    async def promotions(message: Message):
        if not db.is_verified(message.from_user.id):
            await message.answer("Сначала пройди капчу — /start"); return
        await message.answer(db.get_text("promotions"), reply_markup=main_menu())

    @dp.message(F.text == "👤 Пр0филь")
    async def profile(message: Message):
        if not db.is_verified(message.from_user.id):
            await message.answer("Сначала пройди капчу — /start"); return
        await message.answer(db.get_text("profile") + f"\n\nID: {message.from_user.id}\nБаланс: {db.balance(message.from_user.id)} ⭐",
                             reply_markup=main_menu())

    @dp.message(F.text == "📁 Ж@нры")
    async def genres(message: Message):
        if not db.is_verified(message.from_user.id):
            await message.answer("Сначала пройди капчу — /start"); return
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📺 Разное", callback_data="genre:Разное")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back:main")],
        ])
        await message.answer("Выбери жанр:", reply_markup=kb)

    @dp.callback_query(F.data.startswith("genre:"))
    async def choose_genre(call: CallbackQuery, state: FSMContext):
        if not db.is_verified(call.from_user.id):
            await call.answer("Сначала пройди капчу.", show_alert=True); return
        genre = call.data.split(":", 1)[1]
        await state.update_data(genre=genre)
        await call.message.answer(f"✅ Жанр выбран: {genre}")
        await call.answer()

    @dp.message(F.text == "🌅 См0треть")
    async def watch(message: Message, state: FSMContext):
        if not db.is_verified(message.from_user.id):
            await message.answer("Сначала пройди капчу — /start"); return
        data = await state.get_data()
        genre = data.get("genre")
        if not genre:
            await message.answer("Сначала выбери интересующий тебя жанр в разделе «📁 Ж@нры».", reply_markup=main_menu())
            return
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="▶️ Смотреть видео", callback_data="watch:confirm")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back:main")],
        ])
        await message.answer(
            f"🎬 Жанр: {genre}\n"
            f"💰 Цена: 30 ⭐\n\n"
            f"Нажми «Смотреть видео», чтобы продолжить 👇",
            reply_markup=kb
        )

    @dp.callback_query(F.data == "watch:confirm")
    async def watch_confirm(call: CallbackQuery):
        if not db.is_verified(call.from_user.id):
            await call.answer("Сначала пройди капчу.", show_alert=True); return
        user_id = call.from_user.id
        if db.balance(user_id) < 30:
            await call.answer("❌ Недостаточно средств. Пополни баланс.", show_alert=True)
            return
        db.deduct_balance(user_id, 30)
        await call.message.delete()
        await call.message.answer(
            f"✅ Оплата прошла! Списано 30 ⭐\nТекущий баланс: {db.balance(user_id)} ⭐\n\n"
            "🚧 Видео пока недоступно. Скоро добавим!"
        )
        await call.answer()

    @dp.message(F.text == "⭐ П0лучить")
    async def get_stars(message: Message, state: FSMContext):
        if not db.is_verified(message.from_user.id):
            await message.answer("Сначала пройди капчу — /start"); return
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="1) Реферальная программа (+10 ⭐)", callback_data="get:ref")],
            [InlineKeyboardButton(text="2) Telegram Stars", callback_data="get:stars")],
            [InlineKeyboardButton(text="3) Криптовалюта", callback_data="get:crypto")],
            [InlineKeyboardButton(text="4) Банковская карта", callback_data="get:rub")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back:main")],
        ])
        await message.answer(
            "💳 Пополнение баланса:\n\n"
            "1) Реферальная программа (+10 ⭐)\n"
            "2) Telegram Stars\n"
            "3) Криптовалюта\n"
            "4) Банковская карта",
            reply_markup=kb
        )

    @dp.callback_query(F.data == "back:main")
    async def back_main(call: CallbackQuery):
        await call.message.delete()
        await call.message.answer("Главное меню:", reply_markup=main_menu())
        await call.answer()

    @dp.callback_query(F.data == "get:ref")
    async def get_ref(call: CallbackQuery):
        if not db.is_verified(call.from_user.id):
            await call.answer("Сначала пройди капчу.", show_alert=True); return
        code = db.get_or_create_ref_code(call.from_user.id)
        ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{code}"
        ref_count = db.count_refs(call.from_user.id)
        await call.message.answer(
            f"🔗 Твоя реферальная ссылка:\n{ref_link}\n\n"
            f"👥 Ты пригласил: {ref_count} человек\n"
            "За каждого приведённого реферала — 10 ⭐ на баланс."
        )
        await call.answer()

    @dp.callback_query(F.data == "get:stars")
    async def get_stars_inline(call: CallbackQuery, state: FSMContext):
        if not db.is_verified(call.from_user.id):
            await call.answer("Сначала пройди капчу.", show_alert=True); return
        await state.set_state(TopupFlow.amount)
        await call.message.answer("Введи сумму пополнения в звёздах (чётное число, минимум 10):")
        await call.answer()

    @dp.callback_query(F.data == "get:crypto")
    async def get_crypto(call: CallbackQuery, state: FSMContext):
        if not db.is_verified(call.from_user.id):
            await call.answer("Сначала пройди капчу.", show_alert=True); return
        await state.set_state(CryptoFlow.amount)
        await call.message.answer("Введи сумму в USD (например, 5):")
        await call.answer()

    @dp.callback_query(F.data == "get:rub")
    async def get_rub(call: CallbackQuery):
        if not db.is_verified(call.from_user.id):
            await call.answer("Сначала пройди капчу.", show_alert=True); return
        await call.message.answer("💳 Оплата рuблями: в разработке")
        await call.answer()

    @dp.message(TopupFlow.amount)
    async def topup_amount(message: Message, state: FSMContext):
        if not db.is_verified(message.from_user.id):
            await state.clear()
            await message.answer("Сначала пройди капчу — /start"); return
        text = (message.text or "").strip()
        if not text.isdigit():
            await message.answer("Нужно число. Попробуй ещё раз:")
            return
        amount = int(text)
        if amount < 10 or amount % 2 != 0:
            await message.answer("Сумма должна быть чётной и не меньше 10 ⭐. Попробуй ещё раз:")
            return
        await state.clear()
        await message.bot.send_invoice(
            chat_id=message.chat.id,
            title="Пополнение баланса",
            description=f"Пополнение на {amount} ⭐",
            payload=f"topup:{amount}:user:{message.from_user.id}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=f"Пополнение {amount} ⭐", amount=amount)]
        )

    @dp.message(CryptoFlow.amount)
    async def crypto_amount(message: Message, state: FSMContext):
        if not db.is_verified(message.from_user.id):
            await state.clear(); return
        text = (message.text or "").strip().replace(",", ".")
        try:
            amount = float(text)
        except ValueError:
            await message.answer("Нужно число. Например: 5"); return
        if amount < 1:
            await message.answer("Минимум 1 USD. Попробуй ещё раз:"); return
        await state.clear()
        result = await create_crypto_invoice(amount, message.from_user.id)
        if not result.get("ok"):
            await message.answer("Ошибка создания счёта. Попробуй позже.")
            return
        inv = result["result"]
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить", url=inv["pay_url"])],
            [InlineKeyboardButton(text="✅ Проверить оплату", callback_data=f"crypto_check:{inv['invoice_id']}")],
        ])
        await message.answer(
            f"Счёт на {amount} USD создан.\n\n"
            f"Оплати по кнопке ниже, потом нажми «Проверить оплату».",
            reply_markup=kb
        )

    @dp.callback_query(F.data.startswith("crypto_check:"))
    async def crypto_check(call: CallbackQuery):
        invoice_id = int(call.data.split(":")[1])
        inv = await get_invoice(invoice_id)
        if inv and inv.get("status") == "paid":
            payload = inv.get("payload", "")
            parts = payload.split(":")
            if len(parts) == 3 and parts[0] == "crypto":
                user_id = int(parts[1])
                amount_usd = float(parts[2])
                stars = int(amount_usd * USD_TO_STARS)
                db.add_balance(user_id, stars)
                await call.message.answer(
                    f"✅ Оплата получена!\n"
                    f"Баланс пополнен на {stars} ⭐ (за {amount_usd} USD)\n"
                    f"Текущий баланс: {db.balance(user_id)} ⭐",
                    reply_markup=main_menu()
                )
            else:
                await call.message.answer("✅ Оплата получена, но данные заказа некорректны. Свяжись с админом.")
        else:
            await call.answer("❌ Оплата ещё не поступила. Попробуй позже.", show_alert=True)
        await call.answer()

    @dp.message(F.text == "🆘 П0ддержка")
    async def support(message: Message):
        if not db.is_verified(message.from_user.id):
            await message.answer("Сначала пройди капчу — /start"); return
        await message.answer("Чтобы позвать поддержку, нужно написать /help", reply_markup=main_menu())

    @dp.message(F.text == "🎁 Б0нусы")
    async def daily_bonus(message: Message):
        if not db.is_verified(message.from_user.id):
            await message.answer("Сначала пройди капчу — /start"); return
        user_id = message.from_user.id
        if not db.can_claim_bonus(user_id):
            await message.answer("⏳ Ты уже получал бонус сегодня. Возвращайся через 24 часа!", reply_markup=main_menu())
            return
        db.claim_bonus(user_id)
        await message.answer(
            f"✅ Ежедневный бонус получен: +20 ⭐\n"
            f"Текущий баланс: {db.balance(user_id)} ⭐",
            reply_markup=main_menu()
        )

    @dp.callback_query(F.data.startswith("film:"))
    async def show_film(call: CallbackQuery):
        if not db.is_verified(call.from_user.id):
            await call.answer("Сначала пройди капчу.", show_alert=True); return
        film_id = int(call.data.split(":")[1])
        f = db.film(film_id)
        if not f:
            await call.answer("Видео не найдено", show_alert=True); return
        caption = f"🎬 {f['title']}\n\n{f['description']}\n\nЦена: {f['price']} ⭐"
        await call.message.answer(caption, reply_markup=film_actions(film_id))
        await call.answer()

    @dp.callback_query(F.data.startswith("buy:"))
    async def buy(call: CallbackQuery):
        if not db.is_verified(call.from_user.id):
            await call.answer("Сначала пройди капчу.", show_alert=True); return
        film_id = int(call.data.split(":")[1])
        f = db.film(film_id)
        if not f:
            await call.answer("Видео недоступно", show_alert=True); return
        if db.already_bought(call.from_user.id, film_id):
            await call.answer("Ты уже покупал это видео.", show_alert=True); return
        if db.balance(call.from_user.id) < int(f["price"]):
            await call.answer("❌ Недостаточно средств. Пополни баланс.", show_alert=True); return
        await call.bot.send_invoice(
            chat_id=call.from_user.id,
            title=f["title"][:32],
            description=f["description"][:255],
            payload=f"film:{film_id}:user:{call.from_user.id}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=f["title"][:32], amount=int(f["price"]))]
        )
        await call.answer()

    @dp.pre_checkout_query()
    async def pre_checkout(query: PreCheckoutQuery):
        try:
            parts = query.invoice_payload.split(":")
            if parts[0] == "topup":
                amount = int(parts[1])
                user_id = int(parts[3])
                ok = (user_id == query.from_user.id and query.total_amount == amount and query.currency == "XTR")
                await query.answer(ok=ok, error_message=None if ok else "Ошибка проверки.")
                return
            film_id, user_id = int(parts[1]), int(parts[3])
            f = db.film(film_id)
            ok = bool(f and user_id == query.from_user.id and not db.already_bought(user_id, film_id)
                      and query.total_amount == int(f["price"]) and query.currency == "XTR")
            await query.answer(ok=ok, error_message=None if ok else "Не удалось проверить заказ. Попробуй ещё раз.")
        except Exception:
            await query.answer(ok=False, error_message="Некорректный заказ.")

    @dp.message(F.successful_payment)
    async def paid(message: Message):
        sp = message.successful_payment
        parts = sp.invoice_payload.split(":")
        if parts[0] == "topup":
            amount = int(parts[1])
            user_id = int(parts[3])
            if user_id != message.from_user.id:
                await message.answer("Платёж получен, но заказ требует проверки администратором.")
                return
            db.add_balance(user_id, amount)
            cashback = int(amount * 5 / 100) if amount >= 150 else 0
            if cashback > 0:
                db.add_balance(user_id, cashback)
                await message.answer(
                    f"✅ Баланс пополнен на {amount} ⭐\n"
                    f"🎁 Кешбек 5%: +{cashback} ⭐\n"
                    f"Текущий баланс: {db.balance(user_id)} ⭐",
                    reply_markup=main_menu()
                )
            else:
                await message.answer(
                    f"✅ Баланс пополнен на {amount} ⭐\n"
                    f"Текущий баланс: {db.balance(user_id)} ⭐",
                    reply_markup=main_menu()
                )
            return
        if len(parts) != 4 or parts[0] != "film" or int(parts[3]) != message.from_user.id:
            await message.answer("Платёж получен, но заказ требует проверки администратором.")
            return
        film_id = int(parts[1])
        f = db.film(film_id)
        if not f:
            await message.answer("Платёж получен. Свяжись с администратором для получения заказа.")
            return
        db.record_purchase(message.from_user.id, film_id, sp.telegram_payment_charge_id)
        db.deduct_balance(message.from_user.id, int(f["price"]))
        await message.answer("✅ Оплата прошла! Вот твой материал:")
        if f["file_id"]:
            await message.answer_video(f["file_id"])
        else:
            await message.answer(f"🎬 {f['title']}\n\n{f['description']}")

    @dp.callback_query(F.data == "adm:texts")
    async def admin_texts(call: CallbackQuery):
        if not is_admin(call.from_user.id): return
        await call.message.answer("Выбери раздел для изменения:", reply_markup=text_keys())
        await call.answer()

    @dp.callback_query(F.data.startswith("edit:"))
    async def edit_text(call: CallbackQuery, state: FSMContext):
        if not is_admin(call.from_user.id): return
        key = call.data.split(":", 1)[1]
        await state.update_data(edit_key=key)
        await state.set_state(AdminFlow.edit_text)
        await call.message.answer(f"Отправь новый текст для раздела «{key}».")
        await call.answer()

    @dp.message(AdminFlow.edit_text)
    async def save_text(message: Message, state: FSMContext):
        if not is_admin(message.from_user.id): return
        data = await state.get_data()
        db.set_text(data["edit_key"], message.text or "")
        await state.clear()
        await message.answer("✅ Текст сохранён.")

    @dp.callback_query(F.data == "adm:addfilm")
    async def addfilm_start(call: CallbackQuery, state: FSMContext):
        if not is_admin(call.from_user.id): return
        await state.set_state(AdminFlow.film_title)
        await call.message.answer("Отправь название видео.")
        await call.answer()

    @dp.message(AdminFlow.film_title)
    async def film_title(message: Message, state: FSMContext):
        if not is_admin(message.from_user.id): return
        await state.update_data(title=message.text)
        await state.set_state(AdminFlow.film_description)
        await message.answer("Отправь описание видео.")

    @dp.message(AdminFlow.film_description)
    async def film_description(message: Message, state: FSMContext):
        if not is_admin(message.from_user.id): return
        await state.update_data(description=message.text)
        await state.set_state(AdminFlow.film_price)
        await message.answer("Укажи цену целым числом в ⭐.")

    @dp.message(AdminFlow.film_price)
    async def film_price(message: Message, state: FSMContext):
        if not is_admin(message.from_user.id): return
        if not message.text or not message.text.isdigit() or int(message.text) < 1:
            await message.answer("Нужно целое число больше нуля. Попробуй ещё раз."); return
        await state.update_data(price=int(message.text))
        await state.set_state(AdminFlow.film_file)
        await message.answer("Пришли видеофайл для выдачи после покупки или напиши «нет».")

    @dp.message(AdminFlow.film_file)
    async def film_file(message: Message, state: FSMContext):
        if not is_admin(message.from_user.id): return
        file_id = ""
        if message.video:
            file_id = message.video.file_id
        elif (message.text or "").lower() not in ("нет", "no"):
            await message.answer("Пришли видео как файл/видео или напиши «нет»."); return
        data = await state.get_data()
        new_id = db.add_film(data["title"], data["description"], data["price"], file_id)
        await state.clear()
        await message.answer(f"✅ Видео добавлено. ID: {new_id}", reply_markup=admin_menu())

    @dp.callback_query(F.data == "adm:films")
    async def admin_films(call: CallbackQuery):
        if not is_admin(call.from_user.id): return
        items = db.films()
        if not items:
            await call.message.answer("Видео пока нет.")
        else:
            await call.message.answer("\n".join(f"#{f['id']} — {f['title']} — {f['price']} ⭐" for f in items))
        await call.answer()

    @dp.callback_query(F.data == "adm:stats")
    async def stats(call: CallbackQuery):
        if not is_admin(call.from_user.id): return
        import sqlite3
        from config import DB_PATH
        with sqlite3.connect(DB_PATH) as c:
            users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            sales = c.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]
        await call.message.answer(f"👥 Пользователей: {users}\n🛒 Покупок: {sales}")
        await call.answer()

    @dp.message()
    async def fallback(message: Message, state: FSMContext):
        db.ensure_user(message.from_user.id)
        if not db.is_verified(message.from_user.id):
            await require_captcha(message, state)
            return
        await message.answer(
            f"Здравствуйте! 👋\nБаланс: {db.balance(message.from_user.id)} ⭐\n\nНиже предоставлен каталог услуг:",
            reply_markup=main_menu()
        )

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
