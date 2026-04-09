from odoo import models, fields, api

class TnwLineSession(models.Model):
    _name = 'tnw.line.session'
    _description = 'Session สำหรับติดตามการลงทะเบียนทาง LINE'

    line_user_id = fields.Char(string='LINE User ID', index=True, required=True)
    state = fields.Selection([
        ('none', 'เริ่มต้น'),
        ('waiting_emp_id', 'รอกรอกรหัสพนักงาน'),
        ('waiting_phone', 'รอกรอกเบอร์โทรศัพท์'),
    ], string='สถานะปัจจุบัน', default='none')
    
    employee_id = fields.Many2one('hr.employee', string='พนักงานที่ระบุ')
    last_activity = fields.Datetime(string='กิจกรรมล่าสุด', default=fields.Datetime.now)

    _sql_constraints = [
        ('line_user_id_unique', 'unique(line_user_id)', 'LINE User ID ต้องไม่ซ้ำกัน!')
    ]

    def reset_session(self):
        """รีเซ็ตสถานะ Session"""
        self.write({
            'state': 'none',
            'employee_id': False,
            'last_activity': fields.Datetime.now()
        })
