from __future__ import annotations

from copy import deepcopy
from typing import Any


Record = dict[str, Any]


class MockRepository:

    def __init__(self) -> None:
        self._data: dict[str, list[Record]] = {
            "employees": [
                {"id": 1, "name": "Иванов Иван Иванович", "role": "Директор", "status": "Действующий"},
                {"id": 2, "name": "Петров Сергей Александрович", "role": "Менеджер", "status": "Действующий"},
                {"id": 3, "name": "Сидорова Анна Викторовна", "role": "Фотограф", "status": "Действующий"},
                {"id": 4, "name": "Кузнецова Мария Сергеевна", "role": "Менеджер", "status": "Уволен"},
                {"id": 5, "name": "Смирнов Алексей Олегович", "role": "Фотограф", "status": "Уволен"},
            ],
            "clients": [
                {"id": 1, "name": "Анна", "phone": "+79161234567"},
                {"id": 2, "name": "Сергей", "phone": "+79261112233"},
                {"id": 26, "name": "Антон", "phone": "+79165920192"},
                {"id": 27, "name": "Полина", "phone": "+79361827495"},
                {"id": 30, "name": "Глеб", "phone": "+79268475910"},
                {"id": 33, "name": "Софья", "phone": "+79268473821"},
                {"id": 34, "name": "Кирилл", "phone": "+79157394820"},
                {"id": 35, "name": "Валерия", "phone": "+79153827465"},
                {"id": 3, "name": "Екатерина", "phone": "+79051567890"},
                {"id": 15, "name": "Дарья", "phone": "+79061829374"},
            ],
            "services": [
                {"id": 1, "name": "Печать фото 10x15 (глянец)", "price": 25.0},
                {"id": 2, "name": "Печать фото 15x20 (глянец)", "price": 60.0},
                {"id": 3, "name": "Печать фото A4 (матовая)", "price": 150.0},
                {"id": 9, "name": "Ламинирование A4", "price": 70.0},
                {"id": 12, "name": "Кружка с фотопечатью", "price": 450.0},
                {"id": 13, "name": "Магнит виниловый 10x15", "price": 200.0},
                {"id": 15, "name": "Футболка с фотопечатью", "price": 800.0},
                {"id": 18, "name": "Печать на холсте 30x40", "price": 1200.0},
            ],
            "materials": [
                {"id": 1, "name": "Фотобумага глянцевая 10x15", "stock": 800},
                {"id": 2, "name": "Фотобумага глянцевая 15x20", "stock": 500},
                {"id": 3, "name": "Фотобумага матовая A4", "stock": 300},
                {"id": 7, "name": "Картридж чёрный", "stock": 6},
                {"id": 11, "name": "Плёнка для ламинирования A4", "stock": 150},
                {"id": 14, "name": "Кружка-заготовка белая", "stock": 40},
                {"id": 16, "name": "Футболка-заготовка белая, M", "stock": 25},
                {"id": 20, "name": "Холст печатный 30x40", "stock": 15},
            ],
            "orders": [
                {"id": 28, "client_id": 26, "registrar_id": 2, "performer_id": 3, "date": "2026-04-30", "status": "В работе", "total": 1350.0},
                {"id": 29, "client_id": 27, "registrar_id": 2, "performer_id": 3, "date": "2026-05-03", "status": "Выполнен", "total": 1550.0},
                {"id": 33, "client_id": 30, "registrar_id": 2, "performer_id": 3, "date": "2026-05-12", "status": "Отменён", "total": 1200.0},
                {"id": 36, "client_id": 33, "registrar_id": 2, "performer_id": 3, "date": "2026-05-18", "status": "В работе", "total": 1000.0},
                {"id": 37, "client_id": 34, "registrar_id": 2, "performer_id": 3, "date": "2026-05-20", "status": "Принят", "total": 1600.0},
                {"id": 38, "client_id": 35, "registrar_id": 2, "performer_id": 3, "date": "2026-05-22", "status": "В работе", "total": 1000.0},
                {"id": 39, "client_id": 3, "registrar_id": 2, "performer_id": 3, "date": "2026-05-23", "status": "Принят", "total": 640.0},
                {"id": 40, "client_id": 15, "registrar_id": 2, "performer_id": 3, "date": "2026-05-24", "status": "Принят", "total": 650.0},
            ],
            "purchases": [
                {"id": 10, "material_id": 17, "employee_id": 2, "quantity": 100, "date": "2026-05-01", "status": "Выполнена"},
                {"id": 11, "material_id": 20, "employee_id": 2, "quantity": 20, "date": "2026-05-10", "status": "Отменена"},
                {"id": 12, "material_id": 6, "employee_id": 2, "quantity": 1000, "date": "2026-05-15", "status": "Создана"},
                {"id": 13, "material_id": 9, "employee_id": 2, "quantity": 5, "date": "2026-05-20", "status": "Создана"},
            ],
            "order_items": [
                {"id": 1, "order_id": 28, "service_id": 12, "quantity": 3, "price": 450.0},
                {"id": 2, "order_id": 29, "service_id": 2, "quantity": 20, "price": 60.0},
                {"id": 3, "order_id": 29, "service_id": 9, "quantity": 5, "price": 70.0},
                {"id": 4, "order_id": 37, "service_id": 15, "quantity": 2, "price": 800.0},
                {"id": 5, "order_id": 40, "service_id": 12, "quantity": 1, "price": 450.0},
                {"id": 6, "order_id": 40, "service_id": 13, "quantity": 1, "price": 200.0},
            ],
            "consumption": [
                {"id": 1, "service_id": 1, "material_id": 1, "quantity": 1},
                {"id": 2, "service_id": 2, "material_id": 2, "quantity": 1},
                {"id": 3, "service_id": 3, "material_id": 3, "quantity": 1},
                {"id": 4, "service_id": 9, "material_id": 11, "quantity": 1},
                {"id": 5, "service_id": 12, "material_id": 14, "quantity": 1},
                {"id": 6, "service_id": 18, "material_id": 20, "quantity": 1},
            ],
        }

    def list(self, entity: str) -> list[Record]:
        return deepcopy(self._data[entity])

    def get(self, entity: str, record_id: int) -> Record | None:
        return deepcopy(next((row for row in self._data[entity] if row["id"] == record_id), None))

    def save(self, entity: str, record: Record) -> Record:
        records = self._data[entity]
        if record.get("id"):
            index = next((i for i, row in enumerate(records) if row["id"] == record["id"]), None)
            if index is None:
                raise ValueError("Запись уже не существует")
            records[index] = deepcopy(record)
        else:
            record = deepcopy(record)
            record["id"] = max((row["id"] for row in records), default=0) + 1
            records.append(record)
        return deepcopy(record)

    def delete(self, entity: str, record_id: int) -> None:
        if entity in {"clients", "services", "materials", "employees", "orders"}:
            references = {
                "clients": (("orders", "client_id"),),
                "employees": (("orders", "registrar_id"), ("orders", "performer_id"), ("purchases", "employee_id")),
                "services": (("order_items", "service_id"), ("consumption", "service_id")),
                "materials": (("consumption", "material_id"), ("purchases", "material_id")),
                "orders": (("order_items", "order_id"),),
            }
            for referenced_entity, field in references[entity]:
                if any(row[field] == record_id for row in self._data[referenced_entity]):
                    raise ValueError("Запись связана с другими данными и не может быть удалена")
        self._data[entity] = [row for row in self._data[entity] if row["id"] != record_id]

    def delete_order_item(self, record_id: int) -> None:
        self.delete("order_items", record_id)

    def stats(self) -> dict[str, Any]:
        orders = self._data["orders"]
        completed = [order for order in orders if order["status"] == "Выполнен"]
        return {
            "orders": len(orders),
            "queue": len([order for order in orders if order["status"] in {"Принят", "В работе"}]),
            "clients": len(self._data["clients"]),
            "revenue": sum(order["total"] for order in completed),
            "low_stock": sum(1 for item in self._data["materials"] if item["stock"] < 20),
        }

    def labels(self, entity: str, field: str = "name") -> dict[int, str]:
        return {row["id"]: str(row[field]) for row in self._data[entity]}

    def database_metadata(self) -> dict[str, Any]:
        return {
            "server": "mssql-docker-sqlserver-1",
            "database": "Kapitonov_SR",
            "engine": "Microsoft SQL Server 2022",
            "api": "Mock-интерфейс",
            "tables": [
                ("Сотрудник", len(self._data["employees"])),
                ("Клиент", len(self._data["clients"])),
                ("Услуга", len(self._data["services"])),
                ("Расходный_материал", len(self._data["materials"])),
                ("Заказ", len(self._data["orders"])),
                ("Закупка", len(self._data["purchases"])),
                ("Состав_заказа", len(self._data["order_items"])),
                ("Норма_расхода", len(self._data["consumption"])),
            ],
            "views": [
                "v_Заказ_Подробно",
                "v_Очередь_заказов",
                "v_Материал_Остатки",
                "v_Клиент_Статистика",
                "v_Выручка_По_Услугам",
                "v_Сотрудник_Нагрузка",
                "v_Сотрудник_Действующие",
                "v_Состав_заказа_Подробно",
            ],
        }
