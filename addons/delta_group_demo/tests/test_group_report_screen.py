from datetime import date

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import APRIL, MARCH, DemoCase


@tagged('post_install', '-at_install')
class TestGroupReportScreen(DemoCase):
    """What the controller sees around the numbers: warnings, layout and access."""

    def _open(self, day, **values):
        closing = self._closing(day, **values)
        closing.action_open_report()
        return closing

    def _render(self, closing):
        html, _type = self.env['ir.actions.report'].with_user(closing.env.user)._render_qweb_html(
            'delta_group_consolidation.report_group_results', closing.ids)
        return html.decode()

    def test_no_warning_after_eliminations(self):
        self._run_eliminations(MARCH)
        self.assertFalse(self._open(MARCH).report_warning)

    def test_warning_when_eliminations_were_not_run(self):
        self.assertIn('2026-03', self._open(MARCH).report_warning)

    def test_warning_when_books_changed_after_the_run(self):
        self._run_eliminations(MARCH)
        self.env['account.move'].search([
            ('company_id', '=', self.us.id), ('move_type', '=', 'in_invoice'), ('date', '=', MARCH),
            ('partner_id', '=', self.pl.partner_id.id),
        ]).button_draft()
        self.assertIn('2026-03', self._open(MARCH).report_warning)

    def test_warning_when_a_booking_moved_to_another_account(self):
        self._run_eliminations(MARCH)
        lines = self.env['account.move.line'].search([
            ('company_id', '=', self.us.id), ('partner_id', '=', self.pl.partner_id.id),
            ('account_id.internal_group', '=', 'expense'), ('date', '<=', MARCH),
        ])
        lines.account_id = lines.account_id.copy({'name': 'Design Services'})
        self.assertIn('2026-03', self._open(MARCH).report_warning)

    def test_warning_when_a_missing_payment_gets_an_earlier_date(self):
        """The balances stay the same, but the payment is no longer in transit."""
        payment = self._us_pays_poland(5_000, date(2026, 3, 20))
        self._run_eliminations(MARCH)
        payment.button_draft()
        payment.write({'name': False, 'date': date(2026, 2, 27)})
        payment.action_post()
        self.assertIn('2026-03', self._open(MARCH).report_warning)

    def test_warning_when_a_reversal_is_missing(self):
        march_entries = self._run_eliminations(MARCH)
        self._run_eliminations(APRIL)
        march_entries.reversal_move_ids[0].button_cancel()
        warning = self._open(APRIL).report_warning
        self.assertIn('2026-03', warning)
        self.assertNotIn('2026-04', warning)

    def test_eliminations_are_on_the_row_of_the_account_they_remove(self):
        """The elimination company may use another code for an account with the same name."""
        sales = self.env['account.account'].with_company(self.elimination).search([
            ('company_ids', 'in', self.elimination.ids), ('code', '=', '400000')])
        sales.code = '400999'
        self._run_eliminations(MARCH)
        rows = self._open(MARCH)._get_report_section('income')['rows']
        amounts = {row['code']: row['amounts'] for row in rows}
        self.assertEqual(amounts['400999'], [480000, 165000, 139000, -199000, 585000])
        self.assertNotIn('400000', amounts)

    def _book_office_rent(self, company, code, name="Office Rent"):
        account = self.env['account.account'].with_company(company).create({
            'name': name, 'code': code, 'account_type': 'expense', 'company_ids': [Command.set(company.ids)],
        })
        self._book(company, MARCH, "Rent", [(account, False, 100), (self._bank(company), False, -100)])

    def test_same_account_with_another_code_is_on_one_row(self):
        """The elimination company does not have the account, because it is never used between companies."""
        self._book_office_rent(self.us, '655001')
        self._book_office_rent(self.pl, '655002')
        rows = self._open(MARCH)._get_report_section('expense')['rows']
        self.assertEqual([row['code'] for row in rows if row['name'] == "Office Rent"], ['655001'])

    def test_two_accounts_with_one_name_in_a_company_stay_separate(self):
        self._book_office_rent(self.us, '655001')
        self._book_office_rent(self.pl, '655002')
        self._book_office_rent(self.pl, '655003')
        rows = self._open(MARCH)._get_report_section('expense')['rows']
        self.assertEqual([row['code'] for row in rows if row['name'] == "Office Rent"], ['655001', '655003'])

    def test_account_with_another_name_is_not_added_to_a_shared_row(self):
        """Delta Poland uses the code of the shared row itself, so its rent stays on its own row."""
        self._book_office_rent(self.us, '655002')
        self._book_office_rent(self.pl, '655001')
        self._book_office_rent(self.pl, '655002', name="Office Supplies")
        rows = self._open(MARCH)._get_report_section('expense')['rows']
        poland = [row['amounts'][2] for row in rows if row['code'] in ('655001', '655002')]
        self.assertEqual(poland, [-100, -100])

    def test_single_month_also_needs_the_month_before(self):
        self._run_eliminations(APRIL)
        self.assertFalse(self._open(APRIL).report_warning)
        warning = self._open(APRIL, period='month').report_warning
        self.assertIn('2026-03', warning)
        self.assertNotIn('2026-04', warning)

    def test_balance_sheet_balances_in_every_column(self):
        self._run_eliminations(MARCH)
        closing = self._open(MARCH)
        asset, liability, equity = (
            closing._get_report_section(section)['total'] for section in ('asset', 'liability', 'equity'))
        for assets, liabilities, capital in zip(asset, liability, equity, strict=True):
            self.assertAlmostEqual(assets, liabilities + capital, places=2)

    def test_readonly_accountant_with_one_company_ticked(self):
        self._run_eliminations(MARCH)
        companies = self.us | self.ua | self.pl | self.elimination
        user = new_test_user(
            self.env, 'group_controller', groups='account.group_account_readonly',
            company_id=self.us.id, company_ids=companies.ids,
        )
        closing = self.env['delta.group.closing'].with_user(user).with_context(
            allowed_company_ids=self.us.ids).create({'date': MARCH})
        closing.action_open_report()
        html = self._render(closing)
        self.assertFalse(closing.report_warning)
        self.assertIn('225,460.43', html)
        self.assertIn('Delta Poland', html)

    def test_results_of_another_user_are_not_readable(self):
        """That user may have access to companies the reader has no access to."""
        companies = self.us | self.ua | self.pl | self.elimination
        controller = new_test_user(
            self.env, 'group_controller', groups='account.group_account_readonly',
            company_id=self.elimination.id, company_ids=companies.ids,
        )
        accountant = new_test_user(
            self.env, 'poland_accountant', groups='account.group_account_manager', company_id=self.pl.id)
        closing = self.env['delta.group.closing'].with_user(controller).with_context(
            allowed_company_ids=companies.ids).create({'date': MARCH})
        closing.action_open_report()
        for records in (closing, closing.report_line_ids):
            with self.subTest(model=records._name), self.assertRaises(AccessError):
                records.with_user(accountant).check_access('read')
