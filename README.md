# Турнирная таблица любительской лиги

Лабораторная работа № 6, тема 28. Серверное приложение для учёта команд и результатов матчей любительской спортивной лиги.

## Возможности

- добавление команд с проверкой уникальности названия без учёта регистра;
- регистрация результатов матчей и просмотр истории;
- автоматический расчёт сыгранных матчей, побед, ничьих, поражений, забитых и пропущенных мячей;
- начисление очков: 3 за победу, 1 за ничью и 0 за поражение;
- сортировка команд по очкам, разнице мячей, забитым мячам и названию;
- удаление ошибочно внесённого матча с автоматическим пересчётом таблицы;
- веб-интерфейс, REST API и интерактивная документация Swagger UI.

## Технологии

Python 3.12, FastAPI, SQLite, Pydantic, pytest, Docker, OpenAPI 3.1, Swagger UI, GitHub Actions, GitHub Pages и GitHub Container Registry.

## Локальный запуск

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Откройте http://127.0.0.1:8000. Веб-интерфейс позволяет добавлять команды и фиксировать результаты. Swagger UI доступен по адресу http://127.0.0.1:8000/docs, а JSON-схема API — http://127.0.0.1:8000/openapi.json.

SQLite-база создаётся автоматически в `data/league.db`. Чтобы изменить путь, задайте переменную окружения `DATABASE_PATH`.

## Автоматические тесты

```bash
python -m pytest -q
```

Тесты проверяют health endpoint, главную страницу, создание и получение команд, запрет пустых и повторяющихся названий (в том числе кириллических без учёта регистра), регистрацию матчей, валидацию участников и счёта, расчёт статистики и сортировку турнирной таблицы, удаление матча и обработку неизвестного идентификатора.

## Docker

```bash
docker build -t amateur-league .
docker run --rm -p 8000:8000 -v league-data:/app/data amateur-league
```

После запуска приложение доступно на http://localhost:8000. Именованный volume сохраняет базу данных между перезапусками контейнера. Контейнер запускает приложение от непривилегированного пользователя и содержит health check.

## GitHub Actions, GitHub Pages и GHCR

1. Репозиторий: https://github.com/Pytoonboss/amateur-league-tournament
2. Основная ветка — `main`.
3. В настройках репозитория откройте `Settings → Pages` и выберите `Source: GitHub Actions`.
4. Workflow `.github/workflows/ci-cd.yml` запускает `pytest` при создании Pull Request в `main`.
5. После успешного push в `main` workflow публикует каталог `docs/` в GitHub Pages и собирает Docker-образ в `ghcr.io`.
6. После первой публикации откройте пакет в `GitHub → Packages → amateur-league-tournament → Package settings → Change visibility` и установите `Public`. Это необходимо для скачивания образа без авторизации.
7. Скопируйте адрес GitHub Pages в поле `About → Website` на главной странице репозитория.

Адреса:

- Репозиторий: https://github.com/Pytoonboss/amateur-league-tournament
- Документация: https://pytoonboss.github.io/amateur-league-tournament/
- Docker-образ: `ghcr.io/pytoonboss/amateur-league-tournament:latest`

Владелец репозитория: `Pytoonboss`. Docker image публикуется в нижнем регистре, как требует формат имени контейнерного образа.

## API

Спецификация OpenAPI находится в `docs/openapi.yaml`. Swagger UI публикуется через GitHub Pages из `docs/index.html`.

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/api/teams` | Список команд |
| POST | `/api/teams` | Добавить команду |
| GET | `/api/matches` | Список матчей |
| POST | `/api/matches` | Записать результат |
| DELETE | `/api/matches/{match_id}` | Удалить матч |
| GET | `/api/standings` | Рассчитанная турнирная таблица |
| GET | `/health` | Проверка состояния сервиса |
