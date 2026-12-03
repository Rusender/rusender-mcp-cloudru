# RuSender MCP

<!-- Card texts (the "Для каталога" section) are shown to Cloud.ru users and need approval of the RuSender text owner. -->

## Для каталога

**RuSender** — сервис email-рассылок. MCP-сервер даёт AI-агенту доступ к аккаунту RuSender:

- списки, контакты и сегменты: создание, импорт, подписка и отписка;
- шаблоны писем, отправители и домены;
- рассылки: черновики, A/B-тесты, запуск по расписанию, пауза, статистика по открытиям, кликам и доменам;
- транзакционные письма и их история;
- вебхуки, переменные, файлы.

### Как получить API-ключ

1. Войдите в личный кабинет [RuSender](https://rusender.ru) или зарегистрируйтесь.
2. Создайте API-ключ в личном кабинете. Подробнее — в статье [«Возможности MCP RuSender»](https://rusender.ru/knowledge-base/email-service/vozmozhnosti-mcp-rusender/).
3. Укажите ключ в поле `API_KEY` при запуске сервера.

Агенту доступны только те действия, которые разрешены ключу.

## Как устроен сервер

Сервер — тонкий слой перед MCP-сервером RuSender (`https://mcp.rusender.ru/mcp`). Каждый инструмент проверяет
аргументы и пересылает вызов в RuSender с API-ключом пользователя; данные на стороне сервера не хранятся.

- Транспорт — Streamable HTTP без сессий (`stateless_http`), эндпоинт `/mcp`, порт из `PORT`.
- Ключ берётся из `API_KEY`, а если переменная не задана — из заголовка `Authorization: Bearer <ключ>` запроса.
- `/health` — проверка живости, `/metrics` — метрики Prometheus.
- Трейсы OpenTelemetry уходят на `OTEL_ENDPOINT` (OTLP/HTTP), если он задан и `ENABLE_MONITORING` не выключен.
- Логи — в stdout: инструмент, результат, длительность.

### Структура

```
server.py              запуск: трейсинг, /health, /metrics, streamable-http
mcp_instance.py        экземпляр FastMCP
instructions.py        инструкции и версия сервера RuSender (генерируется)
tools/<агрегат>.py     инструменты по разделам API: campaigns, contacts, lists, ... (генерируются)
tools/utils.py         forward(): пересылка вызова, ошибки, трейсы, метрики
middleware/            отбрасывание null-аргументов
metrics.py, tracing.py
scripts/codegen.py     генератор инструментов
mcp_tools.json         снимок списка инструментов RuSender (генерируется)
mcp-server-catalog.yaml карточка каталога (генерируется из scripts/catalog_base.yaml)
```

## Переменные окружения

| Переменная | Обязательна | По умолчанию | Описание |
|---|---|---|---|
| `API_KEY` | да* | — | API-ключ RuSender. *Не нужен, если клиент передаёт ключ в `Authorization` |
| `RUSENDER_MCP_URL` | нет | `https://mcp.rusender.ru/mcp` | Адрес MCP-сервера RuSender |
| `TIMEOUT` | нет | `60` | Таймаут запроса к RuSender, секунд |
| `PORT` | нет | `8000` | Порт сервера |
| `HOST` | нет | `0.0.0.0` | Адрес сервера |
| `LOG_LEVEL` | нет | `INFO` | Уровень логирования |
| `OTEL_ENDPOINT` | нет | — | OTLP/HTTP-коллектор трейсов |
| `OTEL_SERVICE_NAME` | нет | `rusender-mcp` | Имя сервиса в трейсах |
| `ENABLE_MONITORING` | нет | `true` | Выключает отправку трейсов |

## Запуск

Требуется Python 3.14 и [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env   # заполнить API_KEY
uv run python server.py
```

Docker:

```bash
docker build -t rusender-mcp .
docker run --rm -p 8000:8000 -e API_KEY=... rusender-mcp
```

## Обновление инструментов

Инструменты описываются на стороне RuSender. Когда там появляются новые или меняются существующие, файлы
`tools/*.py`, `instructions.py`, `mcp_tools.json` и `mcp-server-catalog.yaml` генерируются заново:

```bash
uv run python scripts/codegen.py   # key from RUSENDER_API_KEY or .env
```

Ключ должен иметь все права: RuSender показывает только инструменты, доступные ключу. Если по сравнению с
`mcp_tools.json` какой-то инструмент пропал, генератор останавливается (обычно ключу не хватает права);
настоящее удаление подтверждается флагом `--allow-removed`. После генерации — просмотреть дифф, добавить
запись в `CHANGELOG.md`, поднять версию.

## Тесты

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

`test/test_integration.py` сверяет сгенерированные инструменты с живым сервером RuSender и запускается,
только если задан `RUSENDER_API_KEY`.

## Репозиторий и релизы

- Основной репозиторий — `usender/mcp-cloudru` на gitlab.ukit.space, изменения через MR в `main`.
- GitHub-репозиторий для Cloud.ru — push-зеркало: GitLab сам отправляет туда `main` и теги
  (Settings → Repository → Mirroring repositories, «Mirror only protected branches»). Правки прямо в GitHub
  затираются зеркалом: изменения от Cloud.ru принимаются issue или патчем в GitLab.
- Релиз — тег `vX.Y.Z` на `main` и запись в `CHANGELOG.md`; о значимых обновлениях сообщаем Cloud.ru.

## CI

- `lint`, `test`, `docker-build` (сборка образа без публикации) — на каждый push.
- `upstream-sync` — по ежедневному расписанию (CI/CD → Schedules) с переменной `RUSENDER_API_KEY` (ключ со
  всеми правами): падает, если инструменты на mcp.rusender.ru разошлись с `mcp_tools.json`. Тогда —
  `scripts/codegen.py`, MR, запись в CHANGELOG.

## Лицензия

[Apache License 2.0](LICENSE). Лицензия распространяется на код сервера; название и товарный знак RuSender ею не передаются,
а использование сервиса RuSender регулируется его собственными условиями.
