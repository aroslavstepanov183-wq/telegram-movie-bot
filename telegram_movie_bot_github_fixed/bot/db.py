import sqlite3
import secrets
from datetime import datetime, timezone, timedelta
from config import DB_PATH

MSK = timezone(timedelta(hours=3))


def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with conn() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY, balance INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS settings(
            key TEXT PRIMARY KEY, value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS films(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, description TEXT NOT NULL,
            price INTEGER NOT NULL, file_id TEXT NOT NULL DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS purchases(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, film_id INTEGER NOT NULL,
            charge_id TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS refs(
            user_id INTEGER PRIMARY KEY,
            referrer_id INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ref_codes(
            user_id INTEGER PRIMARY KEY,
            code TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS bonuses(
            user_id INTEGER PRIMARY KEY,
            last_claim TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS join_requests(
            user_id INTEGER PRIMARY KEY
        );
        ''')
        defaults = {
            "promotions": "🎁 Акции:\n\nПри пополнении от 150 ⭐ действует кешбек 5% на баланс.",
            "profile": "👤 Твой профиль.",
            "watch": "🌅 Выбери фильм из каталога ниже.",
            "genres": "📁 Жанры скоро появятся.",
            "get": "⭐ Пополняй баланс через доступные способы оплаты.",
            "shop": "🛍️ Добро пожаловать в магазин!",
        }
        for k, v in defaults.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))


def get_text(key):
    with conn() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else ""


def set_text(key, value):
    with conn() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def ensure_user(user_id):
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO users(user_id) VALUES(?)", (user_id,))


def balance(user_id):
    ensure_user(user_id)
    with conn() as c:
        return c.execute("SELECT balance FROM users WHERE user_id=?", (user_id,)).fetchone()["balance"]


def films():
    with conn() as c:
        return c.execute("SELECT * FROM films WHERE active=1 ORDER BY id DESC").fetchall()


def film(film_id):
    with conn() as c:
        return c.execute("SELECT * FROM films WHERE id=? AND active=1", (film_id,)).fetchone()


def add_film(title, description, price, file_id=""):
    with conn() as c:
        cur = c.execute("INSERT INTO films(title,description,price,file_id) VALUES(?,?,?,?)",
                        (title, description, price, file_id))
        return cur.lastrowid


def already_bought(user_id, film_id):
    with conn() as c:
        return c.execute("SELECT 1 FROM purchases WHERE user_id=? AND film_id=?", (user_id, film_id)).fetchone() is not None


def record_purchase(user_id, film_id, charge_id):
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO purchases(user_id,film_id,charge_id) VALUES(?,?,?)",
                  (user_id, film_id, charge_id))


def add_balance(user_id, amount):
    ensure_user(user_id)
    with conn() as c:
        c.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, user_id))


def deduct_balance(user_id, amount):
    ensure_user(user_id)
    with conn() as c:
        c.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (amount, user_id))


def get_or_create_ref_code(user_id):
    ensure_user(user_id)
    with conn() as c:
        row = c.execute("SELECT code FROM ref_codes WHERE user_id=?", (user_id,)).fetchone()
        if row:
            return row["code"]
        code = secrets.token_urlsafe(6)
        c.execute("INSERT INTO ref_codes(user_id, code) VALUES(?,?)", (user_id, code))
        return code


def get_user_by_ref_code(code):
    with conn() as c:
        row = c.execute("SELECT user_id FROM ref_codes WHERE code=?", (code,)).fetchone()
        return row["user_id"] if row else None


def add_ref(user_id, referrer_id):
    ensure_user(user_id)
    ensure_user(referrer_id)
    with conn() as c:
        row = c.execute("SELECT 1 FROM refs WHERE user_id=?", (user_id,)).fetchone()
        if row:
            return
        c.execute("INSERT INTO refs(user_id, referrer_id) VALUES(?,?)", (user_id, referrer_id))
        c.execute("UPDATE users SET balance = balance + 10 WHERE user_id=?", (referrer_id,))


def count_refs(referrer_id):
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM refs WHERE referrer_id=?", (referrer_id,)).fetchone()[0]


def can_claim_bonus(user_id):
    with conn() as c:
        row = c.execute("SELECT last_claim FROM bonuses WHERE user_id=?", (user_id,)).fetchone()
        if not row:
            return True
        last_date = row["last_claim"][:10]
        today_msk = datetime.now(MSK).date().isoformat()
        return last_date != today_msk


def claim_bonus(user_id):
    ensure_user(user_id)
    with conn() as c:
        c.execute("INSERT INTO bonuses(user_id, last_claim) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET last_claim=excluded.last_claim",
                  (user_id, datetime.now(MSK).date().isoformat()))
        c.execute("UPDATE users SET balance = balance + 20 WHERE user_id=?", (user_id,))


def mark_join_request(user_id):
    ensure_user(user_id)
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO join_requests(user_id) VALUES(?)", (user_id,))


def has_join_request(user_id):
    with conn() as c:
        return c.execute("SELECT 1 FROM join_requests WHERE user_id=?", (user_id,)).fetchone() is not None
