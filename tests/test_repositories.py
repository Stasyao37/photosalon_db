import unittest

from photosalon.config import AppConfig, DatabaseConfig, load_config
from photosalon.repositories.mock import MockRepository
from photosalon.repositories.mssql import MssqlRepository
from photosalon.database import Database


class MockRepositoryTests(unittest.TestCase):
    def test_mock_crud_and_isolation(self) -> None:
        repository = MockRepository()
        original = repository.list("clients")
        original[0]["name"] = "Изменённая копия"

        self.assertEqual(repository.list("clients")[0]["name"], "Анна")
        saved = repository.save("clients", {"name": "Новый клиент", "phone": "+70000000000"})
        self.assertEqual(repository.get("clients", saved["id"]), saved)
        repository.delete("clients", saved["id"])
        self.assertIsNone(repository.get("clients", saved["id"]))

    def test_delete_referenced_record_is_rejected(self) -> None:
        repository = MockRepository()
        with self.assertRaises(ValueError):
            repository.delete("clients", 26)


class MssqlRepositoryTests(unittest.TestCase):
    def test_unknown_entity_is_rejected(self) -> None:
        config = DatabaseConfig()
        repository = MssqlRepository(Database(config, "user", "password"))
        with self.assertRaises(ValueError):
            repository.list("unknown")


class MssqlProcedureTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import Mock
        self.database = Mock()
        self.repository = MssqlRepository(self.database)

    def test_order_tvp_preserves_rows(self):
        self.database.query.return_value = [{"ID_заказа": 5}]
        result = self.repository.create_order(7, [(1, 2), (3, 4)])
        self.assertEqual(result, {"ID_заказа": 5})
        self.database.query.assert_called_once_with(
            "{CALL dbo.sp_Создать_Заказ (?, ?)}",
            (7, ["Тип_Состав_Заказа", "dbo", (1, 2), (3, 4)]),
        )

    def test_invalid_tvp_does_not_execute_sql(self):
        for rows in ([], [(1, 0)], [(1, 2), (1, 3)], [(True, 1)], [(1,)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.repository.create_order(7, rows)
        self.database.query.assert_not_called()

    def test_batch_keeps_partial_results(self):
        rows = [{"ID_заказа": 1, "Успех": True}, {"ID_заказа": 2, "Успех": False}]
        self.database.query.return_value = rows
        self.assertEqual(self.repository.process_orders([1, 2], "В работе"), rows)

    def test_composite_keys_are_stable(self):
        self.database.query.return_value = [{"order_id": 7, "service_id": 3}]
        self.assertEqual(self.repository.list("order_items")[0]["id"], (7, 3))

    def test_delete_does_not_execute_sql(self):
        with self.assertRaises(ValueError):
            self.repository.delete("orders", 1)
        self.database.query.assert_not_called()


if __name__ == "__main__":
    unittest.main()
