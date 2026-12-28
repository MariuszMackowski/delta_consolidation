from datetime import date, timedelta

from odoo import Command

YEAR = 2026
MONTH_ENDS = {1: date(YEAR, 1, 31), 2: date(YEAR, 2, 28), 3: date(YEAR, 3, 31), 4: date(YEAR, 4, 30)}

# Month: amount in the company's own currency
SALES = {
    'us': {1: 150_000, 2: 160_000, 3: 170_000, 4: 180_000},
    'ua': {1: 400_000, 2: 410_000, 3: 420_000, 4: 430_000},
    'pl': {1: 100_000, 2: 102_500, 3: 100_000, 4: 97_500},
}
PAYROLL = {
    'us': {1: 60_000, 2: 60_000, 3: 60_000, 4: 60_000},
    'ua': {1: 1_200_000, 2: 1_230_000, 3: 1_260_000, 4: 1_290_000},
    'pl': {1: 60_000, 2: 61_500, 3: 60_000, 4: 58_500},
}
US_OTHER_COSTS = 10_000


def load_demo_transactions(env):
    """Book the demo scenario when the module is installed (not when it is upgraded)."""
    DemoBooks(env).load()


class DemoBooks:
    """Books January to April 2026 in date order, as each company's accountant would."""

    def __init__(self, env):
        self.env = env
        self.usd = env.ref('base.USD')
        self.companies = {
            key: env.ref(f'delta_group_demo.company_{key}') for key in ('us', 'ua', 'pl', 'elimination')
        }
        self.partners = {key: company.partner_id for key, company in self.companies.items()}
        for key in ('us_client', 'us_supplier', 'ua_client', 'pl_client'):
            self.partners[key] = env.ref(f'delta_group_demo.partner_{key}')

    def load(self):
        for company in self.companies.values():
            self._load_chart(company)
        self._create_group_accounts()
        self._book_capital()
        self._book_january()
        self._book_february()
        self._book_march()
        self._book_april()

    # -- Setup ---------------------------------------------------------------

    def _load_chart(self, company):
        """Load the generic chart, keep the company's own currency and book payments straight to the bank.

        The chart template switches a new company to USD. `_load` is used because `try_loading`
        logs a warning during a module installation.
        """
        currency = company.currency_id
        self.env['account.chart.template'].with_company(company)._load('generic_coa', company, install_demo=False)
        company.currency_id = currency
        bank = self._journal(company, 'bank')
        methods = bank.inbound_payment_method_line_ids | bank.outbound_payment_method_line_ids
        methods.payment_account_id = bank.default_account_id

    def _create_group_accounts(self):
        def create(key, code, name, account_type):
            company = self.companies[key]
            return self.env['account.account'].with_company(company).create({
                'code': code, 'name': name, 'account_type': account_type, 'company_ids': [Command.set(company.ids)],
            })

        self.investment = create('us', '193000', 'Investments in Subsidiaries', 'asset_non_current')
        self.loan_given = create('us', '192000', 'Loans to Group Companies', 'asset_non_current')
        self.loan_received = create('ua', '292000', 'Loans from Group Companies', 'liability_non_current')

    def _journal(self, company, journal_type):
        return self.env['account.journal'].search(
            [('company_id', '=', company.id), ('type', '=', journal_type)], limit=1,
        )

    def _account(self, key, xmlid):
        company = self.companies[key]
        if xmlid == 'bank':
            return self._journal(company, 'bank').default_account_id
        return self.env['account.chart.template'].with_company(company).ref(xmlid)

    # -- Scenario ------------------------------------------------------------

    def _book_capital(self):
        start = date(YEAR, 1, 1)
        self._entry('us', start, "Share capital", self._account('us', 'bank'), self._account('us', 'capital'), 500_000)
        for sub, amount in (('ua', 50_000), ('pl', 25_000)):
            self._entry('us', start, f"Share capital of {self.companies[sub].name}",
                        self.investment, self._account('us', 'bank'), amount, partner=sub)
            self._entry(sub, start, "Share capital", self._account(sub, 'bank'), self._account(sub, 'capital'),
                        amount, partner='us', currency=self.usd)

    def _book_january(self):
        loan_date = date(YEAR, 1, 15)
        self._entry('us', loan_date, "Loan to Delta Ukraine", self.loan_given, self._account('us', 'bank'),
                    200_000, partner='ua')
        self._entry('ua', loan_date, "Loan from Delta US", self._account('ua', 'bank'), self.loan_received,
                    200_000, partner='us', currency=self.usd)
        self._book_external(1)
        self.ua_january = self._intercompany_invoice('ua', 40_000, MONTH_ENDS[1])
        self.pl_january = self._intercompany_invoice('pl', 20_000, MONTH_ENDS[1])
        self._revalue(1)

    def _book_february(self):
        self._book_external(2)
        self.ua_february = self._intercompany_invoice('ua', 45_000, MONTH_ENDS[2])
        self.pl_february = self._intercompany_invoice('pl', 22_000, MONTH_ENDS[2])
        self._intercompany_payment(self.ua_january, paid=MONTH_ENDS[2], received=MONTH_ENDS[2])
        self._revalue(2)

    def _book_march(self):
        # The March client invoice and supplier bill of Delta US stay open until April.
        self.us_open_items = self._book_external(3, us_paid=False)
        self._partial_credit_note('pl', self.pl_february, 2_000, date(YEAR, 3, 15))
        self._intercompany_payment(self.ua_february, paid=date(YEAR, 3, 20), received=date(YEAR, 3, 20))
        # Cut-off case 1: Delta US books Ukraine's March invoice on 2 April.
        self._intercompany_invoice('ua', 50_000, MONTH_ENDS[3], booked=date(YEAR, 4, 2))
        self._intercompany_invoice('pl', 24_000, MONTH_ENDS[3])
        # Cut-off case 2: the payment leaves Delta US on 31 March and Poland records it on 1 April.
        seller_invoice, buyer_bill = self.pl_january
        self._pay(buyer_bill, MONTH_ENDS[3])
        self._revalue(3)
        self._pay(seller_invoice, date(YEAR, 4, 1))

    def _book_april(self):
        self._book_external(4)
        for document in self.us_open_items:
            self._pay(document, date(YEAR, 4, 15))
        self._revalue(4)

    def _book_external(self, month, us_paid=True):
        """Book sales, payroll and other costs with outside partners; return Delta US's documents."""
        day = date(YEAR, month, 15)
        us_documents = self.env['account.move']
        for key in ('us', 'ua', 'pl'):
            invoice = self._document(key, 'out_invoice', f'{key}_client', SALES[key][month], day, "Services")
            if key == 'us':
                us_documents |= invoice
            else:
                self._pay(invoice, day)
            self._entry(key, day, "Payroll", self._account(key, 'expense_salary'), self._account(key, 'bank'),
                        PAYROLL[key][month])
        us_documents |= self._document(
            'us', 'in_invoice', 'us_supplier', US_OTHER_COSTS, day, "Office costs", ref=f'SUP-{YEAR}-{month:02}',
        )
        if us_paid:
            for document in us_documents:
                self._pay(document, day)
        return us_documents

    # -- Bookings ------------------------------------------------------------

    def _entry(self, key, day, ref, debit_account, credit_account, amount, partner=None, currency=None):
        """Post a two-line journal entry; `amount` is in `currency` (default: the company's own)."""
        company = self.companies[key]
        currency = currency or company.currency_id
        partner_id = self.partners[partner].id if partner else False
        self._post(self.env['account.move'].with_company(company).create({
            'move_type': 'entry',
            'journal_id': self._journal(company, 'general').id,
            'date': day,
            'ref': ref,
            'line_ids': [
                Command.create({
                    'name': ref, 'account_id': account.id, 'partner_id': partner_id,
                    'currency_id': currency.id, 'amount_currency': signed_amount,
                })
                for account, signed_amount in ((debit_account, amount), (credit_account, -amount))
            ],
        }))

    def _document(self, key, move_type, partner, amount, day, label, booked=None, currency=None, **values):
        """Post an invoice, bill or credit note without taxes.

        `booked` is the accounting date. It is always set, because Odoo would otherwise move
        a bill for a past month to the end of that month.
        """
        company = self.companies[key]
        account = self._account(key, 'income' if move_type.startswith('out_') else 'expense')
        return self._post(self.env['account.move'].with_company(company).create({
            'move_type': move_type,
            'partner_id': self.partners[partner].id,
            'currency_id': (currency or company.currency_id).id,
            'invoice_date': day,
            'invoice_date_due': day + timedelta(days=30),
            'date': booked or day,
            'invoice_line_ids': [Command.create({
                'name': label, 'quantity': 1, 'price_unit': amount,
                'account_id': account.id, 'tax_ids': [Command.clear()],
            })],
            **values,
        }))

    def _intercompany_invoice(self, seller, amount, day, booked=None):
        """Book the seller's invoice to Delta US and the matching bill; return both."""
        label = f"Services {day:%B %Y}"
        invoice = self._document(seller, 'out_invoice', 'us', amount, day, label, currency=self.usd)
        bill = self._document('us', 'in_invoice', seller, amount, day, label, booked=booked, ref=invoice.name)
        return invoice, bill

    def _partial_credit_note(self, seller, documents, amount, day):
        invoice, bill = documents
        label = f"Correction of {invoice.name}"
        seller_note = self._document(
            seller, 'out_refund', 'us', amount, day, label, currency=self.usd, reversed_entry_id=invoice.id)
        buyer_note = self._document(
            'us', 'in_refund', seller, amount, day, label, ref=seller_note.name, reversed_entry_id=bill.id)
        for original, note in ((invoice, seller_note), (bill, buyer_note)):
            (original | note).line_ids.filtered(
                lambda line: line.account_type in ('asset_receivable', 'liability_payable')
            ).reconcile()

    def _intercompany_payment(self, documents, paid, received):
        invoice, bill = documents
        self._pay(bill, paid)
        self._pay(invoice, received)

    def _pay(self, document, day):
        """Pay an invoice or bill in full, using its number as the payment reference on both sides.

        Odoo dates the exchange difference at the end of a past month. Someone booking the payment
        on the day itself would get that day, so the difference is moved to the payment date.
        """
        wizard = self.env['account.payment.register'].with_company(document.company_id).with_context(
            active_model='account.move', active_ids=document.ids,
        ).create({
            'payment_date': day,
            'journal_id': self._journal(document.company_id, 'bank').id,
            'communication': document.name if document.is_sale_document() else document.ref,
        })
        payment = wizard._create_payments()
        lines = payment.move_id.line_ids
        partials = lines.matched_debit_ids | lines.matched_credit_ids
        partials.exchange_move_id.with_context(skip_readonly_check=True).date = day

    def _revalue(self, month):
        """Bring open USD balances to the month-end rate and reverse that on the next day.

        Odoo Community has no revaluation wizard, so this books what an accountant would.
        """
        day = MONTH_ENDS[month]
        for key in ('ua', 'pl'):
            company = self.companies[key]
            accounts = self._account(key, 'receivable')
            if key == 'ua':
                accounts |= self.loan_received
            lines = []
            groups = self.env['account.move.line']._read_group(
                [('company_id', '=', company.id), ('parent_state', '=', 'posted'), ('date', '<=', day),
                 ('account_id', 'in', accounts.ids), ('currency_id', '=', self.usd.id)],
                ['account_id', 'partner_id'], ['amount_currency:sum', 'balance:sum'],
            )
            for account, partner, usd_balance, balance in groups:
                gain = self.usd._convert(usd_balance, company.currency_id, company, day) - balance
                if company.currency_id.is_zero(gain):
                    continue
                result = 'income_currency_exchange' if gain > 0 else 'expense_currency_exchange'
                for line_account, amount in ((account, gain), (self._account(key, result), -gain)):
                    lines.append(Command.create({
                        'name': f"Revaluation at {day}", 'account_id': line_account.id, 'partner_id': partner.id,
                        'currency_id': self.usd.id, 'amount_currency': 0, 'balance': amount,
                    }))
            if lines:
                move = self._post(self.env['account.move'].with_company(company).create({
                    'move_type': 'entry',
                    'journal_id': company.currency_exchange_journal_id.id,
                    'date': day,
                    'ref': f"Revaluation at {day}",
                    'line_ids': lines,
                }))
                next_day = day + timedelta(days=1)
                move._reverse_moves([{'date': next_day, 'ref': f"Reversal of {move.name}"}], cancel=True)

    def _post(self, move):
        move.action_post()
        return move
