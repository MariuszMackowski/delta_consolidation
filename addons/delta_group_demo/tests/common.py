from datetime import date

from odoo import Command
from odoo.tests import TransactionCase

MARCH = date(2026, 3, 31)
APRIL = date(2026, 4, 30)


class DemoCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.us, cls.ua, cls.pl, cls.elimination = (
            cls.env.ref(f'delta_group_demo.company_{key}') for key in ('us', 'ua', 'pl', 'elimination')
        )
        cls.group_partners = (cls.us | cls.ua | cls.pl).partner_id

    def _closing(self, day, **values):
        """The wizard Finance uses at month end."""
        return self.env['delta.group.closing'].with_company(self.elimination).create({
            'elimination_company_id': self.elimination.id, 'date': day, **values,
        })

    def _run_eliminations(self, day):
        """Run the eliminations and return the posted entries dated `day`."""
        self._closing(day).action_run_eliminations()
        return self.env['account.move'].search([
            ('company_id', '=', self.elimination.id), ('state', '=', 'posted'), ('date', '=', day),
        ])

    def _account(self, company, xmlid):
        return self.env['account.chart.template'].with_company(company).ref(xmlid)

    def _bank(self, company):
        return self.env['account.journal'].search(
            [('company_id', '=', company.id), ('type', '=', 'bank')], limit=1).default_account_id

    def _book(self, company, day, ref, lines):
        """Post an entry with (account, partner company or False, USD amount) lines."""
        move = self.env['account.move'].with_company(company).create({
            'move_type': 'entry', 'date': day, 'ref': ref,
            'line_ids': [
                Command.create({
                    'name': ref,
                    'account_id': account.id,
                    'partner_id': partner and partner.partner_id.id,
                    'currency_id': self.elimination.currency_id.id,
                    'amount_currency': amount,
                })
                for account, partner, amount in lines
            ],
        })
        move.action_post()
        return move

    def _us_pays_poland(self, amount, day, ref="PAY/US"):
        """The bank lines have no partner, as when they come from a bank statement."""
        return self._book(self.us, day, ref, [
            (self._account(self.us, 'payable'), self.pl, amount), (self._bank(self.us), False, -amount)])

    def _poland_receives(self, amount, day, ref="PAY/US"):
        return self._book(self.pl, day, ref, [
            (self._bank(self.pl), False, amount), (self._account(self.pl, 'receivable'), self.us, -amount)])
