"""
Настройки ботов. Секреты только из переменных окружения или .env.
Не храните токены в коде — используйте .env (см. .env.example).
"""
import os
from pathlib import Path

# Загружаем .env из текущей директории (если есть python-dotenv)
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).resolve().parent / ".env"
    load_dotenv(env_path)
except ImportError:
    pass


def _get_required(key: str, default: str = "") -> str:
    """Значение из окружения. В продакшене лучше не задавать default для токенов."""
    return os.environ.get(key, default).strip()


def _get_int(key: str, default: int = 0) -> int:
    try:
        return int(os.environ.get(key, str(default)).strip())
    except ValueError:
        return default


# Покупательский бот
BOT_TOKEN = _get_required("BOT_TOKEN")
PAYMENT_TOKEN = _get_required("PAYMENT_TOKEN")

# Бариста
BARISTA_BOT_TOKEN = _get_required("BARISTA_BOT_TOKEN")
BARISTA_ID = _get_int("BARISTA_ID")

# Админ-бот
ADMIN_BOT_TOKEN = _get_required("ADMIN_BOT_TOKEN")
ADMIN_IDS = []
for x in _get_required("ADMIN_IDS").split(","):
    x = x.strip()
    if x and x.isdigit():
        ADMIN_IDS.append(int(x))
# База данных (путь к файлу; на хостинге лучше абсолютный путь в volume)
DB_PATH = os.environ.get("DB_PATH", "coffee_menu.db")

# Ссылка на карту с местоположением кофейни (для кнопки «О нас»)
MAP_URL = os.environ.get("MAP_URL", "https://go.2gis.com/R1V8a")


def _is_valid_bot_token(token: str) -> bool:
    """Токен Telegram-бота: число:строка, длина обычно 45+ символов."""
    if not token or ":" not in token:
        return False
    return len(token) >= 40


def check_config() -> list[str]:
    """Проверка обязательных переменных. Возвращает список ошибок."""
    errors = []
    if not BOT_TOKEN:
        errors.append("BOT_TOKEN не задан")
    elif not _is_valid_bot_token(BOT_TOKEN):
        errors.append("BOT_TOKEN неверный формат (нужен токен от @BotFather, вид 123456:ABC...)")
    if not PAYMENT_TOKEN:
        errors.append("PAYMENT_TOKEN не задан")
    if not BARISTA_BOT_TOKEN:
        errors.append("BARISTA_BOT_TOKEN не задан")
    elif not _is_valid_bot_token(BARISTA_BOT_TOKEN):
        errors.append("BARISTA_BOT_TOKEN неверный формат (токен от @BotFather)")
    if not BARISTA_ID:
        errors.append("BARISTA_ID не задан")
    if not ADMIN_BOT_TOKEN:
        errors.append("ADMIN_BOT_TOKEN не задан")
    elif not _is_valid_bot_token(ADMIN_BOT_TOKEN):
        errors.append("ADMIN_BOT_TOKEN неверный формат (токен от @BotFather)")
    if not ADMIN_IDS:
        errors.append("ADMIN_IDS не задан (хотя бы один Telegram user_id)")
    return errors
