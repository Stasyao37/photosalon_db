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


def result_title(action, arguments, result, record=None, choices=None):
    record = record or {}
    choices = choices or {}
    output = result if isinstance(result, dict) else {}
    method = action.method
    name = record.get('name') or record.get('Имя') or record.get('ФИО') or record.get('Наименование')
    order_titles = {
        'get_order_items': 'Состав заказа',
        'get_order_requirements': 'Потребность материалов заказа',
        'create_order': 'Создан заказ',
        'update_order_items': 'Обновлён состав заказа',
        'update_order_status': 'Изменён статус заказа',
    }
    if method in order_titles:
        identifier = output.get('ID_заказа', '—' if method == 'create_order' else arguments[0])
        client = record.get('client_name') or record.get('Клиент')
        if method == 'create_order':
            client = next((row['name'] for row in choices.get('clients', []) if row['id'] == arguments[0]), None)
        subject = f'{identifier}, {client}' if client else str(identifier)
        title = f'{order_titles[method]} {subject}'
        if method == 'update_order_status':
            title += f' — {arguments[1]}'
        return title
    if method == 'get_client_history':
        return f'История клиента {name or arguments[0]}'
    if method == 'create_client':
        if not output.get('Создан', True):
            return f'Клиент {name or output.get("ID_клиента", "")} уже существует'
        return f'Создан клиент {output.get("Имя") or arguments[0]}'
    if method == 'update_client':
        return f'Обновлены данные клиента {arguments[1]}'
    if method == 'hire_employee':
        return f'Принят сотрудник {output.get("ФИО") or arguments[0]}'
    if method == 'replace_employee':
        return f'Замена сотрудника {name or arguments[0]} → {output.get("ФИО_нового") or arguments[1]}'
    if method in {'issue_employee_token', 'regenerate_employee_token'}:
        prefix = 'Выдан токен сотрудника' if method == 'issue_employee_token' else 'Перевыпущен токен сотрудника'
        return f'{prefix} {name or arguments[0]}'
    service_titles = {
        'get_service_materials': 'Нормы услуги', 'update_service_materials': 'Обновлены нормы услуги',
        'update_service_price': 'Изменена цена услуги', 'create_service': 'Создана услуга',
    }
    if method in service_titles:
        subject = output.get('Наименование') or (arguments[0] if method == 'create_service' else name or arguments[0])
        return f'{service_titles[method]} «{subject}»'
    if method == 'create_material':
        return f'Создан материал «{output.get("Наименование") or arguments[0]}»'
    if method == 'write_off_material':
        return f'Списание материала «{name or arguments[0]}»'
    if method in {'create_purchase', 'update_purchase_status'}:
        identifier = output.get('ID_закупки', '—' if method == 'create_purchase' else arguments[0])
        if method == 'create_purchase':
            material = next((row['name'] for row in choices.get('materials', []) if row['id'] == arguments[0]), None)
            return f'Создана закупка {identifier}' + (f', {material}' if material else '')
        return f'Закупка {identifier} — {arguments[1]}'
    if method == 'generate_purchases':
        return f'Сформированы закупки · {len(result)}'
    if method in {'get_revenue', 'get_service_popularity'}:
        return f'{action.title} · {arguments[0]:%d.%m.%Y} — {arguments[1]:%d.%m.%Y}'
    return action.title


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
    width = sum(widths.values()) + 12 * (len(keys) - 1) + 16
    return ft.Row([table], width=width, scroll=ft.ScrollMode.AUTO)
