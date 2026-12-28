from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestGroupStructure(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eliminations, cls.parent_company, cls.subsidiary = cls.env['res.company'].create([
            {'name': 'Test Eliminations'},
            {'name': 'Test Parent'},
            {'name': 'Test Subsidiary'},
        ])

    def test_group_is_companies_sharing_an_elimination_company(self):
        group = self.parent_company + self.subsidiary
        group.elimination_company_id = self.eliminations
        self.assertEqual(self.eliminations.consolidated_company_ids, group)

    def test_company_cannot_be_its_own_elimination_company(self):
        with self.assertRaises(ValidationError):
            self.parent_company.elimination_company_id = self.parent_company

    def test_consolidated_company_cannot_hold_eliminations(self):
        self.parent_company.elimination_company_id = self.eliminations
        with self.assertRaises(ValidationError):
            self.subsidiary.elimination_company_id = self.parent_company

    def test_elimination_company_cannot_be_consolidated(self):
        self.parent_company.elimination_company_id = self.eliminations
        with self.assertRaises(ValidationError):
            self.eliminations.elimination_company_id = self.subsidiary

    def test_archived_companies_still_belong_to_the_group(self):
        self.subsidiary.elimination_company_id = self.eliminations
        self.subsidiary.active = False
        self.env.invalidate_all()
        with self.assertRaises(ValidationError):
            self.eliminations.elimination_company_id = self.parent_company

    def test_branch_cannot_hold_eliminations(self):
        branch = self.env['res.company'].create({'name': 'Test Branch', 'parent_id': self.parent_company.id})
        with self.assertRaises(ValidationError):
            self.parent_company.elimination_company_id = branch
