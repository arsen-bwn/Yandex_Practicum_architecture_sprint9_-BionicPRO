# Задание 2. Сервис отчётов

## Задача 1. Архитектура решения

Файл **`Task2_Reports_Architecture.drawio.xml`** (в корне проекта) — диаграмма архитектуры подготовки и получения отчётов:

- **Пользователь** → **Фронтенд** (запрос отчёта с Bearer JWT).
- **Фронтенд** → **Reports API** (`GET /reports`) → **OLAP (ClickHouse)** — чтение витрины `reports_mart` по email из JWT (только свой отчёт).
- **Apache Airflow** (ETL по расписанию): извлечение клиентов из **CRM DB (PostgreSQL)**, агрегация телеметрии из **ClickHouse** (`emg_sensor_data`), загрузка витрины **reports_mart** в OLAP.

Отчёт отдаётся из уже подготовленной витрины, без тяжёлых вычислений в реальном времени. Данные доступны только за периоды, которые уже обработаны Airflow.

---

## Задача 2. Airflow DAG

- **Файл DAG:** `src/airflow/dags/reports_etl_dag.py`
- **Расписание:** ежедневно в 02:00 (`schedule_interval="0 2 * * *"`).
- **Шаги ETL:**
  1. Извлечение клиентов из CRM (PostgreSQL): `customers` (id, name, email, country).
  2. Агрегация телеметрии из ClickHouse за последние 90 дней по месяцам: `user_id`, `period_start`, `total_signals`, `avg_amplitude`, `max_amplitude`, `prosthesis_types`.
  3. Создание таблицы `reports_mart` в ClickHouse (если нет), очистка, вставка объединённых данных (клиент + агрегаты по user_id).

**Витрина `reports_mart`:**  
`user_id`, `email`, `customer_name`, `country`, `period_start`, `total_signals`, `avg_amplitude`, `max_amplitude`, `prosthesis_types` — порядок по `(email, period_start)` для быстрого доступа по пользователю.

**Запуск Airflow:** в составе `docker compose up` (сервисы `airflow-db`, `airflow`). Веб-интерфейс: http://localhost:8081 (логин/пароль: admin/admin). DAG можно запустить вручную или дождаться расписания.

**Однократная загрузка витрины (без ожидания расписания):** из каталога `src` выполнить:
```bash
docker compose run --rm airflow python /scripts/fill_reports_mart.py
```
После этого в приложении (http://localhost:3002) под пользователем **prothetic1** / **prothetic123** (email paige.gonzales@example.com) кнопка «Получить отчёт» вернёт данные.

---

## Задача 3. Бэкенд API

- **Стек:** FastAPI (Python), uvicorn.
- **Путь:** `src/reports-api/` (Dockerfile, `main.py`, `requirements.txt`).
- **Эндпоинт:** `GET /reports` — возвращает отчёт по текущему пользователю из витрины OLAP. Чтение только из ClickHouse (`reports_mart`), без сложных вычислений на лету.
- **Аутентификация:** JWT в заголовке `Authorization: Bearer <token>`. Проверка подписи через Keycloak JWKS (`/realms/reports-realm/protocol/openid-connect/certs`).

---

## Задача 4. Ограничение доступа

- Доступ к отчёту только по **своему** пользователю: из JWT берётся `email` (или `preferred_username`), запрос в ClickHouse выполняется с условием `WHERE email = %(email)s`. Идентификатор пользователя не передаётся в запросе — только из токена.
- Неавторизованный запрос (нет или невалидный Bearer) — ответ **401**.

---

## Задача 5. UI

- На странице отчётов (**ReportPage**) кнопка **«Получить отчёт»** вызывает `GET /reports` с заголовком `Authorization: Bearer <token>` (токен Keycloak).
- Отображаются таблица по периодам (period_start, total_signals, avg_amplitude, max_amplitude, prosthesis_types) и сообщения об ошибках или об отсутствии данных за обработанные периоды.


## Соответствие пользователя и данных

Для проверки: пользователь Keycloak **prothetic1** привязан к email **paige.gonzales@example.com** (клиент CRM с id=2; в телеметрии есть `user_id=2`). После запуска DAG отчёт для prothetic1 будет содержать данные по этому клиенту.
