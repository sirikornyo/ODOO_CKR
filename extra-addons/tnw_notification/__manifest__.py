{
    'name': 'TNW Notification (Line OA & Telegram)',
    'version': '18.0.1.1.1',
    'category': 'Tools',
    'summary': 'บริการส่งการแจ้งเตือนผ่าน Line OA และ Telegram Bot สำหรับโมดูล TNWG',
    'description': """
        TNW Notification Service & Management App
        ========================================
        - จัดการพนักงานที่เชื่อมต่อกับ LINE/Telegram ผ่าน Dashboard
        - ตรวจสอบสถานะการลงทะเบียนพนักงานแบบ Real-time
        - ส่งข้อความผ่าน LINE Messaging API (Line OA)
        - ส่งข้อความผ่าน Telegram Bot API
        - รองรับระบบ Bot กลาง (Central Bot)
    """,
    'author': 'TNW IT Team / Supakit Thongdee',
    'depends': ['base', 'mail', 'hr'],
    'data': [
        'security/ir.model.access.csv',
        'views/res_company_notification_view.xml',
        'views/hr_employee_view.xml',
        'views/menu.xml',
        'views/notification_views.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
