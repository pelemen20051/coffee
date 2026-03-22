# Боты кофейни

Три Telegram-бота на одной SQLite базе данных:

1. **buyer_bot** — для клиентов: меню, корзина, оплата, статус заказа. После оплаты — кнопка «В главное меню».
2. **barista_bot** — для баристы: просмотр заказов, смена статуса (принят / готовится / готов / выдан).
3. **admin_bot** — для администратора: категории, напитки (добавление/удаление/редактирование), стоп-лист.

## Установка

```bash
pip install -r requirements.txt
```

## Настройка (безопасность)

Секреты **не хранятся в коде**. Используйте файл `.env`:

```bash
cp .env.example .env
# Отредактируйте .env и заполните токены (от @BotFather) и ID
```

Переменные в `.env`: `BOT_TOKEN`, `PAYMENT_TOKEN`, `BARISTA_BOT_TOKEN`, `BARISTA_ID`, `ADMIN_BOT_TOKEN`, `ADMIN_IDS`, `DB_PATH`.  
Файл `.env` в `.gitignore` — не коммитьте его в репозиторий.

Подробнее: [SECURITY.md](SECURITY.md).

## Первый запуск

1. Создать и заполнить базу (опционально — можно заполнить меню через админ-бота):
   ```bash
   python init_db.py
   ```

2. Запуск **всех ботов** в одном процессе (удобно для хостинга):
   ```bash
   python run_all_bots.py
   ```

   Или по отдельности в разных терминалах:
   ```bash
   python buyer_bot.py
   python barista_bot.py
   python admin_bot.py
   ```

Один файл БД: по умолчанию `coffee_menu.db` (таблицы: `menu`, `cart`, `orders`).

## Размещение на хостинге

- **Docker**: `docker compose up -d --build` (перед этим создайте `.env` из `.env.example`).
- **VPS без Docker**: см. [DEPLOY.md](DEPLOY.md) — раздел «Вариант 3».
- **Railway / Render**: см. [DEPLOY.md](DEPLOY.md) — раздел «Вариант 2».

Подробная инструкция: [DEPLOY.md](DEPLOY.md).
