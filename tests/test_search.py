import unittest

from photosalon.search import matches_record, phone_digits


class SearchTests(unittest.TestCase):
    def test_formatted_full_and_partial_phone_queries(self):
        record = {"name": "Анна", "phone": "+7 (916) 123-45-67"}
        for query in ("АННА", "916123", "123-45-67", "8 (916) 123 45 67", "+79161234567", ""):
            with self.subTest(query=query):
                self.assertTrue(matches_record(record, query))
        for query in ("Антон", "9991234567", "---", "123 имя"):
            with self.subTest(query=query):
                self.assertFalse(matches_record(record, query))

    def test_sql_and_ui_phone_fields_are_supported(self):
        for key in ("phone", "client_phone", "Телефон", "Номер_телефона"):
            self.assertTrue(matches_record({key: "89161234567"}, "+7 (916) 123-45-67"))
        self.assertFalse(matches_record({"phone": None}, "+7 (916) 123-45-67"))

    def test_non_russian_numbers_keep_country_code(self):
        self.assertEqual(phone_digits("+44 (20) 1234-5678"), "442012345678")
        self.assertEqual(phone_digits("+7 (916) 123-45-67"), phone_digits("8 916 123 45 67"))
