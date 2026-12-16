from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

import flet as ft
import pyodbc

from .config import AppConfig
from .session import authenticate, error_message
from .search import matches_record
from .result_views import column_label, result_table, result_title
from .analytics_ui import AnalyticsView


@dataclass(frozen=True)
class Action:
    title: str
    method: str
    fields: tuple[tuple[str, str], ...] = ()
    writing: bool = True


ACTIONS = {
    "clients": (
        Action("Добавить клиента", "create_client", (("Имя", "text"), ("Телефон", "text"))),
        Action("Изменить клиента", "update_client", (("ID клиента", "id"), ("Имя", "text"), ("Телефон", "text"))),
        Action("История клиента", "get_client_history", (("ID клиента", "id"),), False),
    ),
    "orders": (
        Action("Оформить заказ", "create_order", (("Клиент", "clients"), ("Состав заказа", "items"))),
        Action("Изменить состав", "update_order_items", (("ID заказа", "id"), ("Состав заказа", "items"))),
        Action("Отменить заказ", "update_order_status", (("ID заказа", "id"), ("Новый статус", "Отменён"))),
        Action("Потребность материалов", "get_order_requirements", (("ID заказа", "id"),), False),
        Action("Состав заказа", "get_order_items", (("ID заказа", "id"),), False),
    ),
    "queue": (
        Action("Начать заказ", "update_order_status", (("ID заказа", "id"), ("Новый статус", "В работе"))),
        Action("Завершить заказ", "update_order_status", (("ID заказа", "id"), ("Новый статус", "Выполнен"))),
        Action("Состав заказа", "get_order_items", (("ID заказа", "id"),), False),
        Action("Потребность материалов", "get_order_requirements", (("ID заказа", "id"),), False),
    ),
    "materials": (
        Action("Создать материал", "create_material", (("Наименование", "text"),)),
        Action("Списать материал", "write_off_material", (("ID материала", "id"), ("Количество", "number"))),
    ),
    "purchases": (
        Action("Оформить закупку", "create_purchase", (("Материал", "materials"), ("Количество", "number"))),
        Action("Выполнить закупку", "update_purchase_status", (("ID закупки", "id"), ("Новый статус", "Выполнена"))),
        Action("Отменить закупку", "update_purchase_status", (("ID закупки", "id"), ("Новый статус", "Отменена"))),
        Action("Сформировать закупки", "generate_purchases", (("Целевой свободный остаток", "number"),)),
    ),
    "services": (
        Action("Создать услугу", "create_service", (("Наименование", "text"), ("Цена", "money"), ("Нормы расхода", "norms"))),
        Action("Изменить цену", "update_service_price", (("ID услуги", "id"), ("Новая цена", "money"))),
        Action("Заменить нормы", "update_service_materials", (("ID услуги", "id"), ("Нормы расхода", "norms"))),
        Action("Посмотреть нормы", "get_service_materials", (("ID услуги", "id"),), False),
    ),
    "employees": (
        Action("Нанять сотрудника", "hire_employee", (("ФИО", "text"), ("Должность", "role"))),
        Action("Заменить сотрудника", "replace_employee", (("ID сотрудника", "id"), ("ФИО нового сотрудника", "text"))),
        Action("Выдать токен", "issue_employee_token", (("ID сотрудника", "id"),)),
        Action("Перевыпустить токен", "regenerate_employee_token", (("ID сотрудника", "id"),)),
        Action("Нагрузка сотрудников", "get_employee_workload", (), False),
    ),
    "analytics": (
        Action("Выручка за период", "get_revenue", (("Начало периода", "date"), ("Конец периода", "date")), False),
        Action("Популярность услуг", "get_service_popularity", (("Начало периода", "date"), ("Конец периода", "date")), False),
    ),
}

SCREENS = {
    "services": ("Услуги", ft.Icons.PHOTO_CAMERA, "get_services"),
    "clients": ("Клиенты", ft.Icons.PEOPLE, "get_client_statistics"),
    "orders": ("Заказы", ft.Icons.RECEIPT_LONG, None),
    "queue": ("Очередь заказов", ft.Icons.RECEIPT_LONG, "get_order_queue"),
    "materials": ("Склад", ft.Icons.INVENTORY_2, "get_material_stocks"),
    "purchases": ("Закупки", ft.Icons.LOCAL_SHIPPING, None),
    "employees": ("Сотрудники", ft.Icons.BADGE, None),
    "analytics": ("Выручка по услугам", ft.Icons.PAYMENTS, "get_service_revenue"),
}
ROLE_SCREENS = {
    "Менеджер": ("orders", "clients", "services", "materials", "purchases"),
    "Фотограф": ("queue", "services"),
    "Директор": ("analytics", "employees", "services", "orders", "clients", "materials"),
}
LABELS = {
    "id": "ID", "name": "Наименование", "role": "Должность", "status": "Статус",
    "date": "Дата", "total": "Сумма", "client_id": "ID клиента", "registrar": "Менеджер",
    "performer": "Фотограф", "material_id": "ID материала", "employee_id": "ID сотрудника",
    "quantity": "Количество",
    "client_name": "Клиент", "client_phone": "Телефон",
    "ID_заказа": "№ заказа", "ID_материала": "№", "ID_услуги": "№",
    "ID_клиента": "№ клиента", "ID_сотрудника": "№",
    "Дата_заказа": "Дата", "Дата_закупки": "Дата",
    "Потребность_активных_заказов": "Резерв",
    "Свободный_остаток": "Свободно", "Ожидается_по_закупкам": "Ожидается",
}

