   # Быстрый старт: размещение на хостинге

## Проверка перед деплоем

1. Создайте 3 бота в [@BotFather](https://t.me/BotFather): покупатель, бариста, админ.
2. Включите приём платежей для покупательского бота (Payments → ЮKassa или др.).
3. Узнайте свой Telegram `user_id` (например, через [@userinfobot](https://t.me/userinfobot)).

---
   /Users/kazigasanov/Desktop/progect_bot/bot_cursor
## Вариант 1: Docker (VPS)

```bash
# На сервере
cd /opt
git clone <ваш-репозиторий> bot_cursor
cd bot_cursor

cp .env.example .env
nano .env   # заполнить BOT_TOKEN, PAYMENT_TOKEN, BARISTA_BOT_TOKEN, BARISTA_ID, ADMIN_BOT_TOKEN, ADMIN_IDS
chmod 600 .env

docker compose up -d --build
docker compose logs -f
```

**Заполнение меню (опционально):**
```bash
docker compose run --rm bots python init_db.py
```

---

## Вариант 2: Railway

1. Подключите GitHub-репозиторий к [Railway](https://railway.app).
2. Создайте **Volume** (путь `/data`).
3. Добавьте переменные окружения (Settings → Variables):
   - `BOT_TOKEN`, `PAYMENT_TOKEN`, `BARISTA_BOT_TOKEN`, `BARISTA_ID`, `ADMIN_BOT_TOKEN`, `ADMIN_IDS`
   - `DB_PATH=/data/coffee_menu.db`
   - `MAP_URL` (опционально)
4. Deploy — сборка по `Dockerfile`, запуск автоматический.

---

## Вариант 3: Render

1. Создайте **Background Worker** в [Render](https://render.com).
2. Подключите репозиторий.
3. Build: `pip install -r requirements.txt`
4. Start: `python -u run_all_bots.py`
5. Добавьте переменные из `.env.example` в Environment.
6. На бесплатном плане `DB_PATH=/tmp/coffee_menu.db` — данные сбрасываются при перезапуске.

---

## Вариант 4: VPS без Docker (systemd)

```bash
cd /opt/bot_cursor
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && nano .env
chmod 600 .env

# Установить systemd-сервис
sudo cp deploy/coffee-bots.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable coffee-bots
sudo systemctl start coffee-bots
sudo systemctl status coffee-bots
```

---

## Переменные окружения (.env)

| Переменная       | Описание                              |
|------------------|---------------------------------------|
| BOT_TOKEN        | Токен бота покупателя (от @BotFather) |
| PAYMENT_TOKEN    | Платёжный токен (ЮKassa и т.п.)       |
| BARISTA_BOT_TOKEN| Токен бота баристы                    |
| BARISTA_ID       | Telegram user_id баристы              |
| ADMIN_BOT_TOKEN  | Токен админ-бота                      |
| ADMIN_IDS        | user_id админов через запятую         |
| DB_PATH          | Путь к SQLite (Docker: `/data/coffee_menu.db`) |
| MAP_URL          | Ссылка на карту (опционально)         |

---

## Бэкап базы данных

```bash
# На VPS с Docker
docker compose exec bots cp /data/coffee_menu.db /data/coffee_menu.db.bak

# Или скопировать volume
cp /var/lib/docker/volumes/bot_cursor_db_data/_data/coffee_menu.db ./backup/
```

Подробнее: [DEPLOY.md](DEPLOY.md)
