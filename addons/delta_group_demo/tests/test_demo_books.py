from datetime import date

from odoo.tests import TransactionCase, tagged

MARCH = date(2026, 3, 31)
APRIL = date(2026, 4, 30)


@tagged('post_install', '-at_install')
class TestDemoBooks(TransactionCase):
    """Each company's own books equal docs/EXPECTED_NUMBERS.md (debit +, credit -)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.us, cls.ua, cls.pl, cls.elimination = (
            cls.env.ref(f'delta_group_demo.company_{key}') for key in ('us', 'ua', 'pl', 'elimination')
        )
        cls.group_partners = (cls.us | cls.ua | cls.pl).partner_id

    def _balances(self, company, day):
        """Non-zero balances by account code, with 'IC' added when the partner is a group company."""
        balances = {}
        groups = self.env['account.move.line'].with_company(company)._read_group(
            [('company_id', '=', company.id), ('parent_state', '=', 'posted'), ('date', '<=', day)],
            ['account_id', 'partner_id'], ['balance:sum'],
        )
        for account, partner, balance in groups:
            key = account.code
            if account.account_type == 'asset_cash':
                key = 'bank'
            elif key in ('441000', '641000'):
                key = 'fx'
            elif partner in self.group_partners:
                key += ' IC'
            balances[key] = balances.get(key, 0) + balance
        return {key: round(balance, 2) for key, balance in balances.items() if round(balance, 2)}

    def _bill_for(self, invoice):
        return self.env['account.move'].search([
            ('company_id', '=', self.us.id), ('move_type', '=', 'in_invoice'),
            ('partner_id', '=', invoice.company_id.partner_id.id), ('ref', '=', invoice.name),
        ])

    def test_companies_keep_their_currency(self):
        currencies = [company.currency_id.name for company in (self.us, self.ua, self.pl, self.elimination)]
        self.assertEqual(currencies, ['USD', 'UAH', 'PLN', 'USD'])

    def test_us_books_march(self):
        self.assertEqual(self._balances(self.us, MARCH), {
            '400000': -480_000, '630000': 180_000, '600000': 30_000, '600000 IC': 149_000,
            'bank': 230_000, '121000': 170_000, '192000 IC': 200_000, '193000 IC': 75_000,
            '211000': -10_000, '211000 IC': -44_000, '301000': -500_000,
        })

    def test_ua_books_march(self):
        self.assertEqual(self._balances(self.ua, MARCH), {
            '400000': -1_230_000, '400000 IC': -5_680_000, '630000': 3_690_000, 'fx': 560_000,
            'bank': 11_110_000, '121000 IC': 2_150_000, '292000 IC': -8_600_000, '301000 IC': -2_000_000,
        })

    def test_pl_books_march(self):
        self.assertEqual(self._balances(self.pl, MARCH), {
            '400000': -302_500, '400000 IC': -255_600, '630000': 181_500, 'fx': 6_000,
            'bank': 221_000, '121000 IC': 249_600, '301000 IC': -100_000,
        })

    def test_us_books_april(self):
        self.assertEqual(self._balances(self.us, APRIL), {
            '400000': -660_000, '630000': 240_000, '600000': 40_000, '600000 IC': 199_000,
            'bank': 500_000, '192000 IC': 200_000, '193000 IC': 75_000, '211000 IC': -94_000, '301000': -500_000,
        })

    def test_ua_books_april(self):
        self.assertEqual(self._balances(self.ua, APRIL), {
            '400000': -1_660_000, '400000 IC': -5_680_000, '630000': 4_980_000, 'fx': 710_000,
            'bank': 10_250_000, '121000 IC': 2_200_000, '292000 IC': -8_800_000, '301000 IC': -2_000_000,
        })

    def test_pl_books_april(self):
        self.assertEqual(self._balances(self.pl, APRIL), {
            '400000': -400_000, '400000 IC': -255_600, '630000': 240_000, 'fx': 1_600,
            'bank': 338_000, '121000 IC': 176_000, '301000 IC': -100_000,
        })

    def test_elimination_company_is_empty(self):
        self.assertFalse(self._balances(self.elimination, APRIL))

    def test_ukraine_march_invoice_is_booked_late_by_us(self):
        invoice = self.env['account.move'].search([
            ('company_id', '=', self.ua.id), ('move_type', '=', 'out_invoice'), ('date', '=', MARCH),
        ])
        bill = self._bill_for(invoice)
        self.assertRecordValues(invoice | bill, [
            {'amount_total': 50_000, 'currency_id': self.env.ref('base.USD').id, 'date': MARCH},
            {'amount_total': 50_000, 'currency_id': self.env.ref('base.USD').id, 'date': date(2026, 4, 2)},
        ])

    def test_payment_to_poland_is_recorded_a_day_later(self):
        payments = self.env['account.payment'].search([
            ('company_id', 'in', (self.us | self.pl).ids),
            ('partner_id', 'in', self.group_partners.ids),
            ('partner_id', '!=', self.ua.partner_id.id),
        ], order='date')
        self.assertRecordValues(payments, [
            {'company_id': self.us.id, 'amount': 20_000, 'date': MARCH, 'payment_type': 'outbound'},
            {'company_id': self.pl.id, 'amount': 20_000, 'date': date(2026, 4, 1), 'payment_type': 'inbound'},
        ])
        self.assertEqual(payments[0].memo, payments[1].memo)

    def test_credit_note_leaves_the_rest_of_the_invoice_open(self):
        credit_note = self.env['account.move'].search([
            ('company_id', '=', self.pl.id), ('move_type', '=', 'out_refund'),
        ])
        invoice = credit_note.reversed_entry_id
        documents = invoice | self._bill_for(invoice)
        self.assertEqual(credit_note.amount_total, 2_000)
        self.assertEqual(documents.mapped('amount_residual'), [20_000, 20_000])