STATUS_COLORS = {
    "Принят": (ft.Colors.BLUE_50, ft.Colors.BLUE_900),
    "В работе": (ft.Colors.AMBER_50, ft.Colors.AMBER_900),
    "Выполнен": (ft.Colors.GREEN_50, ft.Colors.GREEN_900),
    "Отменён": (ft.Colors.BLUE_GREY_50, ft.Colors.BLUE_GREY_800),
    "Создана": (ft.Colors.BLUE_50, ft.Colors.BLUE_900),
    "Выполнена": (ft.Colors.GREEN_50, ft.Colors.GREEN_900),
    "Отменена": (ft.Colors.BLUE_GREY_50, ft.Colors.BLUE_GREY_800),
}

RAIL_WIDTH = 192

STATUS_FILTERS = {
    "orders": ("Принят", "В работе", "Выполнен", "Отменён"),
    "queue": ("Принят", "В работе"),
    "purchases": ("Создана", "Выполнена", "Отменена"),
    "employees": ("Действующий", "Уволен"),
}


def row_status(row):
    return row.get("status", row.get("Статус", row.get("Статус_сотрудника", row.get("Статус_закупки"))))


class MssqlApp:
    def __init__(self, page: ft.Page, config: AppConfig):
        self.page = page
        self.config = config
        self.repository = None
        self.employee = None
        self.generation = 0
        self.request = 0
        self.rows = []
        self.selected = None
        self.selected_ids = set()
        self.key = ""
        self.dialog = None
        self.busy = False

    # Вход и жизненный цикл сеанса

    def build(self):
        self.page.title = "Фотосалон"
        self.page.theme = ft.Theme(color_scheme_seed=ft.Colors.TEAL)
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.window.width = 1280
        self.page.window.height = 760
        self.page.window.min_width = 920
        self.page.window.min_height = 600
        self.page.on_resize = self.resize
        self.login_view()

    def login_view(self, message=""):
        self.page.clean()
        self.token = ft.TextField(label="Токен сотрудника", password=True, can_reveal_password=True, autofocus=True)
        self.login_error = ft.Text(message, color=ft.Colors.RED_700)
        self.login_progress = ft.ProgressRing(visible=False, width=24, height=24)
        self.login_button = ft.FilledButton("Войти", on_click=self.login)
        self.token.on_submit = self.login
        self.page.add(ft.Container(
            content=ft.Column([
                ft.Text("Фотосалон", size=28, weight=ft.FontWeight.BOLD),
                self.token, self.login_error,
                ft.Row([self.login_button, self.login_progress]),
            ], tight=True, spacing=16),
            width=460, padding=32,
        ))

    async def login(self, _):
        if self.busy:
            return
        self.busy = True
        generation = self.generation
        token = self.token.value or ""
        self.token.value = ""
        self.login_error.value = ""
        self.login_button.disabled = True
        self.login_progress.visible = True
        self.page.update()
        try:
            repository, employee = await asyncio.to_thread(authenticate, self.config.database, token)
        except (ValueError, RuntimeError, pyodbc.Error) as exc:
            if generation == self.generation:
                self.login_error.value = error_message(exc)
        else:
            if generation == self.generation:
                self.repository = repository
                self.employee = employee
                self.workspace()
                await self.refresh()
        finally:
            token = ""
            if generation == self.generation:
                self.busy = False
                self.login_button.disabled = False
                self.login_progress.visible = False
                self.page.update()

    def logout(self, _=None):
        self.generation += 1
        self.repository = None
        self.employee = None
        self.rows = []
        self.selected = None
        self.selected_ids.clear()
        self.busy = False
        if self.dialog:
            self.close_dialog()
        self.login_view()
        self.page.update()

    def workspace(self):
        self.page.clean()
        self.keys = ROLE_SCREENS[self.employee["Должность"]]
        self.key = self.keys[0]
        self.search = ft.TextField(label="Поиск", on_change=self.filter_rows, width=420)
        statuses = STATUS_FILTERS.get(self.key, ())
        self.status_filter = ft.Dropdown(
            label="Статус", value="Все", width=190, on_select=self.filter_rows,
            options=[ft.DropdownOption(key=value) for value in ("Все", *statuses)], visible=bool(statuses),
        )
        self.batch_count = ft.Text()
        self.batch_start = ft.FilledButton("Начать выбранные", on_click=self.batch_handler("В работе"))
        self.batch_complete = ft.FilledButton("Завершить выбранные", on_click=self.batch_handler("Выполнен"))
        self.batch_bar = ft.Row([self.batch_count, self.batch_start, self.batch_complete],
                                wrap=True, visible=self.key == "queue")
        self.update_batch_controls()
        self.status = ft.Text()
        self.progress = ft.ProgressBar(visible=False)
        self.table = ft.Container(expand=True)
        self.actions = ft.Row(wrap=True)
        self.rail = ft.NavigationRail(
            extended=True,
            width=RAIL_WIDTH,
            min_extended_width=RAIL_WIDTH,
            selected_index=0,
            destinations=[ft.NavigationRailDestination(icon=SCREENS[key][1], label=SCREENS[key][0]) for key in self.keys],
            on_change=self.navigate,
        )
        self.page.add(ft.Column([
            ft.Row([
                ft.Text(f'{self.employee["ФИО"]} · {self.employee["Должность"]}', size=18),
                ft.TextButton("Выйти", on_click=self.logout),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            self.progress,
            ft.Row([self.rail, ft.VerticalDivider(width=1), ft.Column([
                ft.Row([self.search, self.status_filter,
                        ft.IconButton(ft.Icons.REFRESH, tooltip="Обновить", on_click=self.refresh)], wrap=True),
                self.actions, self.batch_bar, self.status, self.table,
            ], expand=True)], expand=True),
        ], expand=True))

    # Чтение данных и навигация

    def resize(self, _):
        if self.employee is not None and self.rows:
            self.render_table()
            self.page.update()

    async def navigate(self, event):
        self.key = self.keys[event.control.selected_index]
        self.search.value = ""
        self.status_filter.value = "Все"
        await self.refresh()

    async def refresh(self, _=None):
        if self.repository is None:
            return
        self.request += 1
        ticket, generation, key = self.request, self.generation, self.key
        repository = self.repository
        self.rows = []
        self.selected = None
        self.selected_ids.clear()
        self.batch_bar.visible = key == "queue"
        self.update_batch_controls()
        statuses = STATUS_FILTERS.get(key, ())
        self.status_filter.visible = bool(statuses)
        self.status_filter.options = [ft.DropdownOption(key=value) for value in ("Все", *statuses)]
        self.table.content = ft.Text("Загрузка…")
        self.actions.controls = []
        self.status.value = ""
        self.search.label = ("Поиск по имени или телефону" if key in {"clients", "orders"}
                             else "Поиск")
        self.search.visible = key != "analytics"
        self.progress.visible = True
        self.page.update()
        try:
            if key == "analytics":
                view = AnalyticsView(
                    self.page, repository,
                    lambda: generation == self.generation and ticket == self.request and self.key == key,
                    self.logout,
                )
                self.table.content = view
                self.page.update()
                await view.load()
                return
            reader = SCREENS[key][2]
            if reader:
                rows = await asyncio.to_thread(getattr(repository, reader))
            else:
                rows = await asyncio.to_thread(repository.list, key)
        except (ValueError, RuntimeError, pyodbc.Error) as exc:
            if generation == self.generation and ticket == self.request:
                if isinstance(exc, pyodbc.Error) and exc.args and exc.args[0] == "28000":
                    self.logout()
                    self.login_error.value = error_message(exc)
                else:
                    self.status.value = error_message(exc)
                    self.table.content = ft.Text("Данные не загружены. Повторите обновление.")
        else:
            if generation == self.generation and ticket == self.request:
                self.rows = rows
                self.render_table()
                actions = self.available_actions()
                self.actions.controls = [
                    ft.OutlinedButton(action.title, on_click=self.action_handler(action)) for action in actions
                ]
        finally:
            if generation == self.generation and ticket == self.request:
                self.progress.visible = False
                self.page.update()

    def available_actions(self):
        actions = ACTIONS.get(self.key, ())
        role = self.employee["Должность"]
        if role == "Директор" and self.key in {"orders", "clients", "materials"}:
            return tuple(action for action in actions if not action.writing)
        if self.key == "services" and role != "Директор":
            return tuple(action for action in actions if not action.writing and role == "Менеджер")
        return actions

    def action_handler(self, action):
        async def handler(_):
            await self.open_action(action)
        return handler

    def row_actions(self, row):
        actions = [action for action in self.available_actions()
                   if action.fields and action.fields[0][1] == "id"]
        status = row_status(row)
        transitions = {
            "Отменить заказ": "Принят",
            "Изменить состав": "Принят",
            "Начать заказ": "Принят",
            "Завершить заказ": "В работе",
            "Выполнить закупку": "Создана",
            "Отменить закупку": "Создана",
            "Заменить сотрудника": "Действующий",
            "Выдать токен": "Действующий",
            "Перевыпустить токен": "Действующий",
        }
        return [action for action in actions
                if action.title not in transitions or status == transitions[action.title]]

    def row_action_handler(self, action, row):
        generation, key = self.generation, self.key

        async def handler(_):
            if (generation != self.generation or key != self.key or self.busy
                    or not any(current is row for current in self.rows)):
                return
            self.selected = row
            self.render_table()
            self.page.update()
            await self.open_action(action, row)
        return handler

    def row_menu_items(self, row):
        return [ft.PopupMenuItem(content=action.title,
                                 on_click=self.row_action_handler(action, row))
                for action in self.row_actions(row)]

    def row_cell(self, row, key, width):
        value = self.format_value(row.get(key))
        content = ft.Text(value, size=14, no_wrap=False)
        if key == "client_name":
            content = ft.Column([
                content,
                ft.Text(str(row.get("client_phone") or "Телефон не указан"),
                        size=12, color=ft.Colors.BLUE_GREY_700),
            ], spacing=3, tight=True)
        if key in {"status", "Статус", "Статус_закупки"} and value in STATUS_COLORS:
            background, foreground = STATUS_COLORS[value]
            content = ft.Container(
                ft.Text(value, size=12, weight=ft.FontWeight.W_600, color=foreground),
                bgcolor=background, border_radius=8,
                padding=ft.Padding.symmetric(horizontal=8, vertical=5),
            )
        text = ft.Container(content, width=width, padding=ft.Padding.symmetric(vertical=8),
                            alignment=ft.Alignment.CENTER_LEFT)
        items = self.row_menu_items(row)
        if items:
            return ft.ContextMenu(content=text, secondary_items=items)
        return text

    def column_widths(self, columns, has_actions):
        minimums = []
        weights = []
        for key in columns:
            label = LABELS.get(key, key).casefold()
            if key.casefold().startswith("id"):
                minimum, weight = 48, 0
            elif "дата" in label:
                minimum, weight = 96, 0
            elif "статус" in label:
                minimum, weight = 110, 0
            elif key in {"name", "client_name", "registrar", "performer"} or any(
                word in label for word in ("наименование", "фио", "фотограф", "менеджер", "состав")
            ):
                minimum, weight = 120, 2
            else:
                minimum, weight = 80, 1
            minimums.append(minimum)
            weights.append(weight)
        page_width = getattr(self.page, "width", None) or self.page.window.width or 1280
        overhead = 64 + 16 + 12 * (len(columns) - 1)
        if has_actions:
            overhead += 52
        if self.key == "queue":
            overhead += 40
        spare = max(0, page_width - RAIL_WIDTH - overhead - sum(minimums))
        total_weight = sum(weights) or 1
        return {key: minimum + spare * weight / total_weight
                for key, minimum, weight in zip(columns, minimums, weights)}

    def filter_rows(self, _):
        self.render_table()
        self.page.update()

    def visible_rows(self):
        query = self.search.value or ""
        status = self.status_filter.value
        return [row for row in self.rows if matches_record(row, query)
                and (status == "Все" or not self.status_filter.visible or row_status(row) == status)]

    @staticmethod
    def order_id(row):
        return row.get("ID_заказа", row.get("id"))

    def update_batch_controls(self):
        selected = [row for row in self.rows if self.order_id(row) in self.selected_ids]
        self.batch_count.value = f"Выбрано заказов — {len(selected)}"
        self.batch_start.disabled = not selected or any(row_status(row) != "Принят" for row in selected)
        self.batch_complete.disabled = not selected or any(row_status(row) != "В работе" for row in selected)
        if selected and self.batch_start.disabled and self.batch_complete.disabled:
            self.batch_count.value += " · выберите заказы с одним статусом"

    def batch_handler(self, new_status):
        async def handler(_):
            if (self.busy or self.key != "queue" or self.employee is None
                    or self.employee["Должность"] != "Фотограф"):
                return
            selected = [row for row in self.visible_rows() if self.order_id(row) in self.selected_ids]
            expected = "Принят" if new_status == "В работе" else "В работе"
            if not selected or any(row_status(row) != expected for row in selected):
                return
            ids = [self.order_id(row) for row in selected]
            title = "Начать выбранные заказы" if new_status == "В работе" else "Завершить выбранные заказы"
            await self.open_action(Action(title, "process_orders"), fixed_arguments=[ids, new_status])
        return handler

    def select_all(self, event):
        ids = {self.order_id(row) for row in self.visible_rows()}
        value = getattr(event, "data", None)
        selecting = value in (True, "true") if value is not None else not ids.issubset(self.selected_ids)
        if selecting:
            self.selected_ids.update(ids)
        else:
            self.selected_ids.difference_update(ids)
        self.render_table()
        self.page.update()

    def render_table(self):
        rows = self.visible_rows()
        if self.selected is not None and not any(self.selected is row for row in rows):
            self.selected = None
        if self.key == "queue":
            self.selected_ids.intersection_update(self.order_id(row) for row in rows)
            self.update_batch_controls()
        if not rows:
            self.table.content = ft.Text("Записей нет")
            return
        columns = list(rows[0])
        if "client_name" in columns:
            columns = [key for key in columns if key not in {"client_id", "client_phone"}]
        has_actions = any(self.row_actions(row) for row in rows)
        widths = self.column_widths(columns, has_actions)
        labels = LABELS | {"name": {"employees": "ФИО", "clients": "Имя"}.get(self.key, "Наименование")}
        headings = [ft.DataColumn(ft.Container(
            ft.Text(column_label(key, labels), size=12, no_wrap=False),
            width=widths[key], tooltip=key.replace("_", " "),
        )) for key in columns]
        if has_actions:
            headings.append(ft.DataColumn(ft.Container(width=40)))
        table_rows = []
        for row in rows:
            cells = [ft.DataCell(self.row_cell(row, key, widths[key])) for key in columns]
            if has_actions:
                cells.append(ft.DataCell(ft.PopupMenuButton(
                    tooltip="Действия со строкой", items=self.row_menu_items(row),
                    disabled=not self.row_actions(row),
                )))
            table_rows.append(ft.DataRow(
                selected=self.order_id(row) in self.selected_ids if self.key == "queue" else row is self.selected,
                on_select_change=self.selection_handler(row), cells=cells,
            ))
        self.table.content = ft.Column([ft.Row([ft.DataTable(
            columns=headings, rows=table_rows,
            show_checkbox_column=self.key == "queue", checkbox_horizontal_margin=8,
            on_select_all=self.select_all if self.key == "queue" else None,
            column_spacing=12, horizontal_margin=8,
            heading_row_height=64,
            data_row_min_height=52, data_row_max_height=float("inf"),
        )], scroll=ft.ScrollMode.AUTO)], scroll=ft.ScrollMode.AUTO)

    def selection_handler(self, row):
        def select(event):
            if self.key == "queue":
                identifier = self.order_id(row)
                value = getattr(event, "data", None)
                selecting = value in (True, "true") if value is not None else identifier not in self.selected_ids
                if selecting:
                    self.selected_ids.add(identifier)
                else:
                    self.selected_ids.discard(identifier)
            self.selected = None if row is self.selected else row
            self.render_table()
            self.page.update()
        return select

    @staticmethod
    def format_value(value):
        if value is None:
            return "—"
        if isinstance(value, Decimal):
            return f"{value:.2f}"
        return str(value)

    # Формы бизнес-операций

    async def open_action(self, action, row=None, fixed_arguments=None):
        if self.busy or self.repository is None:
            return
        generation = self.generation
        ticket = self.request
        direct = row is not None and not action.writing
        repository = self.repository
        selected = dict(row if row is not None else self.selected or {})
        source_rows = [dict(record) for record in self.rows]
        if action.method == "update_order_items" and not selected:
            self.status.value = "Выберите заказ в таблице, чтобы загрузить его состав и исторические цены"
            self.page.update()
            return
        sensitive = action.method in {"replace_employee", "regenerate_employee_token", "issue_employee_token"}
        if sensitive and not selected:
            self.status.value = "Выберите сотрудника в таблице перед выполнением кадровой операции"
            self.page.update()
            return
        choices = {}
        initial_pairs = []
        historical_prices = {}
        self.busy = True
        try:
            for _, kind in action.fields:
                entity = {"items": "services", "norms": "materials"}.get(kind, kind)
                if entity in {"services", "materials", "clients"} and entity not in choices:
                    choices[entity] = await asyncio.to_thread(repository.list, entity)
            if selected and action.method == "update_order_items":
                items = await asyncio.to_thread(repository.get_order_items, selected["id"])
                initial_pairs = [(row["ID_услуги"], row["Количество"]) for row in items]
                historical_prices = {row["ID_услуги"]: row["Цена_на_момент"] for row in items}
            if selected and action.method == "update_service_materials":
                norms = await asyncio.to_thread(repository.get_service_materials, selected["ID_услуги"])
                initial_pairs = [(row["ID_материала"], row["Количество_расхода"]) for row in norms]
        except (ValueError, RuntimeError, pyodbc.Error) as exc:
            if generation == self.generation:
                if isinstance(exc, pyodbc.Error) and exc.args and exc.args[0] == "28000":
                    self.logout()
                    self.login_error.value = error_message(exc)
                else:
                    self.status.value = error_message(exc)
                self.page.update()
            return
        finally:
            if generation == self.generation:
                self.busy = False
        if generation != self.generation:
            return
        controls = []
        readers = []
        if fixed_arguments is not None:
            controls.append(ft.Text(f"Заказы — {', '.join(str(value) for value in fixed_arguments[0])}"))
            controls.append(ft.Text(f"Новый статус — {fixed_arguments[1]}"))
        for label, kind in action.fields:
            control, reader = self.form_field(label, kind, choices, selected, initial_pairs, historical_prices)
            controls.append(control)
            readers.append(reader)
        confirmation = None
        if sensitive:
            name = selected.get("name", selected.get("ФИО", ""))
            controls.append(ft.Text(f"Сотрудник — {name}", weight=ft.FontWeight.BOLD))
            consequences = {
                "replace_employee": "Прежний сотрудник потеряет доступ. Активные заказы фотографа будут переданы замене.",
                "regenerate_employee_token": "Прежний токен перестанет действовать для новых подключений.",
                "issue_employee_token": "Сотрудник получит доступ к приложению.",
            }
            controls.append(ft.Text(consequences[action.method]))
            confirmation = ft.Checkbox(label="Подтверждаю операцию для выбранного сотрудника", value=False)
            controls.append(confirmation)
        error = ft.Text(color=ft.Colors.RED_700)
        progress = ft.ProgressBar(visible=False)
        cancel = ft.TextButton("Отмена", on_click=lambda _: self.close_dialog())

        async def submit(_):
            if self.busy or generation != self.generation or repository is not self.repository:
                return
            try:
                if confirmation is not None and not confirmation.value:
                    raise ValueError("Подтвердите кадровую операцию")
                arguments = fixed_arguments if fixed_arguments is not None else [reader() for reader in readers]
                context = selected
                if action.fields and action.fields[0][1] == "id":
                    id_keys = ("id", "ID_заказа", "ID_сотрудника", "ID_услуги", "ID_клиента", "ID_материала")
                    context = next((record for record in source_rows
                                    if any(record.get(key) == arguments[0] for key in id_keys)), selected)
                if action.method == "create_client":
                    context = next((record for record in source_rows
                                    if record.get("Телефон", record.get("phone")) == arguments[1]), {})
                if action.method in {"get_revenue", "get_service_popularity"} and arguments[0] > arguments[1]:
                    raise ValueError("Начало периода должно предшествовать окончанию")
            except (ValueError, InvalidOperation) as exc:
                error.value = str(exc) or "Проверьте значения полей"
                self.page.update()
                return
            self.busy = True
            save.disabled = True
            cancel.disabled = True
            progress.visible = True
            error.value = ""
            self.page.update()
            try:
                result = await asyncio.to_thread(getattr(repository, action.method), *arguments)
            except (ValueError, RuntimeError, pyodbc.Error) as exc:
                if generation == self.generation:
                    if isinstance(exc, pyodbc.Error) and exc.args and exc.args[0] == "28000":
                        self.logout()
                        self.login_error.value = error_message(exc)
                        self.page.update()
                    else:
                        error.value = error_message(exc, writing=action.writing)
            else:
                if generation == self.generation and (not direct or ticket == self.request):
                    self.close_dialog()
                    self_changed = (
                        action.method in {"replace_employee", "regenerate_employee_token"}
                        and arguments[0] == self.employee["ID_сотрудника"]
                    )
                    if action.writing and not self_changed:
                        await self.refresh()
                    if generation == self.generation:
                        self.show_result(action, arguments, result, context, choices)
            finally:
                if generation == self.generation:
                    self.busy = False
                    save.disabled = False
                    cancel.disabled = False
                    progress.visible = False
                    self.page.update()

        save = ft.FilledButton("Выполнить" if action.writing else "Показать", on_click=submit)
        if direct:
            self.status.value = ""
            self.progress.visible = True
            self.page.update()
            try:
                await submit(None)
            finally:
                if generation == self.generation and ticket == self.request:
                    self.progress.visible = False
                    self.status.value = error.value
                    self.page.update()
            return
        self.dialog = ft.AlertDialog(
            modal=True, title=ft.Text(action.title),
            content=ft.Column([*controls, error, progress], tight=True, width=580, scroll=ft.ScrollMode.AUTO),
            actions=[cancel, save],
        )
        self.page.show_dialog(self.dialog)

    def form_field(self, label, kind, choices, selected, initial_pairs=(), historical_prices=None):
        if kind == "clients":
            return self.client_picker(choices["clients"])
        if kind in {"items", "norms"}:
            return self.pair_editor(
                label, choices["services" if kind == "items" else "materials"], initial_pairs,
                historical_prices=(historical_prices or {}) if kind == "items" else None,
            )
        options = {
            "role": ("Директор", "Менеджер", "Фотограф"),
        }
        if kind in choices:
            control = ft.Dropdown(label=label, options=[
                ft.DropdownOption(key=str(row["id"]), text=f'{row["id"]} · {row["name"]}') for row in choices[kind]
            ])
        elif kind in options:
            control = ft.Dropdown(label=label, options=[ft.DropdownOption(key=value) for value in options[kind]])
        else:
            initial = ""
            if kind == "id":
                id_keys = ("id", "ID_заказа", "ID_сотрудника", "ID_услуги", "ID_клиента", "ID_материала")
                initial = str(next((selected[key] for key in id_keys if key in selected), ""))
            if kind == "text":
                initial = str(selected.get({"Имя": "Имя", "Телефон": "Телефон"}.get(label, ""), ""))
            if kind == "money":
                initial = str(selected.get("Цена", ""))
            if kind == "date":
                initial = date.today().isoformat()
            if kind in {"Отменён", "В работе", "Выполнен", "Выполнена", "Отменена"}:
                initial = kind
            control = ft.TextField(label=label, value=initial,
                                   read_only=initial == kind or (kind == "id" and bool(initial)),
                                   hint_text="ГГГГ-ММ-ДД" if kind == "date" else None)

        def read():
            value = (control.value or "").strip()
            if not value:
                raise ValueError(f"Заполните поле «{label}»")
            if kind in {"id", "number", "clients", "materials"}:
                number = int(value)
                if number <= 0:
                    raise ValueError(f"«{label}» должно быть больше нуля")
                return number
            if kind == "money":
                amount = Decimal(value.replace(",", "."))
                if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
                    raise ValueError("Введите положительную цену с точностью до копеек")
                return amount
            if kind == "date":
                return date.fromisoformat(value)
            return value
        return control, read

    def client_picker(self, clients):
        lookup = {str(client["id"]): client for client in clients}

        def options(rows):
            return [ft.DropdownOption(
                key=str(client["id"]),
                text=f'{client["name"]} · {client.get("phone") or "Телефон не указан"}',
            ) for client in rows]

        dropdown = ft.Dropdown(label="Клиент", options=options(clients))
        empty = ft.Text("Клиент не найден", visible=not clients, color=ft.Colors.BLUE_GREY_700)

        def filter_clients(_):
            found = [client for client in clients if matches_record(client, search.value or "")]
            dropdown.options = options(found)
            if dropdown.value not in {str(client["id"]) for client in found}:
                dropdown.value = None
            empty.visible = not found
            self.page.update()

        search = ft.TextField(label="Найти клиента по имени или телефону", on_change=filter_clients,
                              prefix_icon=ft.Icons.SEARCH)

        def read():
            if dropdown.value not in lookup:
                raise ValueError("Выберите клиента из списка")
            return lookup[dropdown.value]["id"]

        return ft.Column([search, dropdown, empty], tight=True, spacing=8), read

    def pair_editor(self, label, choices, initial_pairs=(), historical_prices=None):
        rows = ft.Column()
        preview = historical_prices is not None
        prices = {str(item["id"]): item.get("price") for item in choices}
        if preview:
            prices.update({str(key): value for key, value in historical_prices.items()})
        total = ft.Text(size=18, weight=ft.FontWeight.BOLD)

        def recalculate(_=None):
            amount = Decimal("0")
            valid = bool(rows.controls)
            seen = set()
            for row in rows.controls:
                item, quantity = row.controls[:2]
                item.error_text = None
                quantity.error = None
                duplicate = bool(item.value) and item.value in seen
                if duplicate:
                    item.error_text = "Услуга уже добавлена"
                seen.add(item.value)
                price = prices.get(item.value)
                try:
                    count = int(quantity.value or "0")
                    if not 1 <= count <= 2_147_483_647:
                        raise ValueError
                except ValueError:
                    count = 0
                    quantity.error = "Введите положительное целое количество"
                line = row.controls[3].controls
                if price is None:
                    line[0].value = "Цена —"
                    line[1].value = "Сумма —"
                    valid = False
                    continue
                price = Decimal(str(price))
                line[0].value = f"{price:.2f} ₽ / ед."
                if not count or duplicate:
                    line[1].value = "Сумма —"
                    valid = False
                    continue
                subtotal = price * count
                line[1].value = f"{subtotal:.2f} ₽"
                amount += subtotal
            total.value = f"Предварительный итог — {amount:.2f} ₽" if valid else "Итог — заполните корректный состав"
            if _ is not None:
                self.page.update()

        def add(_=None):
            item = ft.Dropdown(label="Услуга / материал", expand=True, options=[
                ft.DropdownOption(key=str(row["id"]), text=f'{row["id"]} · {row["name"]}') for row in choices
            ])
            quantity = ft.TextField(label="Количество", value="1", width=105)
            row = ft.Row([item, quantity])
            def remove(_):
                rows.controls.remove(row)
                if preview:
                    recalculate()
                self.page.update()
            row.controls.append(ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Удалить строку", on_click=remove))
            if preview:
                row.controls.append(ft.Column([ft.Text(size=12), ft.Text(weight=ft.FontWeight.W_600)], width=140, spacing=4))
                item.on_select = recalculate
                quantity.on_change = recalculate
            rows.controls.append(row)
            if _ is not None:
                if preview:
                    recalculate()
                self.page.update()
        for item_id, quantity in initial_pairs:
            add()
            rows.controls[-1].controls[0].value = str(item_id)
            rows.controls[-1].controls[1].value = str(quantity)
        if not initial_pairs:
            add()
        if preview:
            recalculate()
        def read():
            result = []
            for row in rows.controls:
                item, quantity = row.controls[:2]
                if not item.value:
                    raise ValueError("Выберите услугу или материал в каждой строке")
                count = int(quantity.value or "0")
                if not 1 <= count <= 2_147_483_647:
                    raise ValueError("Количество должно быть положительным целым числом в пределах SQL int")
                result.append((int(item.value), count))
            if not result:
                raise ValueError("Добавьте хотя бы одну позицию")
            if len({item_id for item_id, _ in result}) != len(result):
                raise ValueError("Объедините повторяющиеся услуги или материалы в одну позицию")
            return result
        controls = [ft.Text(label), rows, ft.TextButton("Добавить строку", on_click=add)]
        if preview:
            controls.append(total)
        return ft.Column(controls), read

    # Результаты операций и выдача токенов

    def close_dialog(self):
        if self.dialog:
            for control in self.dialog.content.controls:
                if isinstance(control, ft.TextField) and "токен" in str(control.label).lower():
                    control.value = ""
                if isinstance(control, ft.TextButton):
                    control.action = None
            self.dialog.open = False
            self.dialog = None
        self.page.update()

    def show_result(self, action, arguments, result, context=None, choices=None):
        if action.method == "process_orders":
            self.show_batch_result(result)
            return
        generation = self.generation
        if isinstance(result, dict):
            records = [result]
        elif isinstance(result, list):
            records = result
        else:
            records = [{"Результат": result}]
        controls = []
        content_width = 620
        if isinstance(result, list):
            table = result_table(records)
            controls.append(table)
            content_width = max(content_width, table.width or 0)
        page_width = getattr(self.page, "width", None) or self.page.window.width or 1280
        content_width = min(content_width, max(240, page_width - 64))
        for record in records if not isinstance(result, list) else []:
            for key, value in record.items():
                if key == "Токен":
                    controls.append(ft.TextField(label="Новый токен · сохраните перед закрытием", value=value, read_only=True))
                    controls.append(ft.TextButton("Копировать токен", icon=ft.Icons.CONTENT_COPY,
                                                  action=ft.CopyToClipboard(value)))
                else:
                    controls.append(ft.Text(f"{key.replace('_', ' ')} — {self.format_value(value)}", selectable=True))
            controls.append(ft.Divider())
        if not records:
            if not isinstance(result, list):
                controls.append(ft.Text("Нет строк результата"))
        duplicate_client = action.method == "create_client" and isinstance(result, dict) and not result.get("Создан", True)
        if duplicate_client:
            controls.insert(0, ft.Text("Этот телефон уже есть в базе. Возвращена запись существующего клиента."))
        self_replaced = (
            action.method in {"replace_employee", "regenerate_employee_token"}
            and arguments[0] == self.employee["ID_сотрудника"]
        )
        if self_replaced:
            controls.append(ft.Text("После сохранения токена войдите заново."))
        def dismiss(_):
            for control in controls:
                if isinstance(control, ft.TextField):
                    control.value = ""
                if isinstance(control, ft.TextButton):
                    control.action = None
            if self_replaced and self.employee is not None and generation == self.generation:
                self.logout()
        def done(event):
            self.close_dialog()
            dismiss(event)
        self.dialog = ft.AlertDialog(
            modal=True, title=ft.Text(result_title(action, arguments, result, context, choices)),
            content=ft.Column(controls, tight=True, width=content_width, scroll=ft.ScrollMode.AUTO),
            inset_padding=ft.Padding.symmetric(horizontal=12, vertical=24),
            content_padding=20,
            title_padding=ft.Padding.only(left=20, right=20, top=20, bottom=12),
            actions=[ft.TextButton("Закрыть", on_click=done)],
            on_dismiss=dismiss,
        )
        self.page.show_dialog(self.dialog)

    def show_batch_result(self, records):
        successful = sum(bool(record["Успех"]) for record in records)
        table_rows = []
        for record in records:
            success = bool(record["Успех"])
            color = ft.Colors.GREEN_800 if success else ft.Colors.RED_800
            table_rows.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(str(record["ID_заказа"]))),
                ft.DataCell(ft.Text("Успешно" if success else "Ошибка", color=color)),
                ft.DataCell(ft.Text(self.format_value(record.get("Код_ошибки")))),
                ft.DataCell(ft.Container(ft.Text(str(record.get("Сообщение") or "—"), no_wrap=False), width=280)),
            ]))
        table = ft.DataTable(
            columns=[ft.DataColumn(ft.Text(label)) for label in ("", "Результат", "Код", "Сообщение")],
            rows=table_rows, column_spacing=12, horizontal_margin=8,
            data_row_min_height=48, data_row_max_height=float("inf"),
        )
        self.dialog = ft.AlertDialog(
            modal=True, title=ft.Text(f"Пакетная обработка завершена · заказов {len(records)}"),
            content=ft.Column([
                ft.Text(f"Успешно — {successful} · Ошибок — {len(records) - successful}"),
                ft.Row([table], scroll=ft.ScrollMode.AUTO),
            ], tight=True, width=660, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("Закрыть", on_click=lambda _: self.close_dialog())],
        )
        self.page.show_dialog(self.dialog)
