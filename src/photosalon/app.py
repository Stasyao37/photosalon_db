from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import flet as ft

from .config import load_config
from .repository import Record, Repository
from .repositories.mock import MockRepository
from .repositories.mssql import MssqlRepository


STATUS_COLORS = {
    "Принят": ft.Colors.BLUE,
    "В работе": ft.Colors.ORANGE,
    "Выполнен": ft.Colors.GREEN,
    "Отменён": ft.Colors.RED,
    "Создана": ft.Colors.BLUE,
    "Выполнена": ft.Colors.GREEN,
    "Отменена": ft.Colors.RED,
}


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str = "text"
    options: tuple[str, ...] = ()
    reference: str | None = None
    reference_field: str = "name"


@dataclass(frozen=True)
class Entity:
    key: str
    title: str
    singular: str
    icon: str
    fields: tuple[Field, ...]
    columns: tuple[str, ...]
    search_fields: tuple[str, ...]


ENTITIES = (
    Entity("orders", "Заказы", "заказ", ft.Icons.RECEIPT_LONG, (
        Field("client_id", "Клиент", "reference", reference="clients"),
        Field("registrar_id", "Менеджер", "reference", reference="employees"),
        Field("performer_id", "Фотограф", "reference", reference="employees"),
        Field("date", "Дата", "date"),
        Field("status", "Статус", "select", ("Принят", "В работе", "Выполнен", "Отменён")),
        Field("total", "Итоговая сумма", "money"),
    ), ("id", "date", "client_id", "status", "total"), ("date", "client_id", "status")),
    Entity("clients", "Клиенты", "клиента", ft.Icons.PEOPLE, (
        Field("name", "Имя"),
        Field("phone", "Номер телефона"),
    ), ("id", "name", "phone"), ("name", "phone")),
    Entity("services", "Услуги", "услугу", ft.Icons.PHOTO_CAMERA, (
        Field("name", "Наименование"),
        Field("price", "Цена", "money"),
    ), ("id", "name", "price"), ("name",)),
    Entity("materials", "Материалы", "материал", ft.Icons.INVENTORY_2, (
        Field("name", "Наименование"),
        Field("stock", "Остаток", "number"),
    ), ("id", "name", "stock"), ("name",)),
    Entity("employees", "Сотрудники", "сотрудника", ft.Icons.BADGE, (
        Field("name", "ФИО"),
        Field("role", "Должность", "select", ("Директор", "Менеджер", "Фотограф")),
        Field("status", "Статус", "select", ("Действующий", "Уволен")),
    ), ("id", "name", "role", "status"), ("name", "role", "status")),
    Entity("purchases", "Закупки", "закупку", ft.Icons.LOCAL_SHIPPING, (
        Field("material_id", "Материал", "reference", reference="materials"),
        Field("employee_id", "Оформил", "reference", reference="employees"),
        Field("quantity", "Количество", "number"),
        Field("date", "Дата", "date"),
        Field("status", "Статус", "select", ("Создана", "Выполнена", "Отменена")),
    ), ("id", "date", "material_id", "quantity", "status"), ("date", "material_id", "status")),
    Entity("order_items", "Состав заказов", "позицию заказа", ft.Icons.LIST_ALT, (
        Field("order_id", "Заказ", "reference", reference="orders", reference_field="id"),
        Field("service_id", "Услуга", "reference", reference="services"),
        Field("quantity", "Количество", "number"),
        Field("price", "Цена на момент заказа", "money"),
    ), ("id", "order_id", "service_id", "quantity", "price"), ("order_id", "service_id")),
    Entity("consumption", "Нормы расхода", "норму расхода", ft.Icons.SCALE, (
        Field("service_id", "Услуга", "reference", reference="services"),
        Field("material_id", "Материал", "reference", reference="materials"),
        Field("quantity", "Количество расхода", "number"),
    ), ("id", "service_id", "material_id", "quantity"), ("service_id", "material_id")),
)

