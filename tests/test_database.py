import unittest
from unittest.mock import MagicMock

from photosalon.config import DatabaseConfig
from photosalon.database import Database


class DatabaseTests(unittest.TestCase):
    def test_connection_string_escapes_values(self):
        database = Database(DatabaseConfig(server="host", name="db"), "user", "a;}b")
        self.assertIn("PWD={a;}}b};", database._build_connection_string())

    def test_query_closes_resources_on_success_and_failure(self):
        database = Database(DatabaseConfig(), "user", "password")
        connection = MagicMock()
        cursor = connection.cursor.return_value
        cursor.description = [("id",)]
        cursor.fetchall.return_value = [(1,)]
        database.connect = lambda: connection

        self.assertEqual(database.query("SELECT ?", (1,)), [{"id": 1}])
        cursor.execute.assert_called_once_with("SELECT ?", (1,))
        cursor.close.assert_called_once()
        connection.close.assert_called_once()

        connection.reset_mock()
        cursor.execute.side_effect = RuntimeError("failed")
        with self.assertRaises(RuntimeError):
            database.query("SELECT 1")
        cursor.close.assert_called_once()
        connection.close.assert_called_once()
