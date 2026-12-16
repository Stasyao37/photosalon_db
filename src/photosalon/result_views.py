from __future__ import annotations

from decimal import Decimal

import flet as ft


LABELS = {
    "ID_заказа": "№ заказа", "ID_услуги": "№ услуги", "ID_материала": "№ материала",
    "ID_сотрудника": "№ сотрудника", "Дата_заказа": "Дата",
    "Цена_на_момент": "Цена заказа, ₽", "Текущая_цена": "Текущая цена, ₽",
    "Итоговая_сумма": "Сумма, ₽", "Сумма_строки": "Сумма позиции, ₽",
    "Необходимое_количество": "Требуется", "Количество_расхода": "Расход",
    "Продано_единиц": "Продано", "Количество_заказов": "Заказов",
}


def format_value(value):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Да" if value else "Нет"
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    return str(value)


def column_label(key, labels):
    normalized = key.casefold()
    if normalized == "id" or normalized.startswith("id_") or normalized.endswith("_id"):
        return ""
    return labels.get(key, key.replace('_', ' '))


def result_table(records):
    if not records:
        return ft.Text("Записей нет")
    keys = list(dict.fromkeys(key for record in records for key in record))
    widths = {key: 48 if not column_label(key, LABELS) else 130 for key in keys}
    table = ft.DataTable(
        columns=[ft.DataColumn(ft.Container(
            ft.Text(column_label(key, LABELS), size=12), width=widths[key], tooltip=key.replace('_', ' '),
        )) for key in keys],
        rows=[ft.DataRow(cells=[ft.DataCell(ft.Container(
            ft.Text(format_value(record.get(key)), size=14, selectable=True, no_wrap=False),
            width=widths[key], padding=ft.Padding.symmetric(vertical=8),
        )) for key in keys]) for record in records],
        column_spacing=12, horizontal_margin=8,
        heading_row_height=64, data_row_min_height=48, data_row_max_height=float('inf'),
    )
    return ft.Row([table], scroll=ft.ScrollMode.AUTO)
