from __future__ import annotations

import asyncio
import math
from datetime import date, timedelta

import flet as ft
import flet_charts as fc
import pyodbc

from .result_views import format_value, result_table
from .session import error_message


def revenue_grouping(start, end):
    days = (end - start).days
    if days <= 31:
        return 'day'
    if days <= 120:
        return 'week'
    if days <= 730:
        return 'month'
    return 'year'


def revenue_periods(start, end, grouping):
    def beginning(value):
        if grouping == 'week':
            return value - timedelta(days=value.weekday())
        if grouping == 'month':
            return value.replace(day=1)
        if grouping == 'year':
            return value.replace(month=1, day=1)
        return value

    current, last = beginning(start), beginning(end)
    periods = []
    while True:
        periods.append(current)
        if current == last:
            return periods
        if grouping == 'year':
            current = current.replace(year=current.year + 1)
        elif grouping == 'month':
            current = date(current.year + current.month // 12, current.month % 12 + 1, 1)
        else:
            current += timedelta(days=7 if grouping == 'week' else 1)


def value_axis(maximum, *, integer=False):
    target = max(maximum * 1.08, 1)
    raw_step = target / 4
    magnitude = 10 ** math.floor(math.log10(raw_step))
    step = next(factor * magnitude for factor in (1, 2, 5, 10) if factor * magnitude >= raw_step)
    if integer:
        step = max(1, step)
    top = max(step, math.ceil(target / step) * step)
    ticks = [index * step for index in range(round(top / step) + 1)]
    axis = fc.ChartAxis(
        label_size=76, label_spacing=step,
        labels=[fc.ChartAxisLabel(value=value, label=ft.Text(
            (f'{value:,.0f}' if step >= 1 else f'{value:,.2f}').replace(',', ' '),
            size=11, no_wrap=True, text_align=ft.TextAlign.RIGHT,
        )) for value in ticks],
    )
    return axis, top, step


class AnalyticsView(ft.Column):
    def __init__(self, page, repository, active, on_access_denied):
        super().__init__(expand=True, scroll=ft.ScrollMode.AUTO, spacing=20)
        self.host = page
        self.repository = repository
        self.active = active
        self.on_access_denied = on_access_denied
        self.ticket = 0
        today = date.today()
        self.start = ft.TextField(label='Начало периода', value=today.replace(month=1, day=1).isoformat(), width=190)
        self.end = ft.TextField(label='Конец периода', value=today.isoformat(), width=190)
        self.start.suffix = ft.IconButton(ft.Icons.CALENDAR_MONTH, tooltip='Выбрать начало периода', on_click=self.calendar_handler(self.start))
        self.end.suffix = ft.IconButton(ft.Icons.CALENDAR_MONTH, tooltip='Выбрать конец периода', on_click=self.calendar_handler(self.end))
        self.error = ft.Text(color=ft.Colors.RED_700)
        self.progress = ft.ProgressBar(visible=False)
        self.body = ft.Column(spacing=20)
        self.controls = [
            ft.Text('Аналитика', size=26, weight=ft.FontWeight.BOLD),
            ft.Row([self.start, self.end, ft.FilledButton('Показать', on_click=self.load),
                    ft.TextButton('Этот месяц', on_click=self.month),
                    ft.TextButton('Этот год', on_click=self.year)], wrap=True),
            self.error, self.progress, self.body,
        ]

    def calendar_handler(self, field):
        def open_calendar(_):
            def choose(event):
                if event.control.value is not None:
                    field.value = event.control.value.date().isoformat()
                    self.host.update()
            try:
                value = date.fromisoformat(field.value)
            except ValueError:
                value = date.today()
            self.host.show_dialog(ft.DatePicker(value=value, on_change=choose))
        return open_calendar

    async def month(self, event):
        self.start.value = date.today().replace(day=1).isoformat()
        self.end.value = date.today().isoformat()
        await self.load(event)

    async def year(self, event):
        self.start.value = date.today().replace(month=1, day=1).isoformat()
        self.end.value = date.today().isoformat()
        await self.load(event)

    def read_data(self, start, end):
        return {
            'revenue': self.repository.get_revenue(start, end),
            'counts': self.repository.get_period_order_counts(start, end),
            'trend': self.repository.get_revenue_trend(start, end, revenue_grouping(start, end)),
            'services': self.repository.get_service_popularity(start, end),
            'workload': self.repository.get_employee_workload(),
        }

    async def load(self, _=None):
        if not self.active():
            return
        self.ticket += 1
        ticket = self.ticket
        try:
            start, end = date.fromisoformat(self.start.value), date.fromisoformat(self.end.value)
            if start > end:
                raise ValueError('Начало периода должно предшествовать окончанию')
        except (ValueError, TypeError):
            self.progress.visible = False
            self.error.value = 'Укажите корректные даты ГГГГ-ММ-ДД и порядок периода'
            self.body.controls = []
            self.host.update()
            return
        self.error.value = ''
        self.progress.visible = True
        self.body.controls = []
        self.host.update()
        try:
            data = await asyncio.to_thread(self.read_data, start, end)
        except (ValueError, RuntimeError, pyodbc.Error) as error:
            if self.active() and ticket == self.ticket:
                if isinstance(error, pyodbc.Error) and error.args and error.args[0] == '28000':
                    self.on_access_denied()
                else:
                    self.error.value = error_message(error)
        else:
            if self.active() and ticket == self.ticket:
                self.body.controls = self.render_data(data, start, end)
        finally:
            if self.active() and ticket == self.ticket:
                self.progress.visible = False
                self.host.update()

    @staticmethod
    def card(label, value, color):
        return ft.Container(ft.Column([
            ft.Text(label, size=13), ft.Text(value, size=24, weight=ft.FontWeight.BOLD, color=color),
        ], spacing=6), width=220, padding=18, border_radius=12,
            border=ft.Border.all(1, ft.Colors.BLUE_GREY_100), bgcolor=ft.Colors.WHITE)

    def render_data(self, data, start, end):
        controls = [
            ft.Text(f'{start:%d.%m.%Y} — {end:%d.%m.%Y}', size=16),
            ft.Row([
                self.card('Выручка за период', f'{format_value(data["revenue"])} ₽', ft.Colors.TEAL_800),
                self.card('Заказов за период', str(data['counts']['orders']), ft.Colors.BLUE_800),
                self.card('Выполненных заказов', str(data['counts']['completed']), ft.Colors.GREEN_800),
            ], wrap=True),
            ft.Text('Динамика выручки, ₽', size=18, weight=ft.FontWeight.W_600),
        ]
        trend = data['trend']
        if trend:
            values = {row['date']: float(row['revenue']) for row in trend}
            grouping = revenue_grouping(start, end)
            periods = revenue_periods(start, end, grouping)
            names = {'day': 'По дням', 'week': 'По неделям', 'month': 'По месяцам', 'year': 'По годам'}
            controls.append(ft.Text(f'{names[grouping]} · по датам регистрации выполненных заказов', size=12))
            pattern = {'day': '%d.%m', 'week': '%d.%m', 'month': '%m.%Y', 'year': '%Y'}[grouping]
            points = [fc.LineChartDataPoint(
                index, values.get(period, 0),
                tooltip=fc.LineChartDataPointTooltip(
                    text=f'{period:%d.%m.%Y}\n{values.get(period, 0):.2f} ₽',
                    text_style=ft.TextStyle(color=ft.Colors.WHITE, size=13, weight=ft.FontWeight.W_600),
                ),
            ) for index, period in enumerate(periods)]
            axis, top, step = value_axis(max(values.values()))
            controls.append(ft.Container(fc.LineChart(
                tooltip=fc.LineChartTooltip(bgcolor=ft.Colors.BLUE_GREY_900, max_width=280,
                                            fit_inside_horizontally=True, fit_inside_vertically=True),
                data_series=[fc.LineChartData(
                    points=points, color=ft.Colors.TEAL_600, curved=False, stroke_width=2,
                    point=fc.ChartCirclePoint(radius=3, color=ft.Colors.TEAL_600),
                )],
                min_x=-0.35, max_x=max(0.65, len(periods) - 0.65), min_y=0, max_y=top,
                horizontal_grid_lines=fc.ChartGridLines(interval=step, color=ft.Colors.BLUE_GREY_100, width=1),
                right_axis=fc.ChartAxis(show_labels=False), top_axis=fc.ChartAxis(show_labels=False),
                bottom_axis=fc.ChartAxis(
                    label_size=32, label_spacing=max(1, math.ceil(len(periods) / 6)), show_min=False, show_max=False,
                    labels=[fc.ChartAxisLabel(value=index, label=ft.Text(period.strftime(pattern), size=11, no_wrap=True))
                            for index, period in enumerate(periods)],
                ),
                left_axis=axis, height=280,
            ), padding=ft.Padding.only(left=8, right=32, bottom=12)))
        else:
            controls.append(ft.Text('Выполненных заказов за период нет'))
        services = data['services']
        controls.append(ft.Text('Популярность услуг · продано единиц', size=18, weight=ft.FontWeight.W_600))
        ranked = sorted(services, key=lambda row: row['Продано_единиц'], reverse=True)[:8]
        if ranked and any(row['Продано_единиц'] for row in ranked):
            colors = (ft.Colors.BLUE_600, ft.Colors.TEAL_600, ft.Colors.AMBER_700, ft.Colors.GREEN_600)
            axis, top, step = value_axis(max(row['Продано_единиц'] for row in ranked), integer=True)
            controls.append(fc.BarChart(
                tooltip=fc.BarChartTooltip(bgcolor=ft.Colors.BLUE_GREY_900, max_width=280,
                                           fit_inside_horizontally=True, fit_inside_vertically=True),
                groups=[fc.BarChartGroup(x=index, rods=[fc.BarChartRod(
                    from_y=0, to_y=float(row['Продано_единиц']), width=28, color=colors[row['ID_услуги'] % len(colors)],
                    tooltip=fc.BarChartRodTooltip(
                        text=f'{row["Услуга"]}\n{row["Продано_единиц"]} шт.',
                        text_style=ft.TextStyle(color=ft.Colors.WHITE, size=13, weight=ft.FontWeight.W_600),
                    ),
                )]) for index, row in enumerate(ranked)],
                min_y=0, max_y=top, height=260, left_axis=axis,
                right_axis=fc.ChartAxis(show_labels=False), top_axis=fc.ChartAxis(show_labels=False),
                horizontal_grid_lines=fc.ChartGridLines(interval=step, color=ft.Colors.BLUE_GREY_100, width=1),
                bottom_axis=fc.ChartAxis(label_size=28, label_spacing=1, show_min=False, show_max=False, labels=[
                    fc.ChartAxisLabel(value=index, label=ft.Text(str(index + 1), no_wrap=True)) for index in range(len(ranked))]),
            ))
            controls.append(ft.Column([ft.Text(f'{index + 1}. {row["Услуга"]}',
                                               color=colors[row['ID_услуги'] % len(colors)])
                                       for index, row in enumerate(ranked)]))
        else:
            controls.append(ft.Text('Продаж за период нет'))
        controls.extend([
            ft.Text('Услуги за выбранный период', size=18, weight=ft.FontWeight.W_600), result_table(services),
            ft.Text('Нагрузка сотрудников · общие показатели', size=18, weight=ft.FontWeight.W_600),
            result_table(data['workload']),
        ])
        return controls
