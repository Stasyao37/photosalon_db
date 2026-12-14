from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from .config import DatabaseConfig


class MssqlConnectionError(RuntimeError):
    pass


class MssqlDatabase:
    """Future pyodbc infrastructure; no SQL objects are defined here."""

    def __init__(self, config: DatabaseConfig) -> None:
        self.config = config

    def connection_string(self) -> str:
        port = f",{self.config.port}" if self.config.port else ""
        return (
            f"DRIVER={{{self.config.driver}}};"
            f"SERVER={self.config.server}{port};"
            f"DATABASE={self.config.name};"
            f"UID={self.config.user};"
            f"PWD={self.config.password};"
            f"Encrypt={self.config.encrypt};"
            f"TrustServerCertificate={self.config.trust_server_certificate};"
        )

    @contextmanager
    def connect(self) -> Iterator[object]:
        try:
            import pyodbc
        except ImportError as exc:
            raise MssqlConnectionError(
                "Драйвер pyodbc ещё не установлен или не настроен"
            ) from exc

        try:
            connection = pyodbc.connect(self.connection_string())
        except Exception as exc:
            raise MssqlConnectionError(f"Не удалось подключиться к SQL Server: {exc}") from exc
        try:
            yield connection
        finally:
            connection.close()
