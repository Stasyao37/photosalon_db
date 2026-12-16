from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from ..database import Database
from ..repository import Record


class MssqlRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    # Авторизация и транспорт

    def check_connection(self) -> None:
        connection = self.database.connect()
        connection.close()

    def _one(self, sql: str, params: tuple = ()) -> Record:
        rows = self.database.query(sql, params)
        if len(rows) != 1:
            raise RuntimeError("Ожидалась одна строка результата SQL")
        return rows[0]

    def get_current_employee(self) -> Record:
        rows = self.database.query("EXEC dbo.sp_Текущий_Сотрудник")
        if len(rows) != 1:
            raise ValueError("Не удалось получить профиль сотрудника")
        return rows[0]

    # Чтение и формат данных интерфейса

    def get_services(self) -> list[Record]:
        return self.database.query(
            "SELECT ID_услуги, Наименование, Цена FROM dbo.Услуга ORDER BY ID_услуги"
        )

    def list(self, entity: str) -> list[Record]:
        queries = {
            "services": "SELECT ID_услуги AS id, Наименование AS name, Цена AS price FROM dbo.Услуга ORDER BY ID_услуги",
            "clients": "SELECT ID_клиента AS id, Имя AS name, Телефон AS phone FROM dbo.v_Клиент_Статистика ORDER BY ID_клиента",
            "employees": "SELECT ID_сотрудника AS id, ФИО AS name, Должность AS role, Статус_сотрудника AS status FROM dbo.Сотрудник ORDER BY ID_сотрудника",
            "materials": "SELECT ID_материала AS id, Наименование AS name, Остаток AS stock, Потребность_активных_заказов AS reserved, Свободный_остаток AS available, Ожидается_по_закупкам AS expected FROM dbo.v_Материал_Остатки ORDER BY ID_материала",
            "orders": "SELECT ID_заказа AS id, ID_клиента AS client_id, Клиент AS client_name, Телефон AS client_phone, Дата_заказа AS date, Статус AS status, Итоговая_сумма AS total, Менеджер AS registrar, Фотограф AS performer FROM dbo.v_Заказ_Подробно ORDER BY ID_заказа",
            "purchases": "SELECT ID_закупки AS id, ID_материала AS material_id, ID_сотрудника_оформ AS employee_id, Количество AS quantity, Дата_закупки AS date, Статус_закупки AS status FROM dbo.Закупка ORDER BY ID_закупки",
            "order_items": "SELECT ID_заказа AS order_id, ID_услуги AS service_id, Количество AS quantity, Цена_на_момент AS price FROM dbo.v_Состав_заказа_Подробно ORDER BY ID_заказа, ID_услуги",
            "consumption": "SELECT ID_услуги AS service_id, ID_материала AS material_id, Количество_расхода AS quantity FROM dbo.Норма_расхода ORDER BY ID_услуги, ID_материала",
        }
        if entity not in queries:
            raise ValueError("Неизвестная сущность")
        rows = self.database.query(queries[entity])
        # Составные ключи сохраняют идентичность строк между загрузками.
        if entity == "order_items":
            for row in rows:
                row["id"] = (row["order_id"], row["service_id"])
        if entity == "consumption":
            for row in rows:
                row["id"] = (row["service_id"], row["material_id"])
        return rows

    def get(self, entity: str, record_id: int | tuple[int, int]) -> Record | None:
        return next((row for row in self.list(entity) if row["id"] == record_id), None)

    def labels(self, entity: str, field: str = "name") -> dict:
        return {row["id"]: str(row[field]) for row in self.list(entity)}

    def get_order_queue(self) -> list[Record]:
        return self.database.query("SELECT * FROM dbo.v_Очередь_заказов")

    def get_order_items(self, order_id: int) -> list[Record]:
        return self.database.query(
            "SELECT * FROM dbo.v_Состав_заказа_Подробно WHERE ID_заказа = ?",
            (order_id,),
        )

    def get_material_stocks(self) -> list[Record]:
        return self.database.query("SELECT * FROM dbo.v_Материал_Остатки")

    def get_client_statistics(self) -> list[Record]:
        return self.database.query("SELECT * FROM dbo.v_Клиент_Статистика")

    def get_employee_workload(self) -> list[Record]:
        return self.database.query("SELECT * FROM dbo.v_Сотрудник_Нагрузка")

    def get_active_employees(self) -> list[Record]:
        return self.database.query("SELECT * FROM dbo.v_Сотрудник_Действующие")

    def get_service_materials(self, service_id: int) -> list[Record]:
        return self.database.query(
            "SELECT ID_материала, Количество_расхода FROM dbo.Норма_расхода WHERE ID_услуги = ?",
            (service_id,),
        )

    # Клиенты, склад и закупки

    def create_client(self, name: str, phone: str) -> Record:
        return self._one("EXEC dbo.sp_Создать_Клиента ?, ?", (name, phone))

    def update_client(self, client_id: int, name: str, phone: str) -> Record:
        return self._one("EXEC dbo.sp_Изменить_Клиента ?, ?, ?", (client_id, name, phone))

    def create_material(self, name: str) -> Record:
        return self._one("EXEC dbo.sp_Создать_Материал ?", (name,))

    def write_off_material(self, material_id: int, quantity: int) -> Record:
        return self._one("EXEC dbo.sp_Списать_Материал ?, ?", (material_id, quantity))

    def create_purchase(self, material_id: int, quantity: int) -> Record:
        return self._one("EXEC dbo.sp_Создать_Закупку ?, ?", (material_id, quantity))

    def update_purchase_status(self, purchase_id: int, status: str) -> Record:
        return self._one("EXEC dbo.sp_Изменить_Статус_Закупки ?, ?", (purchase_id, status))

    def generate_purchases(self, target_stock: int) -> list[Record]:
        return self.database.query("EXEC dbo.sp_Сформировать_Закупки ?", (target_stock,))

    # Заказы и табличные параметры

    @staticmethod
    def _tvp(type_name: str, rows: list[tuple], width: int) -> list:
        if not rows:
            raise ValueError("Перечень не должен быть пустым")
        normalized = [tuple(row) for row in rows]
        if any(len(row) != width for row in normalized):
            raise ValueError("Неверное число столбцов табличного параметра")
        if any(type(value) is not int or value <= 0 for row in normalized for value in row):
            raise ValueError("ID и количества должны быть положительными целыми числами")
        ids = [row[0] for row in normalized]
        if len(set(ids)) != len(ids):
            raise ValueError("Повторяющиеся ID в перечне")
        return [type_name, "dbo", *normalized]

    def create_order(self, client_id: int, items: list[tuple[int, int]]) -> Record:
        tvp = self._tvp("Тип_Состав_Заказа", items, 2)
        return self._one("{CALL dbo.sp_Создать_Заказ (?, ?)}", (client_id, tvp))

    def update_order_items(self, order_id: int, items: list[tuple[int, int]]) -> Record:
        tvp = self._tvp("Тип_Состав_Заказа", items, 2)
        return self._one("{CALL dbo.sp_Изменить_Состав_Заказа (?, ?)}", (order_id, tvp))

    def update_order_status(self, order_id: int, status: str) -> Record:
        return self._one("EXEC dbo.sp_Изменить_Статус_Заказа ?, ?", (order_id, status))

    def process_orders(self, order_ids: list[int], new_status: str) -> list[Record]:
        if new_status not in {"В работе", "Выполнен"}:
            raise ValueError("Недопустимый статус пакетной обработки")
        tvp = self._tvp("Тип_Список_Заказов", [(value,) for value in order_ids], 1)
        return self.database.query("{CALL dbo.sp_Обработать_Заказы (?, ?)}", (tvp, new_status))

    # Услуги и сотрудники

    def create_service(self, name: str, price: Decimal, materials: list[tuple[int, int]]) -> Record:
        tvp = self._tvp("Тип_Нормы_Расхода", materials, 2)
        return self._one("{CALL dbo.sp_Создать_Услугу (?, ?, ?)}", (name, price, tvp))

    def update_service_price(self, service_id: int, price: Decimal) -> Record:
        return self._one("EXEC dbo.sp_Изменить_Цену ?, ?", (service_id, price))

    def update_service_materials(self, service_id: int, materials: list[tuple[int, int]]) -> list[Record]:
        tvp = self._tvp("Тип_Нормы_Расхода", materials, 2)
        return self.database.query("{CALL dbo.sp_Изменить_Норму_Расхода (?, ?)}", (service_id, tvp))

    def hire_employee(self, full_name: str, role: str) -> Record:
        return self._one("EXEC dbo.sp_Нанять_Сотрудника ?, ?", (full_name, role))

    def replace_employee(self, employee_id: int, new_full_name: str) -> Record:
        return self._one("EXEC dbo.sp_Уволить_Сотрудника ?, ?", (employee_id, new_full_name))

    def issue_employee_token(self, employee_id: int) -> Record:
        return self._one(
            "SET NOCOUNT ON; DECLARE @Токен nvarchar(100); "
            "EXEC dbo.sp_Выдать_Токен @ID_сотрудника = ?, @Токен = @Токен OUTPUT; "
            "SELECT @Токен AS Токен;",
            (employee_id,),
        )

    def regenerate_employee_token(self, employee_id: int) -> Record:
        return self._one("EXEC dbo.sp_Перевыпустить_Токен ?", (employee_id,))

    # Функции и аналитика

    def get_order_cost(self, order_id: int) -> Decimal:
        return self._one("SELECT dbo.fn_Стоимость_Заказа(?) AS result", (order_id,))["result"]

    def has_materials(self, service_id: int, quantity: int) -> bool:
        return bool(self._one("SELECT dbo.fn_Хватает_Материалов(?, ?) AS result", (service_id, quantity))["result"])

    def get_order_requirements(self, order_id: int) -> list[Record]:
        return self.database.query("SELECT * FROM dbo.fn_Потребность_Заказа(?)", (order_id,))

    def get_client_history(self, client_id: int) -> list[Record]:
        return self.database.query("SELECT * FROM dbo.fn_История_Клиента(?)", (client_id,))

    def get_revenue(self, start: date, end: date) -> Decimal | None:
        return self._one("SELECT dbo.fn_Выручка_За_Период(?, ?) AS result", (start, end))["result"]

    def get_service_popularity(self, start: date, end: date) -> list[Record]:
        return self.database.query("SELECT * FROM dbo.fn_Популярность_Услуг(?, ?)", (start, end))

    def get_service_revenue(self) -> list[Record]:
        return self.database.query("SELECT * FROM dbo.v_Выручка_По_Услугам")

    def get_revenue_trend(self, start: date, end: date, grouping: str = "day") -> list[Record]:
        periods = {
            "day": "Дата_заказа",
            "week": "DATEADD(day, -((DATEDIFF(day, CONVERT(date, '19000101'), Дата_заказа) % 7 + 7) % 7), Дата_заказа)",
            "month": "DATEFROMPARTS(YEAR(Дата_заказа), MONTH(Дата_заказа), 1)",
            "year": "DATEFROMPARTS(YEAR(Дата_заказа), 1, 1)",
        }
        if grouping not in periods:
            raise ValueError("Неизвестная группировка выручки")
        period = periods[grouping]
        return self.database.query(
            f"SELECT {period} AS date, SUM(Итоговая_сумма) AS revenue "
            "FROM dbo.v_Заказ_Подробно WHERE Статус = N'Выполнен' "
            f"AND Дата_заказа BETWEEN ? AND ? GROUP BY {period} ORDER BY date",
            (start, end),
        )

    def get_period_order_counts(self, start: date, end: date) -> Record:
        return self._one(
            "SELECT COUNT(*) AS orders, "
            "COUNT(CASE WHEN Статус = N'Выполнен' THEN 1 END) AS completed "
            "FROM dbo.v_Заказ_Подробно WHERE Дата_заказа BETWEEN ? AND ?",
            (start, end),
        )

    def stats(self) -> dict[str, Any]:
        role = self.get_current_employee()["Должность"]
        if role == "Фотограф":
            return self._one("SELECT COUNT(*) AS queue FROM dbo.v_Очередь_заказов")
        if role not in {"Директор", "Менеджер"}:
            raise ValueError("Неизвестная должность сотрудника")
        result = self._one(
            "SELECT COUNT(*) AS orders, "
            "COUNT(CASE WHEN Статус IN (N'Принят', N'В работе') THEN 1 END) AS queue "
            "FROM dbo.v_Заказ_Подробно"
        )
        result.update(self._one("SELECT COUNT(*) AS clients FROM dbo.v_Клиент_Статистика"))
        result.update(self._one(
            "SELECT COUNT(*) AS low_stock FROM dbo.v_Материал_Остатки WHERE Свободный_остаток < 20"
        ))
        if role == "Директор":
            result.update(self._one(
                "SELECT COALESCE(SUM(Выручка), 0) AS revenue FROM dbo.v_Выручка_По_Услугам"
            ))
        return result

    # Совместимость с формами общего интерфейса

    def save(self, entity: str, record: Record) -> Record:
        record_id = record.get("id")
        if entity == "clients":
            if record_id:
                self.update_client(record_id, record["name"], record["phone"])
            else:
                result = self.create_client(record["name"], record["phone"])
                record_id = result["ID_клиента"]
            saved = self.get(entity, record_id)
            if saved is None:
                raise RuntimeError("Клиент сохранён, но повторное чтение не вернуло запись")
            return saved
        if entity == "materials" and not record_id:
            if record.get("stock", 0) != 0:
                raise ValueError("Новый материал создаётся с нулевым остатком")
            result = self.create_material(record["name"])
            return {"id": result["ID_материала"], "name": result["Наименование"], "stock": result["Остаток"]}
        raise ValueError("Для этой операции используйте специализированный метод репозитория")

    def delete(self, entity: str, record_id: int) -> None:
        raise ValueError("Удаление через приложение не предусмотрено. Используйте отмену или замену")

    def delete_order_item(self, record_id: int) -> None:
        raise ValueError("Передайте полный новый состав в update_order_items()")

    def database_metadata(self) -> dict[str, Any]:
        return {
            "server": self.database.config.server or "Не настроен",
            "database": self.database.config.name or "Не настроена",
            "engine": "Microsoft SQL Server",
            "api": "Прямое подключение Python",
        }
