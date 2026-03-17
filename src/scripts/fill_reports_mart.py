#!/usr/bin/env python3
"""
Однократная загрузка витрины reports_mart (без Airflow).
Запуск: из каталога src выполнить
  docker compose run --rm airflow python /scripts/fill_reports_mart.py
"""
import os
import urllib.parse
import urllib.request


def _get_crm_customers():
    import psycopg2
    conn = psycopg2.connect(
        host=os.environ.get("CRM_DB_HOST", "crm_db"),
        port=int(os.environ.get("CRM_DB_PORT", "5432")),
        dbname=os.environ.get("CRM_DB_NAME", "crm_db"),
        user=os.environ.get("CRM_DB_USER", "crm_user"),
        password=os.environ.get("CRM_DB_PASSWORD", "crm_password"),
    )
    cur = conn.cursor()
    cur.execute("SELECT id, name, email, country FROM customers")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [{"user_id": r[0], "name": r[1], "email": r[2] or "", "country": r[3] or ""} for r in rows]


def _get_telemetry_aggregates_from_clickhouse():
    host = os.environ.get("OLAP_DB_HOST", "olap_db")
    port = os.environ.get("OLAP_DB_PORT", "8123")
    # Берём все данные (телеметрия в CSV может быть за прошлый год)
    query = """
    SELECT
        user_id,
        formatDateTime(toStartOfMonth(signal_time), '%Y-%m-%d') AS period_start,
        count() AS total_signals,
        round(avg(signal_amplitude), 2) AS avg_amplitude,
        round(max(signal_amplitude), 2) AS max_amplitude,
        arrayStringConcat(groupArray(DISTINCT prosthesis_type), ',') AS prosthesis_types
    FROM emg_sensor_data
    GROUP BY user_id, period_start
    ORDER BY user_id, period_start
    """
    url = f"http://{host}:{port}/"
    req = urllib.request.Request(url, data=query.strip().encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read().decode()
    lines = [l for l in data.strip().split("\n") if l]
    result = []
    for line in lines:
        parts = line.split("\t")
        if len(parts) >= 6:
            result.append({
                "user_id": int(parts[0]),
                "period_start": parts[1],
                "total_signals": int(parts[2]),
                "avg_amplitude": float(parts[3]),
                "max_amplitude": float(parts[4]),
                "prosthesis_types": parts[5],
            })
    return result


def _ensure_mart_table(host, port):
    create_sql = (
        "CREATE TABLE IF NOT EXISTS default.reports_mart "
        "(user_id UInt32, email String, customer_name String, country String, "
        "period_start Date, total_signals UInt64, avg_amplitude Float64, max_amplitude Float64, prosthesis_types String) "
        "ENGINE = MergeTree() ORDER BY (email, period_start)"
    )
    url = f"http://{host}:{port}/"
    req = urllib.request.Request(url, data=create_sql.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        resp.read()


def main():
    host = os.environ.get("OLAP_DB_HOST", "olap_db")
    port = os.environ.get("OLAP_DB_PORT", "8123")

    print("Загрузка клиентов из CRM...")
    customers = _get_crm_customers()
    customer_by_id = {c["user_id"]: c for c in customers}
    print(f"  Найдено клиентов: {len(customers)}")

    print("Агрегация телеметрии из ClickHouse...")
    aggregates = _get_telemetry_aggregates_from_clickhouse()
    print(f"  Записей агрегатов: {len(aggregates)}")

    print("Создание таблицы reports_mart...")
    _ensure_mart_table(host, port)

    print("Очистка витрины...")
    try:
        url = f"http://{host}:{port}/"
        with urllib.request.urlopen(urllib.request.Request(url, data=b"TRUNCATE TABLE IF EXISTS default.reports_mart", method="POST"), timeout=30) as resp:
            resp.read()
    except Exception:
        pass

    def esc(s: str) -> str:
        return (s or "").replace("\\", "\\\\").replace("'", "\\'")

    inserted = 0
    for ag in aggregates:
        c = customer_by_id.get(ag["user_id"])
        if not c:
            continue
        email = esc(c["email"])
        name = esc(c["name"])
        country = esc(c["country"])
        pt = esc(str(ag.get("prosthesis_types", "")))
        insert_sql = (
            f"INSERT INTO default.reports_mart (user_id, email, customer_name, country, period_start, total_signals, avg_amplitude, max_amplitude, prosthesis_types) "
            f"VALUES ({ag['user_id']}, '{email}', '{name}', '{country}', '{ag['period_start']}', {ag['total_signals']}, {ag['avg_amplitude']}, {ag['max_amplitude']}, '{pt}')"
        )
        url = f"http://{host}:{port}/"
        with urllib.request.urlopen(urllib.request.Request(url, data=insert_sql.encode(), method="POST"), timeout=30) as resp:
            resp.read()
        inserted += 1

    print(f"Загружено в витрину: {inserted} записей. Готово.")


if __name__ == "__main__":
    main()
