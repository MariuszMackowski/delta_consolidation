from datetime import date

from odoo import Command
from odoo.tests import tagged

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
        accounts = self.env['account.chart.template'].with_company(self.us)
        self.env['account.move'].with_company(self.us).create({
            'move_type': 'entry',
            'date': MARCH,
            'line_ids': [
                Command.create({
                    'account_id': accounts.ref('payable').id, 'partner_id': self.pl.partner_id.id, 'debit': amount,
                }),
                Command.create({'account_id': accounts.ref('other_income').id, 'credit': amount}),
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
