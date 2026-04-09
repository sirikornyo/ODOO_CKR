{
    'name': 'Price Adjustment TNW',
    'version': '18.0.1.0.309',
    'category': 'Purchase',
    'summary': 'Cassava Purchase System - Price Adjustment & Dashboards',
    'description': """
        Cassava Purchase Application (Simplified)
        - Price Adjustment Request & Approval Workflow
        - Price Table Management
        - Price Analysis Dashboards
        - Vendor Evaluation & Scoring
    """,
    'author': 'Supakit Thongdee',
    'depends': ['base', 'mail', 'product', 'web', 'website', 'hr', 'tnw_notification'],
    'data': [
        'security/raw_material_security.xml',
        'security/ir.model.access.csv',
        'data/type_data.xml',
        'data/vendor_config_data.xml',
        'data/evaluation_criteria_data.xml',
        'data/lang_config_update.xml',
        'data/vendor_evaluation_sequence.xml',
        'data/vendor_code_sequence.xml',
        'data/mail_templates.xml',
        'wizard/reject_reason_view.xml',
        'wizard/price_adjustment_export_wizard_view.xml',
        'views/menu.xml',
        'views/res_company_view.xml',
        'views/type_view.xml',
        'views/price_table_view.xml',
        'views/price_adjustment_view.xml',
        'views/vendor_view.xml',
        'views/partner_view.xml',
        'views/vendor_evaluation_view.xml',
        'views/website_template.xml',
        'views/report_price_table.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'price_adjustment_TNW/static/src/css/raw_material_app.css',
        ],
        'web.assets_backend_lazy': [
            'price_adjustment_TNW/static/src/js/graph_renderer.js',
        ],
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
