from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton


def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎁 Аkции"), KeyboardButton(text="🎁 Б0нусы")],
            [KeyboardButton(text="👤 Пр0филь")],
            [KeyboardButton(text="🌅 См0треть"), KeyboardButton(text="📁 Ж@нры")],
            [KeyboardButton(text="⭐ П0лучить"), KeyboardButton(text="🆘 П0ддержка")],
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
        "promotions": "🎁 Аkции",
        "profile": "👤 Пр0филь",
        "watch": "🌅 См0треть",
        "genres": "📁 Ж@нры",
        "get": "⭐ П0лучить",
    }
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=f"edit:{key}")]
        for key, label in names.items()
    ])
