# Боты кофейни: покупатель, бариста, админ. Один образ — все три бота.
FROM python:3.12-slim

WORKDIR /app

# Зависимости
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Код
COPY config.py database.py security.py init_db.py ./
COPY buyer_bot.py barista_bot.py admin_bot.py run_all_bots.py ./

# Переменные окружения задаются при запуске (docker-compose или хостинг).
# База SQLite: путь /data/coffee_menu.db (volume).
ENV DB_PATH=/data/coffee_menu.db

# Запуск всех ботов
CMD ["python", "-u", "run_all_bots.py"]
