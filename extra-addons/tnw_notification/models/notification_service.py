import logging
import urllib.request
import urllib.parse
import urllib.error
import json

from odoo import models, api, _

_logger = logging.getLogger(__name__)


class TnwNotificationService(models.AbstractModel):
    """
    บริการส่งการแจ้งเตือนกลาง สำหรับ Line OA และ Telegram Bot
    ─────────────────────────────────────────────────────────
    วิธีใช้จากโมดูลอื่น (ไม่ต้อง import โดยตรง ใช้ env แทน):

        service = self.env['tnw.notification.service']

        # ส่ง Line (ระบุ company ที่มี Token ตั้งค่าไว้)
        service.send_line(company, "ข้อความ")

        # ส่ง Telegram
        service.send_telegram(company, "ข้อความ")

        # ส่งทั้งคู่พร้อมกัน
        service.send_all(company, "ข้อความ")
    """
    _name = 'tnw.notification.service'
    _description = 'TNW Notification Service (Line OA & Telegram)'

    # ─────────────────────────────────────────────────────────────────────────
    # PUBLIC API — ให้โมดูลอื่นเรียกใช้
    # ─────────────────────────────────────────────────────────────────────────

    @api.model
    def send_line(self, company, message: str) -> bool:
        """
        ส่งข้อความผ่าน LINE Messaging API (Push Message)
        :param company: record ของ res.company ที่ต้องการใช้ Token
        :param message: ข้อความที่จะส่ง (plain text)
        :return: True ถ้าส่งสำเร็จ, False ถ้าไม่สำเร็จ
        """
        # Central Bot Support: หากบริษัทนี้ไม่มี Token ให้ลองใช้ของบริษัทที่เป็นศูนย์กลาง
        target_company = self._get_effective_company(company)

        # ตรวจสอบว่าเปิดใช้งานและมี Token
        if not target_company.enable_line_notify:
            _logger.info("TNW Notify: Line disabled for company '%s'", target_company.name)
            return False
        if not target_company.line_channel_access_token:
            _logger.warning("TNW Notify: line_channel_access_token not set for company '%s'", target_company.name)
            return False
        if not target_company.line_notify_user_id:
            _logger.warning("TNW Notify: line_notify_user_id not set for company '%s'", target_company.name)
            return False

        return self._do_send_line(
            token=target_company.line_channel_access_token,
            recipient_id=target_company.line_notify_user_id,
            message=message,
        )

    @api.model
    def send_telegram(self, company, message: str) -> bool:
        """
        ส่งข้อความผ่าน Telegram Bot API
        :param company: record ของ res.company ที่ต้องการใช้ Token
        :param message: ข้อความที่จะส่ง (รองรับ Markdown)
        :return: True ถ้าส่งสำเร็จ, False ถ้าไม่สำเร็จ
        """
        # Telegram มักใช้ Bot ตัวเดียวกันทั้งเครือ แต่รองรับ Fallback เช่นกัน
        target_company = self._get_effective_company(company)

        if not target_company.enable_telegram_notify:
            _logger.info("TNW Notify: Telegram disabled for company '%s'", target_company.name)
            return False
        if not target_company.telegram_bot_token:
            _logger.warning("TNW Notify: telegram_bot_token not set for company '%s'", target_company.name)
            return False
        if not target_company.telegram_chat_id:
            _logger.warning("TNW Notify: telegram_chat_id not set for company '%s'", target_company.name)
            return False

        return self._do_send_telegram(
            bot_token=target_company.telegram_bot_token,
            chat_id=target_company.telegram_chat_id,
            message=message,
        )

    @api.model
    def send_all(self, company, message: str) -> dict:
        """
        ส่งข้อความผ่านทุกช่องทางที่เปิดใช้งาน (Line + Telegram)
        :return: dict {'line': bool, 'telegram': bool}
        """
        return {
            'line': self.send_line(company, message),
            'telegram': self.send_telegram(company, message),
        }

    @api.model
    def send_test_line(self, company) -> dict:
        """ส่งข้อความทดสอบ Line OA — ใช้สำหรับปุ่มทดสอบใน View"""
        msg = "✅ ทดสอบระบบแจ้งเตือน Line OA\nจาก: Odoo TNWG\nสถานะ: ส่งสำเร็จ 🎉"
        ok = self.send_line(company, msg)
        return {'success': ok, 'message': 'ส่งสำเร็จ!' if ok else 'เกิดข้อผิดพลาด ตรวจสอบ Token และ User ID'}

    @api.model
    def send_test_telegram(self, company) -> dict:
        """ส่งข้อความทดสอบ Telegram — ใช้สำหรับปุ่มทดสอบใน View"""
        msg = "✅ *ทดสอบระบบแจ้งเตือน Telegram*\nจาก: Odoo TNWG\nสถานะ: ส่งสำเร็จ 🎉"
        ok = self.send_telegram(company, msg)
        return {'success': ok, 'message': 'ส่งสำเร็จ!' if ok else 'เกิดข้อผิดพลาด ตรวจสอบ Bot Token และ Chat ID'}

    # ─────────────────────────────────────────────────────────────────────────
    # HR-BASED API — ส่งตรงหาพนักงานแต่ละคนผ่าน line_user_id ใน hr.employee
    # ─────────────────────────────────────────────────────────────────────────

    @api.model
    def send_line_to_users(self, company, odoo_users, message: str) -> int:
        """
        ส่ง Line Message ตรงหาพนักงานแต่ละคนโดยดึง line_user_id จาก hr.employee
        :param company: record res.company สำหรับใช้ Channel Access Token
        :param odoo_users: recordset ของ res.users ที่ต้องการแจ้งเตือน
        :param message: ข้อความที่จะส่ง (plain text)
        :return: จำนวนคนที่ส่งสำเร็จ
        """
        # Central Bot Support
        target_company = self._get_effective_company(company)

        if not target_company.enable_line_notify:
            return 0
        if not target_company.line_channel_access_token:
            _logger.warning("TNW Notify: line_channel_access_token not set for '%s'", target_company.name)
            return 0

        token = target_company.line_channel_access_token
        success_count = 0

        for user in odoo_users:
            # Odoo 18 Multi-company Support:
            # ค้นหาพนักงานที่ผูกกับ Odoo user นี้ ในทุกบริษัทที่มีการเชื่อมต่อ LINE ไว้
            employee = self.env['hr.employee'].sudo().search([
                ('user_id', '=', user.id),
                ('line_user_id', '!=', False)
            ], limit=1)
            
            if not employee or not employee.line_user_id:
                _logger.info(
                    "TNW Notify: No line_user_id for user '%s' in any company — skipped", user.name
                )
                continue

            line_id = employee.line_user_id.strip()
            ok = self._do_send_line(token=token, recipient_id=line_id, message=message)
            if ok:
                success_count += 1
                _logger.info("TNW Notify: Line sent to employee '%s' (%s) via token from '%s'", employee.name, line_id, target_company.name)
            else:
                _logger.warning("TNW Notify: Line FAILED for employee '%s' using token from '%s'", employee.name, target_company.name)

        return success_count

    @api.model
    def send_all_to_users(self, company, odoo_users, message: str) -> dict:
        """
        ส่งแจ้งเตือนผ่านทุกช่องทางให้พนักงานแต่ละคน (Line per-user + Telegram group)
        :return: dict {'line': int (จำนวนคนที่ส่งสำเร็จ), 'telegram': bool}
        """
        return {
            'line': self.send_line_to_users(company, odoo_users, message),
            'telegram': self.send_telegram(company, message),  # Telegram ยังส่งไป group เดิม
        }

    # ─────────────────────────────────────────────────────────────────────────
    # INTERNAL HELPERS
    # ─────────────────────────────────────────────────────────────────────────

    def _get_effective_company(self, company):
        """
        Logic: หากบริษัทที่ระบุมาไม่มี Token ให้ลองใช้ของบริษัทที่เป็น Bot กลาง (Central Bot)
        """
        if not company:
            return self.env.company
            
        # 1. หากมี Token เองอยู่แล้ว ให้ใช้ของตัวเอง
        if company.line_channel_access_token:
            return company
            
        # 2. หากไม่มี ให้หาบริษัทที่เป็นศูนย์กลาง (Central Bot)
        central_company = self.env['res.company'].sudo().search([('is_central_line_bot', '=', True)], limit=1)
        if central_company:
            return central_company
            
        # 3. Fallback สุดท้าย กลับไปใช้ตัวเดิม (เพื่อให้ระบบ Error Check ทำงานตามปกติ)
        return company


    # ─────────────────────────────────────────────────────────────────────────
    # INTERNAL — ตัว HTTP Caller จริง (ใช้ urllib ที่มีใน Python stdlib)
    # ─────────────────────────────────────────────────────────────────────────

    def _do_send_line(self, token: str, recipient_id: str, message: str) -> bool:
        """
        เรียก LINE Messaging API (Push Message)
        Docs: https://developers.line.biz/en/reference/messaging-api/#send-push-message
        """
        url = 'https://api.line.me/v2/bot/message/push'
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {token}',
        }
        # กำหนดประเภทผู้รับ: ถ้า ID ขึ้นต้น 'C' = group, 'U' = user, 'R' = room
        to = recipient_id.strip()
        payload = {
            'to': to,
            'messages': [
                {
                    'type': 'text',
                    'text': message,
                }
            ]
        }
        try:
            data = json.dumps(payload).encode('utf-8')
            req = urllib.request.Request(url, data=data, headers=headers, method='POST')
            with urllib.request.urlopen(req, timeout=10) as resp:
                status = resp.getcode()
                if status == 200:
                    _logger.info("TNW Notify: Line message sent successfully to '%s'", to)
                    return True
                else:
                    _logger.error("TNW Notify: Line API returned status %s", status)
                    return False
        except urllib.error.HTTPError as e:
            body = e.read().decode('utf-8', errors='replace')
            _logger.error("TNW Notify: Line API HTTPError %s — %s", e.code, body)
            return False
        except Exception as e:
            _logger.error("TNW Notify: Line send failed — %s", str(e))
            return False

    def _do_send_telegram(self, bot_token: str, chat_id: str, message: str) -> bool:
        """
        เรียก Telegram Bot API (sendMessage)
        Docs: https://core.telegram.org/bots/api#sendmessage
        รองรับ Markdown V2 (ใส่ parse_mode='MarkdownV2')
        """
        url = f'https://api.telegram.org/bot{bot_token}/sendMessage'
        payload = {
            'chat_id': chat_id.strip(),
            'text': message,
            'parse_mode': 'Markdown',        # รองรับ *bold*, _italic_, `code`, [link](url)
            'disable_web_page_preview': True, # ไม่แสดง preview ของ URL
        }
        try:
            data = urllib.parse.urlencode(payload).encode('utf-8')
            req = urllib.request.Request(url, data=data, method='POST')
            with urllib.request.urlopen(req, timeout=10) as resp:
                status = resp.getcode()
                resp_body = json.loads(resp.read().decode('utf-8'))
                if status == 200 and resp_body.get('ok'):
                    _logger.info(
                        "TNW Notify: Telegram message sent to chat_id='%s'", chat_id
                    )
                    return True
                else:
                    _logger.error("TNW Notify: Telegram API error — %s", resp_body)
                    return False
        except urllib.error.HTTPError as e:
            body = e.read().decode('utf-8', errors='replace')
            _logger.error("TNW Notify: Telegram HTTPError %s — %s", e.code, body)
            return False
        except Exception as e:
            _logger.error("TNW Notify: Telegram send failed — %s", str(e))
            return False
