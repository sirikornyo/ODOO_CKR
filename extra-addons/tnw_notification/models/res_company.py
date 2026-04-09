import logging
from odoo import models, fields
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ResCompanyNotification(models.Model):
    """
    ขยาย res.company เพื่อเพิ่มการตั้งค่า Token ของ Line OA และ Telegram
    โมดูลอื่นสามารถอ่าน field เหล่านี้ได้จาก self.env.company หรือ record.company_id
    """
    _inherit = 'res.company'

    # ─── LINE OA ─────────────────────────────────────────────────────────────
    enable_line_notify = fields.Boolean(
        string='เปิดใช้งาน Line OA',
        default=False,
        help='เปิด/ปิด การแจ้งเตือนผ่าน LINE Messaging API'
    )
    line_channel_access_token = fields.Char(
        string='Line Channel Access Token',
        help='Channel Access Token จาก LINE Developers Console\n'
             'เส้นทาง: developers.line.biz → Channel → Messaging API → Channel access token'
    )
    line_notify_user_id = fields.Char(
        string='Line User ID / Group ID',
        help='User ID หรือ Group ID ที่จะรับข้อความ\n'
             'รับค่าได้จาก Webhook event (source.userId หรือ source.groupId)'
    )
    line_destination_id = fields.Char(
        string='LINE Destination ID',
        help='รหัสเฉพาะของบอต (รับมาจากฟิลด์ destination ใน Webhook payload)\n'
             'ใช้สำหรับระบุบริษัทในระบบ Multi-Company'
    )
    is_central_line_bot = fields.Boolean(
        string='เป็น Bot กลาง (Central Bot)',
        default=False,
        help='หากติ๊กช่องนี้ Bot ตัวนี้จะถูกใช้เป็นช่องทางกลางสำหรับทุกบริษัทในระบบ\n'
             'พนักงานจากทุกบริษัทจะสามารถลงทะเบียนผ่าน Bot ตัวนี้ได้โดยตรง'
    )

    line_webhook_url = fields.Char(
        string='LINE Webhook URL',
        compute='_compute_line_webhook_url',
        help='คัดลอก URL นี้ไปใส่ใน LINE Developers Console (Messaging API settings -> Webhook URL)'
    )

    def _compute_line_webhook_url(self):
        """คำนวณ Webhook URL อัตโนมัติสำหรับแต่ละบริษัท"""
        # ดึง Base URL จาก System Parameter
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        for company in self:
            if base_url:
                company.line_webhook_url = f"{base_url}/tnw_notification/line/webhook/{company.id}"
            else:
                company.line_webhook_url = f"/tnw_notification/line/webhook/{company.id}"

    # ─── TELEGRAM ────────────────────────────────────────────────────────────
    enable_telegram_notify = fields.Boolean(
        string='เปิดใช้งาน Telegram',
        default=False,
        help='เปิด/ปิด การแจ้งเตือนผ่าน Telegram Bot'
    )
    telegram_bot_token = fields.Char(
        string='Telegram Bot Token',
        help='Bot Token จาก @BotFather บน Telegram\n'
             'รูปแบบ: 123456789:ABCdefGhIJklmNOpqrsTUVwxyz'
    )
    telegram_chat_id = fields.Char(
        string='Telegram Chat ID',
        help='Chat ID ของกลุ่มหรือช่องที่ Bot เป็นสมาชิก\n'
             'วิธีหา Chat ID: ส่งข้อความในกลุ่ม แล้วเรียก\n'
             'https://api.telegram.org/bot{TOKEN}/getUpdates'
    )

    def action_test_line_notify(self):
        """ปุ่มทดสอบส่งข้อความ Line OA จากหน้า Company Settings"""
        self.ensure_one()

        # ตรวจสอบ field ก่อนส่ง (ต้อง save ก่อนกดปุ่มทดสอบ)
        if not self.line_channel_access_token:
            return self._show_notification(
                'warning',
                'ขาดข้อมูล Token',
                'กรุณากรอก Line Channel Access Token แล้วกด Save ก่อนทดสอบ'
            )
        if not self.line_notify_user_id:
            return self._show_notification(
                'warning',
                'ขาดข้อมูล User ID',
                'กรุณากรอก Line User ID / Group ID แล้วกด Save ก่อนทดสอบ'
            )

        result = self.env['tnw.notification.service'].send_test_line(self)
        if result.get('success'):
            return self._show_notification(
                'success',
                '✅ Line OA ส่งสำเร็จ!',
                'ตรวจสอบข้อความใหม่ที่ Line ของท่าน'
            )
        else:
            return self._show_notification(
                'danger',
                '❌ Line OA ส่งไม่สำเร็จ',
                'ตรวจสอบ Channel Access Token และ User ID/Group ID ให้ถูกต้อง '
                'แล้วดู Log: docker logs odoo_web_1 --tail=30'
            )

    def action_test_telegram_notify(self):
        """ปุ่มทดสอบส่งข้อความ Telegram จากหน้า Company Settings"""
        self.ensure_one()

        if not self.telegram_bot_token:
            return self._show_notification(
                'warning',
                'ขาดข้อมูล Bot Token',
                'กรุณากรอก Telegram Bot Token แล้วกด Save ก่อนทดสอบ'
            )
        if not self.telegram_chat_id:
            return self._show_notification(
                'warning',
                'ขาดข้อมูล Chat ID',
                'กรุณากรอก Telegram Chat ID แล้วกด Save ก่อนทดสอบ'
            )

        result = self.env['tnw.notification.service'].send_test_telegram(self)
        if result.get('success'):
            return self._show_notification(
                'success',
                '✅ Telegram ส่งสำเร็จ!',
                'ตรวจสอบข้อความใหม่ในกลุ่ม Telegram ของท่าน'
            )
        else:
            return self._show_notification(
                'danger',
                '❌ Telegram ส่งไม่สำเร็จ',
                'ตรวจสอบ Bot Token และ Chat ID ให้ถูกต้อง '
                'แล้วดู Log: docker logs odoo_web_1 --tail=30'
            )

    def _show_notification(self, msg_type: str, title: str, message: str) -> dict:
        """
        แสดง notification popup ที่มุมขวาบนของ Odoo UI (Odoo 18 style)
        :param msg_type: 'success' | 'warning' | 'danger' | 'info'
        :param title: หัวข้อ
        :param message: รายละเอียด
        """
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': title,
                'message': message,
                'type': msg_type,      # success / warning / danger / info
                'sticky': msg_type in ('danger', 'warning'),  # ค้างจนกว่าจะปิด
                'next': {'type': 'ir.actions.act_window_close'},
            }
        }
