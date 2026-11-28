# Локальная разработка

Нужны Python 3.12, Node.js 22 и PostgreSQL 16. Токен MAX и ключи ЮKassa не нужны.

## База

```bash
sudo -u postgres psql -c "CREATE USER taro WITH PASSWORD 'taro' SUPERUSER;"
sudo -u postgres psql -c "CREATE DATABASE taro OWNER taro;"
```

Если роль уже есть, команды можно пропустить.

## Настройка

```bash
cp .env.example .env
```

Для локальной работы оставьте:

- `APP_ENV=development`
- `DEV_MODE=true`
- `PAYMENT_PROVIDER=mock`

`DEV_MODE` включает тестового пользователя, тестовый вход и тестовую оплату. При `APP_ENV=production` процесс не запустится, если тестовый вход или mock-оплата включены.

## Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

При первом старте применятся таблицы и загрузятся демонстрационные колоды. Картинки появятся в каталоге `media/`.

Проверка: http://127.0.0.1:8000/api/v1/health → `{"status":"ok"}`.

## Мини-приложение

```bash
cd frontend
npm install
npm run dev
```

Откройте http://127.0.0.1:5173 . Приложение само войдёт тестовым пользователем и начислит 2 расклада. Повторный вход подарок не повторяет.

Панель: http://127.0.0.1:5173/admin .

Тестовая покупка ведёт на страницу «Песочница». После подтверждения расклады появляются в профиле. Деньги не списываются.

## Тесты

```bash
cd backend && .venv/bin/python -m pytest
cd frontend && npx playwright test
```

Подробности — в [TESTING.md](TESTING.md).

## Что не делать локально

Не выключайте проверку TLS, чтобы «заработал» MAX. Для `platform-api2.max.ru` нужен корень Минцифры из `certs/russian_trusted_root_ca.pem`. Отпечаток SHA-256: `D2:6D:2D:02:31:B7:C3:9F:92:CC:73:85:12:BA:54:10:35:19:E4:40:5D:68:B5:BD:70:3E:97:88:CA:8E:CF:31`.
