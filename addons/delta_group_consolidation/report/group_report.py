from datetime import timedelta
from itertools import combinations

from odoo import _, fields, models
from odoo.fields import Command, Domain
from odoo.tools import date_utils

# Accounts that normally have a debit balance; the others are shown with the opposite sign.
DEBIT_SECTIONS = ('asset',)


class DeltaGroupClosing(models.TransientModel):
    _inherit = 'delta.group.closing'

    period = fields.Selection(
        selection=[('year', "Year to date"), ('month', "Selected month only")],
        string='Profit and Loss for',
        required=True,
        default='year',
    )
    currency_id = fields.Many2one(related='elimination_company_id.currency_id', related_sudo=True)
    report_line_ids = fields.One2many('delta.group.report.line', 'closing_id', readonly=True)
    report_warning = fields.Text(readonly=True)
    elimination_entries = fields.Char(readonly=True)

    def action_open_report(self):
        """Calculate the group results and show them on screen, from where they can be printed."""
        self.ensure_one()
        companies = self._get_group_companies() | self.elimination_company_id
        # Every company of the group is needed, also those not ticked in the company selector.
        report = self.with_context(allowed_company_ids=companies.ids)
        # The parent was normally created first, so a shared row gets its code and name.
        lines = [
            line for company in companies.with_env(report.env).sorted('id')
            for line in report._prepare_report_lines(company)
        ]
        report._set_account_codes(lines)
        report.write({
            'report_line_ids': [Command.clear(), *(Command.create(line) for line in lines)],
            'report_warning': report._get_report_warning(),
            'elimination_entries': ", ".join(report._get_elimination_entries().sorted('name').mapped('name')),
        })
        action = self.env.ref('delta_group_consolidation.action_report_group_results')
        return action.report_action(self, config=False)

    # -- Lines ---------------------------------------------------------------

    def _prepare_report_lines(self, company):
        """Return the company's column: its accounts, this year's profit and the translation difference."""
        year_to_date = self._prepare_account_lines(company, [])
        profit_and_loss = [line for line in year_to_date if line['section'] in ('income', 'expense')]
        balance_sheet = [line for line in year_to_date if line['section'] not in ('income', 'expense')]
        balance_sheet.append({
            'company_id': company.id,
            'section': 'equity',
            'name': _("Net Profit for the Year"),
            'amount': sum(line['amount'] for line in profit_and_loss),
        })
        # Assets and liabilities use another rate than equity and profit, so they no longer balance.
        balance_sheet.append({
            'company_id': company.id,
            'section': 'equity',
            'name': _("Translation Difference (CTA)"),
            'amount': sum(
                line['amount'] if line['section'] in DEBIT_SECTIONS else -line['amount'] for line in balance_sheet),
            'is_translation_difference': True,
        })
        if self.period == 'month':
            profit_and_loss = self._prepare_account_lines(company, [
                ('account_id.internal_group', 'in', ('income', 'expense')),
                ('date', '>=', self._get_month_start()),
            ])
        return [
            line for line in profit_and_loss + balance_sheet
            if not self.currency_id.is_zero(line['amount'])
        ]

    def _prepare_account_lines(self, company, domain):
        """Return one line per account, rounded, so that the totals are the sum of what is shown."""
        totals = {}
        for (account, _partner), balance in self._get_translated_balances(company, Domain(domain)).items():
            totals[account] = totals.get(account, 0) + balance
        return [
            {
                'company_id': company.id,
                'section': account.internal_group,
                'account_id': account.id,
                'name': account.name,
                'amount': self.currency_id.round(
                    balance if account.internal_group in DEBIT_SECTIONS else -balance),
            }
            for account, balance in totals.items()
        ]

    def _set_account_codes(self, lines):
        """Give the lines of the same account in different companies the same code, so they share a row.

        An account is shown under the code its eliminations are booked on. Accounts the elimination
        company does not have are matched with those of the other companies, by code and then by name.
        """
        codes, names = {}, {}  # (type, code or name): code of the row
        used = set()  # (company, code of the row), so that two accounts of one company are not added up
        unmatched = []

        def assign(line, company, account, row_code):
            line['account_code'] = row_code
            used.add((company, row_code))
            codes.setdefault((account.account_type, account.with_company(company).code), row_code)
            names.setdefault((account.account_type, account.name), row_code)

        for line in lines:
            if not line.get('account_id'):
                continue
            company = self.env['res.company'].browse(line['company_id'])
            account = self.env['account.account'].browse(line['account_id'])
            match = self._get_matching_account(company, account)
            if match:
                assign(line, company, account, match.with_company(self.elimination_company_id).code)
            else:
                unmatched.append((line, company, account))
        used.update((company, account.with_company(company).code) for _line, company, account in unmatched)
        for line, company, account in unmatched:
            own_code = account.with_company(company).code
            row_code = (
                codes.get((account.account_type, own_code))
                or names.get((account.account_type, account.name))
            )
            if not row_code or (company, row_code) in used:
                row_code = own_code
            assign(line, company, account, row_code)

    def _get_matching_account(self, company, account):
        return self._find_elimination_account(
            account.with_company(company).code, account.name, account.account_type)

    def _get_month_start(self):
        return date_utils.start_of(self.date, 'month')

    # -- Are the eliminations up to date? ------------------------------------

    def _get_elimination_entries(self):
        return self.env['account.move'].search([
            ('company_id', '=', self.elimination_company_id.id),
            ('group_elimination_date', '=', self._get_month_end()),
            ('date', '=', self._get_month_end()),
            ('state', '=', 'posted'),
        ])

    def _get_report_warning(self):
        """Name the months whose eliminations do not match the companies' books.

        A single month also contains the reversal of the month before, so both must be right.
        """
        closings = self
        year_start = self.elimination_company_id.compute_fiscalyear_dates(self.date)['date_from']
        if self.period == 'month' and self._get_month_start() > year_start:
            closings |= self.create({
                'elimination_company_id': self.elimination_company_id.id,
                'date': self._get_month_start() - timedelta(days=1),
            })
        outdated = {closing._get_month_end() for closing in closings if not closing._is_eliminated()}
        outdated |= self._get_unreversed_months()
        if not outdated:
            return False
        return _(
            "The eliminations in these results are missing or out of date. Run them again for: %s",
            ", ".join(f"{month_end:%Y-%m}" for month_end in sorted(outdated)),
        )

    def _get_unreversed_months(self):
        """Return earlier months whose entry or reversal is no longer posted, so they do not cancel out."""
        earlier_entries = self.env['account.move'].search([
            ('company_id', '=', self.elimination_company_id.id),
            ('group_elimination_date', '<', self._get_month_end()),
            ('state', '=', 'posted'),
        ])
        return {
            entry.group_elimination_date for entry in earlier_entries
            if 'posted' not in (entry.reversed_entry_id | entry.reversal_move_ids).mapped('state')
        }

    def _is_eliminated(self):
        """Compare the posted entries with what a run would remove now."""
        currency = self.elimination_company_id.currency_id
        companies = self._get_group_companies().with_env(self.env)
        expected = []
        for company, other_company in combinations(companies, 2):
            lines = [
                (self._get_matching_account(booking_company, account).id, partner.id, -currency.round(balance))
                for booking_company, partner_company in ((company, other_company), (other_company, company))
                for (account, partner), balance in self._get_translated_balances(
                    booking_company, self._get_intercompany_domain(booking_company, partner_company)).items()
                if not currency.is_zero(balance)
            ]
            difference = -sum(balance for _account, _partner, balance in lines)
            # The split can change while the balances stay the same, for example when a payment gets another date.
            expected += lines + [
                (self._find_elimination_account(code, name, 'asset_current').id, False, amount)
                for code, name, amount in self._split_difference(company, other_company, difference)
            ]
        expected.sort()
        posted = sorted(
            (line.account_id.id, line.partner_id.id, line.balance)
            for line in self._get_elimination_entries().line_ids
        )
        return len(expected) == len(posted) and all(
            key == posted_key and currency.compare_amounts(balance, posted_balance) == 0
            for (*key, balance), (*posted_key, posted_balance) in zip(expected, posted)
        )

    # -- Layout --------------------------------------------------------------

    def _get_report_columns(self):
        """Return the companies in the order they were created, so normally the parent first.

        Use sudo because only companies ticked in the company selector are readable.

        The user's access to them was checked when the report was calculated.
        """
        elimination_company = self.elimination_company_id.sudo()
        return elimination_company.consolidated_company_ids.sorted('id') | elimination_company

    def _get_report_section(self, section):
        """Return the rows of a section and its total, with one amount per column and the group last.

        Accounts with the same code are one row, as in the eliminations.
        """
        columns = self._get_report_columns()
        lines = self.report_line_ids.filtered(lambda line: line.section == section)
        accounts = lines.filtered('account_code').sorted('account_code').grouped('account_code')
        calculated = lines.filtered(lambda line: not line.account_code).grouped('name')
        return {
            'rows': [
                {'code': row_lines[0].account_code, 'name': row_lines[0].name, 'amounts': row_lines._get_amounts(columns)}
                for row_lines in [*accounts.values(), *calculated.values()]
            ],
            'total': lines._get_amounts(columns),
        }


class DeltaGroupReportLine(models.TransientModel):
    _name = 'delta.group.report.line'
    _description = 'Group Results Line'

    closing_id = fields.Many2one('delta.group.closing', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', required=True)
    section = fields.Selection(
        selection=[
            ('income', "Income"),
            ('expense', "Expenses"),
            ('asset', "Assets"),
            ('liability', "Liabilities"),
            ('equity', "Equity"),
        ],
        required=True,
    )
    account_id = fields.Many2one('account.account')
    account_code = fields.Char(help="Code of the row, which can differ from the code in the company itself.")
    name = fields.Char(required=True)
    currency_id = fields.Many2one(related='closing_id.currency_id')
    amount = fields.Monetary(help="In group currency. Costs are negative, everything else is positive.")
    is_translation_difference = fields.Boolean()

    def _get_amounts(self, columns):
        """Return the total per company, followed by the total of the group."""
        amounts = [sum(line.amount for line in self if line.company_id.id == company.id) for company in columns]
        return [*amounts, sum(amounts)]
