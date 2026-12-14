from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv


@dataclass(frozen=True)
class DatabaseConfig:
    server: str = ""
    port: str = "1433"
    name: str = ""
    driver: str = "ODBC Driver 18 for SQL Server"
    encrypt: str = "yes"
    trust_server_certificate: str = "no"


@dataclass(frozen=True)
class AppConfig:
    data_source: str
    database: DatabaseConfig


def load_config() -> AppConfig:
    load_dotenv(Path.cwd() / ".env")

    data_source = os.getenv(
        "APP_DATA_SOURCE", "mock"
    ).strip().lower()

    if data_source not in {"mock", "mssql"}:
        raise ValueError(
            "APP_DATA_SOURCE должен быть mock или mssql"
        )

    return AppConfig(
        data_source=data_source,
        database=DatabaseConfig(
            server=os.getenv("DB_SERVER", ""),
            port=os.getenv("DB_PORT", "1433"),
            name=os.getenv("DB_NAME", ""),
            driver=os.getenv(
                "DB_DRIVER",
                "ODBC Driver 18 for SQL Server"
            ),
            encrypt=os.getenv("DB_ENCRYPT", "yes"),
            trust_server_certificate=os.getenv(
                "DB_TRUST_SERVER_CERTIFICATE", "no"
            ),
        ),
    )