# Размещение ботов и базы данных на хостинге

## Защита от взлома

### Что уже сделано в проекте

1. **Секреты только в переменных окружения**
   - Токены ботов и платёжный токен не хранятся в коде.
   - Используется файл `.env` (не коммитится в git, см. `.gitignore`).
   - Пример переменных — в `.env.example`.

2. **Проверка конфигурации при старте**
   - Если не заданы обязательные переменные (`BOT_TOKEN`, `ADMIN_BOT_TOKEN`, `ADMIN_IDS` и т.д.), приложение не запускается и выводит список ошибок.

3. **Валидация ввода в админ-боте**
   - Модуль `security.py`: ограничение длины и проверка категорий, названий, объёма, цены.
   - Защита от слишком длинных или некорректных данных.

4. **База данных**
   - Все запросы к БД с параметрами (нет SQL-инъекций).
   - Путь к БД задаётся через `DB_PATH` (на хостинге лучше отдельный каталог/volume).

5. **Доступ к админ-боту**
   - Только пользователи из `ADMIN_IDS` могут управлять меню и стоп-листом.

### Рекомендации по безопасности

- **Не публикуйте `.env` и реальные токены** в репозитории и чатах.
- **Права на сервере**: каталог с `.env` и БД — только для пользователя, под которым запускаются боты (например `chmod 600 .env`).
- **Резервные копии БД**: регулярно копируйте `coffee_menu.db` (или тот путь, что в `DB_PATH`) на отдельный диск или в облако.
- При утечке токена — смените его в @BotFather и обновите переменные на хостинге.

---

## Размещение на хостинге

### Вариант 1: VPS (Ubuntu/Debian)

Подойдёт любой VPS (Timeweb, Selectel, DigitalOcean, Beget и т.п.) с Ubuntu 22.04 или аналогичным.

#### 1. Подключение к серверу

```bash
ssh root@IP_ВАШЕГО_СЕРВЕРА
```

#### 2. Установка Docker (если ещё нет)

```bash
apt update && apt install -y docker.io docker-compose-v2
systemctl enable docker --now
```

#### 3. Загрузка проекта на сервер

- Через git (если репозиторий приватный и без секретов):

```bash
cd /opt
git clone https://github.com/ВАШ_ЛОГИН/bot_cursor.git
cd bot_cursor
```

- Или скопируйте папку проекта через `scp`/rsync (без `.env` и без `*.db`):

```bash
scp -r /путь/к/bot_cursor root@IP_ВАШЕГО_СЕРВЕРА:/opt/bot_cursor
```

#### 4. Создание .env на сервере

```bash
cd /opt/bot_cursor
cp .env.example .env
nano .env
```

Заполните в `.env` все переменные из `.env.example` (токены от @BotFather, `BARISTA_ID`, `ADMIN_IDS` и т.д.). Для хостинга можно оставить:

```env
DB_PATH=/data/coffee_menu.db
```

Сохраните файл и ограничьте доступ:

```bash
chmod 600 .env
```

#### 5. Запуск через Docker Compose

```bash
docker compose up -d --build
```

Проверка логов:

```bash
docker compose logs -f
```

Бот должен написать в логах что-то вроде: «База данных инициализирована» и далее работа трёх ботов.

#### 6. Первый запуск БД (если нужно начальное меню)

Если нужно заполнить меню тестовыми позициями из `init_db.py`, один раз выполните (после первого запуска контейнера, чтобы создался volume):

```bash
docker compose run --rm bots python init_db.py
```

Либо заполните меню через админ-бота после запуска.

#### 7. Автозапуск при перезагрузке сервера

В `docker-compose.yml` уже указано `restart: unless-stopped`, поэтому контейнер будет подниматься после перезагрузки.

---

### Вариант 2: Railway / Render (PaaS)

На таких платформах обычно не используют локальные файлы для БД; они дают свою БД или временное хранилище.

- **Railway**: создайте проект, подключите репозиторий. В настройках проекта добавьте **Variables** (все переменные из `.env.example`). Для SQLite на Railway можно задать `DB_PATH=/data/coffee_menu.db` и подключить **Volume** к пути `/data`, чтобы БД сохранялась между деплоями. Сборка — по `Dockerfile` в корне репозитория.
- **Render**: создайте **Background Worker**, укажите репозиторий и команду запуска, например `python run_all_bots.py`. Переменные окружения задайте в панели Render. Учтите, что на бесплатном плане файловая система может очищаться — для постоянной БД лучше использовать их PostgreSQL или внешний хостинг БД.

Общий порядок:

1. Репозиторий без `.env` и без `*.db` (они в `.gitignore`).
2. В настройках сервиса/воркера добавить все переменные из `.env.example`.
3. Сборка по `Dockerfile`, команда запуска: `python run_all_bots.py`.
4. Для SQLite на Railway — создать Volume и задать `DB_PATH` в каталог этого volume (например `/data/coffee_menu.db`).

---

### Вариант 3: Запуск без Docker на VPS

Если Docker не используете:

```bash
cd /opt/bot_cursor
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env   # заполнить токены
chmod 600 .env
```

Запуск всех ботов:

```bash
python run_all_bots.py
```

Чтобы процесс не завершался при отключении SSH, используйте `screen` или `systemd`:

```bash
# Пример через screen
screen -S bots
source .venv/bin/activate
python run_all_bots.py
# Ctrl+A, D — отключиться; screen -r bots — вернуться
```

Или создайте unit systemd (файл `/etc/systemd/system/coffee-bots.service`):

```ini
[Unit]
Description=Coffee shop Telegram bots
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/bot_cursor
EnvironmentFile=/opt/bot_cursor/.env
ExecStart=/opt/bot_cursor/.venv/bin/python run_all_bots.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Далее:

```bash
systemctl daemon-reload
systemctl enable coffee-bots
systemctl start coffee-bots
systemctl status coffee-bots
```

---

## Резюме

| Действие | Где |
|----------|-----|
| Секреты (токены, ID) | Только в `.env`, не в коде |
| Проверка конфигурации | `config.check_config()` при старте |
| Валидация ввода админки | `security.py` + вызовы в `admin_bot.py` |
| Защита БД от инъекций | Параметризованные запросы в `database.py` |
| Запуск на VPS | Docker: `docker compose up -d --build` |
| Запуск без Docker | `python run_all_bots.py` в screen или systemd |
| Бэкап БД | Копировать файл из `DB_PATH` (например `/data/coffee_menu.db`) |

После выполнения шагов боты и база данных будут работать на выбранном хостинге с учётом описанных мер защиты.
