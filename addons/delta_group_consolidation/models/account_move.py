from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    group_elimination_date = fields.Date(
        string='Elimination Month End',
        copy=False,
        readonly=True,
        index='btree_not_null',
        help="Set on elimination entries and their reversals: the month end they were created for.",
    )
