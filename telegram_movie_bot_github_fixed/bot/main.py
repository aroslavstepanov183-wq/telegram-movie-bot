import asyncio
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from config import BOT_TOKEN, ADMIN_IDS
import db
from keyboards import main_menu, film_list, film_actions, admin_menu, text_keys

BOT_USERNAME = "interesting_watch_bot"
CHANNEL_ID = -1005909272941
CHANNEL_LINK = "https://t.me/+vnwsX8SSUVA4ODA9"


class AdminFlow(StatesGroup):
    edit_text = State()
    film_title = State()
    film_description = State()
    film_price = State()
    film_file = State()


class TopupFlow(StatesGroup):
    amount = State()


def is_admin(user_id):
    return user_id in ADMIN_IDS


async def check_subscription(bot: Bot, user_id: int) -> bool:
    """Проверяет, что пользователь либо подписан, либо подал заявку (restricted)."""
    try:
        member = await bot.get_chat_member(CHANNEL_ID, user_id)
        return member.status in ("member", "administrator", "creator", "restricted")
    except Exception:
        return False


async def require_subscription(message: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📩 Подать заявку на канал", url=CHANNEL_LINK)],
        [InlineKeyboardButton(text="✅ Я подал заявку — проверить", callback_data="check_sub")],
    ])
    await message.answer(
        "❌ Для использования бота нужно подать заявку на вступление в канал.\n\n"
        "1. Нажми «📩 Подать заявку на канал»\n"
        "2. После подачи заявки нажми «✅ Я подал заявку — проверить»",
        reply_markup=kb
    )


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Укажи BOT_TOKEN в .env")
    db.init_db()
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher()

    @dp.message(CommandStart())
    async def start(message: Message):
        db.ensure_user(message.from_user.id)
        if not await check_subscription(bot, message.from_user.id):
            await require_subscription(message)
            return
        parts = message.text.split()
        if len(parts) > 1 and parts[1].startswith("ref_"):
            code = parts[1].replace("ref_", "")
            referrer_id = db.get_user_by_ref_code(code)
            if referrer_id and referrer_id != message.from_user.id:
                db.add_ref(message.from_user.id, referrer_id)
        await message.answer(f"Баланс: {db.balance(message.from_user.id)} ⭐", reply_markup=main_menu())

    @dp.callback_query(F.data == "check_sub")
    async def check_sub_callback(call: CallbackQuery):
        if await check_subscription(bot, call.from_user.id):
            await call.message.answer(f"✅ Заявка подтверждена! Баланс: {db.balance(call.from_user.id)} ⭐", reply_markup=main_menu())
        else:
            await call.answer("❌ Заявка ещё не подана. Нажми «📩 Подать заявку на канал».", show_alert=True)
        await call.answer()

    @dp.message(Command("admin"))
    async def admin(message: Message):
        if not is_admin(message.from_user.id):
            return
        await message.answer("⚙️ Админ-панель", reply_markup=admin_menu())

    @dp.message(F.text == "🎁 Аkции")
    async def promotions(message: Message):
        if not await check_subscription(bot, message.from_user.id):
            await require_subscription(message); return
        await message.answer(db.get_text("promotions"), reply_markup=main_menu())

    @dp.message(F.text == "👤 Пр0филь")
    async def profile(message: Message):
        if not await check_subscription(bot, message.from_user.id):
            await require_subscription(message); return
        await message.answer(db.get_text("profile") + f"\n\nID: {message.from_user.id}\nБаланс: {db.balance(message.from_user.id)} ⭐",
                             reply_markup=main_menu())

    @dp.message(F.text == "📁 Ж@нры")
    async def genres(message: Message):
        if not await check_subscription(bot, message.from_user.id):
            await require_subscription(message); return
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📺 Разное", callback_data="genre:Разное")],
        ])
        await message.answer("Выбери жанр:", reply_markup=kb)

    @dp.callback_query(F.data.startswith("genre:"))
    async def choose_genre(call: CallbackQuery, state: FSMContext):
        if not await check_subscription(bot, call.from_user.id):
            await call.answer("❌ Сначала подай заявку на канал.", show_alert=True); return
        genre = call.data.split(":", 1)[1]
        await state.update_data(genre=genre)
        await call.message.answer(f"✅ Жанр выбран: {genre}")
        await call.answer()

    @dp.message(F.text == "🌅 См0треть")
    async def watch(message: Message, state: FSMContext):
        if not await check_subscription(bot, message.from_user.id):
            await require_subscription(message); return
        data = await state.get_data()
        genre = data.get("genre")
        if not genre:
            await message.answer("Сначала выбери интересующий тебя жанр в разделе «📁 Ж@нры».", reply_markup=main_menu())
            return
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎬 Смотреть", callback_data="watch:confirm")]
        ])
        await message.answer(
            f"Жанр: {genre}\nСтоимость видео: 30 ⭐",
            reply_markup=kb
        )

    @dp.callback_query(F.data == "watch:confirm")
    async def watch_confirm(call: CallbackQuery):
        if not await check_subscription(bot, call.from_user.id):
            await call.answer("❌ Сначала подай заявку на канал.", show_alert=True); return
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
        if not await check_subscription(bot, message.from_user.id):
            await require_subscription(message); return
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="1) Реферал (+10 ⭐)", callback_data="get:ref")],
            [InlineKeyboardButton(text="2) Оплата звёздами", callback_data="get:stars")],
            [InlineKeyboardButton(text="3) Оплата крuптой", callback_data="get:crypto")],
            [InlineKeyboardButton(text="4) Оплата рuблями", callback_data="get:rub")],
        ])
        await message.answer(
            "Выбери способ получения:\n\n"
            "1) За приведённого реферала даём 10 ⭐\n"
            "2) Оплата звёздами\n"
            "3) Оплата крuптой\n"
            "4) Оплата рuблями",
            reply_markup=kb
        )

    @dp.callback_query(F.data == "get:ref")
    async def get_ref(call: CallbackQuery):
        if not await check_subscription(bot, call.from_user.id):
            await call.answer("❌ Сначала подай заявку на канал.", show_alert=True); return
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
        if not await check_subscription(bot, call.from_user.id):
            await call.answer("❌ Сначала подай заявку на канал.", show_alert=True); return
        await state.set_state(TopupFlow.amount)
        await call.message.answer("Введи сумму пополнения в звёздах (чётное число, минимум 10):")
        await call.answer()

    @dp.callback_query(F.data == "get:crypto")
    async def get_crypto(call: CallbackQuery):
        if not await check_subscription(bot, call.from_user.id):
            await call.answer("❌ Сначала подай заявку на канал.", show_alert=True); return
        await call.message.answer("💰 Оплата крuптой:\n\nАдрес: (будет добавлен позже)")
        await call.answer()

    @dp.callback_query(F.data == "get:rub")
    async def get_rub(call: CallbackQuery):
        if not await check_subscription(bot, call.from_user.id):
            await call.answer("❌ Сначала подай заявку на канал.", show_alert=True); return
        await call.message.answer("💳 Оплата рuблями:\n\nРеквизиты: (будут добавлены позже)")
        await call.answer()

    @dp.message(TopupFlow.amount)
    async def topup_amount(message: Message, state: FSMContext):
        if not await check_subscription(bot, message.from_user.id):
            await state.clear()
            await require_subscription(message); return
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

    @dp.message(F.text == "🆘 П0ддержка")
    async def support(message: Message):
        if not await check_subscription(bot, message.from_user.id):
            await require_subscription(message); return
        await message.answer("Бот для связи с поддержкой: @", reply_markup=main_menu())

    @dp.message(F.text == "🎁 Б0нусы")
    async def daily_bonus(message: Message):
        if not await check_subscription(bot, message.from_user.id):
            await require_subscription(message); return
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
        if not await check_subscription(bot, call.from_user.id):
            await call.answer("❌ Сначала подай заявку на канал.", show_alert=True); return
        film_id = int(call.data.split(":")[1])
        f = db.film(film_id)
        if not f:
            await call.answer("Фильм не найден", show_alert=True); return
        caption = f"🎬 {f['title']}\n\n{f['description']}\n\nЦена: {f['price']} ⭐"
        await call.message.answer(caption, reply_markup=film_actions(film_id))
        await call.answer()

    @dp.callback_query(F.data.startswith("buy:"))
    async def buy(call: CallbackQuery):
        if not await check_subscription(bot, call.from_user.id):
            await call.answer("❌ Сначала подай заявку на канал.", show_alert=True); return
        film_id = int(call.data.split(":")[1])
        f = db.film(film_id)
        if not f:
            await call.answer("Фильм недоступен", show_alert=True); return
        if db.already_bought(call.from_user.id, film_id):
            await call.answer("Ты уже покупал этот фильм.", show_alert=True); return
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
        await call.message.answer("Отправь название фильма.")
        await call.answer()

    @dp.message(AdminFlow.film_title)
    async def film_title(message: Message, state: FSMContext):
        if not is_admin(message.from_user.id): return
        await state.update_data(title=message.text)
        await state.set_state(AdminFlow.film_description)
        await message.answer("Отправь описание фильма.")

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
        await message.answer(f"✅ Фильм добавлен. ID: {new_id}", reply_markup=admin_menu())

    @dp.callback_query(F.data == "adm:films")
    async def admin_films(call: CallbackQuery):
        if not is_admin(call.from_user.id): return
        items = db.films()
        if not items:
            await call.message.answer("Фильмов пока нет.")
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
    async def fallback(message: Message):
        db.ensure_user(message.from_user.id)
        if not await check_subscription(bot, message.from_user.id):
            await require_subscription(message)
            return
        await message.answer(
            f"Здравствуйте! 👋\nБаланс: {db.balance(message.from_user.id)} ⭐\n\nНиже предоставлен каталог услуг:",
            reply_markup=main_menu()
        )

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
