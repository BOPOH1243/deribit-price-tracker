# Deribit Price Tracker

Сервис раз в минуту получает индексные цены BTC/USD и ETH/USD из Deribit, сохраняет историю в PostgreSQL и предоставляет её через REST API на FastAPI.

## Стек

- Python 3.12
- FastAPI + Pydantic
- aiohttp для HTTP-клиента Deribit
- SQLAlchemy 2.0 (async) + asyncpg
- PostgreSQL
- Celery Worker + Celery Beat
- Redis как брокер и backend результатов Celery
- Alembic для миграций
- pytest + httpx для тестов
- Docker Compose

## Как устроен сбор котировок

Используется публичный метод Deribit API v2 `public/get_index_price`:

- `index_name=btc_usd` — индекс BTC/USD;
- `index_name=eth_usd` — индекс ETH/USD.

Официальная документация: <https://docs.deribit.com/api-reference/market-data/public-get_index_price>.

HTTP-запрос выполняется методом POST на `https://www.deribit.com/api/v2/public/get_index_price` с JSON-RPC 2.0 телом:

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "public/get_index_price",
  "params": {
    "index_name": "btc_usd"
  }
}
```

Сохраняется поле `result.index_price`. `estimated_delivery_price` не используется: оно не является требуемой индексной ценой.

У этого метода в успешном ответе нет временной метки котировки. Поэтому `timestamp` — UNIX timestamp в секундах, сформированный приложением в момент фиксации полученного значения, а не timestamp, предоставленный биржей.

Celery Beat ставит `app.tasks.prices.collect_prices` в очередь раз в 60 секунд. Worker запрашивает BTC и ETH параллельно. Если один индекс временно недоступен, второй всё равно будет сохранён. Если оба запроса завершились ошибкой, задача завершается ошибкой и использует retry с ограниченным экспоненциальным backoff.

## Быстрый запуск через Docker Compose

Нужны Docker Engine и Docker Compose plugin.

```bash
cp .env.example .env
docker compose up --build -d
```

При старте контейнера API выполняется `alembic upgrade head`, после чего запускается Uvicorn. Worker и Beat ждут, пока API пройдёт healthcheck. Первая плановая задача будет отправлена Beat по его 60-секундному расписанию.

Проверить состояние контейнеров:

```bash
docker compose ps
docker compose logs -f api worker beat
```

API будет доступно по адресу <http://localhost:8000>, Swagger UI — <http://localhost:8000/docs>, ReDoc — <http://localhost:8000/redoc>.

Остановить сервисы, сохранив данные PostgreSQL и Redis:

```bash
docker compose down
```

Удалить также volumes с данными:

```bash
docker compose down -v
```

### Сервисы Compose

| Сервис | Назначение |
|---|---|
| `api` | FastAPI и применение миграций при старте |
| `worker` | Исполнение задач Celery |
| `beat` | Периодическая постановка задачи сбора в очередь |
| `db` | PostgreSQL |
| `redis` | Брокер и backend результатов Celery |

Worker и Beat запускаются отдельными контейнерами из того же Docker-образа, что и API. Это разделяет жизненные циклы HTTP-сервера, фонового исполнителя и планировщика. В production должен работать ровно один экземпляр Beat для данного расписания: несколько планировщиков создадут дублирующие запуски.

## Конфигурация

Настройки читаются из переменных окружения. Для локального запуска можно скопировать `.env.example` в `.env`.

| Переменная | Назначение | Значение по умолчанию |
|---|---|---|
| `APP_NAME` | Название приложения | `Deribit Price Tracker` |
| `DATABASE_URL` | Async URL PostgreSQL | локальная БД `deribit_prices` |
| `REDIS_URL` | Celery broker | `redis://localhost:6379/0` |
| `CELERY_RESULT_BACKEND` | Хранилище результатов | `redis://localhost:6379/1` |
| `DERIBIT_API_URL` | Базовый URL API Deribit | `https://www.deribit.com/api/v2` |
| `DERIBIT_TIMEOUT_SECONDS` | Таймаут HTTP-запроса | `10` |
| `API_PREFIX` | Префикс REST API | `/api/v1` |
| `POSTGRES_PASSWORD` | Пароль PostgreSQL в Compose | `deribit` |
| `API_PORT` | Порт API на хосте | `8000` |

