from __future__ import annotations

from typing import Any

from ..database import MssqlDatabase
from ..repository import Record


class MssqlRepository:
    """Architectural placeholder. SQL object names are intentionally not invented."""

    def __init__(self, database: MssqlDatabase) -> None:
        self.database = database

    def check_connection(self) -> None:
        with self.database.connect():
            pass

    def list(self, entity: str) -> list[Record]:
        raise NotImplementedError("МSSQL-репозиторий ещё не реализован")

    def get(self, entity: str, record_id: int) -> Record | None:
        raise NotImplementedError("МSSQL-репозиторий ещё не реализован")

    def save(self, entity: str, record: Record) -> Record:
        raise NotImplementedError("МSSQL-репозиторий ещё не реализован")

    def delete(self, entity: str, record_id: int) -> None:
        raise NotImplementedError("МSSQL-репозиторий ещё не реализован")

    def delete_order_item(self, record_id: int) -> None:
        raise NotImplementedError("МSSQL-репозиторий ещё не реализован")

    def stats(self) -> dict[str, Any]:
        raise NotImplementedError("МSSQL-репозиторий ещё не реализован")

    def labels(self, entity: str, field: str = "name") -> dict[int, str]:
        raise NotImplementedError("МSSQL-репозиторий ещё не реализован")

    def database_metadata(self) -> dict[str, Any]:
        return {
            "server": self.database.config.server or "Не настроен",
            "database": self.database.config.name or "Не настроена",
            "engine": "Microsoft SQL Server",
            "api": "Прямое подключение Python",
        }
