from __future__ import annotations
import pyodbc

from .config import DatabaseConfig

pyodbc.pooling = False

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


    def _build_connection_string(self) -> str:
        return(
            f"DRIVER={{{self._config.driver}}};"
            f"SERVER={self._config.server},{self._config.port};"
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


        finally:
            connection.close()