Для публичных методов получения индексных цен ключ Deribit не нужен.

## REST API

Все три бизнес-метода — GET и требуют query-параметр `ticker`. Допустимые значения: `BTC_USD`, `ETH_USD`.

### 1. Получить сохранённые значения по тикеру

```http
GET /api/v1/prices?ticker=BTC_USD
```

Поддерживаются `limit` и `offset`:

```http
GET /api/v1/prices?ticker=BTC_USD&limit=50&offset=0
```

По умолчанию возвращается до 100 записей, максимум за один запрос — 1000. Сортировка — от новых записей к старым. Для последовательного чтения всей истории используйте пагинацию через `offset`.

### 2. Получить последнюю цену

```http
GET /api/v1/prices/latest?ticker=ETH_USD
```

Если для тикера ещё нет записей, возвращается `404 Not Found`.

### 3. Получить историю с фильтром по дате

`date_from` и `date_to` — UNIX timestamp в секундах. Границы интервала включительные. Можно передать обе границы или только одну:

```http
GET /api/v1/prices/history?ticker=BTC_USD&date_from=1796000000&date_to=1796100000
GET /api/v1/prices/history?ticker=BTC_USD&date_from=1796000000
GET /api/v1/prices/history?ticker=BTC_USD&date_to=1796100000
```

Нужно передать хотя бы одну границу. Если `date_from > date_to`, API возвращает `422 Unprocessable Entity`. История также поддерживает `limit` и `offset`.

### Формат ответа

```json
{
  "id": 42,
  "ticker": "BTC_USD",
  "price": 91234.12,
  "timestamp": 1796050800
}
```

Исторические методы возвращают массив таких объектов. В PostgreSQL цена хранится как `NUMERIC(30, 12)`; в JSON отдается числовое значение.

### Примеры curl

```bash
curl "http://localhost:8000/api/v1/prices?ticker=BTC_USD"
curl "http://localhost:8000/api/v1/prices/latest?ticker=ETH_USD"
curl "http://localhost:8000/api/v1/prices/history?ticker=BTC_USD&date_from=1796000000&date_to=1796100000"
```

## Локальный запуск без Docker

