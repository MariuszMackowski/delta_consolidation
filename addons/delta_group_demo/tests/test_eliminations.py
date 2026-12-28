from datetime import date
from unittest.mock import patch

from psycopg2.errors import LockNotAvailable

from odoo import Command
from odoo.exceptions import UserError
from odoo.sql_db import db_connect
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from .common import APRIL, MARCH, DemoCase

REVENUE, COSTS = '400000', '600000'
RECEIVABLE, PAYABLE = '121000', '211000'
LOAN_GIVEN, LOAN_RECEIVED = '192000', '292000'
CAPITAL, INVESTMENT = '301000', '193000'
CASH_IN_TRANSIT, UNEXPLAINED = '101800', '101900'


@tagged('post_install', '-at_install')
class TestEliminations(DemoCase):
    """Elimination entries in USD equal the hand-made ones in tools/expected_numbers.py (debit +, credit -)."""

    def _entry_for(self, moves, subsidiary):
        """The one entry whose lines name only Delta US and `subsidiary` as partners."""
        pair = (self.us | subsidiary).partner_id
        move = moves.filtered(lambda move: move.line_ids.partner_id == pair)
        self.assertEqual(len(move), 1)
        return move

    def _amounts(self, moves):
        amounts = {}
        for line in moves.line_ids:
            code = line.account_id.with_company(self.elimination).code
            amounts[code] = round(amounts.get(code, 0) + line.balance, 2)
        return {code: amount for code, amount in amounts.items() if amount}

    def _real_books(self):
        return self.env['account.move.line'].search_read(
            [('company_id', 'in', (self.us | self.ua | self.pl).ids)],
            ['move_id', 'account_id', 'date', 'balance', 'amount_currency', 'amount_residual', 'parent_state'],
            order='id',
        )

    def _write_off_debt_to_poland(self, amount):
        """Delta US lowers what it owes Poland on 31 March; Poland knows nothing about it."""
        income = self.env['account.chart.template'].with_company(self.us).ref('other_income')
        self._lower_debt_to_poland(amount, MARCH, income)

    def _pay_poland_without_receipt(self, amount, day):
        bank = self.env['account.journal'].search([('company_id', '=', self.us.id), ('type', '=', 'bank')], limit=1)
        self._lower_debt_to_poland(amount, day, bank.default_account_id, credit_partner=self.pl.partner_id)

    def _lower_debt_to_poland(self, amount, day, credit_account, credit_partner=None):
        payable = self.env['account.chart.template'].with_company(self.us).ref('payable')
        self.env['account.move'].with_company(self.us).create({
            'move_type': 'entry',
            'date': day,
            'line_ids': [
                Command.create({'account_id': payable.id, 'partner_id': self.pl.partner_id.id, 'debit': amount}),
                Command.create({
                    'account_id': credit_account.id, 'credit': amount,
                    'partner_id': credit_partner.id if credit_partner else False,
                }),
            ],
        }).action_post()

    def test_march_ukraine_removes_the_invoice_us_has_not_booked(self):
        entry = self._entry_for(self._run_eliminations(MARCH), self.ua)
        self.assertEqual(self._amounts(entry), {
            REVENUE: 135_000, COSTS: -85_000, RECEIVABLE: -50_000,
            LOAN_RECEIVED: 200_000, LOAN_GIVEN: -200_000, CAPITAL: 50_000, INVESTMENT: -50_000,
        })

    def test_march_poland_shows_the_payment_as_cash_in_transit(self):
        entry = self._entry_for(self._run_eliminations(MARCH), self.pl)
        self.assertEqual(self._amounts(entry), {
            REVENUE: 64_000, COSTS: -64_000, RECEIVABLE: -64_000, PAYABLE: 44_000,
            CASH_IN_TRANSIT: 20_000, CAPITAL: 25_000, INVESTMENT: -25_000,
        })

    def test_april_ukraine_removes_the_late_cost(self):
        entry = self._entry_for(self._run_eliminations(APRIL), self.ua)
        self.assertEqual(self._amounts(entry), {
            REVENUE: 135_000, COSTS: -135_000, RECEIVABLE: -50_000, PAYABLE: 50_000,
            LOAN_RECEIVED: 200_000, LOAN_GIVEN: -200_000, CAPITAL: 50_000, INVESTMENT: -50_000,
        })

    def test_april_poland_has_no_cash_in_transit_left(self):
        entry = self._entry_for(self._run_eliminations(APRIL), self.pl)
        self.assertEqual(self._amounts(entry), {
            REVENUE: 64_000, COSTS: -64_000, RECEIVABLE: -44_000, PAYABLE: 44_000,
            CAPITAL: 25_000, INVESTMENT: -25_000,
        })

    def test_entries_are_reversed_on_the_first_day_of_the_next_month(self):
        moves = self._run_eliminations(MARCH)
        reversals = moves.reversal_move_ids
        self.assertEqual(len(moves), 2)
        self.assertEqual(reversals.mapped('date'), [date(2026, 4, 1)] * 2)
        self.assertEqual(reversals.mapped('state'), ['posted'] * 2)
        self.assertFalse(self._amounts(moves | reversals))

    def test_running_again_leaves_no_duplicates(self):
        self._run_eliminations(MARCH)
        self._run_eliminations(MARCH)
        posted = self.env['account.move'].search([
            ('company_id', '=', self.elimination.id), ('state', '=', 'posted'),
        ], order='date')
        self.assertEqual(posted.mapped('date'), [MARCH] * 2 + [date(2026, 4, 1)] * 2)
        self.assertFalse(self._amounts(posted))

    def test_running_again_picks_up_a_late_correction(self):
        self._run_eliminations(MARCH)
        self._write_off_debt_to_poland(300)
        entry = self._entry_for(self._run_eliminations(MARCH), self.pl)
        self.assertEqual(self._amounts(entry)[PAYABLE], 43_700)

    def test_real_books_are_never_changed(self):
        before = self._real_books()
        self._run_eliminations(MARCH)
        self._run_eliminations(APRIL)
        self.assertEqual(self._real_books(), before)

    def test_unexplained_difference_is_shown(self):
        """No invoice or payment explains the write-off, so it gets its own line."""
        self._write_off_debt_to_poland(300)
        amounts = self._amounts(self._entry_for(self._run_eliminations(MARCH), self.pl))
        self.assertEqual(
            {code: amounts.get(code) for code in (PAYABLE, CASH_IN_TRANSIT, UNEXPLAINED)},
            {PAYABLE: 43_700, CASH_IN_TRANSIT: 20_000, UNEXPLAINED: 300},
        )

    def test_payment_still_missing_a_month_later_is_unexplained(self):
        """A payment is in transit for days, not weeks: after that Finance has to look for it."""
        self._pay_poland_without_receipt(5_000, date(2026, 3, 20))
        march = self._amounts(self._entry_for(self._run_eliminations(MARCH), self.pl))
        april = self._amounts(self._entry_for(self._run_eliminations(APRIL), self.pl))
        self.assertEqual((march.get(CASH_IN_TRANSIT), march.get(UNEXPLAINED)), (25_000, None))
        self.assertEqual((april.get(CASH_IN_TRANSIT), april.get(UNEXPLAINED)), (None, 5_000))

    def test_payment_booked_in_two_parts_is_not_in_transit(self):
        """Delta US pays the same reference in two parts; Poland records one receipt."""
        closing = self._closing(MARCH)
        with patch.object(type(closing), '_get_payments', autospec=True, side_effect=lambda _self, company, _partner: (
            [(MARCH, 'PAY/1', -12_000), (MARCH, 'PAY/1', -8_000)] if company == self.us
            else [(MARCH, 'PAY/1', 20_000)]
        )):
            self.assertEqual(closing._get_cash_in_transit(self.us, self.pl), 0)

    def test_new_year_starts_with_a_clean_profit(self):
        """Last year's intercompany profit moves to equity; everything else stays as in December."""
        income = self.env['account.chart.template'].with_company(self.us).ref('other_income')
        self._lower_debt_to_poland(300, date(2026, 12, 15), income, credit_partner=self.pl.partner_id)
        december = self._entry_for(self._run_eliminations(date(2026, 12, 31)), self.pl)
        january = self._entry_for(self._run_eliminations(date(2027, 1, 31)), self.pl)

        profit = december.line_ids.filtered(lambda line: line.account_id.internal_group in ('income', 'expense'))
        self.assertEqual(sum(profit.mapped('balance')), 300)
        expected = self._amounts(december)
        for account in profit.account_id.with_company(self.elimination):
            del expected[account.code]
        earnings = self.elimination.get_unaffected_earnings_account().with_company(self.elimination)
        self.assertEqual(self._amounts(january), {**expected, earnings.code: 300})

    def test_december_reversal_leaves_nothing_behind(self):
        moves = self._run_eliminations(date(2026, 12, 31))
        balance_sheet = (moves | moves.reversal_move_ids).line_ids.filtered(
            lambda line: line.account_id.internal_group not in ('income', 'expense')
            and line.account_id.account_type != 'equity_unaffected')
        self.assertFalse(sum(balance_sheet.mapped('balance')))
        self.assertFalse({
            account: lines for account, lines in balance_sheet.grouped('account_id').items()
            if round(sum(lines.mapped('balance')), 2)
        })

    def test_missing_exchange_rate_is_refused(self):
        """Odoo would silently use a later rate, or 1 when the currency has no rates at all."""
        rates = self.env['res.currency.rate'].search([('currency_id', '=', self.pl.currency_id.id)])
        for case, removed in (
            ("first rate is too late", rates.filtered(lambda rate: rate.name < MARCH)),
            ("no rates at all", rates),
        ):
            with self.subTest(case=case):
                removed.exists().unlink()
                with self.assertRaisesRegex(UserError, "no exchange rate between PLN and USD"):
                    self._run_eliminations(MARCH)

    def test_later_rate_of_the_base_currency_is_not_a_missing_rate(self):
        """Rates are based on USD, so it is always 1, also before its first rate."""
        self.env['res.currency.rate'].create({
            'currency_id': self.elimination.currency_id.id, 'company_id': False, 'name': MARCH, 'rate': 1,
        })
        self.assertEqual(len(self._run_eliminations(MARCH)), 2)

    def test_second_run_at_the_same_time_has_to_wait(self):
        """Otherwise two users would both post the eliminations of the same month."""
        self._run_eliminations(MARCH)
        # A real second connection: the test cursor is shared by everything in this test.
        with db_connect(self.env.cr.dbname).cursor() as other_cr, mute_logger('odoo.sql_db'):
            with self.assertRaises(LockNotAvailable):
                other_cr.execute(
                    "SELECT id FROM res_company WHERE id = %s FOR NO KEY UPDATE NOWAIT", [self.elimination.id])

    def test_group_with_a_branch_is_refused(self):
        self.env['res.company'].create({'name': "Delta US Branch", 'parent_id': self.us.id})
        with self.assertRaisesRegex(UserError, "Delta US Branch"):
            self._run_eliminations(MARCH)

    def test_secured_journal_is_not_used(self):
        """Secured entries can never be replaced, so running again would fail."""
        self.env['account.journal'].search([
            ('company_id', '=', self.elimination.id), ('type', '=', 'general'),
        ]).restrict_mode_hash_table = True
        with self.assertRaisesRegex(UserError, "secured"):
            self._run_eliminations(MARCH)

    def test_any_day_of_the_month_closes_the_whole_month(self):
        self._closing(date(2026, 3, 10)).action_run_eliminations()
        entries = self.env['account.move'].search([('group_elimination_date', '=', MARCH)], order='date')
        self.assertEqual(entries.mapped('date'), [MARCH] * 2 + [date(2026, 4, 1)] * 2)

    def test_locked_month_is_refused(self):
        self.elimination.fiscalyear_lock_date = MARCH
        with self.assertRaisesRegex(UserError, "locked"):
            self._run_eliminations(MARCH)

    def test_user_needs_access_to_the_whole_group(self):
        """Otherwise the eliminations of the hidden company would silently be missing."""
        user = new_test_user(
            self.env, 'group_accountant', groups='account.group_account_manager',
            company_id=self.elimination.id, company_ids=[Command.set((self.elimination | self.us | self.ua).ids)],
        )
        closing = self.env['delta.group.closing'].with_user(user).with_company(self.elimination).create({'date': MARCH})
        with self.assertRaisesRegex(UserError, "Delta Poland"):
            closing.action_run_eliminations()

    def test_finance_user_can_run_eliminations(self):
        user = new_test_user(
            self.env, 'group_accountant', groups='account.group_account_manager', company_id=self.elimination.id,
            company_ids=[Command.set((self.elimination | self.us | self.ua | self.pl).ids)],
        )
        self.env['delta.group.closing'].with_user(user).with_company(self.elimination).create({
            'date': MARCH,
        }).action_run_eliminations()
        entries = self.env['account.move'].search([('group_elimination_date', '=', MARCH), ('date', '=', MARCH)])
        self.assertEqual(entries.mapped('state'), ['posted'] * 2)
