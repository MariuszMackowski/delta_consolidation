from collections import defaultdict
from datetime import timedelta
from itertools import combinations

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain
from odoo.tools import date_utils

CASH_IN_TRANSIT_CODE = '101800'
UNEXPLAINED_CODE = '101900'


class DeltaGroupClosing(models.TransientModel):
    _name = 'delta.group.closing'
    _description = 'Group Month-End Closing'

    elimination_company_id = fields.Many2one(
        comodel_name='res.company',
        string='Elimination Company',
        required=True,
        domain=[('elimination_company_id', '=', False)],
        default=lambda self: self._default_elimination_company_id(),
    )
    date = fields.Date(
        string='Month',
        required=True,
        default=lambda self: date_utils.start_of(fields.Date.context_today(self), 'month') - timedelta(days=1),
        help="Any day of the month to close. Entries are always dated on its last day.",
    )

    @api.model
    def _default_elimination_company_id(self):
        """Use sudo because only companies ticked in the company selector are readable."""
        company = self.env.company.sudo()
        return (company if company.consolidated_company_ids else company.elimination_company_id).id

    # -- Eliminations --------------------------------------------------------

    def action_run_eliminations(self):
        """Replace the month's elimination entries: one per pair of companies, reversed on the next day."""
        self.ensure_one()
        companies = self._get_group_companies()
        elimination_company = self.elimination_company_id
        # Every company of the group is needed, also those not ticked in the company selector.
        closing = self.with_context(allowed_company_ids=(elimination_company | companies).ids)
        journal = closing._get_elimination_journal()
        closing._cancel_previous_entries()
        for company, other_company in combinations(companies.with_env(closing.env), 2):
            closing._create_elimination_entry(company, other_company, journal)

        action = self.env['ir.actions.act_window']._for_xml_id(
            'delta_group_consolidation.action_elimination_entries')
        action['domain'] = [
            ('company_id', '=', elimination_company.id),
            ('group_elimination_date', '=', self._get_month_end()),
            ('state', '=', 'posted'),
        ]
        action['views'] = [(action['view_id'][0], 'list'), (False, 'form')]
        # Entries of a company that is not ticked in the company selector would stay hidden.
        return {
            'type': 'ir.actions.client',
            'tag': 'delta_group_open_with_companies',
            'params': {'company_ids': elimination_company.ids, 'next': action},
        }

    def _get_month_end(self):
        return date_utils.end_of(self.date, 'month')

    def _get_group_companies(self):
        """Return the real companies of the group, or stop if the user cannot see all of them.

        Without `sudo` the companies the user has no access to would silently be left out.
        """
        elimination_company = self.elimination_company_id.sudo()
        companies = elimination_company.consolidated_company_ids
        if not companies:
            raise UserError(_("%s has no consolidated companies.", elimination_company.name))
        if branches := companies.with_context(active_test=False).child_ids | companies.filtered('parent_id'):
            raise UserError(_("Branches are not supported in a group: %s", ", ".join(branches.mapped('name'))))
        missing = (elimination_company | companies).filtered(
            lambda company: company.id not in self.env.user._get_company_ids())
        if missing and not self.env.su:
            raise UserError(_(
                "You need access to all companies of the group, and none of them can be archived. Missing: %s",
                ", ".join(missing.mapped('name')),
            ))
        return companies.sudo(self.env.su)

    def _get_elimination_journal(self):
        """Return the journal for the entries, or stop if the month is locked.

        Odoo would otherwise move the entry of a locked month to a later date. Journals secured with
        a hash are skipped, because their entries can never be replaced by a later run.
        """
        company = self.elimination_company_id
        journal = self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(company),
            ('type', '=', 'general'),
            ('restrict_mode_hash_table', '=', False),
            ('id', 'not in', (company.currency_exchange_journal_id | company.tax_cash_basis_journal_id).ids),
        ], limit=1)
        if not journal:
            raise UserError(_(
                "%s needs a journal of type Miscellaneous that is not secured with a hash.", company.name))
        if locks := company._get_violated_lock_dates(self._get_month_end(), False, journal):
            raise UserError(_(
                "This month is locked in %(company)s: %(locks)s",
                company=company.name, locks=company._format_lock_dates(locks),
            ))
        return journal

    def _cancel_previous_entries(self):
        """Cancel, not delete, so the auditor can still see what an earlier run had posted."""
        self.env['account.move'].search([
            ('company_id', '=', self.elimination_company_id.id),
            ('group_elimination_date', '=', self._get_month_end()),
            ('state', '!=', 'cancel'),
        ]).button_cancel()

    def _create_elimination_entry(self, company, other_company, journal):
        """Remove what both companies booked with each other this year, and explain what does not match."""
        month_end = self._get_month_end()
        lines = [
            *self._prepare_elimination_lines(company, other_company),
            *self._prepare_elimination_lines(other_company, company),
        ]
        lines += self._prepare_difference_lines(company, other_company, -sum(line['balance'] for line in lines))
        if not lines:
            return
        pair = f"{company.name} / {other_company.name}"
        move = self.env['account.move'].with_company(self.elimination_company_id).create({
            'move_type': 'entry',
            'journal_id': journal.id,
            'date': month_end,
            'ref': _("Eliminations %(month)s: %(pair)s", month=f"{month_end:%Y-%m}", pair=pair),
            'group_elimination_date': month_end,
            'line_ids': [Command.create(line) for line in lines],
        })
        move._post(soft=False)
        reversal = move._reverse_moves([{
            'date': month_end + timedelta(days=1),
            'ref': _("Reversal of eliminations %(month)s: %(pair)s", month=f"{month_end:%Y-%m}", pair=pair),
            'group_elimination_date': month_end,
        }])
        if month_end == self.elimination_company_id.compute_fiscalyear_dates(month_end)['date_to']:
            # Last year's profit is equity by now, so its reversal must not touch the new year's profit.
            reversal.line_ids.filtered(
                lambda line: line.account_id.internal_group in ('income', 'expense')
            ).account_id = self.elimination_company_id.get_unaffected_earnings_account()
        reversal._post(soft=False)

    def _prepare_elimination_lines(self, company, partner_company):
        """Return the opposite of everything `company` booked with `partner_company`."""
        balances = self._get_translated_balances(company, self._get_intercompany_domain(company, partner_company))
        currency = self.elimination_company_id.currency_id
        return [
            {
                'name': _("Booked by %s", company.name),
                'account_id': self._get_elimination_account(
                    account.with_company(company).code, account.name, account.account_type).id,
                'partner_id': partner.id,
                'balance': -currency.round(balance),
            }
            for (account, partner), balance in balances.items()
            if not currency.is_zero(balance)
        ]

    def _get_intercompany_domain(self, company, partner_company):
        """Bookings with the other company, except bank, exchange differences and taxes: those are real."""
        kept_accounts = (
            self._get_liquidity_accounts(company)
            | company.income_currency_exchange_account_id
            | company.expense_currency_exchange_account_id
        )
        return Domain([
            ('partner_id.commercial_partner_id', '=', partner_company.partner_id.commercial_partner_id.id),
            ('account_id', 'not in', kept_accounts.ids),
            ('tax_line_id', '=', False),
        ])

    def _get_liquidity_accounts(self, company):
        """Bank and cash, and the accounts money passes through on its way there."""
        journals = self.env['account.journal'].with_context(active_test=False).search([
            ('company_id', '=', company.id), ('type', 'in', ('bank', 'cash', 'credit')),
        ])
        payment_methods = journals.inbound_payment_method_line_ids | journals.outbound_payment_method_line_ids
        return (
            self.env['account.account'].with_context(active_test=False).search([
                *self.env['account.account']._check_company_domain(company),
                ('account_type', 'in', ('asset_cash', 'liability_credit_card')),
            ])
            | journals.default_account_id
            | journals.suspense_account_id
            | payment_methods.payment_account_id
            | company.transfer_account_id
        )

    def _get_elimination_account(self, code, name, account_type):
        """Find the matching account in the elimination company, or create it."""
        company = self.elimination_company_id
        if account := self._find_elimination_account(code, name, account_type):
            return account
        if account_type == 'equity_unaffected':
            return company.get_unaffected_earnings_account()
        Account = self.env['account.account'].with_company(company)
        code_is_taken = Account.with_context(active_test=False).search_count(
            [*Account._check_company_domain(company), ('code', '=', code)], limit=1)
        return Account.create({
            'code': Account._search_new_account_code(code) if code_is_taken else code,
            'name': name,
            'account_type': account_type,
            'company_ids': [Command.set(company.ids)],
        })

    def _find_elimination_account(self, code, name, account_type):
        """Return the elimination company's account for a company's account, empty if there is none."""
        company = self.elimination_company_id
        Account = self.env['account.account'].with_company(company)
        domain = Domain(Account._check_company_domain(company)) & Domain('account_type', '=', account_type)
        if account_type == 'equity_unaffected':  # Odoo allows only one such account in a company.
            return Account.search(domain, limit=1)
        return (
            Account.search(domain & Domain('code', '=', code), limit=1)
            or Account.search(domain & Domain('name', '=', name), limit=1)
        )

    # -- Differences ---------------------------------------------------------

    def _prepare_difference_lines(self, company, other_company, difference):
        """Split what does not match into cash in transit and a visible unexplained rest."""
        in_transit = (
            self._get_cash_in_transit(company, other_company)
            + self._get_cash_in_transit(other_company, company)
        )
        currency = self.elimination_company_id.currency_id
        return [
            {
                'name': name,
                'account_id': self._get_elimination_account(code, name, 'asset_current').id,
                'balance': currency.round(amount),
            }
            for code, name, amount in (
                (CASH_IN_TRANSIT_CODE, _("Cash in Transit"), in_transit),
                (UNEXPLAINED_CODE, _("Unexplained Difference"), difference - in_transit),
            )
            if not currency.is_zero(amount)
        ]

    def _get_cash_in_transit(self, sender, receiver):
        """Total sent this month by `sender` that `receiver` has not recorded by the month end.

        Older missing payments are not a timing difference, so they stay unexplained.
        """
        sent = [(date, ref, -amount) for date, ref, amount in self._get_payments(sender, receiver) if amount < 0]
        received = [payment for payment in self._get_payments(receiver, sender) if payment[2] > 0]
        # One payment may be booked in parts on the other side, so compare totals per reference first.
        sent_totals, received_totals = self._get_totals_by_reference(sent), self._get_totals_by_reference(received)
        settled = {
            ref for ref, total in sent_totals.items()
            if ref and self.elimination_company_id.currency_id.compare_amounts(total, received_totals[ref]) == 0
        }
        sent = [payment for payment in sent if payment[1] not in settled]
        received = [payment for payment in received if payment[1] not in settled]
        # Then the best evidence first. Reference alone covers bank fees, amount alone covers different references.
        for get_key in (
            lambda date, ref, amount: ref and (ref, amount),
            lambda date, ref, amount: ref,
            lambda date, ref, amount: amount,
        ):
            sent, received = self._drop_matching_payments(sent, received, get_key)
        month_start = date_utils.start_of(self._get_month_end(), 'month')
        return sum(amount for date, _ref, amount in sent if date >= month_start)

    @api.model
    def _get_totals_by_reference(self, payments):
        totals = defaultdict(float)
        for _date, ref, amount in payments:
            totals[ref] += amount
        return totals

    @api.model
    def _drop_matching_payments(self, sent, received, get_key):
        """Pair payments with the same key one to one, oldest first, and return those left on each side."""
        candidates = defaultdict(list)
        for payment in received:
            candidates[get_key(*payment)].append(payment)
        unmatched = []
        for payment in sent:
            key = get_key(*payment)
            if key and candidates[key]:
                candidates[key].pop(0)
            else:
                unmatched.append(payment)
        return unmatched, sorted(payment for payments in candidates.values() for payment in payments)

    def _get_payments(self, company, partner_company):
        """Return (date, reference, amount) of the company's payments with the other one, oldest first.

        Amounts are in group currency, positive when money came in. Entries that only move money
        between liquidity accounts (such as a bank statement line clearing a payment) add up to zero.
        """
        group_currency = self.elimination_company_id.currency_id
        lines = self.env['account.move.line'].search([
            ('company_id', '=', company.id),
            ('parent_state', '=', 'posted'),
            ('date', '<=', self._get_month_end()),
            ('partner_id.commercial_partner_id', '=', partner_company.partner_id.commercial_partner_id.id),
            ('account_id', 'in', self._get_liquidity_accounts(company).ids),
        ])
        payments = []
        for move, move_lines in lines.grouped('move_id').items():
            amount = group_currency.round(sum(
                line.amount_currency if line.currency_id == group_currency
                else company.currency_id._convert(line.balance, group_currency, company, line.date, round=False)
                for line in move_lines
            ))
            if amount:
                payments.append((move.date, move.ref or move.statement_line_id.payment_ref or '', amount))
        return sorted(payments)

    # -- Translation ---------------------------------------------------------

    def _get_translated_balances(self, company, domain):
        """Return {(account, partner): balance in group currency} of the company's posted items.

        Profit and loss is translated at the rate of each transaction's date, and so is equity;
        assets and liabilities at the month-end rate. Profit of earlier years counts as equity:
        Odoo has no closing entry for it, so it is moved to the current year earnings account here.
        """
        month_end = self._get_month_end()
        year_start = self.elimination_company_id.compute_fiscalyear_dates(month_end)['date_from']
        group_currency = self.elimination_company_id.currency_id
        rows = self.env['account.move.line']._read_group(
            Domain([
                ('company_id', '=', company.id),
                ('parent_state', '=', 'posted'),
                ('date', '<=', month_end),
                ('account_id.internal_group', 'in', ('asset', 'liability', 'equity', 'income', 'expense')),
            ]) & Domain(domain),
            ['account_id', 'partner_id', 'date:day'], ['balance:sum'],
        )
        balances = defaultdict(float)
        for account, partner, day, balance in rows:
            rate_date = month_end if account.internal_group in ('asset', 'liability') else day
            if account.internal_group in ('income', 'expense') and day < year_start:
                # Odoo creates this account when it is missing, which a read-only user may not do.
                account = company.sudo().get_unaffected_earnings_account().sudo(self.env.su)
            balances[account, partner] += company.currency_id._convert(
                balance, group_currency, company, rate_date, round=False)
        return balances
