import asyncio
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pyodbc
import flet as ft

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

    async def test_context_read_opens_result_without_intermediate_form(self):
        cases = (
            ('Менеджер', 'orders', {'id': 22, 'client_name': 'Анна'}, 'get_order_items', 22, 'Состав заказа 22, Анна'),
            ('Менеджер', 'orders', {'id': 22, 'client_name': 'Анна'}, 'get_order_requirements', 22, 'Потребность материалов заказа 22, Анна'),
            ('Менеджер', 'clients', {'ID_клиента': 17, 'Имя': 'Анна'}, 'get_client_history', 17, 'История клиента Анна'),
            ('Директор', 'services', {'ID_услуги': 3, 'Наименование': 'Печать'}, 'get_service_materials', 3, 'Нормы услуги «Печать»'),
        )
        for role, key, row, method, identifier, title in cases:
            with self.subTest(method=method):
                self.app.repository = Mock()
                getattr(self.app.repository, method).return_value = [{'Результат': 'Данные'}]
                self.app.employee = {'ID_сотрудника': 1, 'ФИО': 'Тест', 'Должность': role}
                self.app.workspace()
                self.app.key = key
                self.app.rows = [row]
                action = next(action for action in self.app.row_actions(row) if action.method == method)
                with patch.object(self.page, 'show_dialog', wraps=self.page.show_dialog) as show_dialog:
                    await self.app.row_action_handler(action, row)(None)
                    show_dialog.assert_called_once()
                getattr(self.app.repository, method).assert_called_once_with(identifier)
                self.assertEqual(self.app.dialog.title.value, title)
                self.assertEqual(self.app.dialog.actions[0].content, 'Закрыть')
                self.assertFalse(self.app.busy)
                self.assertFalse(self.app.progress.visible)
                self.app.close_dialog()

    async def test_toolbar_read_still_requests_record(self):
        self.app.repository = Mock()
        self.app.employee = {'ID_сотрудника': 1, 'ФИО': 'Тест', 'Должность': 'Менеджер'}
        self.app.workspace()
        await self.app.open_action(ACTIONS['orders'][-1])
        self.app.repository.get_order_items.assert_not_called()
        self.assertEqual(self.app.dialog.actions[-1].content, 'Показать')

    async def test_direct_read_error_is_visible_without_a_form(self):
        self.app.repository = Mock()
        self.app.repository.get_order_items.side_effect = pyodbc.Error('08001', 'connection failed')
        self.app.employee = {'ID_сотрудника': 1, 'ФИО': 'Тест', 'Должность': 'Менеджер'}
        self.app.workspace()
        row = {'id': 22}
        self.app.rows = [row]
        with patch.object(self.page, 'show_dialog') as show_dialog:
            await self.app.row_action_handler(ACTIONS['orders'][-1], row)(None)
            show_dialog.assert_not_called()
        self.assertIn('SQL Server', self.app.status.value)
        self.assertFalse(self.app.busy)
        self.assertFalse(self.app.progress.visible)

    async def test_direct_read_does_not_open_a_dialog_after_navigation(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def delayed_read(*args):
            entered.set()
            await release.wait()
            return []
        self.app.repository = Mock()
        self.app.employee = {'ID_сотрудника': 1, 'ФИО': 'Тест', 'Должность': 'Менеджер'}
        self.app.workspace()
        row = {'id': 22}
        self.app.rows = [row]
        with patch('photosalon.mssql_ui.asyncio.to_thread', side_effect=delayed_read), patch.object(self.page, 'show_dialog') as show_dialog:
            task = asyncio.create_task(self.app.row_action_handler(ACTIONS['orders'][-1], row)(None))
            await entered.wait()
            self.app.request += 1
            release.set()
            await task
            show_dialog.assert_not_called()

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
        repository.get_order_items.return_value = []
        self.app.repository = repository
        for role, screens in ROLE_SCREENS.items():
            self.app.employee = {"ID_сотрудника": 1, "ФИО": "Тест", "Должность": role}
            self.app.workspace()
            for key in screens:
                self.app.key = key
                for action in self.app.available_actions():
                    needs_record = action.method in {"update_order_items", "replace_employee", "regenerate_employee_token", "issue_employee_token"}
                    self.app.selected = {"id": 1, "name": "Тест"} if needs_record else None
                    await self.app.open_action(action)
                    self.assertIsNotNone(self.app.dialog)
                    self.app.close_dialog()
        self.assertNotIn(unittest.mock.call('employees'), repository.list.call_args_list)

    @patch('flet.controls.services.clipboard.shared_service', return_value=ft.Clipboard())
    async def test_self_token_is_shown_before_ending_session(self, clipboard):
        repository = Mock()
        repository.regenerate_employee_token.return_value = {"Токен": "new-secret"}
        self.app.repository = repository
        self.app.employee = {"ID_сотрудника": 1, "ФИО": "Тест", "Должность": "Директор"}
        self.app.workspace()
        self.app.selected = {"id": 1}
        action = next(a for a in ACTIONS['employees'] if a.method == 'regenerate_employee_token')
        await self.app.open_action(action)
        confirmation = next(control for control in self.app.dialog.content.controls if isinstance(control, ft.Checkbox))
        await self.app.dialog.actions[-1].on_click(None)
        repository.regenerate_employee_token.assert_not_called()
        confirmation.value = True
        await self.app.dialog.actions[-1].on_click(None)
        repository.get_service_revenue.assert_not_called()
        dialog = self.app.dialog
        token_control = next(control for control in dialog.content.controls if hasattr(control, 'label'))
        self.assertEqual(token_control.value, 'new-secret')
        copy = next(control for control in dialog.content.controls if isinstance(control, ft.TextButton))
        self.assertEqual(copy.action.data, 'new-secret')
        dialog.actions[0].on_click(None)
        self.assertEqual(token_control.value, '')
        self.assertIsNone(copy.action)
        self.assertIsNone(self.app.employee)
        self.app.employee = {'ID_сотрудника': 2, 'ФИО': 'Другой сотрудник', 'Должность': 'Менеджер'}
        dialog.on_dismiss(None)
        self.assertEqual(self.app.employee['ID_сотрудника'], 2)

    async def test_row_menu_binds_operation_to_clicked_record(self):
        repository = Mock()
        repository.update_order_status.return_value = {"ID_заказа": 22}
        self.app.repository = repository
        self.app.employee = {"ID_сотрудника": 1, "ФИО": "Тест", "Должность": "Менеджер"}
        self.app.workspace()
        first = {"id": 11, "status": "Принят"}
        clicked = {"id": 22, "status": "Принят", "client_name": "Анна"}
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
        self.assertEqual(self.app.dialog.title.value, 'Изменён статус заказа 22, Анна — Отменён')

    async def test_toolbar_history_uses_name_for_entered_client(self):
        self.app.repository = Mock()
        self.app.repository.get_client_history.return_value = []
        self.app.employee = {'ID_сотрудника': 1, 'ФИО': 'Тест', 'Должность': 'Менеджер'}
        self.app.workspace()
        self.app.key = 'clients'
        self.app.rows = [{'ID_клиента': 17, 'Имя': 'Анна'}, {'ID_клиента': 18, 'Имя': 'Мария'}]
        await self.app.open_action(ACTIONS['clients'][2])
        self.app.dialog.content.controls[0].value = '18'
        await self.app.dialog.actions[-1].on_click(None)
        self.assertEqual(self.app.dialog.title.value, 'История клиента Мария')

    async def test_creation_titles_use_returned_ids_and_target_names(self):
        from photosalon.result_views import result_title
        self.assertEqual(result_title(ACTIONS['orders'][0], [17, [(3, 1)]], {'ID_заказа': 25},
                                      choices={'clients': [{'id': 17, 'name': 'Анна'}]}),
                         'Создан заказ 25, Анна')
        self.assertEqual(result_title(ACTIONS['employees'][0], ['Иван Петров', 'Менеджер'], {'ID_сотрудника': 8}),
                         'Принят сотрудник Иван Петров')
        self.assertEqual(result_title(ACTIONS['employees'][1], [8, 'Пётр Иванов'], {}, {'name': 'Иван Петров'}),
                         'Замена сотрудника Иван Петров → Пётр Иванов')
        self.assertEqual(result_title(ACTIONS['services'][0], ['Печать', '10.00', [(1, 1)]], {}),
                         'Создана услуга «Печать»')
        self.assertEqual(result_title(ACTIONS['purchases'][0], [3, 10], {'ID_закупки': 50},
                                      choices={'materials': [{'id': 3, 'name': 'Бумага'}]}),
                         'Создана закупка 50, Бумага')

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

    async def test_order_preview_uses_decimal_and_recalculates_quantity(self):
        from decimal import Decimal
        editor, read = self.app.pair_editor(
            'Состав', [{'id': 1, 'name': 'Печать', 'price': Decimal('0.10')}],
            [(1, 3)], historical_prices={},
        )
        row = editor.controls[1].controls[0]
        self.assertIn('0.30 ₽', editor.controls[3].value)
        row.controls[1].value = '7'
        row.controls[1].on_change(None)
        self.assertIn('0.70 ₽', editor.controls[3].value)
        self.assertEqual(read(), [(1, 7)])
        for value in ('', '0', '-1', '1.5', 'abc', '2147483648'):
            row.controls[1].value = value
            row.controls[1].on_change(None)
            self.assertNotIn('Предварительный итог', editor.controls[3].value)
            with self.assertRaises(ValueError):
                read()

    async def test_order_preview_retains_historical_prices_after_remove_and_readd(self):
        from decimal import Decimal
        choices = [
            {'id': 1, 'name': 'Старая услуга', 'price': Decimal('100.00')},
            {'id': 2, 'name': 'Новая услуга', 'price': Decimal('20.00')},
        ]
        editor, read = self.app.pair_editor(
            'Состав', choices, [(1, 2)], historical_prices={1: Decimal('15.00')},
        )
        rows, add, total = editor.controls[1:4]
        self.assertIn('30.00 ₽', total.value)
        add.on_click(None)
        second = rows.controls[1]
        second.controls[0].value = '2'
        second.controls[0].on_select(None)
        self.assertIn('50.00 ₽', total.value)
        first = rows.controls[0]
        first.controls[2].on_click(None)
        self.assertIn('20.00 ₽', total.value)
        add.on_click(None)
        readded = rows.controls[1]
        readded.controls[0].value = '1'
        readded.controls[0].on_select(None)
        self.assertIn('35.00 ₽', total.value)
        self.assertEqual(read(), [(2, 1), (1, 1)])
        readded.controls[0].value = '2'
        readded.controls[0].on_select(None)
        self.assertNotIn('Предварительный итог', total.value)
        with self.assertRaises(ValueError):
            read()

    async def test_edit_order_loads_historical_prices_and_sends_only_composition(self):
        from decimal import Decimal
        repository = Mock()
        repository.list.return_value = [{'id': 3, 'name': 'Печать', 'price': Decimal('25.00')}]
        repository.get_order_items.return_value = [
            {'ID_услуги': 3, 'Количество': 2, 'Цена_на_момент': Decimal('10.00')},
        ]
        repository.update_order_items.return_value = {'ID_заказа': 5, 'Итоговая_сумма': Decimal('20.00')}
        self.app.repository = repository
        self.app.employee = {'ID_сотрудника': 1, 'ФИО': 'Тест', 'Должность': 'Менеджер'}
        self.app.workspace()
        self.app.selected = {'id': 5}
        await self.app.open_action(ACTIONS['orders'][1])
        editor = self.app.dialog.content.controls[1]
        self.assertIn('20.00 ₽', editor.controls[3].value)
        repository.get_order_items.assert_called_once_with(5)
        repository.list.return_value = []
        await self.app.dialog.actions[-1].on_click(None)
        repository.update_order_items.assert_called_once_with(5, [(3, 2)])

    async def test_norm_editor_has_no_price_preview(self):
        editor, read = self.app.pair_editor('Нормы', [{'id': 1, 'name': 'Бумага'}], [(1, 2)])
        self.assertEqual(len(editor.controls), 3)
        self.assertEqual(read(), [(1, 2)])

    async def test_queue_filters_and_select_all_only_include_visible_rows(self):
        self.app.employee = {'ID_сотрудника': 3, 'ФИО': 'Тест', 'Должность': 'Фотограф'}
        self.app.workspace()
        self.app.rows = [
            {'ID_заказа': 1, 'Статус': 'Принят', 'Клиент': 'Анна'},
            {'ID_заказа': 2, 'Статус': 'В работе', 'Клиент': 'Анна'},
            {'ID_заказа': 3, 'Статус': 'Принят', 'Клиент': 'Борис'},
        ]
        self.app.status_filter.value = 'Принят'
        self.app.search.value = 'Анна'
        self.app.select_all(SimpleNamespace(data='true'))
        self.assertEqual(self.app.selected_ids, {1})
        self.assertFalse(self.app.batch_start.disabled)
        self.assertTrue(self.app.batch_complete.disabled)
        table = self.app.table.content.controls[0].controls[0]
        self.assertTrue(table.show_checkbox_column)
        self.app.search.value = ''
        self.app.select_all(SimpleNamespace(data=True))
        self.assertEqual(self.app.selected_ids, {1, 3})
        self.app.status_filter.value = 'В работе'
        self.app.filter_rows(None)
        self.assertEqual(self.app.selected_ids, set())
        self.assertTrue(self.app.batch_start.disabled)
        self.assertTrue(self.app.batch_complete.disabled)

    async def test_batch_uses_selection_snapshot_and_displays_partial_result(self):
        repository = Mock()
        repository.process_orders.return_value = [
            {'ID_заказа': 1, 'Успех': True, 'Код_ошибки': None, 'Сообщение': 'Готово'},
            {'ID_заказа': 2, 'Успех': False, 'Код_ошибки': 50015, 'Сообщение': 'Недостаточно материалов'},
        ]
        repository.get_order_queue.return_value = []
        self.app.repository = repository
        self.app.employee = {'ID_сотрудника': 3, 'ФИО': 'Тест', 'Должность': 'Фотограф'}
        self.app.workspace()
        self.app.rows = [{'ID_заказа': i, 'Статус': 'В работе'} for i in (1, 2)]
        self.app.selected_ids = {1, 2}
        await self.app.batch_complete.on_click(None)
        self.assertIn('1, 2', self.app.dialog.content.controls[0].value)
        self.app.selected_ids = {99}
        await self.app.dialog.actions[-1].on_click(None)
        repository.process_orders.assert_called_once_with([1, 2], 'Выполнен')
        self.assertEqual(self.app.selected_ids, set())
        summary, result = self.app.dialog.content.controls
        self.assertIn('Успешно — 1', summary.value)
        self.assertIn('Ошибок — 1', summary.value)
        table = result.controls[0]
        self.assertEqual(len(table.rows), 2)
        self.assertEqual(table.rows[1].cells[1].content.value, 'Ошибка')
        self.assertEqual(table.rows[1].cells[2].content.value, '50015')

    async def test_mixed_status_selection_cannot_be_sent(self):
        from unittest.mock import AsyncMock
        self.app.employee = {'ID_сотрудника': 3, 'ФИО': 'Тест', 'Должность': 'Фотограф'}
        self.app.workspace()
        self.app.rows = [{'id': 1, 'status': 'Принят'}, {'id': 2, 'status': 'В работе'}]
        self.app.selected_ids = {1, 2}
        self.app.render_table()
        self.assertTrue(self.app.batch_start.disabled)
        self.assertTrue(self.app.batch_complete.disabled)
        with patch.object(self.app, 'open_action', new_callable=AsyncMock) as open_action:
            await self.app.batch_start.on_click(None)
            await self.app.batch_complete.on_click(None)
            open_action.assert_not_awaited()

    async def test_status_filter_handles_normalized_and_sql_fields(self):
        from photosalon.mssql_ui import row_status
        for row in ({'status': 'Создана'}, {'Статус_закупки': 'Создана'}, {'Статус': 'Создана'}):
            self.assertEqual(row_status(row), 'Создана')
        self.app.employee = {'ID_сотрудника': 1, 'ФИО': 'Тест', 'Должность': 'Директор'}
        self.app.workspace()
        self.app.key = 'employees'
        self.app.status_filter.visible = True
        self.app.status_filter.value = 'Действующий'
        self.app.rows = [{'id': 1, 'status': 'Действующий'}, {'id': 2, 'status': 'Уволен'}]
        self.assertEqual([row['id'] for row in self.app.visible_rows()], [1])

    async def test_identifier_headers_are_blank_and_values_remain_visible(self):
        from photosalon.result_views import result_table, column_label
        for key in ('id', 'client_id', 'ID_заказа', 'ID_услуги', 'ID_материала'):
            self.assertEqual(column_label(key, {}), '')
        report = result_table([{'ID_заказа': 15, 'Услуга': 'Печать'}]).controls[0]
        self.assertEqual(report.columns[0].label.content.value, '')
        self.assertEqual(report.columns[0].label.width, 48)
        self.assertEqual(report.rows[0].cells[0].content.content.value, '15')

    async def test_result_lists_use_table_and_duplicate_client_is_explained(self):
        self.app.employee = {'ID_сотрудника': 1, 'ФИО': 'Тест', 'Должность': 'Менеджер'}
        self.app.show_result(ACTIONS['clients'][2], [1], [{'ID_заказа': 3, 'Статус': 'Принят'}])
        table = self.app.dialog.content.controls[0].controls[0]
        self.assertIsInstance(table, ft.DataTable)
        self.assertEqual(len(table.rows), 1)
        self.app.close_dialog()
        self.app.show_result(ACTIONS['clients'][0], ['Тест', 'телефон'], {'ID_клиента': 1, 'Создан': False})
        self.assertEqual(self.app.dialog.title.value, 'Клиент 1 уже существует')
        self.assertIn('существующего клиента', self.app.dialog.content.controls[0].value)
