# -*- coding: utf-8 -*-
{
    'name': 'ITSM Core',
    'version': '18.0.1.1.38',
    'summary': 'Basic IT Service Management System',
    'description': """
IT Service Management (ITSM) Core
=================================
โมดูลพื้นฐานสำหรับการจัดการระบบสารสนเทศ (ITSM) ประกอบด้วย:
- การจัดการสินทรัพย์ทางไอที (IT Assets)
- ระบบแจ้งซ่อม (Helpdesk Extension)
- การบำรุงรักษาเชิงป้องกัน (Preventive Maintenance - PM)
- เว็บไซต์พอร์ทัลสำหรับผู้ใช้ (Portal / Frontend)
- ปรับปรุงฟอนต์ภาษาไทยในรายงาน PDF ทั้งหมด (Noto Sans Thai)
    """,
    'author': 'I_am_jj',
    'depends': ['base', 'mail', 'hr', 'portal', 'website'],
    'data': [
        'security/itsm_security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'data/it_access_category_data.xml',
        'views/category_views.xml',
        'views/location_views.xml',
        'views/asset_views.xml',
        'views/pm_views.xml',
        'report/asset_report.xml',
        'report/helpdesk_ticket_report.xml',
        'report/helpdesk_ticket_xlsx_wizard_view.xml',
        'views/report_assets.xml',
        'views/helpdesk_views.xml',
        'views/it_spare_item_views.xml',
        'views/it_access_views.xml',
        'views/knowledge_base_views.xml',
        'views/menu.xml',
        'views/itsm_sla_checklist_views.xml',
        'views/res_config_settings_views.xml',
        'views/portal_templates.xml',
        'data/cron.xml',
        'report/iso_reports.xml',
        'report/iso_pm_reports.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'itsm_core/static/src/css/it_portal_theme.css',
            'itsm_core/static/src/css/kb_bot.css',
            'itsm_core/static/src/js/kb_bot.js',
        ],
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
