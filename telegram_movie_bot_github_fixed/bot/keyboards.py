from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton


def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎁 Акции")],
            [KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="🌅 Смотреть"), KeyboardButton(text="📁 Жанры")],
            [KeyboardButton(text="⭐ Получить"), KeyboardButton(text="🆘 Поддержка")],
        ],
        resize_keyboard=True
    )


def film_list(items):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{f['title']} — {f['price']} ⭐", callback_data=f"film:{f['id']}")]
        for f in items
    ])


def film_actions(film_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐ Купить за Stars", callback_data=f"buy:{film_id}")]
    ])


def admin_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить тексты", callback_data="adm:texts")],
        [InlineKeyboardButton(text="🎬 Добавить фильм", callback_data="adm:addfilm")],
        [InlineKeyboardButton(text="📚 Список фильмов", callback_data="adm:films")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adm:stats")],
    ])


def text_keys():
    names = {
        "promotions": "🎁 Акции",
        "profile": "👤 Профиль",
        "watch": "🌅 Смотреть",
        "genres": "📁 Жанры",
        "get": "⭐ Получить",
    }
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=f"edit:{key}")]
        for key, label in names.items()
    ])
