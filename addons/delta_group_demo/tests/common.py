from datetime import date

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
