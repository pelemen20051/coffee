"""
Запуск всех трёх ботов в одном процессе (для хостинга).
Перед запуском задайте переменные окружения или создайте .env (см. .env.example).
"""
import asyncio
import sys
import time

import config

# Проверяем конфигурацию до импорта ботов (иначе Bot() упадёт с Token is invalid)
errors = config.check_config()
if errors:
    print("Ошибка конфигурации. Создайте .env из .env.example и заполните токены (от @BotFather):")
    for e in errors:
        print("  -", e)
    sys.exit(1)

import database as db
from buyer_bot import bot as buyer_bot, dp as buyer_dp
from barista_bot import bot as barista_bot, dp as barista_dp
from admin_bot import bot as admin_bot, dp as admin_dp


async def check_barista_break_and_notify():
    """Периодически проверяем: если перерыв истёк — снимаем и уведомляем всех пользователей."""
    while True:
        try:
            await asyncio.sleep(30)
            break_until, _ = await db.get_barista_break()
            if break_until is not None and break_until <= time.time():
                await db.clear_barista_break_and_set_notify()
                user_ids = await db.get_all_buyer_user_ids()
                for uid in user_ids:
                    try:
                        await buyer_bot.send_message(
                            uid,
                            "☕ <Бариста пришёл и примет заказ.>",
                        )
                    except Exception:
                        pass
        except asyncio.CancelledError:
            break
        except Exception:
            pass


async def run_polling_with_retry(dp, bot_instance, name: str):
    """Запуск polling с повторными попытками при сетевых ошибках (Connection reset by peer и т.п.)."""
    delay = 1.0
    max_delay = 60.0
    while True:
        try:
            await dp.start_polling(bot_instance)
            break
        except Exception as e:
            print(f"Polling error ({name}): {e}. Restart in {delay:.0f}s...")
            await asyncio.sleep(delay)
            delay = min(delay * 2, max_delay)


async def main():
    await db.init_db()
    print("База данных инициализирована.")

    break_task = asyncio.create_task(check_barista_break_and_notify())

    try:
        await asyncio.gather(
            run_polling_with_retry(buyer_dp, buyer_bot, "buyer"),
            run_polling_with_retry(barista_dp, barista_bot, "barista"),
            run_polling_with_retry(admin_dp, admin_bot, "admin"),
        )
    finally:
        break_task.cancel()
        try:
            await break_task
        except asyncio.CancelledError:
            pass


if __name__ == "__main__":
    asyncio.run(main())
