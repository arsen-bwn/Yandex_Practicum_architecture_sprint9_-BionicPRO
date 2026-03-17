"""
Reports API: выдача отчёта по пользователю из витрины OLAP (ClickHouse).
Доступ только к своему отчёту (по email из JWT Keycloak).
"""
import os
from typing import Optional

import clickhouse_connect
import jwt
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

app = FastAPI(title="Reports API", description="Отчёты по телеметрии протезов из OLAP")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3002", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

security = HTTPBearer(auto_error=False)

KEYCLOAK_URL = os.environ.get("KEYCLOAK_URL", "http://keycloak:8080")
KEYCLOAK_REALM = os.environ.get("KEYCLOAK_REALM", "reports-realm")
OLAP_HOST = os.environ.get("OLAP_DB_HOST", "olap_db")
OLAP_PORT = int(os.environ.get("OLAP_DB_PORT", "8123"))

JWKS_URI = f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/certs"


def verify_token(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> dict:
    """Проверить JWT через Keycloak JWKS и вернуть payload. Иначе 401."""
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    token = credentials.credentials
    try:
        jwks_client = jwt.PyJWKClient(JWKS_URI)
        header = jwt.get_unverified_header(token)
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=[header.get("alg", "RS256")],
            options={"verify_aud": False},
        )
        return payload
    except jwt.PyJWKClientError as e:
        raise HTTPException(status_code=401, detail="Invalid token key")
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail="Invalid token")


def get_email_from_payload(payload: dict) -> str:
    """Email пользователя из JWT (доступ только к своему отчёту)."""
    email = payload.get("email")
    if not email:
        # fallback: preferred_username как идентификатор (если в витрине есть маппинг)
        email = payload.get("preferred_username", "")
    return (email or "").strip()


@app.get("/reports")
def get_reports(payload: dict = Depends(verify_token)):
    """
    Вернуть отчёт по текущему пользователю из витрины OLAP.
    Данные доступны только за периоды, уже обработанные Airflow.
    """
    email = get_email_from_payload(payload)
    if not email:
        raise HTTPException(status_code=403, detail="User email not found in token")

    try:
        client = clickhouse_connect.get_client(
            host=OLAP_HOST,
            port=OLAP_PORT,
        )
        # Запрос только по email текущего пользователя — доступ только к своему отчёту
        query = """
        SELECT user_id, email, customer_name, country, period_start, total_signals, avg_amplitude, max_amplitude, prosthesis_types
        FROM reports_mart
        WHERE email = %(email)s
        ORDER BY period_start DESC
        """
        result = client.query(query, parameters={"email": email})
        rows = result.result_rows
        column_names = result.column_names
    except Exception as e:
        # Таблица может ещё не существовать или данных нет (Airflow не успел обработать)
        if "reports_mart" in str(e) or "Unknown table" in str(e):
            return {
                "message": "Данные отчёта ещё не подготовлены. Витрина обновляется по расписанию (Airflow).",
                "reports": [],
            }
        raise HTTPException(status_code=503, detail="OLAP unavailable")

    reports = []
    for row in rows:
        reports.append({
            "user_id": row[0],
            "email": row[1],
            "customer_name": row[2],
            "country": row[3],
            "period_start": str(row[4]) if row[4] else None,
            "total_signals": row[5],
            "avg_amplitude": float(row[6]) if row[6] is not None else None,
            "max_amplitude": float(row[7]) if row[7] is not None else None,
            "prosthesis_types": row[8],
        })

    if not reports:
        return {
            "message": "За выбранный период данных по вашему протезу ещё нет. Отчёт формируется по расписанию.",
            "reports": [],
        }

    return {"reports": reports}
