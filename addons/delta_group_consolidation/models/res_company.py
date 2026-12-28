from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = 'res.company'

    elimination_company_id = fields.Many2one(
        comodel_name='res.company',
        string='Elimination Company',
        index='btree_not_null',
        ondelete='restrict',
        help="Separate company that holds the group's elimination entries. "
             "All companies with the same elimination company form one group.",
    )
    consolidated_company_ids = fields.One2many(
        comodel_name='res.company',
        inverse_name='elimination_company_id',
        string='Consolidated Companies',
        context={'active_test': False},
        help="The real companies whose results are added up into the group result.",
    )

    @api.constrains('elimination_company_id')
    def _check_elimination_company_id(self):
        """Keep the group one level deep: a company is either consolidated or holds eliminations.

        Otherwise elimination entries would themselves be consolidated, or would end up in real books.
        Branches share the books of their parent company, so they cannot hold eliminations either.
        """
        for company in self.sudo().filtered('elimination_company_id'):
            elimination_company = company.elimination_company_id
            if elimination_company == company:
                raise ValidationError(_("%s cannot be its own elimination company.", company.name))
            if elimination_company.elimination_company_id:
                raise ValidationError(_(
                    "%s is consolidated in a group itself, so it cannot hold eliminations.",
                    elimination_company.name,
                ))
            if elimination_company.parent_id or elimination_company.with_context(active_test=False).child_ids:
                raise ValidationError(_(
                    "%s is a branch or has branches, so it cannot hold eliminations.",
                    elimination_company.name,
                ))
            if company.consolidated_company_ids:
                raise ValidationError(_(
                    "%s holds the eliminations of a group, so it cannot be consolidated.",
                    company.name,
                ))
