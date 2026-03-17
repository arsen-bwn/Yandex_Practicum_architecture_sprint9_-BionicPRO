"""
ETL DAG: извлечение данных из CRM, агрегация телеметрии из OLAP (ClickHouse),
формирование витрины reports_mart для сервиса отчётов.
Запуск по расписанию: ежедневно в 02:00.
"""
from datetime import datetime, timedelta
import urllib.parse
import urllib.request
import json
import os

from airflow import DAG
from airflow.operators.python import PythonOperator


def _get_crm_customers():
    """Извлечь клиентов из CRM (PostgreSQL)."""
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
    """Агрегация телеметрии по user_id из ClickHouse (за последний обработанный период)."""
    host = os.environ.get("OLAP_DB_HOST", "olap_db")
    port = os.environ.get("OLAP_DB_PORT", "8123")
    # Агрегируем по user_id за последние 90 дней по месяцам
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
    """Создать таблицу reports_mart в ClickHouse, если её нет."""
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


def _load_mart(**context):
    """Объединить данные CRM и телеметрии, загрузить в витрину."""
    host = os.environ.get("OLAP_DB_HOST", "olap_db")
    port = os.environ.get("OLAP_DB_PORT", "8123")

    customers = _get_crm_customers()
    customer_by_id = {c["user_id"]: c for c in customers}

    aggregates = _get_telemetry_aggregates_from_clickhouse()

    _ensure_mart_table(host, port)

    # Очищаем витрину и загружаем заново (полная перезагрузка за период)
    try:
        url = f"http://{host}:{port}/"
        with urllib.request.urlopen(urllib.request.Request(url, data=b"TRUNCATE TABLE IF EXISTS default.reports_mart", method="POST"), timeout=30) as resp:
            resp.read()
    except Exception:
        pass  # таблица могла быть пустой

    def esc(s: str) -> str:
        return (s or "").replace("\\", "\\\\").replace("'", "\\'")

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

    return len(aggregates)


default_args = {
    "owner": "airflow",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
}

with DAG(
    dag_id="reports_etl_dag",
    default_args=default_args,
    description="ETL: CRM + телеметрия → витрина reports_mart в OLAP",
    schedule_interval="0 2 * * *",  # ежедневно в 02:00
    start_date=datetime(2025, 1, 1),
    catchup=False,
    tags=["reports", "etl", "bionicpro"],
) as dag:
    load_mart = PythonOperator(
        task_id="load_reports_mart",
        python_callable=_load_mart,
    )
