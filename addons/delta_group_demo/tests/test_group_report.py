from odoo.tests import tagged

from .common import APRIL, MARCH, DemoCase


@tagged('post_install', '-at_install')
class TestGroupReport(DemoCase):
    """Group results in USD equal docs/EXPECTED_NUMBERS.md.

    Columns: Delta US, Delta Ukraine, Delta Poland, eliminations, group. Income, assets, liabilities
    and equity are positive, costs are negative.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.columns = (cls.us, cls.ua, cls.pl, cls.elimination)

    def _report(self, day, period='year'):
        closing = self._closing(day, period=period)
        closing.action_open_report()
        return closing.report_line_ids

    def _assert_row(self, lines, expected):
        """Compare to the cent; each account is rounded on its own, so a sum may be one cent off."""
        row = [sum(lines.filtered(lambda line: line.company_id == company).mapped('amount'))
               for company in self.columns]
        for amount, expected_amount in zip(row + [sum(row)], expected, strict=True):
            self.assertAlmostEqual(amount, expected_amount, delta=0.011)

    def _section(self, lines, *sections):
        return lines.filtered(lambda line: line.section in sections)

    def test_march_net_profit(self):
        self._run_eliminations(MARCH)
        self._assert_row(
            self._section(self._report(MARCH), 'income', 'expense'),
            [121_000, 61_998.89, 92_461.54, -50_000, 225_460.43],
        )

    def test_march_sales_are_external_only(self):
        self._run_eliminations(MARCH)
        sales = self._report(MARCH).filtered(lambda line: line.account_code == '400000')
        self._assert_row(sales, [480_000, 165_000, 139_000, -199_000, 585_000])

    def test_march_balance_sheet(self):
        self._run_eliminations(MARCH)
        lines = self._report(MARCH)
        for section, expected in (
            ('asset', [675_000, 308_372.09, 120_666.67, -369_000, 735_038.76]),
            ('liability', [54_000, 200_000, 0, -244_000, 10_000]),
            ('equity', [621_000, 108_372.09, 120_666.67, -125_000, 725_038.76]),
        ):
            with self.subTest(section=section):
                self._assert_row(self._section(lines, section), expected)

    def test_march_translation_difference(self):
        self._run_eliminations(MARCH)
        lines = self._report(MARCH).filtered('is_translation_difference')
        self._assert_row(lines, [0, -3_626.80, 3_205.13, 0, -421.67])

    def test_april_net_profit(self):
        self._run_eliminations(APRIL)
        self._assert_row(
            self._section(self._report(APRIL), 'income', 'expense'),
            [181_000, 38_906.93, 103_574.36, 0, 323_481.29],
        )

    def test_april_balance_sheet(self):
        self._run_eliminations(APRIL)
        lines = self._report(APRIL)
        for section, expected in (
            ('asset', [775_000, 282_954.55, 128_500, -369_000, 817_454.55]),
            ('liability', [94_000, 200_000, 0, -294_000, 0]),
            ('equity', [681_000, 82_954.55, 128_500, -75_000, 817_454.55]),
        ):
            with self.subTest(section=section):
                self._assert_row(self._section(lines, section), expected)

    def test_april_alone_is_not_charged_with_the_late_invoice(self):
        """The reversal of March and the entry of April together cancel the cost booked on 2 April."""
        self._run_eliminations(MARCH)
        self._run_eliminations(APRIL)
        self._assert_row(
            self._section(self._report(APRIL, period='month'), 'income', 'expense'),
            [60_000, -23_091.97, 11_112.82, 50_000, 98_020.85],
        )
