from __future__ import annotations

from typing import Any

from ..database import Database
from ..repository import Record


class MssqlRepository:
    """Architectural placeholder. SQL object names are intentionally not invented."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def check_connection(self) -> None:
        connection = self.database.connect()
        connection.close()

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

    def get_current_employee(self) -> dict:
        rows = self.database.query("EXEC dbo.sp_Текущий_Сотрудник")

        if len(rows) != 1:
            raise ValueError("Не удалось получить профиль сотрудника")
        return rows[0]

    def database_metadata(self) -> dict[str, Any]:
        return {
            "server": self.database.config.server or "Не настроен",
            "database": self.database.config.name or "Не настроена",
            "engine": "Microsoft SQL Server",
            "api": "Прямое подключение Python",
        }