Нужны Python 3.12+, доступный PostgreSQL и Redis.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\\Scripts\\activate
pip install -r requirements-dev.txt
cp .env.example .env
```

Перед запуском проверьте `DATABASE_URL`, `REDIS_URL` и `CELERY_RESULT_BACKEND` в `.env`: при локальном запуске адреса контейнеров `db` и `redis` обычно нужно заменить на `localhost`.

```bash
alembic upgrade head
uvicorn app.main:app --reload
```

В отдельных терминалах:

```bash
celery -A app.celery_app:celery_app worker --loglevel=INFO --concurrency=1
celery -A app.celery_app:celery_app beat --loglevel=INFO
```

Не запускайте несколько Beat для одного расписания.

## Миграции

Применить миграции:

```bash
alembic upgrade head
```

Создать новую миграцию после изменения моделей:

```bash
alembic revision --autogenerate -m "describe schema change"
```

Откатить последнюю миграцию:

```bash
alembic downgrade -1
```

## Тестирование

Тесты не обращаются к реальной бирже и не требуют работающих PostgreSQL или Redis. Клиент Deribit тестируется на изолированных HTTP-ответах, API — с подменённым сервисным слоем, а repository — с мокированной async-сессией SQLAlchemy.

```bash
pip install -r requirements-dev.txt
pytest -q
```

Покрыты:

- формирование JSON-RPC запроса Deribit;
- разбор успешного ответа, JSON-RPC ошибки, сетевой ошибки и некорректной цены;
- параллельный сбор BTC/ETH и частичный отказ одного индекса;
- получение списка, пагинация и обязательность `ticker`;
- получение последней цены и `404` при отсутствии данных;
- фильтрация истории, односторонние границы, обязательность фильтра и проверка диапазона дат;
- валидация неподдерживаемого тикера.

## Структура проекта

```text
app/
├── api/                 # HTTP endpoints и зависимости FastAPI
├── clients/             # HTTP-клиент Deribit
├── core/                # конфигурация
├── db/                  # SQLAlchemy-модели, подключение и зависимости БД
├── domain/              # доменные типы и тикеры
├── repositories/        # запросы к PostgreSQL
├── schemas/             # схемы ответов API
├── services/            # бизнес-логика чтения и сбора котировок
├── tasks/               # задачи Celery
├── celery_app.py        # конфигурация Celery и Beat
└── main.py              # фабрика и ASGI-приложение
alembic/                 # конфигурация и миграции БД
tests/                   # unit и API-тесты
Dockerfile
docker-compose.yml
```

## Публикация в GitLab

Проект содержит `.gitlab-ci.yml`: после загрузки в GitLab pipeline установит зависимости и запустит `pytest`. Чтобы опубликовать исходники в созданный пустой проект GitLab:

```bash
git init
git add .
git commit -m "Implement Deribit price tracker"
git branch -M main
git remote add origin <URL-вашего-GitLab-репозитория>
git push -u origin main
```

Перед production-развёртыванием замените демонстрационный пароль PostgreSQL из `.env.example` на длинный случайный пароль.

## Design decisions

1. **Используется индекс Deribit, а не цена сделки.** В задаче требуется `index price`, поэтому клиент обращается к `public/get_index_price` и сохраняет именно `result.index_price`. `last_price` относится к последней сделке конкретного инструмента и не является взаимозаменяемым значением.
2. **Имена биржевых индексов отделены от API-тикеров приложения.** В REST API используются читаемые `BTC_USD` / `ETH_USD`, а адаптер клиента переводит их в формат Deribit `btc_usd` / `eth_usd`.
3. **Время фиксируется приложением.** В ответе `public/get_index_price` нет timestamp котировки. Поэтому в БД сохраняется UNIX timestamp в секундах, снятый приложением сразу после получения конкретного ответа. Это timestamp наблюдения, а не биржевая временная метка.
4. **Деньги хранятся в `NUMERIC`.** Для колонки цены выбран `NUMERIC(30, 12)`, чтобы не накапливать погрешность двоичного `FLOAT` в хранилище. API сериализует значение в JSON number для удобства клиентов.
5. **Слой API не содержит SQL.** FastAPI route принимает и валидирует параметры, service координирует операцию, repository инкапсулирует запросы SQLAlchemy. Клиент биржи изолирован от БД и HTTP API.
6. **aiohttp-сессия переиспользуется в рамках одного цикла сбора.** BTC и ETH запрашиваются конкурентно через одну сессию; таймаут ограничивает зависание фоновой задачи.
7. **Частичный отказ не уничтожает успешные данные.** Если один индекс получен, а второй нет, успешная котировка сохраняется, а неуспешный тикер попадёт в лог. Если не получен ни один индекс, задача завершится ошибкой и Celery повторит её с backoff.
8. **Celery Beat отделён от Worker и API.** Beat только планирует задачу, Worker выполняет сетевые запросы и запись в БД, FastAPI обслуживает пользовательские запросы. В Compose это отдельные сервисы одного образа. Должен быть запущен только один Beat.
9. **История читается постранично.** Даже при сборе раз в минуту таблица будет постоянно расти. `limit`/`offset` защищают API от неограниченной выдачи, а индекс `(ticker, timestamp)` ускоряет типовые фильтры и сортировку.
10. **Миграции управляются Alembic.** Схема не создаётся автоматически при каждом старте приложения; Compose применяет версионируемые миграции перед запуском API.
11. **Тесты изолированы от внешних сервисов.** Клиент Deribit проверяется на подменённых HTTP-ответах, API — с подменённым сервисным слоем, а SQL-запросы репозитория — с мокированной асинхронной сессией SQLAlchemy. Это ускоряет тесты и делает их воспроизводимыми. Для проверки особенностей PostgreSQL перед production-развёртыванием желательно дополнительно прогонять интеграционные тесты на PostgreSQL.

## Ограничения и возможные улучшения

- `timestamp` отражает момент получения значения приложением. Если понадобится измерять задержку относительно биржевого времени, это следует проектировать отдельно.
- `offset`-пагинация подходит для тестового и умеренного объёма данных. Для очень больших исторических таблиц предпочтительнее keyset pagination по `(timestamp, id)`.
- Сейчас сохраняются только два заданных индекса. Добавление других тикеров потребует расширения enum и конфигурации сбора.
- В Compose предусмотрен один Beat. При горизонтальном масштабировании планировщика понадобится гарантировать единственность его экземпляра.
