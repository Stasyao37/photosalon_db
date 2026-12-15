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

    async def test_client_picker_distinguishes_namesakes_and_clears_hidden_selection(self):
        clients = [
            {"id": 1, "name": "Анна", "phone": "+79161111111"},
            {"id": 2, "name": "Анна", "phone": "+79162222222"},
        ]
        picker, read = self.app.client_picker(clients)
        search, dropdown, empty = picker.controls
        self.assertIn('+79162222222', dropdown.options[1].text)
        dropdown.value = '1'
        search.value = '8 (916) 222-22-22'
        search.on_change(None)
        self.assertEqual([option.key for option in dropdown.options], ['2'])
        self.assertIsNone(dropdown.value)
        with self.assertRaises(ValueError):
            read()
        dropdown.value = '2'
        self.assertEqual(read(), 2)
        search.value = 'нет такого клиента'
        search.on_change(None)
        self.assertTrue(empty.visible)
        self.assertIsNone(dropdown.value)

    async def test_order_creation_submits_id_of_client_found_by_phone(self):
        repository = Mock()
        repository.list.side_effect = lambda entity: {
            'clients': [{'id': 17, 'name': 'Анна', 'phone': '+79161234567'}],
            'services': [{'id': 3, 'name': 'Печать фото'}],
            'orders': [],
        }[entity]
        repository.create_order.return_value = {'ID_заказа': 25}
        self.app.repository = repository
        self.app.employee = {'ID_сотрудника': 1, 'ФИО': 'Тест', 'Должность': 'Менеджер'}
        self.app.workspace()
        await self.app.open_action(ACTIONS['orders'][0])
        picker, items = self.app.dialog.content.controls[:2]
        search, dropdown, _ = picker.controls
        search.value = '123-45-67'
        search.on_change(None)
        dropdown.value = dropdown.options[0].key
        items.controls[1].controls[0].controls[0].value = '3'
        await self.app.dialog.actions[-1].on_click(None)
        repository.create_order.assert_called_once_with(17, [(3, 1)])

    async def test_orders_display_client_contacts_and_search_formatted_phone(self):
        self.app.employee = {'ID_сотрудника': 1, 'ФИО': 'Тест', 'Должность': 'Менеджер'}
        self.app.workspace()
        self.app.rows = [
            {'id': 1, 'client_id': 17, 'client_name': 'Анна', 'client_phone': '+79161234567'},
            {'id': 2, 'client_id': 18, 'client_name': 'Анна', 'client_phone': '+79169999999'},
        ]
        self.app.search.value = '8 (916) 123-45-67'
        self.app.render_table()
        table = self.app.table.content.controls[0].controls[0]
        self.assertEqual(len(table.rows), 1)
        client_cell = table.rows[0].cells[1].content.content.content
        self.assertEqual(client_cell.controls[0].value, 'Анна')
        self.assertEqual(client_cell.controls[1].value, '+79161234567')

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

    async def test_row_menu_binds_operation_to_clicked_record(self):
        repository = Mock()
        repository.update_order_status.return_value = {"ID_заказа": 22}
        self.app.repository = repository
        self.app.employee = {"ID_сотрудника": 1, "ФИО": "Тест", "Должность": "Менеджер"}
        self.app.workspace()
        first = {"id": 11, "status": "Принят"}
        clicked = {"id": 22, "status": "Принят"}
        self.app.rows = [first, clicked]
        self.app.selected = first
        repository.list.return_value = [clicked]
        menu_item = next(item for item in self.app.row_menu_items(clicked) if item.content == "Отменить заказ")
        await menu_item.on_click(None)
        identifier = self.app.dialog.content.controls[0]
        self.assertEqual(identifier.value, '22')
        self.assertTrue(identifier.read_only)
        await self.app.dialog.actions[-1].on_click(None)
        repository.update_order_status.assert_called_once_with(22, 'Отменён')

    async def test_stale_menu_does_not_open_operation_after_reload(self):
        from unittest.mock import AsyncMock
        self.app.employee = {"ID_сотрудника": 1, "ФИО": "Тест", "Должность": "Менеджер"}
        self.app.workspace()
        row = {"id": 1, "status": "Принят"}
        self.app.rows = [row]
        handler = self.app.row_action_handler(ACTIONS['orders'][2], row)
        self.app.rows = [dict(row)]
        with patch.object(self.app, 'open_action', new_callable=AsyncMock) as open_action:
            await handler(None)
            open_action.assert_not_awaited()

    async def test_context_actions_follow_role_and_status(self):
        cases = (
            ('Менеджер', 'orders', {'id': 1, 'status': 'Выполнен'}, {'get_order_requirements', 'get_order_items'}),
            ('Фотограф', 'queue', {'ID_заказа': 1, 'Статус': 'Принят'}, {'update_order_status', 'get_order_items', 'get_order_requirements'}),
            ('Директор', 'orders', {'id': 1, 'status': 'Принят'}, {'get_order_items', 'get_order_requirements'}),
            ('Менеджер', 'materials', {'ID_материала': 3}, {'write_off_material'}),
        )
        for role, key, row, expected in cases:
            self.app.employee = {'Должность': role}
            self.app.key = key
            self.assertEqual({action.method for action in self.app.row_actions(row)}, expected)
        self.app.employee = {'Должность': 'Фотограф'}
        self.app.key = 'queue'
        self.assertNotIn('Завершить заказ', [action.title for action in self.app.row_actions({'Статус': 'Принят'})])

    async def test_queue_columns_fit_normal_window_and_expand_long_text(self):
        columns = ['ID_заказа', 'Дата_заказа', 'Статус', 'Клиент', 'Фотограф', 'Состав']
        self.page.width = 1280
        widths = self.app.column_widths(columns, True)
        self.assertLessEqual(sum(widths.values()) + 192 + 192, self.page.width)
        self.assertGreater(widths['Состав'], widths['ID_заказа'])
        self.page.width = 1600
        wider = self.app.column_widths(columns, True)
        self.assertGreater(wider['Состав'], widths['Состав'])
        self.assertEqual(wider['ID_заказа'], widths['ID_заказа'])

    async def test_status_cells_keep_text_and_distinct_colors(self):
        from photosalon.mssql_ui import STATUS_COLORS
        self.app.employee = {'Должность': 'Фотограф'}
        self.app.key = 'services'
        for status in ('Принят', 'В работе', 'Выполнен', 'Отменён'):
            cell = self.app.row_cell({'Статус': status}, 'Статус', 110)
            self.assertEqual(cell.content.content.value, status)
            self.assertEqual(cell.content.bgcolor, STATUS_COLORS[status][0])
        self.assertEqual(len(set(STATUS_COLORS[status][0] for status in
                                 ('Принят', 'В работе', 'Выполнен', 'Отменён'))), 4)
