import json
import logging
import urllib.request
from odoo import http, fields
from odoo.http import request

_logger = logging.getLogger(__name__)

class LineWebhookController(http.Controller):
    """
    Controller สำหรับการลงทะเบียนแบบ Multistep ผ่าน LINE (รองรับระบบเรียนรู้อัตโนมัติ)
    """

    @http.route('/tnw_notification/line/webhook', type='json', auth='none', methods=['POST'], csrf=False)
    def line_webhook_generic(self):
        """Endpoint แบบเดิม รูทตาม Destination ID"""
        return self._handle_webhook()

    @http.route('/tnw_notification/line/webhook/<int:company_id>', type='json', auth='none', methods=['POST'], csrf=False)
    def line_webhook_by_company(self, company_id=None, **kwargs):
        """Endpoint ใหม่ ระบุบริษัทโดยตรงจาก URL (แนะนำให้ใช้)"""
        return self._handle_webhook(target_company_id=company_id)

    def _handle_webhook(self, target_company_id=None):
        try:
            body = request.dispatcher.jsonrequest
            _logger.info("TNW Line Webhook: Incoming request for company %s", target_company_id or "Root")

            destination = body.get('destination')
            
            # ค้นหาบริษัท
            company = self._get_company(destination, target_company_id)
            
            # ระบบเรียนรู้อัตโนมัติ (Self-Learning)
            if company and destination and company.line_destination_id != destination:
                try:
                    company.sudo().write({'line_destination_id': destination})
                    _logger.info("TNW Line Webhook: Automatically assigned Destination ID '%s' to company '%s'", destination, company.name)
                except Exception as e:
                    _logger.error("TNW Line Webhook: Failed to auto-assign Destination ID — %s", str(e))

            events = body.get('events', [])
            for event in events:
                if event.get('type') == 'message' and event.get('replyToken'):
                    user_id = event.get('source', {}).get('userId')
                    reply_token = event.get('replyToken')
                    message = event.get('message', {})

                    if user_id and reply_token and message.get('type') == 'text':
                        text = message.get('text', '').strip()
                        _logger.info("TNW Line Webhook: Processing message from user %s: '%s'", user_id, text)
                        self._process_message(reply_token, user_id, text, company, destination)

        except Exception as e:
            _logger.error("TNW Line Webhook CRITICAL: %s", str(e), exc_info=True)
            
        return 'OK'

    def _get_company(self, destination, target_company_id=None):
        """ค้นหาบริษัทจาก ID ใน URL หรือจาก LINE Destination ID"""
        Company = request.env['res.company'].sudo()
        
        # 1. หากมาทาง URL ที่ระบุบริษัท (ลำดับความสำคัญสูงสุด)
        if target_company_id:
            company = Company.browse(target_company_id)
            if company.exists():
                return company

        # 2. หากมาทาง URL กลาง ให้หาจาก Destination ID
        if destination:
            company = Company.search([('line_destination_id', '=', destination)], limit=1)
            if company:
                return company

        # 3. หากยังไม่พบ ให้หาบริษัทที่ตั้งเป็น Bot กลาง (Central Bot)
        central_company = Company.search([('is_central_line_bot', '=', True)], limit=1)
        if central_company:
            return central_company
        
        # Fallback: ระบบเดิม (ให้บริษัทแรกที่มี Token เป็นผู้รับผิดชอบ)
        return Company.search([('line_channel_access_token', '!=', False)], order='id asc', limit=1)

    def _process_message(self, reply_token, line_user_id, text, company, destination=None):
        """จัดลำดับขั้นตอนการตอบโต้ (State Machine)"""
        try:
            # Odoo 18: สร้าง Environment แบบ Superuser + Company
            from odoo import SUPERUSER_ID
            env = request.env(user=SUPERUSER_ID)
            if company:
                env = env['res.company'].browse(company.id).with_company(company).env
                
            # ค้นหาหรือสร้าง Session
            session = env['tnw.line.session'].sudo().search([('line_user_id', '=', line_user_id)], limit=1)
            if not session:
                session = env['tnw.line.session'].sudo().create({'line_user_id': line_user_id})

            # คำสั่งยกเลิก
            if text == "ยกเลิก":
                session.reset_session()
                self._send_reply(reply_token, "🚫 ยกเลิกขั้นตอนการลงทะเบียนเรียบร้อยแล้วครับ", company)
                return

            # ตรวจสอบสถานะ
            if session.state == 'none':
                if text == "ลงทะเบียน":
                    session.write({'state': 'waiting_emp_id', 'last_activity': fields.Datetime.now()})
                    self._send_reply(reply_token, "📝 กรุณาพิมพ์ **รหัสพนักงาน** (หรือรหัสบัตรประชาชน) ครับ", company)
                else:
                    self._reply_user_id(reply_token, line_user_id, company, destination)

            elif session.state == 'waiting_emp_id':
                _logger.info("TNW Line Webhook: Searching for employee: %s", text)
                try:
                    # ค้นหาพนักงานโดยตรงจาก SQL เพื่อความรวดเร็วและข้าม Record Rules
                    env.cr.execute(
                        "SELECT id FROM hr_employee WHERE identification_id = %s OR barcode = %s LIMIT 1",
                        (text, text)
                    )
                    res_sql = env.cr.fetchone()
                    employee_id = res_sql[0] if res_sql else False
                    employee = env['hr.employee'].sudo().browse(employee_id) if employee_id else False
                except Exception as e:
                    _logger.error("TNW Line Webhook: Search failed — %s", str(e), exc_info=True)
                    self._send_reply(reply_token, "❌ เกิดข้อผิดพลาดในการเข้าถึงฐานข้อมูล", company)
                    return

                if employee:
                    # Odoo 18: แนะนำชื่อบริษัทเพื่อให้ผู้ใช้มั่นใจว่าผูกถูกที่ (กรณี Bot กลาง)
                    company_suffix = f" (บริษัท {employee.company_id.name})" if company.is_central_line_bot else ""
                    
                    session.write({
                        'state': 'waiting_phone',
                        'employee_id': employee.id,
                        'last_activity': fields.Datetime.now()
                    })
                    self._send_reply(reply_token, f"🔍 พบข้อมูลพนักงานรหัส '{text}'{company_suffix} แล้วครับ\n\n🛡️ เพื่อความปลอดภัย กรุณาพิมพ์ **เบอร์โทรศัพท์ 4 ตัวท้าย** ที่ลงทะเบียนไว้ในระบบ Odoo ครับ", company)
                else:
                    self._send_reply(reply_token, f"❌ ไม่พบข้อมูลพนักงานรหัส '{text}'\n\nกรุณาลองใหม่อีกครั้ง หรือพิมพ์ 'ยกเลิก' ครับ", company)

            elif session.state == 'waiting_phone':
                employee = session.employee_id
                valid_phone = False
                input_tail = ''.join(filter(str.isdigit, text))
                
                if not employee:
                    self._send_reply(reply_token, "❌ ไม่พบข้อมูลการลงทะเบียนที่ค้างอยู่ กรุณาเริ่มใหม่ครับ", company)
                    return

                try:
                    # ใช้ sudo() เพื่อความชัวร์ในการเข้าถึงข้อมูลพนักงาน
                    p1 = employee.sudo().mobile_phone
                    p2 = employee.sudo().work_phone
                    phones = [p1, p2]
                    
                    for p in phones:
                        if p:
                            clean_p = ''.join(filter(str.isdigit, str(p)))
                            if clean_p.endswith(input_tail) and len(input_tail) >= 4:
                                valid_phone = True
                                break
                except Exception as e:
                    _logger.error("TNW Line Webhook: Phone verification failed — %s", str(e), exc_info=True)
                    self._send_reply(reply_token, "❌ เกิดข้อผิดพลาดในการตรวจสอบข้อมูล", company)
                    return
                
                if valid_phone:
                    try:
                        # ผูก Line User ID กับพนักงาน และรีเซ็ตเซสชัน
                        employee.sudo().write({'line_user_id': line_user_id})
                        session.reset_session()
                        msg = (
                            f"✅ ลงทะเบียนสำเร็จ!\n"
                            f"━━━━━━━━━━━━━━━\n"
                            f"📱 สถานะ: ผูกบัญชี LINE เรียบร้อยแล้ว\n"
                            f"━━━━━━━━━━━━━━━\n"
                            f"คุณจะได้รับการแจ้งเตือนต่างๆ ผ่านช่องทางนี้ครับ"
                        )
                        self._send_reply(reply_token, msg, company)
                    except Exception as e:
                        _logger.error("TNW Line Webhook: Registration failed — %s", str(e))
                        self._send_reply(reply_token, "❌ เกิดข้อผิดพลาดในการบันทึกข้อมูล กรุณาลองใหม่ภายหลัง", company)
                else:
                    self._send_reply(reply_token, "❌ เลข 4 ตัวท้ายไม่ถูกต้อง\n\nกรุณาลองใหม่อีกครั้ง หรือพิมพ์ 'ยกเลิก' ครับ", company)

        except Exception as e:
            _logger.error("TNW Line Webhook [PROCESS CRITICAL]: %s", str(e), exc_info=True)
            self._send_reply(reply_token, "❌ ระบบขัดข้องชั่วคราว กรุณาลองใหม่ในภายหลัง", company)

    def _reply_user_id(self, reply_token, user_id, company, destination=None):
        destination_msg = ""
        if company and company.line_destination_id:
            destination_msg = f"\n🏢 บริษัท: {company.name}"
        
        message_text = (
            f"สวัสดีครับ! ยินดีต้อนรับสู่ระบบ Odoo TNWG{destination_msg}\n\n"
            f"🆔 LINE User ID ของคุณคือ:\n"
            f"{user_id}\n\n"
            f"✨ พิมพ์คำว่า **ลงทะเบียน** เพื่อเริ่มผูกบัญชีอัตโนมัติครับ"
        )
        self._send_reply(reply_token, message_text, company)

    def _send_reply(self, reply_token, message_text, company):
        if not company or not company.line_channel_access_token:
            _logger.warning("TNW Line Webhook: Cannot reply, no company or token found.")
            return

        # ล้างช่องว่างที่อาจติดมา (Clean Token)
        token = company.line_channel_access_token.strip()
        
        url = 'https://api.line.me/v2/bot/message/reply'
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {token}',
        }
        
        payload = {
            'replyToken': reply_token,
            'messages': [{'type': 'text', 'text': message_text}]
        }

        try:
            data = json.dumps(payload).encode('utf-8')
            req = urllib.request.Request(url, data=data, headers=headers, method='POST')
            with urllib.request.urlopen(req, timeout=10) as resp:
                pass
        except Exception as e:
            # ป้องกัน Error ในตัว Error Log เอง (ถ้าชื่อบริษัทมีอักขระประหลาด)
            comp_name = company.name[:50] if company else "Unknown"
            _logger.error("TNW Line Webhook: Reply failed for company '%s' — %s", comp_name, str(e))
