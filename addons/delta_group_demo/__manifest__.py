{
    'name': 'Delta Group Demo Data',
    'version': '19.0.1.1.0',
    'category': 'Accounting/Accounting',
    'summary': 'Delta US, Ukraine and Poland with bookings for January to April 2026',
    'description': """
Creates the three Delta companies, their elimination company and four months of
bookings, including the late March invoice and the payment in transit.

Install it on a test database only.
""",
    'author': 'Mariusz Maćkowski',
    'license': 'LGPL-3',
    'depends': ['delta_group_consolidation'],
    'data': [
        'data/ir_config_parameter.xml',
        'data/res_company.xml',
        'data/res.currency.rate.csv',
    ],
    'post_init_hook': 'load_demo_transactions',
    'installable': True,
}
