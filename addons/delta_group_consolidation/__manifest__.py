{
    'name': 'Delta Group Consolidation',
    'version': '19.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Intercompany eliminations and group results',
    'description': """
Shows the results of a group of companies as if it were one company.

Eliminations are journal entries in a separate elimination company, so the books
of the real companies are never changed.
""",
    'author': 'Mariusz Maćkowski',
    'license': 'LGPL-3',
    'depends': ['account'],
    'data': [
        'views/res_company_views.xml',
    ],
    'installable': True,
}
