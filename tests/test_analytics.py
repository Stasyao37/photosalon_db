import asyncio
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import Mock, patch

import flet_charts as fc
import flet as ft

from photosalon.analytics_ui import AnalyticsView, revenue_grouping, revenue_periods, value_axis


def dataset():
    return {
        'revenue': Decimal('15.50'), 'counts': {'orders': 2, 'completed': 1},
        'trend': [{'date': date(2026, 1, 2), 'revenue': Decimal('15.50')}],
        'services': [{'ID_услуги': 1, 'Услуга': 'Печать', 'Продано_единиц': 2, 'Выручка': Decimal('15.50')}],
        'workload': [],
    }


class AnalyticsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.repository = Mock()
        self.view = AnalyticsView(Mock(), self.repository, lambda: True, Mock())

    async def test_invalid_period_never_queries_database(self):
        self.view.start.value = '2026-02-01'
        self.view.end.value = '2026-01-01'
        await self.view.load()
        self.assertTrue(self.view.error.value)
        self.repository.get_revenue.assert_not_called()

    async def test_charts_use_sql_data_and_zero_days(self):
        controls = self.view.render_data(dataset(), date(2026, 1, 1), date(2026, 1, 3))
        line = next(control.content for control in controls if isinstance(control, ft.Container)
                    and isinstance(control.content, fc.LineChart))
        self.assertEqual([point.y for point in line.data_series[0].points], [0, 15.5, 0])
        bars = next(control for control in controls if isinstance(control, fc.BarChart))
        self.assertEqual(bars.groups[0].rods[0].to_y, 2)
        self.assertEqual(len(controls[1].controls), 3)

    async def test_empty_period_has_no_artificial_chart_values(self):
        data = dataset() | {'revenue': Decimal('0'), 'trend': [], 'services': []}
        controls = self.view.render_data(data, date(2026, 1, 1), date(2026, 1, 3))
        self.assertFalse(any(isinstance(getattr(control, 'content', control), (fc.LineChart, fc.BarChart)) for control in controls))

    async def test_long_period_uses_monthly_buckets_and_keeps_totals(self):
        self.assertEqual(revenue_grouping(date(2026, 1, 1), date(2026, 12, 16)), 'month')
        self.assertEqual(revenue_grouping(date(2026, 1, 1), date(2026, 3, 1)), 'week')
        self.assertEqual(revenue_grouping(date(2020, 1, 1), date(2026, 12, 16)), 'year')
        self.assertEqual(revenue_periods(date(2025, 12, 20), date(2026, 2, 2), 'month'),
                         [date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1)])
        data = dataset() | {'trend': [{'date': date(2026, 1, 1), 'revenue': Decimal('15.50')}]}
        controls = self.view.render_data(data, date(2026, 1, 1), date(2026, 12, 16))
        line = next(control.content for control in controls if isinstance(control, ft.Container)
                    and isinstance(control.content, fc.LineChart))
        self.assertEqual(len(line.data_series[0].points), 12)
        self.assertEqual(sum(point.y for point in line.data_series[0].points), 15.5)
        self.assertGreaterEqual(line.left_axis.label_size, 70)
        self.assertGreaterEqual(line.bottom_axis.label_size, 28)

    async def test_axis_has_readable_ticks_and_encloses_data(self):
        for maximum in (0, 0.01, 15.5, 1900, 100000000):
            axis, top, step = value_axis(maximum)
            self.assertGreaterEqual(top, maximum)
            self.assertLessEqual(len(axis.labels), 6)
            self.assertTrue(all(label.label.no_wrap for label in axis.labels))

    async def test_late_period_result_does_not_replace_new_period(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def read(function, start, end):
            if start.month == 1:
                entered.set()
                await release.wait()
            return dataset() | {'trend': []}
        with patch('photosalon.analytics_ui.asyncio.to_thread', side_effect=read):
            self.view.start.value, self.view.end.value = '2026-01-01', '2026-01-31'
            first = asyncio.create_task(self.view.load())
            await entered.wait()
            self.view.start.value, self.view.end.value = '2026-02-01', '2026-02-28'
            await self.view.load()
            release.set()
            await first
        self.assertIn('01.02.2026', self.view.body.controls[0].value)
        self.assertFalse(self.view.progress.visible)
