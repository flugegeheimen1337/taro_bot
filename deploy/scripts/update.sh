#!/bin/sh
set -eu
git pull --ff-only
docker compose build
docker compose up -d
docker compose exec backend alembic upgrade head
echo "Обновление применено. Проверьте https://ваш-домен/api/v1/health"
