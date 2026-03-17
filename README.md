# BionicPRO — проектная работа, спринт 9


---

## Исходный код

**[src/](src/)** — приложение и инфраструктура:

- `frontend/` — SPA (React, Keycloak, отчёты)
- `reports-api/` — API отчётов (FastAPI, ClickHouse, JWT)
- `airflow/` — DAG ETL (CRM → витрина OLAP)
- `keycloak/` — конфигурация realm (PKCE, клиенты)
- `crm-db/`, `olap-db/` — инициализация БД
- `scripts/` — скрипт однократной загрузки витрины
- `docker-compose.yaml` — запуск всех сервисов

**Запуск:** из каталога `src` выполнить `docker compose up -d --build`.

---

## Задание 1 — безопасность SSO и архитектура

**[Task1/](Task1/)**

- Диаграмма C4: [Task1/BionicPRO_C4_model.drawio.xml](Task1/BionicPRO_C4_model.drawio.xml)
- Описание, развёртывание и тестирование: [Task1/README.md](Task1/README.md)
- PKCE: фронтенд ([src/frontend/src/App.tsx](src/frontend/src/App.tsx)), Keycloak ([src/keycloak/realm-export.json](src/keycloak/realm-export.json))

---

## Задание 2 — сервис отчётов

**[Task2/](Task2/)**

- Диаграмма архитектуры отчётов: [Task2/Reports_Architecture.drawio.xml](Task2/Reports_Architecture.drawio.xml)
- Описание и проверки: [Task2/README.md](Task2/README.md)
- Airflow DAG: [src/airflow/dags/reports_etl_dag.py](src/airflow/dags/reports_etl_dag.py)
- API отчётов: [src/reports-api/](src/reports-api/)
