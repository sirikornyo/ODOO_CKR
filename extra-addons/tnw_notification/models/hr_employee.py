import logging
from odoo import models, fields

_logger = logging.getLogger(__name__)


class HrEmployeeLineId(models.Model):
    """
    เพิ่ม field line_user_id ให้ hr.employee
    เพื่อให้ระบบแจ้งเตือนส่งข้อความตรงถึงพนักงานแต่ละคนผ่าน Line Messaging API

    วิธีได้ userId:
    - ให้พนักงาน Add บอต @389yfoav เป็นเพื่อน
    - ส่งข้อความอะไรก็ได้มาให้บอต 1 ครั้ง
    - Admin ตรวจ webhook log หรือใช้เครื่องมือดู userId แล้วกรอกในช่องนี้
    - รูปแบบ userId: Uxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx (ขึ้นต้นด้วย U)
    """
    _inherit = 'hr.employee'

    line_user_id = fields.Char(
        string='Line User ID',
        help='User ID ของ Line สำหรับส่งแจ้งเตือนตรงถึงพนักงาน\n'
             'รูปแบบ: Uxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\n'
             'วิธีหา: ให้พนักงาน Add บอตแล้วส่งข้อความมา 1 ครั้ง\n'
             'จากนั้นตรวจ webhook หรือขอจาก IT',
        groups='hr.group_hr_user',  # เฉพาะ HR เท่านั้นที่กรอก/แก้ไขได้
    )


class HrEmployeePublicLineId(models.Model):
    """Public variant ของ hr.employee (ใช้ใน portal/public context)"""
    _inherit = 'hr.employee.public'

    line_user_id = fields.Char(
        string='Line User ID',
        groups='hr.group_hr_user',
    )
