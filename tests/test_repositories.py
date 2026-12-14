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
    def test_unimplemented_read_is_explicit(self) -> None:
        config = DatabaseConfig()
        repository = MssqlRepository(Database(config, "user", "password"))
        with self.assertRaises(NotImplementedError):
            repository.list("clients")


if __name__ == "__main__":
    unittest.main()
