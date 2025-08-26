# -*- coding: utf-8 -*-
{
    'name': "Advance",

    'summary': "Short (1 phrase/line) summary of the module's purpose",

    'description': """
Long description of module's purpose
    """,

    'author': "My Company",
    'website': "https://www.yourcompany.com",
    'category': 'Uncategorized',
    'version': '0.1',
    'depends': ['base', 'hr', 'account'],

    'data': [
        'security/hr_advance_security.xml',
        'security/ir.model.access.csv',
        'data/sequence.xml',
        'data/cron.xml',
        'reports/report_hr_advance_templates.xml',
        'reports/report_hr_settlement_templates.xml',
        'reports/report_hr_aging_templates.xml',
        'views/hr_advance_views.xml',
        'views/hr_advance_settlement_views.xml',
        'views/res_config_settings_views.xml',


    ],

}