COLUMN_LABELS = {
    "id": "ID",
    "name": "Наименование",
    "phone": "Телефон",
    "price": "Цена, ₽",
    "stock": "Остаток",
    "client_id": "Клиент",
    "registrar_id": "Регистратор",
    "performer_id": "Исполнитель",
    "date": "Дата",
    "status": "Статус",
    "total": "Сумма, ₽",
    "role": "Должность",
    "material_id": "Материал",
    "employee_id": "Сотрудник",
    "quantity": "Количество",
    "order_id": "Заказ",
    "service_id": "Услуга",
}


class PhotosalonApp:
    def __init__(self, page: ft.Page) -> None:
        self.page = page
        try:
            config = load_config()
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc
        self.config = config
        self.repository: Repository
        if config.data_source == "mssql":
            raise RuntimeError("Вход в MSSQL по токену ещё не реализован")
        else:
            self.repository = MockRepository()
        self.views: dict[str, ft.Control] = {}
        self.current_key = "dashboard"
        self.database_connected = False
        self.database_log: list[str] = []
        self.content = ft.Container(expand=True, padding=24)

    def build(self) -> None:
        self.page.title = "Фотосалон — панель управления"
        self.page.theme = ft.Theme(color_scheme_seed=ft.Colors.TEAL)
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.window.width = 1280
        self.page.window.height = 760
        self.page.window.min_width = 920
        self.page.window.min_height = 600

        destinations = [
            ft.NavigationRailDestination(icon=ft.Icons.DASHBOARD, label="Обзор"),
            ft.NavigationRailDestination(icon=ft.Icons.STORAGE, label="Базы данных"),
            *(ft.NavigationRailDestination(icon=entity.icon, label=entity.title) for entity in ENTITIES),
        ]
        rail = ft.NavigationRail(
            selected_index=0,
            label_type=ft.NavigationRailLabelType.ALL,
            min_width=84,
            min_extended_width=210,
            extended=True,
            destinations=destinations,
            on_change=self.navigate,
        )
        self.page.add(ft.Row([rail, ft.VerticalDivider(width=1), self.content], expand=True))
        self.show("dashboard")

    def navigate(self, event: ft.ControlEvent) -> None:
        keys = ["dashboard", "database", *(entity.key for entity in ENTITIES)]
        self.show(keys[event.control.selected_index])

    def show(self, key: str) -> None:
        self.current_key = key
        if key == "dashboard":
            self.content.content = self.dashboard_view()
        elif key == "database":
            self.content.content = self.database_view()
        else:
            entity = next(item for item in ENTITIES if item.key == key)
            self.content.content = self.entity_view(entity)
        self.page.update()

    def notify(self, message: str, error: bool = False) -> None:
        self.page.show_dialog(
            ft.SnackBar(
                content=message,
                bgcolor=ft.Colors.RED_400 if error else ft.Colors.TEAL_700,
                show_close_icon=True,
            )
        )

    def dashboard_view(self) -> ft.Control:
        stats = self.repository.stats()
        cards = ft.Row(
            [
                self.stat_card("Выручка", f"{stats['revenue']:,.0f} ₽".replace(",", " "), ft.Icons.PAYMENTS, ft.Colors.TEAL),
                self.stat_card("Заказов", str(stats["orders"]), ft.Icons.RECEIPT_LONG, ft.Colors.BLUE),
                self.stat_card("В очереди", str(stats["queue"]), ft.Icons.PENDING_ACTIONS, ft.Colors.ORANGE),
                self.stat_card("Клиентов", str(stats["clients"]), ft.Icons.PEOPLE, ft.Colors.PURPLE),
                self.stat_card("Низкий остаток", str(stats["low_stock"]), ft.Icons.WARNING, ft.Colors.RED),
            ],
            wrap=True,
            spacing=12,
            run_spacing=12,
        )
        queue = self.repository.list("orders")
        queue.sort(key=lambda row: row["date"], reverse=True)
        rows = []
        client_names = self.repository.labels("clients")
        for order in queue:
            if order["status"] not in {"Принят", "В работе"}:
                continue
            rows.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(f"#{order['id']}")),
                ft.DataCell(ft.Text(order["date"])),
                ft.DataCell(ft.Text(client_names.get(order["client_id"], "—"))),
                ft.DataCell(ft.Text(order["status"], color=STATUS_COLORS[order["status"]])),
                ft.DataCell(ft.Text(f"{order['total']:.2f} ₽")),
            ]))
        return ft.Column(
            [
                self.heading("Обзор", "Оперативные показатели фотосалона"),
                cards,
                ft.Container(height=12),
                self.section_title("Очередь заказов"),
                ft.Row([
                    ft.DataTable(
                        columns=[
                            ft.DataColumn(ft.Text("№")),
                            ft.DataColumn(ft.Text("Дата")),
                            ft.DataColumn(ft.Text("Клиент")),
                            ft.DataColumn(ft.Text("Статус")),
                            ft.DataColumn(ft.Text("Сумма"), numeric=True),
                        ],
                        rows=rows,
                    )
                ], scroll=ft.ScrollMode.AUTO),
                ft.Container(
                    content=ft.Row([
                        ft.Icon(ft.Icons.INFO_OUTLINE, color=ft.Colors.BLUE_700),
                        ft.Text(
                            "Демо-режим: CRUD изменяет данные в памяти.",
                            size=12,
                        ),
                    ]),
                    padding=12,
                    border=ft.Border.all(1, ft.Colors.BLUE_100),
                    border_radius=8,
                ),
            ],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            spacing=14,
        )

    def database_view(self) -> ft.Control:
        metadata = self.repository.database_metadata()
        status_text = "Подключено (демо)" if self.database_connected else "Не подключено"
        status_color = ft.Colors.GREEN if self.database_connected else ft.Colors.ORANGE

        connection_card = ft.Container(
            padding=20,
            border=ft.Border.all(1, ft.Colors.BLUE_GREY_100),
            border_radius=12,
            bgcolor=ft.Colors.WHITE,
            content=ft.Column([
                ft.Row([
                    ft.Row([
                        ft.Container(
                            ft.Icon(ft.Icons.DNS, color=ft.Colors.TEAL, size=28),
                            width=52,
                            height=52,
                            bgcolor=ft.Colors.TEAL_50,
                            border_radius=26,
                            alignment=ft.Alignment.CENTER,
                        ),
                        ft.Column([
                            ft.Text(metadata["database"], size=20, weight=ft.FontWeight.BOLD),
                            ft.Text(metadata["engine"]),
                        ], spacing=2),
                    ]),
                    ft.Container(
                        ft.Text(status_text, color=status_color, weight=ft.FontWeight.BOLD),
                        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                        bgcolor=ft.Colors.with_opacity(0.10, status_color),
                        border_radius=16,
                    ),
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ft.Divider(),
                ft.Row([
                    ft.TextField(label="Источник", value=metadata["server"], read_only=True, expand=2),
                    ft.TextField(label="База", value=metadata["database"], read_only=True, expand=2),
                    ft.TextField(label="Архитектура", value=metadata["api"], read_only=True, expand=2),
                ], wrap=True),
                ft.Row([
                    ft.FilledButton(
                        "Проверить подключение",
                        icon=ft.Icons.LINK,
                        on_click=self.check_database_connection,
                    ),
                    ft.OutlinedButton(
                        "Отключиться",
                        icon=ft.Icons.LINK_OFF,
                        disabled=not self.database_connected,
                        on_click=self.disconnect_database,
                    ),
                ]),
            ], spacing=14),
        )

        tables = ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Таблица")),
                ft.DataColumn(ft.Text("Записей в демо"), numeric=True),
                ft.DataColumn(ft.Text("Статус")),
            ],
            rows=[
                ft.DataRow(cells=[
                    ft.DataCell(ft.Text(name)),
                    ft.DataCell(ft.Text(str(count))),
                    ft.DataCell(ft.Text("Доступна" if self.database_connected else "Ожидает подключения",
                                         color=ft.Colors.GREEN if self.database_connected else ft.Colors.BLUE_GREY)),
                ])
                for name, count in metadata["tables"]
            ],
        )
        views = ft.Row(
            [
                ft.Container(
                    ft.Row([ft.Icon(ft.Icons.VISIBILITY, size=16), ft.Text(view)]),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    border=ft.Border.all(1, ft.Colors.BLUE_GREY_100),
                    border_radius=16,
                )
                for view in metadata["views"]
            ],
            spacing=8,
            run_spacing=8,
            wrap=True,
        )
        log = self.database_log or ["Проверка подключения ещё не выполнялась."]
        return ft.Column([
            self.heading("Базы данных", "Наглядная проверка подключения SQL Server для защиты"),
            connection_card,
            ft.Container(
                ft.Row([
                    ft.Icon(ft.Icons.INFO_OUTLINE, color=ft.Colors.BLUE_700),
                    ft.Text(
                        "В mock-режиме подключение к SQL Server не требуется.",
                        size=12,
                    ),
                ]),
                padding=12,
                bgcolor=ft.Colors.BLUE_50,
                border_radius=8,
            ),
            self.section_title("Обнаруженные таблицы"),
            ft.Row([tables], scroll=ft.ScrollMode.AUTO),
            self.section_title("Представления для отчётов"),
            views,
            self.section_title("Журнал подключения"),
            ft.Container(
                ft.Column([ft.Text(line, size=12, selectable=True) for line in log]),
                padding=12,
                bgcolor=ft.Colors.GREY_100,
                border_radius=8,
            ),
        ], scroll=ft.ScrollMode.AUTO, spacing=14, expand=True)

    def check_database_connection(self, _: ft.ControlEvent) -> None:
        if self.config.data_source == "mock":
            self.database_connected = True
            self.database_log = [
                "1. Приложение работает в mock-режиме.",
                "2. Подключение к SQL Server не выполнялось.",
                "3. Демо-данные загружены в память.",
            ]
            message = "Mock-режим активен"
        else:
            try:
                self.repository.check_connection()
            except (RuntimeError, NotImplementedError) as exc:
                self.database_connected = False
                self.database_log = [str(exc)]
                self.notify(str(exc), error=True)
                self.show("database")
                return
            self.database_connected = True
            self.database_log = ["Подключение к SQL Server установлено."]
            message = "Подключение к SQL Server установлено"
        self.show("database")
        self.notify(message)

    def disconnect_database(self, _: ft.ControlEvent) -> None:
        self.database_connected = False
        self.database_log = ["Соединение закрыто пользователем."]
        self.show("database")
        self.notify("Соединение закрыто")

    def entity_view(self, entity: Entity) -> ft.Control:
        search = ft.TextField(
            label="Поиск",
            hint_text="Введите часть имени, телефона, даты или статуса",
            prefix_icon=ft.Icons.SEARCH,
            width=420,
        )
        table = ft.DataTable(
            columns=[
                *(ft.DataColumn(ft.Text(COLUMN_LABELS.get(key, key))) for key in entity.columns),
                ft.DataColumn(ft.Text("")),
            ],
            rows=[],
            heading_row_color=ft.Colors.GREY_100,
        )

        def refresh(_: Any = None) -> None:
            query = (search.value or "").strip().casefold()
            records = self.repository.list(entity.key)
            rows = []
            for record in records:
                haystack = " ".join(self.display_value(entity, field, record) for field in entity.search_fields)
                if query and query not in haystack.casefold():
                    continue
                rows.append(ft.DataRow(
                    cells=[
                        *(ft.DataCell(self.value_control(field, record, entity)) for field in entity.columns),
                        ft.DataCell(ft.Row([
                            ft.IconButton(ft.Icons.EDIT_OUTLINED, tooltip="Редактировать",
                                         on_click=lambda _, r=record: self.open_editor(entity, r, refresh)),
                            ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Удалить",
                                         icon_color=ft.Colors.RED_400,
                                         on_click=lambda _, r=record: self.confirm_delete(entity, r, refresh)),
                        ], spacing=0)),
                    ],
                ))
            table.rows = rows
            self.page.update()

        search.on_change = refresh
        header = ft.Row([
            self.heading(entity.title, self.entity_subtitle(entity)),
            ft.FilledButton("Добавить", icon=ft.Icons.ADD,
                            on_click=lambda _: self.open_editor(entity, None, refresh)),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        refresh()
        return ft.Column(
            [header, search, ft.Container(content=ft.Row([table], scroll=ft.ScrollMode.AUTO), expand=True)],
            spacing=14,
            expand=True,
        )

    def entity_subtitle(self, entity: Entity) -> str:
        examples = {
            "orders": "Регистрация, исполнение и контроль статусов",
            "clients": "Карточки клиентов и контактные данные",
            "services": "Прайс-лист услуг фотосалона",
            "materials": "Остатки расходных материалов",
            "employees": "Действующие и уволенные сотрудники",
            "purchases": "Поступления материалов на склад",
            "order_items": "Услуги, количество и цена на момент заказа",
            "consumption": "Материалы, требуемые для каждой услуги",
        }
        return examples[entity.key]

    def value_control(self, key: str, record: Record, entity: Entity) -> ft.Control:
        text = self.display_value(entity, key, record)
        if key == "status":
            return ft.Container(
                content=ft.Text(text, color=STATUS_COLORS.get(text, ft.Colors.BLUE_GREY), size=12),
                padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                bgcolor=ft.Colors.with_opacity(0.08, STATUS_COLORS.get(text, ft.Colors.BLUE_GREY)),
                border_radius=12,
            )
        if key == "stock" and int(record[key]) < 20:
            return ft.Text(text, color=ft.Colors.RED, weight=ft.FontWeight.BOLD)
        return ft.Text(text)

    def display_value(self, entity: Entity, key: str, record: Record) -> str:
        value = record.get(key, "")
        field = next((item for item in entity.fields if item.key == key), None)
        if field and field.reference:
            labels = self.repository.labels(field.reference, field.reference_field)
            prefix = "№" if field.reference_field == "id" else ""
            return prefix + labels.get(int(value), "—")
        if key in {"price", "total"}:
            return f"{float(value):.2f} ₽"
        return str(value)

    def open_editor(self, entity: Entity, record: Record | None, refresh: Callable[[], None]) -> None:
        controls: dict[str, ft.Control] = {}
        form_fields: list[ft.Control] = []
        for field in entity.fields:
            initial = "" if record is None else record.get(field.key, "")
            if field.kind in {"select", "reference"}:
                if field.reference:
                    labels = self.repository.labels(field.reference, field.reference_field)
                    options = [ft.DropdownOption(key=str(key), text=str(value)) for key, value in labels.items()]
                else:
                    options = [ft.DropdownOption(key=item, text=item) for item in field.options]
                control = ft.Dropdown(
                    label=field.label,
                    value=str(initial) if initial != "" else None,
                    options=options,
                    width=500,
                )
            else:
                control = ft.TextField(
                    label=field.label,
                    value=str(initial),
                    keyboard_type=ft.KeyboardType.NUMBER if field.kind in {"number", "money"} else ft.KeyboardType.TEXT,
                    hint_text="ГГГГ-ММ-ДД" if field.kind == "date" else None,
                    width=500,
                )
            controls[field.key] = control
            form_fields.append(control)

        error_text = ft.Text(color=ft.Colors.RED, visible=False)

        def save(_: Any) -> None:
            try:
                updated = {} if record is None else dict(record)
                for field in entity.fields:
                    value = getattr(controls[field.key], "value", None)
                    if value is None or not str(value).strip():
                        raise ValueError(f"Заполните поле «{field.label}»")
                    if field.kind in {"number", "reference"}:
                        updated[field.key] = int(value)
                    elif field.kind == "money":
                        updated[field.key] = float(value.replace(",", "."))
                    else:
                        updated[field.key] = str(value).strip()
                if self.current_key == "orders" and updated.get("total", 0) <= 0:
                    raise ValueError("Сумма заказа должна быть больше нуля")
                self.repository.save(entity.key, updated)
                dialog.open = False
                self.page.update()
                refresh()
                self.notify("Изменения сохранены")
            except (ValueError, TypeError) as exc:
                error_text.value = str(exc)
                error_text.visible = True
                self.page.update()

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"{'Изменить' if record else 'Добавить'} {entity.singular}"),
            content=ft.Column([*form_fields, error_text], tight=True, width=520, scroll=ft.ScrollMode.AUTO),
            actions=[
                ft.TextButton("Отмена", on_click=lambda _: self.close_dialog(dialog)),
                ft.FilledButton("Сохранить", on_click=save),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self.page.show_dialog(dialog)

    def confirm_delete(self, entity: Entity, record: Record, refresh: Callable[[], None]) -> None:
        def remove(_: Any) -> None:
            try:
                self.repository.delete(entity.key, record["id"])
                self.close_dialog(dialog)
                refresh()
                self.notify("Запись удалена")
            except ValueError as exc:
                self.close_dialog(dialog)
                self.notify(str(exc), error=True)

        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Удалить запись?"),
            content=ft.Text(f"Запись #{record['id']} будет удалена из раздела «{entity.title}»."),
            actions=[
                ft.TextButton("Отмена", on_click=lambda _: self.close_dialog(dialog)),
                ft.FilledButton("Удалить", icon=ft.Icons.DELETE, bgcolor=ft.Colors.RED, on_click=remove),
            ],
        )
        self.page.show_dialog(dialog)

    def close_dialog(self, dialog: ft.AlertDialog) -> None:
        dialog.open = False
        self.page.update()

    @staticmethod
    def heading(title: str, subtitle: str) -> ft.Control:
        return ft.Column([
            ft.Text(title, theme_style=ft.TextThemeStyle.HEADLINE_MEDIUM, weight=ft.FontWeight.BOLD),
            ft.Text(subtitle, color=ft.Colors.BLUE_GREY_600),
        ], spacing=2)

    @staticmethod
    def section_title(title: str) -> ft.Control:
        return ft.Text(title, size=18, weight=ft.FontWeight.W_600)

    @staticmethod
    def stat_card(title: str, value: str, icon: str, color: str) -> ft.Control:
        return ft.Container(
            width=220,
            padding=16,
            bgcolor=ft.Colors.WHITE,
            border=ft.Border.all(1, ft.Colors.BLUE_GREY_100),
            border_radius=12,
            content=ft.Row([
                ft.Container(
                    ft.Icon(icon, color=color, size=26),
                    width=48,
                    height=48,
                    bgcolor=ft.Colors.with_opacity(0.10, color),
                    border_radius=24,
                    alignment=ft.Alignment.CENTER,
                ),
                ft.Column([
                    ft.Text(title, color=ft.Colors.BLUE_GREY_600, size=12),
                    ft.Text(value, size=22, weight=ft.FontWeight.BOLD),
                ], spacing=1),
            ]),
        )


def main(page: ft.Page) -> None:
    config = load_config()
    if config.data_source == "mssql":
        from .mssql_ui import MssqlApp

        MssqlApp(page, config).build()
    else:
        PhotosalonApp(page).build()


if __name__ == "__main__":
    ft.run(main)
