import asyncio
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pyodbc

from photosalon.config import AppConfig, DatabaseConfig
from photosalon.mssql_ui import ACTIONS, ROLE_SCREENS, MssqlApp
from photosalon.session import authenticate, error_message


class Page:
    def __init__(self):
        self.window = SimpleNamespace()
        self.controls = []
        self.dialog = None

    def clean(self):
        self.controls.clear()

    def add(self, control):
        self.controls.append(control)

    def update(self):
        pass

    def show_dialog(self, dialog):
        self.dialog = dialog


class SessionTests(unittest.TestCase):
    def test_profile_must_match_token_and_active_role(self):
        profile = {"ID_сотрудника": 1, "ФИО": "Тест", "Статус_сотрудника": "Действующий", "Должность": "Менеджер"}
        with patch('photosalon.session.MssqlRepository') as factory:
            factory.return_value.get_current_employee.return_value = profile
            token = 'PS-1-Aa1!' + 'a' * 64
            self.assertEqual(authenticate(DatabaseConfig(), token)[1], profile)
            for changes in ({"ID_сотрудника": 2}, {"Должность": "Администратор"}, {"Статус_сотрудника": "Уволен"}):
                factory.return_value.get_current_employee.return_value = profile | changes
                with self.assertRaises(ValueError):
                    authenticate(DatabaseConfig(), token)

    def test_database_errors_hide_diagnostics_and_explain_uncertain_writes(self):
        error = pyodbc.OperationalError('08001', 'PWD=private')
        message = error_message(error, writing=True)
        self.assertNotIn('private', message)
        self.assertIn('неизвестен', message)
        self.assertIn('Недостаточно', error_message(pyodbc.Error('42000', 'SQL (50054)')))


class WorkspaceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.page = Page()
        self.app = MssqlApp(self.page, AppConfig('mssql', DatabaseConfig()))
        self.app.build()

    async def test_logout_during_login_discards_late_profile(self):
        started, release = threading.Event(), threading.Event()
        def slow_auth(*args):
            started.set()
            release.wait(2)
            return Mock(), {"Должность": "Менеджер", "ФИО": "Тест"}
        with patch('photosalon.mssql_ui.authenticate', side_effect=slow_auth):
            task = asyncio.create_task(self.app.login(None))
            await asyncio.to_thread(started.wait, 2)
            self.app.logout()
            release.set()
            await task
        self.assertIsNone(self.app.employee)
        self.assertIsNone(self.app.repository)

    async def test_all_role_forms_construct_without_querying_forbidden_references(self):
        repository = Mock()
        repository.list.return_value = [{"id": 1, "name": "Тест"}]
        self.app.repository = repository
        for role, screens in ROLE_SCREENS.items():
            self.app.employee = {"ID_сотрудника": 1, "ФИО": "Тест", "Должность": role}
            self.app.workspace()
            for key in screens:
                self.app.key = key
                for action in self.app.available_actions():
                    await self.app.open_action(action)
                    self.assertIsNotNone(self.app.dialog)
                    self.app.close_dialog()
        self.assertNotIn(unittest.mock.call('employees'), repository.list.call_args_list)

    async def test_self_token_is_shown_before_ending_session(self):
        repository = Mock()
        repository.regenerate_employee_token.return_value = {"Токен": "new-secret"}
        self.app.repository = repository
        self.app.employee = {"ID_сотрудника": 1, "ФИО": "Тест", "Должность": "Директор"}
        self.app.workspace()
        self.app.selected = {"id": 1}
        action = next(a for a in ACTIONS['employees'] if a.method == 'regenerate_employee_token')
        await self.app.open_action(action)
        await self.app.dialog.actions[-1].on_click(None)
        repository.get_service_revenue.assert_not_called()
        dialog = self.app.dialog
        token_control = next(control for control in dialog.content.controls if hasattr(control, 'label'))
        self.assertEqual(token_control.value, 'new-secret')
        dialog.actions[0].on_click(None)
        self.assertEqual(token_control.value, '')
        self.assertIsNone(self.app.employee)
