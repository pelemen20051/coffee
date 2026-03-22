#!/bin/bash
# Скрипт деплоя на VPS (без Docker)
set -e

INSTALL_DIR="${1:-/opt/bot_cursor}"
cd "$INSTALL_DIR"

echo "Создаём venv..."
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

if [ ! -f .env ]; then
    cp .env.example .env
    echo "Создан .env — заполните токены: nano .env"
fi
chmod 600 .env

echo "Установка systemd-сервиса..."
sudo cp deploy/coffee-bots.service /etc/systemd/system/
sudo sed -i "s|/opt/bot_cursor|$INSTALL_DIR|g" /etc/systemd/system/coffee-bots.service
sudo systemctl daemon-reload
sudo systemctl enable coffee-bots

echo "Запуск: sudo systemctl start coffee-bots"
echo "Логи:   sudo journalctl -u coffee-bots -f"
