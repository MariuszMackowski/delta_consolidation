from datetime import date

from odoo.tests import tagged

from .common import APRIL, MARCH, DemoCase

FEBRUARY_20, MARCH_10, MARCH_12, MARCH_20 = (
    date(2026, 2, 20), date(2026, 3, 10), date(2026, 3, 12), date(2026, 3, 20))


@tagged('post_install', '-at_install')
class TestCashInTransit(DemoCase):
    """Which payments between Delta US and Delta Poland are on their way.

    The demo books already have one at the end of March: USD 20,000. Receipts are booked on the last day
    of the month, at the rate balances are translated at, so that no exchange difference is left.
    """

    def _assert_difference(self, day, in_transit, unexplained):
        lines = self._run_eliminations(day).line_ids
        amounts = [
            sum(lines.filtered(lambda line: line.account_id.with_company(self.elimination).code == code)
                .mapped('balance'))
            for code in ('101800', '101900')
        ]
        for amount, expected in zip(amounts, (in_transit, unexplained), strict=True):
            self.assertAlmostEqual(amount, expected, places=2)

    def test_payment_without_partner_on_the_bank_line_is_in_transit(self):
        self._us_pays_poland(5_000, MARCH_20)
        self._assert_difference(MARCH, 25_000, 0)

    def test_receipt_without_partner_on_the_bank_line_is_received(self):
        self._us_pays_poland(5_000, MARCH_10)
        self._poland_receives(5_000, MARCH)
        self._assert_difference(MARCH, 20_000, 0)

    def test_returned_payment_is_not_in_transit(self):
        self._us_pays_poland(5_000, MARCH_10)
        self._us_pays_poland(-5_000, MARCH_12, ref="Returned by the bank")
        self._assert_difference(MARCH, 20_000, 0)

    def test_two_payments_received_as_one(self):
        self._us_pays_poland(5_000, MARCH_10, ref="PAY/1")
        self._us_pays_poland(3_000, MARCH_10, ref="PAY/2")
        self._poland_receives(8_000, MARCH, ref="Bank statement 12")
        self._assert_difference(MARCH, 20_000, 0)

    def test_only_the_missing_part_of_a_payment_is_in_transit(self):
        self._us_pays_poland(5_000, MARCH_10)
        self._poland_receives(2_000, MARCH)
        self._assert_difference(MARCH, 23_000, 0)

    def test_old_lost_payment_does_not_take_the_receipt_of_a_new_one(self):
        """The companies use different references, so only the dates tell the two payments apart."""
        self._us_pays_poland(10_000, FEBRUARY_20, ref="US/1")
        self._us_pays_poland(10_000, MARCH_10, ref="US/2")
        self._poland_receives(10_000, MARCH, ref="PL/1")
        self._assert_difference(MARCH, 20_000, 10_000)

    def test_bank_fee_next_to_a_payment_is_not_in_transit(self):
        """Delta Poland waits for the payment only; the fee booked on Delta Poland is a mistake to correct."""
        self._book(self.us, MARCH_20, "PAY/US", [
            (self._account(self.us, 'payable'), self.pl, 5_000),
            (self._account(self.us, 'expense'), self.pl, 15),
            (self._bank(self.us), False, -5_015),
        ])
        self._assert_difference(MARCH, 25_000, 15)

    def test_payment_received_next_month_is_settled(self):
        self._us_pays_poland(5_000, MARCH_20)
        self._poland_receives(5_000, APRIL)
        self._assert_difference(APRIL, 0, 0)

    def test_discount_is_not_part_of_the_payment(self):
        """Odoo's payment wizard books a write-off next to the payment, with the same partner."""
        self._book(self.us, MARCH_20, "PAY/US", [
            (self._account(self.us, 'payable'), self.pl, 5_000),
            (self._account(self.us, 'other_income'), self.pl, -100),
            (self._bank(self.us), False, -4_900),
        ])
        self._assert_difference(MARCH, 24_900, 0)

    def test_receipt_is_not_matched_with_a_payment_sent_after_it(self):
        self._us_pays_poland(10_000, date(2026, 3, 5), ref="US/1")
        self._us_pays_poland(10_000, date(2026, 4, 1), ref="US/2")
        self._poland_receives(10_000, MARCH, ref="PL/1")
        in_transit = self._closing(APRIL)._get_cash_in_transit(self.us, self.pl)
        self.assertAlmostEqual(in_transit, 10_000, places=2)

    def test_small_shortfall_is_not_in_transit(self):
        """A bank on the way took a fee: that money will never arrive."""
        self._us_pays_poland(5_000, MARCH_10)
        self._poland_receives(4_985, MARCH)
        self._assert_difference(MARCH, 20_000, 15)

    def test_old_lost_payment_with_a_reused_reference(self):
        """The receipt in two parts belongs to the new payment, although the old one has the same reference."""
        self._us_pays_poland(5_000, FEBRUARY_20, ref="Services")
        self._us_pays_poland(8_000, MARCH_10, ref="Services")
        self._poland_receives(4_000, MARCH, ref="Services")
        self._poland_receives(4_000, MARCH, ref="Services")
        self._assert_difference(MARCH, 20_000, 5_000)
