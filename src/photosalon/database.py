from __future__ import annotations
import pyodbc

from .config import DatabaseConfig

pyodbc.pooling = False

def _odbc_value(value: str) -> str:
    return "{" + value.replace("}", "}}") + "}"

class Database:
    def __init__(
            self,
            config: DatabaseConfig,
            name: str,
            password: str
    ) -> None:
        self._config = config
        self._username = name
        self._password = password

    @property
    def config(self) -> DatabaseConfig:
        return self._config

    def _build_connection_string(self) -> str:
        return(
            f"DRIVER={_odbc_value(self._config.driver)};"
            f"SERVER={_odbc_value(f'{self._config.server},{self._config.port}')};"
            f"DATABASE={_odbc_value(self._config.name)};"
            f"UID={_odbc_value(self._username)};"
            f"PWD={_odbc_value(self._password)};"
            f"Encrypt={_odbc_value(self._config.encrypt)};"
            f"TrustServerCertificate={_odbc_value(self._config.trust_server_certificate)};"
        )

    def connect(self) -> pyodbc.Connection:
        return pyodbc.connect(
            self._build_connection_string(),
            autocommit=True,
            timeout=5
        )
    
    def query(
            self,
            sql: str,
            params: tuple = ()

    ) -> list[dict]:
        connection = self.connect()

        try:
            cursor = connection.cursor()
            try:
                cursor.execute(sql, params)
                if cursor.description is None:
                    return []
                columns = [column[0] for column in cursor.description]
                rows = cursor.fetchall()
                return [dict(zip(columns, row)) for row in rows]
            finally:
                cursor.close()
        finally:
            connection.close()
