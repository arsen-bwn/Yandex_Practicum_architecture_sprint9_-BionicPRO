## Задание 1 – краткое описание выполненных действий

1. **Усиление безопасности SSO (PKCE)**
   - В клиенте Keycloak `reports-frontend` (файл `src/keycloak/realm-export.json`) включён стандартный Authorization Code Flow, отключены Implicit Flow и Direct Access Grants, а также включён PKCE с методом `S256` через атрибут `pkce.code.challenge.method`.
   - Во фронтенде (файл `src/frontend/src/App.tsx`) для `keycloak-js` через `ReactKeycloakProvider` добавлены опции инициализации `pkceMethod: 'S256'`, что переводит существующую авторизацию на схему Code Grant + PKCE.

2. **Архитектурное решение для управления учётными данными**
   - В C4‑диаграмму [BionicPRO_C4_model.drawio.xml](/Task1/BionicPRO_C4_model.drawio.xml) добавлен контейнер `Auth Gateway / BFF` внутри системы BionicPRO как единая точка входа для фронтендов.
   - Добавлена внешняя система `IdP (Россия)`, с которой `Auth Gateway / BFF` взаимодействует по протоколу OAuth2/OIDC (Authorization Code + PKCE) и хранит access/refresh‑токены IdP только на сервере.
   - Архитектурно предполагается, что фронтенды (`Приложение для донастройки протеза`, `Интернет-магазин`) обращаются к API BionicPRO через `Auth Gateway / BFF`, получая только внутреннюю сессию/токен BionicPRO, без прямого доступа к токенам внешнего IdP.

---

## Развёртывание

**Требования:** установленные Docker и Docker Compose (или `docker compose` v2).

1. Перейти в каталог с композом:
   ```bash
   cd src
   ```

2. Запустить все сервисы (сборка образов при необходимости):
   ```bash
   docker compose up -d --build
   ```

3. Остановить и удалить контейнеры:
   ```bash
   docker compose down
   ```

**Сервисы и порты после запуска:**

| Сервис        | Порт  | Назначение                          |
|---------------|-------|-------------------------------------|
| frontend      | 3002  | Веб-приложение (вход, отчёты)      |
| keycloak      | 8080  | IdP (логин/логаут)                  |
| reports-api   | 8000  | API отчётов (заглушка)              |
| keycloak_db   | 5433  | БД Keycloak                          |
| crm_db        | 5444  | БД CRM                              |
| olap_db       | 8123  | ClickHouse HTTP                     |
| minio         | 9000, 9001 | Хранилище, консоль               |
| openldap      | 389, 636 | LDAP                               |

Фронтенд обращается к Keycloak через тот же origin (`http://localhost:3002`): nginx проксирует `/realms/`, `/themes/`, `/resources/`, `/js/` на Keycloak.

---

## Тестирование

1. **Проверка доступности**
   - Открыть в браузере: **http://localhost:3002** — должна загрузиться страница приложения.
   - Должен произойти редирект на страницу входа Keycloak по адресу `http://localhost:3002/realms/reports-realm/...` (стили и скрипты должны подгружаться).

2. **Авторизация (PKCE)**
   - На странице входа ввести учётные данные из realm (например, `prothetic1` / `prothetic123`).
   - После успешного входа — редирект обратно на `http://localhost:3002` и отображение экрана «Usage Reports».
   - В DevTools (Network) при первом входе должен быть запрос к `.../openid-connect/token` с параметрами `code` и `code_verifier` (PKCE), запрос идёт на origin `http://localhost:3002` (через прокси).

3. **Запрос отчёта**
   - Нажать «Download Report» на экране после входа.
   - Должен выполняться запрос `GET http://localhost:8000/reports` с заголовком `Authorization: Bearer <token>`.
   - Ответ от reports-api (заглушка): JSON с полем `reports: []` и сообщением о заглушке (без ошибки соединения).

**Учётные записи для входа (из `src/keycloak/realm-export.json`):**

| Логин      | Пароль      | Роль           |
|------------|-------------|----------------|
| user1      | password123 | user           |
| admin1     | admin123    | administrator  |
| prothetic1 | prothetic123| prothetic_user |

4. **Проверка контейнеров**
   ```bash
   cd src && docker compose ps
   ```
   Все перечисленные сервисы должны быть в состоянии `Up` (для olap_db — `healthy`).

