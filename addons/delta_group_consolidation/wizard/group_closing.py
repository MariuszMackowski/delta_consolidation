from collections import defaultdict
from datetime import timedelta
from itertools import combinations

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain
from odoo.tools import SQL, date_utils, format_date

CASH_IN_TRANSIT_CODE = '101800'
UNEXPLAINED_CODE = '101900'
ELIMINATED_GROUPS = ('asset', 'liability', 'equity', 'income', 'expense')

# Payments with different references can only be the same when received this long after, or before, sending.
MAX_DELAY = timedelta(days=31)
MAX_EARLY = timedelta(days=5)
# A payment that arrived with at most this share missing has arrived.
SMALL_SHORTFALL = 0.05
# Limits how many payments are tried as parts of one combined payment.
MAX_COMBINED_PAYMENTS = 10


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
        self._lock_group()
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

    def _lock_group(self):
        """Let only one run per group proceed at a time, or both would post the same eliminations.

        An update instead of `FOR UPDATE`: a run that waited then fails and Odoo retries it, so that it
        sees the entries of the first run. With only a lock it would continue without seeing them.
        """
        self.env.cr.execute(SQL(
            "UPDATE res_company SET write_date = write_date WHERE id = %s", self.elimination_company_id.id))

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
        return [
            {
                'name': name,
                'account_id': self._get_elimination_account(code, name, 'asset_current').id,
                'balance': amount,
            }
            for code, name, amount in self._split_difference(company, other_company, difference)
        ]

    def _split_difference(self, company, other_company, difference):
        """Split what does not match into cash in transit and a visible unexplained rest.

        Return a list of (account code, name, amount), without zero amounts.
        """
        in_transit = self._get_cash_in_transit(company, other_company)
        currency = self.elimination_company_id.currency_id
        return [
            (code, name, currency.round(amount))
            for code, name, amount in (
                (CASH_IN_TRANSIT_CODE, _("Cash in Transit"), in_transit),
                (UNEXPLAINED_CODE, _("Unexplained Difference"), difference - in_transit),
            )
            if not currency.is_zero(amount)
        ]

    def _get_cash_in_transit(self, company, other_company):
        """Total one company sent the other this month that is not recorded there by the month end.

        Older missing payments are not a timing difference, so they stay unexplained.
        """
        sent, received = self._split_by_direction(self._get_payments(company, other_company))
        other_sent, other_received = self._split_by_direction(self._get_payments(other_company, company))
        sent, other_received = self._drop_matching_payments(sent, other_received)
        other_sent, received = self._drop_matching_payments(other_sent, received)
        # Money that came back to its sender, such as a payment refused by the bank, is not on its way.
        sent, _rest = self._drop_matching_payments(sent, received)
        other_sent, _rest = self._drop_matching_payments(other_sent, other_received)
        month_start = date_utils.start_of(self._get_month_end(), 'month')
        return sum(amount for date, _ref, amount in sent + other_sent if date >= month_start)

    @api.model
    def _split_by_direction(self, payments):
        """Return the payments sent and those received, both with positive amounts."""
        return (
            [(date, ref, -amount) for date, ref, amount in payments if amount < 0],
            [payment for payment in payments if payment[2] > 0],
        )

    def _drop_matching_payments(self, sent, received):
        """Return what is left of both lists after removing payments found in both, best evidence first."""
        for same_reference in (True, False):
            sent, received = self._drop_equal_payments(sent, received, same_reference)
            sent, received = self._drop_combined_payments(sent, received, same_reference)
            if same_reference:
                sent, received = self._drop_partial_payments(sent, received)
        return sent, received

    @api.model
    def _is_possible_match(self, sent, received, same_reference):
        """Without a common reference, only the dates tell whether two payments can be the same."""
        (sent_date, sent_ref, _sent_amount), (received_date, received_ref, _received_amount) = sent, received
        if same_reference:
            return bool(sent_ref) and sent_ref == received_ref
        return -MAX_EARLY <= received_date - sent_date <= MAX_DELAY

    @api.model
    def _get_match_order(self, sent, received):
        """Sort the most likely matches first: received after it was sent, and soon.

        Otherwise a lost payment would be matched with the receipt of a later one.
        """
        return received[0] < sent[0], abs(received[0] - sent[0])

    def _get_possible_matches(self, sent, received, same_reference):
        """Return the positions (in sent, in received) of payments that can be the same, likely ones first."""
        return sorted(
            (
                (i, j)
                for i, sent_payment in enumerate(sent)
                for j, received_payment in enumerate(received)
                if self._is_possible_match(sent_payment, received_payment, same_reference)
            ),
            key=lambda pair: self._get_match_order(sent[pair[0]], received[pair[1]]),
        )

    def _drop_equal_payments(self, sent, received, same_reference):
        """Match payments of the same amount one to one."""
        currency = self.elimination_company_id.currency_id
        matched_sent, matched_received = set(), set()
        for i, j in self._get_possible_matches(sent, received, same_reference):
            if (
                i not in matched_sent and j not in matched_received
                and currency.compare_amounts(sent[i][2], received[j][2]) == 0
            ):
                matched_sent.add(i)
                matched_received.add(j)
        return (
            [payment for i, payment in enumerate(sent) if i not in matched_sent],
            [payment for j, payment in enumerate(received) if j not in matched_received],
        )

    def _drop_combined_payments(self, sent, received, same_reference):
        """Match payments that one of the companies booked as one and the other in several parts."""
        def can_match(sent_payment, received_payment):
            return self._is_possible_match(sent_payment, received_payment, same_reference)

        sent, received = self._drop_parts(sent, received, can_match, self._get_match_order)
        received, sent = self._drop_parts(
            received, sent,
            lambda payment, part: can_match(part, payment),
            lambda payment, part: self._get_match_order(part, payment),
        )
        return sent, received

    def _drop_parts(self, payments, parts, can_match, get_order):
        """Remove payments equal to the sum of several parts, together with those parts."""
        currency = self.elimination_company_id.currency_id
        unmatched, parts = [], list(parts)
        for payment in payments:
            candidates = sorted(
                (part for part in parts if can_match(payment, part)),
                key=lambda part: get_order(payment, part),
            )[:MAX_COMBINED_PAYMENTS]
            combined = next((
                combination
                for size in range(2, len(candidates) + 1)
                for combination in combinations(candidates, size)
                if currency.compare_amounts(sum(part[2] for part in combination), payment[2]) == 0
            ), None)
            if combined is None:
                unmatched.append(payment)
                continue
            for part in combined:
                parts.remove(part)
        return unmatched, parts

    def _drop_partial_payments(self, sent, received):
        """Match payments with the same reference but another amount, and keep the part that is missing.

        A small missing part is a bank fee or a rate difference: nothing is on its way any more.
        """
        currency = self.elimination_company_id.currency_id
        left_sent, left_received = ([payment[2] for payment in payments] for payments in (sent, received))
        for i, j in self._get_possible_matches(sent, received, same_reference=True):
            matched = min(left_sent[i], left_received[j])
            left_sent[i] -= matched
            left_received[j] -= matched
        return tuple(
            [
                (date, ref, currency.round(left))
                for (date, ref, amount), left in zip(payments, lefts)
                if left == amount or left > amount * SMALL_SHORTFALL
            ]
            for payments, lefts in ((sent, left_sent), (received, left_received))
        )

    def _get_payments(self, company, partner_company):
        """Return (date, reference, amount) of the company's payments with the other one, oldest first.

        Amounts are in group currency, positive when money came in. They are taken from what was booked
        with the other company against the bank, because the bank line itself may have no partner.
        Entries that only move money between liquidity accounts have no such lines.
        """
        group_currency = self.elimination_company_id.currency_id
        lines = self.env['account.move.line'].search(Domain([
            ('company_id', '=', company.id),
            ('parent_state', '=', 'posted'),
            ('date', '<=', self._get_month_end()),
            ('account_id.internal_group', 'in', ELIMINATED_GROUPS),
            ('move_id.line_ids.account_id', 'in', self._get_liquidity_accounts(company).ids),
        ]) & self._get_intercompany_domain(company, partner_company))
        payments = []
        for move, move_lines in lines.grouped('move_id').items():
            settled = profit_and_loss = 0
            for line in move_lines:
                amount = -line.amount_currency if line.currency_id == group_currency else -company.currency_id._convert(
                    line.balance, group_currency, company, line.date, round=False)
                if line.account_id.internal_group in ('income', 'expense'):
                    profit_and_loss += amount
                else:
                    settled += amount
            # A discount makes the payment smaller than the settled balance. A bank fee is paid on top
            # of it, but the other company does not wait for that.
            is_fee = settled * profit_and_loss > 0
            amount = group_currency.round(settled if is_fee else settled + profit_and_loss)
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
                ('account_id.internal_group', 'in', ELIMINATED_GROUPS),
            ]) & Domain(domain),
            ['account_id', 'partner_id', 'date:day'], ['balance:sum'],
        )
        if rows:
            self._check_exchange_rate(company, min(day for _account, _partner, day, _balance in rows))
        balances = defaultdict(float)
        for account, partner, day, balance in rows:
            rate_date = month_end if account.internal_group in ('asset', 'liability') else day
            if account.internal_group in ('income', 'expense') and day < year_start:
                # Odoo creates this account when it is missing, which a read-only user may not do.
                account = company.sudo().get_unaffected_earnings_account().sudo(self.env.su)
            balances[account, partner] += company.currency_id._convert(
                balance, group_currency, company, rate_date, round=False)
        return balances

    def _check_exchange_rate(self, company, day):
        """Stop if there is no rate for `day`, because Odoo would silently use a later one or 1.

        The currency all rates are based on often has no rates itself, or only a later one of 1.
        That is fine, as long as the other currency has a real one.
        """
        currencies = company.currency_id | self.elimination_company_id.currency_id
        if len(currencies) == 1:
            return
        Rate = self.env['res.currency.rate']
        rates, is_guessed = Rate, False
        for currency in currencies:
            domain = Domain('currency_id', '=', currency.id) & Domain('company_id', 'in', (False, company.root_id.id))
            rate = Rate.search(domain & Domain('name', '<=', day), order='company_id, name desc', limit=1)
            # Odoo would use the first later rate, which is only right for the currency the rates are based on.
            is_guessed |= not rate and bool(Rate.search_count(domain & Domain('rate', '!=', 1), limit=1))
            rates |= rate
        is_known = len(rates) == 2 or (len(rates) == 1 and rates.rate != 1)
        if is_guessed or not is_known:
            raise UserError(_(
                "There is no exchange rate between %(currency)s and %(group_currency)s for %(date)s. "
                "Add it before you continue.",
                currency=company.currency_id.name,
                group_currency=self.elimination_company_id.currency_id.name,
                date=format_date(self.env, day),
            ))
