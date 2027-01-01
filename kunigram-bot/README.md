# KuniGram Bot (`+69 XXXXX` регистрация, Stars и Premium)

Telegram-бот для экосистемы **KuniGram** (`org.kuni.gram`):
- Выдаёт **1 бесплатный 5-значный номер** с кодом `+69` (`+69 00000`–`+69 99999`) на один Telegram-аккаунт.
- Принимает коды входа от `owpengram-server` по REST API и мгновенно доставляет их пользователю в Telegram.
- Продаёт **KuniGram Stars** и **KuniGram Premium** за **Telegram Stars (`XTR`)** с идемпотентной обработкой платежей **+ ручной выдачей через админ-панель**.
- Поддерживает deep-link переходы из Android-приложения:
  - `https://t.me/<BOT_USERNAME>?start=register` — сразу выдать/показать номер `+69 XXXXX`
  - `https://t.me/<BOT_USERNAME>?start=stars` — магазин Stars
  - `https://t.me/<BOT_USERNAME>?start=premium` — тарифы Premium

## Быстрый старт

### 1. Локально (Python 3.11+)
```bash
cd kunigram-bot
cp .env.example .env
# Заполни BOT_TOKEN, ADMIN_IDS и BRIDGE_API_SECRET
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m bot.main
```

### 2. Через Docker Compose
```bash
cd kunigram-bot
cp .env.example .env
docker compose up -d --build
```
По умолчанию Bridge API слушает `127.0.0.1:8081` (чтобы быть доступным только вашему серверу или reverse-proxy).

## Переменные окружения

| Переменная | Описание |
|---|---|
| `BOT_TOKEN` | Токен от `@BotFather` (обязательно) |
| `ADMIN_IDS` | Telegram ID админов через запятую |
| `DB_PATH` | Путь к SQLite-базе (по умолчанию `data/kunigram_bot.db`) |
| `BRIDGE_HOST` / `BRIDGE_PORT` | Адрес и порт входящего REST Bridge API |
| `BRIDGE_API_SECRET` | Секрет для заголовка `X-API-Key` или `Authorization: Bearer <secret>`. Если пуст — `/api/v1/*` возвращают `503`. |
| `SERVER_API_URL` | URL вашего `owpengram-server` для исходящего пуша событий. Если пуст — работает `StubServerAdapter`. |
| `SERVER_API_TOKEN` | Bearer-токен для исходящих запросов на `owpengram-server` |
| `SERVER_PUBLIC_ADDRESS` | Адрес сервера, показываемый пользователю в инструкции (`host:2398`) |
| `SUPPORT_USERNAME` | Контакт поддержки без `@` для ручных заявок |

## Команды

**Пользовательские:**
- `/start` (`register`, `stars`, `premium`) — меню / deep-link
- `/number` — получить бесплатный `+69 XXXXX` или посмотреть свой
- `/stars` — магазин KuniGram Stars
- `/premium` — тарифы KuniGram Premium
- `/profile` — баланс Stars, статус Premium, номер

**Админские (только для `ADMIN_IDS`):**
- `/admin`, `/stats` — сводка и кнопки управления
- `/orders` — список заявок на ручную выдачу с кнопками `✅` / `❌`
- `/lookup <+69XXXXX|tg_id>` — карточка пользователя
- `/grant_stars <+69XXXXX|tg_id> <кол-во>` — начислить Stars
- `/grant_premium <+69XXXXX|tg_id> <дни>` — выдать/продлить Premium
- `/revoke_premium <+69XXXXX|tg_id>` — снять Premium

## REST Bridge API (интеграция с `owpengram-server`)

Все эндпоинты кроме `/health` требуют заголовок `X-API-Key: <BRIDGE_API_SECRET>` (или `Authorization: Bearer <BRIDGE_API_SECRET>`).

### `GET /health`
```json
{ "ok": true, "issued_numbers": 42, "total_users": 50 }
```

### `GET /api/v1/numbers/{phone}`
Принимает `6912345` или `+69 12345`.
```json
{
  "phone": "6912345",
  "formatted": "+69 12345",
  "owner_tg_id": 123456789,
  "stars_balance": 250,
  "is_premium": true,
  "premium_until": "2027-01-22T20:00:00+00:00"
}
```

### `POST /api/v1/otp`
Вызывается сервером при `auth.sendCode` для номера `+69 XXXXX`. Бот отправляет код владельцу в Telegram.
```json
{ "phone": "+69 12345", "code": "48192", "expires_in": 300 }
```

### `POST /api/v1/orders/fulfill`
Подтверждает и исполняет pending-заказ со стороны бэкенда.
```json
{ "order_id": 7, "note": "confirmed by webhook" }
```

## Исходящий адаптер (`SERVER_API_URL`)
Когда поднимешь свой `owpengram-server`, реализуй на нём 3 эндпоинта (Bearer `SERVER_API_TOKEN`):
1. `POST /internal/kunigram/users` — `{ "tg_id": 123, "phone": "6912345" }`
2. `POST /internal/kunigram/stars` — `{ "tg_id": 123, "phone": "6912345", "delta": 100, "order_id": 7 }`
3. `POST /internal/kunigram/premium` — `{ "tg_id": 123, "phone": "6912345", "days": 30, "premium_until": "...", "order_id": 8 }`

Также в Android-клиенте укажи свой юзернейм бота в `TMessagesProj/src/main/java/org/telegram/owpengram/KuniGramConfig.java` (`BOT_USERNAME`).

## Тесты
```bash
pytest -q
```
