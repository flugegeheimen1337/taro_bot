#!/bin/sh
# Восстановление на остановленном приложении.
# Использование:
#   sh deploy/scripts/restore.sh backups/db-YYYYMMDD-HHMMSS.dump backups/media-YYYYMMDD-HHMMSS.tar.gz
set -eu
dump=${1:?укажите файл дампа}
media=${2:?укажите архив картинок}
docker compose stop backend web
docker compose exec -T db pg_restore --clean --if-exists --no-owner -U taro -d taro < "$dump"
docker compose run --rm -v "$PWD/$media":/restore.tar.gz:ro -v media:/media alpine \
  sh -c "rm -rf /media/* && tar -xzf /restore.tar.gz -C /media"
docker compose start backend web
echo "Восстановление завершено"
