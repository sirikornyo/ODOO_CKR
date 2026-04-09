import datetime
import pytz
import logging
import base64
from odoo import models, fields, api, _, tools
from markupsafe import Markup
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

class PriceAdjustment(models.Model):
    _name = 'raw.material.price.adjustment'
    _description = 'Price Adjustment Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name desc'

    name = fields.Char(string='ID', required=True, copy=False, readonly=True, index=True, default=lambda self: _('New'))
    
    @api.model
    def _default_subsidiary(self):
        return self.env.company.name

    subsidiary = fields.Char(string='บริษัท', required=True, tracking=True, default=_default_subsidiary)
    company_id = fields.Many2one('res.company', string='Company', required=False, index=True, default=lambda self: self.env.company)
    reject_reason = fields.Text(string="Reject Reason", readonly=True, copy=False)

    line_ids = fields.One2many('raw.material.price.adjustment.line', 'adjustment_id', string='รายการปรับราคา')
    
    reason = fields.Text(string='หมายเหตุเพิ่มเติม', tracking=True)
    
    # Signature Fields
    verified_by = fields.Many2one('res.users', string='Verified By', readonly=True, copy=False)
    verified_date = fields.Datetime(string='Verified Date', readonly=True, copy=False)
    approved_by = fields.Many2one('res.users', string='Approved By', readonly=True, copy=False)
    approved_date = fields.Datetime(string='Approved Date', readonly=True, copy=False)

    # Header effective_datetime is no longer required, used as a default for lines if needed
    # Header effective_datetime is no longer required, used as a default for lines if needed
    effective_datetime = fields.Datetime(string='วันและเวลาที่มีผล (เอกสาร)', required=False, default=fields.Datetime.now, tracking=True)
    
    def _get_thai_date_string(self, dt):
        """Returns a formatted Thai date string like '27 กุมภาพันธ์ 2569'"""
        if not dt:
            return ""
        try:
            tz = pytz.timezone(self.env.user.tz or 'Asia/Bangkok')
            dt_tz = dt.astimezone(tz) if getattr(dt, 'tzinfo', None) else pytz.utc.localize(dt).astimezone(tz)
        except Exception:
            dt_tz = dt
        
        thai_months = [
            "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
            "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"
        ]
        day = dt_tz.day
        month = thai_months[dt_tz.month - 1]
        year = dt_tz.year + 543
        return f"{day} {month} {year}"
    
    def _get_thai_datetime_string(self, dt):
        """Returns '27 กุมภาพันธ์ 2569 เวลา 14:30 น.'"""
        if not dt: return ""
        try:
            tz = pytz.timezone(self.env.user.tz or 'Asia/Bangkok')
            dt_tz = dt.astimezone(tz) if getattr(dt, 'tzinfo', None) else pytz.utc.localize(dt).astimezone(tz)
        except Exception:
            dt_tz = dt
        
        date_str = self._get_thai_date_string(dt)
        time_str = dt_tz.strftime('%H:%M')
        return f"{date_str} เวลา {time_str} น."
    
    state = fields.Selection([
        ('draft', 'Draft'),
        ('to_verify', 'Pending Verification'),
        ('verified', 'Verified'),
        ('to_approve', 'Pending Approval'),
        ('approved', 'Approved'),
        ('cancel', 'Rejected/Cancelled')
    ], string='Status', default='draft', tracking=True)

    @api.constrains('line_ids')
    def _check_duplicate_vendors(self):
        for record in self:
            vendor_ids_seen = set()
            duplicate_names = []
            for line in record.line_ids:
                if line.target_type == 'individual' and line.vendor_ids:
                    for vendor in line.vendor_ids:
                        if vendor.id in vendor_ids_seen:
                            if vendor.name not in duplicate_names:
                                duplicate_names.append(vendor.name)
                        vendor_ids_seen.add(vendor.id)
            if duplicate_names:
                raise ValidationError(_("พบข้อผิดพลาด: ไม่สามารถระบุผู้ขายรายเดียวกันซ้ำในหลายตารางราคาภายใต้เอกสารฉบับนี้ได้ (Root Cause Fix)\nรายชื่อที่ซ้ำ: %s") % (", ".join(duplicate_names)))

    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            # Generate Custom Sequence: RMPA-CODE-YYMMDDXX
            subsidiary_name = vals.get('subsidiary')
            company = self.env['res.company'].sudo().search([('name', '=', subsidiary_name)], limit=1) if subsidiary_name else self.env.company
            code = company.raw_material_code or 'UNK'
            
            tz = pytz.timezone(self.env.user.tz or 'Asia/Bangkok')
            now = datetime.datetime.now(tz)
            date_str = now.strftime('%y%m%d') # YYMMDD
            
            # Find last sequence today
            pattern = f"RMPA-{code}-{date_str}%"
            last_record = self.search([('name', 'like', pattern)], order='name desc', limit=1)
            
            if last_record:
                # Extract XX from RMPA-CODE-YYMMDDXX
                try:
                    last_seq = int(last_record.name[-2:])
                    new_seq = last_seq + 1
                except ValueError:
                    new_seq = 1
            else:
                new_seq = 1
            
            vals['name'] = f"RMPA-{code}-{date_str}{new_seq:02d}"
            
        if vals.get('subsidiary'):
            subsidiary_name = vals['subsidiary'].strip()
            company = self.env['res.company'].sudo().search([('name', '=', subsidiary_name)], limit=1)
            if not company:
                all_companies = self.env['res.company'].sudo().search([])
                company = all_companies.filtered(lambda c: c.name == subsidiary_name or c.name == vals.get('subsidiary', self.subsidiary))
                if company:
                    company = company[0]
            if company:
                vals['company_id'] = company.id
            else:
                _logger.warning("Could not find company for subsidiary: %s", vals['subsidiary'])

        res = super(PriceAdjustment, self).create(vals)
        return res

    def write(self, vals):
        if vals.get('subsidiary'):
            subsidiary_name = vals['subsidiary'].strip()
            company = self.env['res.company'].sudo().search([('name', '=', subsidiary_name)], limit=1)
            if not company:
                all_companies = self.env['res.company'].sudo().search([])
                company = all_companies.filtered(lambda c: c.name == subsidiary_name or c.name == vals.get('subsidiary', self.subsidiary))
                if company:
                    company = company[0]
            if company:
                vals['company_id'] = company.id
            else:
                _logger.warning("Could not find company for subsidiary: %s", vals['subsidiary'])
        res = super(PriceAdjustment, self).write(vals)
        return res

    @api.onchange('subsidiary')
    def _onchange_subsidiary(self):
        if self.subsidiary:
            subsidiary_name = self.subsidiary.strip()
            company = self.env['res.company'].sudo().search([('name', '=', subsidiary_name)], limit=1)
            if not company:
                all_companies = self.env['res.company'].sudo().search([])
                company = all_companies.filtered(lambda c: c.name == subsidiary_name or c.name == self.subsidiary)
                if company:
                    company = company[0]
            
            if company:
                self.company_id = company.id
            else:
                _logger.warning("Could not find company for subsidiary: %s", self.subsidiary)

    def unlink(self):
        for record in self:
            # Allow SuperUser (or System Manager) to delete any state
            if not self.env.is_superuser() and not self.env.user.has_group('base.group_system'):
                if record.state != 'draft':
                    raise UserError(_("You cannot delete a Price Adjustment that is not in Draft state (Status: %s). Please cancel/reject it first if needed, or set to draft.") % record.state)
        return super(PriceAdjustment, self).unlink()

    # Helper for Frontend Link
    def _get_share_url(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        return f"{base_url}/price_adjustment/view/{self.id}"

    def _build_notify_message(self, event: str, extra: str = '') -> str:
        """
        สร้างข้อความแจ้งเตือนมาตรฐานสำหรับทุก event ของ Price Adjustment
        รองรับทั้ง Line OA (text) และ Telegram (Markdown อย่างง่าย)
        """
        self.ensure_one()
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        url = f"{base_url}/price_adjustment/view/{self.id}"
        actor = self.env.user.name

        # แมป event → emoji + ชื่อภาษาไทย
        event_map = {
            'to_verify':   ('🔔', 'ส่งขอตรวจสอบ'),
            'to_approve':  ('✅', 'ผ่านการตรวจสอบ รอการอนุมัติ'),
            'approved':    ('🎉', 'อนุมัติแล้ว — ราคามีผลทันที'),
            'rejected':    ('❌', 'ถูกปฏิเสธ'),
        }
        emoji, label = event_map.get(event, ('📋', event))

        lines = [
            f"{emoji} แจ้งเตือน: ปรับราคาวัตถุดิบ",
            f"━━━━━━━━━━━━━━━",
            f"📋 เลขที่: {self.name}",
            f"🏢 บริษัท: {self.subsidiary or self.company_id.name}",
            f"📊 สถานะ: {label}",
            f"👤 โดย: {actor}",
        ]
        if extra:
            lines.append(f"💬 หมายเหตุ: {extra}")
        lines += [
            f"━━━━━━━━━━━━━━━",
            f"🔗 ดูเอกสาร: {url}",
        ]
        return "\n".join(lines)

    def _send_chat_notification(self, event: str, company=None, extra: str = '', odoo_users=None):
        """
        ส่งการแจ้งเตือนผ่าน Line OA และ Telegram ผ่านโมดูล tnw_notification
        (Safe version: ไม่ขัดขวาง workflow หลักหากส่งไม่สำเร็จ)
        """
        self.ensure_one()
        try:
            if not company:
                company = self.company_id or self.env.company
            if not company:
                return

            msg = self._build_notify_message(event, extra)

            # ตรวจสอบการติดตั้งโมดูดล
            if 'tnw.notification.service' not in self.env:
                _logger.warning("RMPA Notify: tnw.notification.service model not found")
                return

            notify_service = self.env['tnw.notification.service'].sudo()

            if odoo_users:
                # ส่งตรงหาแต่ละคนผ่าน Line User ID
                result = notify_service.send_all_to_users(company, odoo_users, msg)
                _logger.info(
                    "RMPA Notify: Per-user notification for %s (event=%s) — Line=%s, Telegram=%s",
                    self.name, event, result.get('line', 0), result.get('telegram')
                )
            else:
                # ส่งเข้ากลุ่มกลาง
                result = notify_service.send_all(company, msg)
                _logger.info(
                    "RMPA Notify: Group notification for %s (event=%s) — Line=%s, Telegram=%s",
                    self.name, event, result.get('line'), result.get('telegram')
                )
        except Exception as e:
            # สำคัญ: ห้าม Exception หลุดออกไปขัดจังหวะการกดปุ่มของผู้ใช้
            _logger.error("RMPA Notify: Critical error in _send_chat_notification — %s", str(e), exc_info=True)

    def _send_adjustment_notification(self, template_xmlid, partner_ids=None):
        """Helper to send mail using template in Odoo 18 with personalization"""
        self.ensure_one()
        template = self.env.ref(template_xmlid, raise_if_not_found=False)
        if not template:
            return False
            
        if partner_ids:
            # Task: Filter out admins only for broadcast requests (Verification/Approval)
            # but KEEP them for status updates (Rejection/Approved) to ensure creators who are admins get notified.
            broadcast_templates = [
                'price_adjustment_TNW.email_template_verification_request',
                'price_adjustment_TNW.email_template_approval_request'
            ]
            if template_xmlid in broadcast_templates:
                admin_group = self.env.ref('price_adjustment_TNW.group_raw_material_admin', raise_if_not_found=False).sudo()
                if admin_group:
                    admin_partners = admin_group.users.mapped('partner_id').ids
                    partner_ids = [pid for pid in partner_ids if pid not in admin_partners]
            
            if not partner_ids:
                return False

            # Also ensure they follow the record for chatter visibility
            self.message_subscribe(partner_ids=partner_ids)
            
            # Fetch sender info once outside the loop
            sender_emp = self.env['hr.employee'].sudo().search([('user_id', '=', self.env.user.id)], limit=1)
            sender_job = sender_emp.job_id.name or sender_emp.job_title or ''
            # Robust phone retrieval: mobile -> work -> partner mobile -> partner phone
            sender_phone = sender_emp.mobile_phone or sender_emp.work_phone or self.env.user.partner_id.mobile or self.env.user.partner_id.phone or ''
            sender_name = self.env.user.name

            for partner_id in partner_ids:
                partner = self.env['res.partner'].sudo().browse(partner_id)
                if not partner.email:
                    continue
                    
                # Find user linked to this partner to get the employee job title
                linked_user = self.env['res.users'].sudo().search([('partner_id', '=', partner.id)], limit=1)
                
                # Get Job Position: Try Job ID first, then Job Title char field
                job_name = False
                if linked_user:
                    emp = self.env['hr.employee'].sudo().search([('user_id', '=', linked_user.id)], limit=1)
                    if emp:
                        job_name = emp.job_id.name or emp.job_title
                
                # Context for Greeting in Template
                ctx = {
                    'recipient_name': partner.name,
                    'recipient_job': job_name or 'ผู้มีอำนาจตรวจสอบ/อนุมัติ',
                    'sender_name': sender_name,
                    'sender_job': sender_job,
                    'sender_phone': sender_phone
                }
                
                try:
                    # Dynamically get the system's catchall or default FROM email
                    system_email = 'notifications@techtnwg.com' # Safe fallback
                    
                    # 1. Primary: Check Outgoing Mail Server (from_filter) to prevent Odoo stripping the display name
                    mail_server = self.env['ir.mail_server'].sudo().search([], order='sequence', limit=1)
                    if mail_server and mail_server.from_filter:
                        system_email = mail_server.from_filter
                    else:
                        # 2. Secondary: Check System Parameters
                        default_from = self.env['ir.config_parameter'].sudo().get_param('mail.default.from')
                        catchall = self.env['ir.config_parameter'].sudo().get_param('mail.catchall.domain')
                        if default_from:
                            system_email = default_from
                        elif catchall:
                            system_email = f"notifications@{catchall}"
                    
                    # Using send_mail on the template is the most direct way to bypass 
                    # Odoo's chatter notification filters/logic and hit the SMTP server.
                    _logger.info("RMPA: Sending personalized mail to %s (%s)", partner.name, partner.email)
                    
                    email_values = {
                        'email_to': partner.email,
                        'recipient_ids': [],  # Clear this to avoid partner object access issues later in the mail queue
                    }
                    
                    if template_xmlid in ['price_adjustment_TNW.email_template_rejection_notification', 'price_adjustment_TNW.email_template_approved_notification']:
                        email_values['email_from'] = f'TNWG Notifications <{system_email}>'
                    
                    # ── Real-time Send with Fallback Logic ─────────────────────────
                    # 1. First, create the email record (force_send=False ensures it's created as 'outgoing')
                    mail_id = template.sudo().with_context(**ctx).send_mail(
                        self.id, 
                        email_values=email_values, 
                        force_send=False,
                        raise_exception=False
                    )
                    
                    # 2. Immediately attempt to push it to the SMTP server
                    if mail_id:
                        mail = self.env['mail.mail'].sudo().browse(mail_id)
                        try:
                            # Use a separate try-block for the actual send to prevent UI hang
                            # We wrap it to ensure that if SMTP is slow/down, we don't block the user.
                            mail.send(raise_exception=True)
                            _logger.info("RMPA: Immediate email sent for ID %s", mail_id)
                        except Exception as send_err:
                            # Fallback: If send fails, ensure it stays in 'outgoing' so the cron can retry later.
                            # Odoo often marks failed 'force_send' as 'exception'. We reset it to 'outgoing'.
                            _logger.warning("RMPA: SMTP issue, email %s moved to queue for automatic retry: %s", mail_id, str(send_err))
                            if mail.exists() and mail.state == 'exception':
                                mail.write({'state': 'outgoing'})
                    # ───────────────────────────────────────────────────────────────
                except Exception as e:
                    _logger.error("Failed to send personalized mail to %s (%s): %s", partner.name, partner.email, str(e))
            return True
        else:
            try:
                template.sudo().send_mail(self.id, force_send=False)
                return True
            except Exception:
                return False
    # 1. Requester Action
    def action_request_verify(self):
        for record in self:
            if not record.line_ids:
                raise UserError(_("Please add at least one adjustment line."))
            
            # Use sudo to bypass record rules which might restrict moving out of 'draft'
            record.sudo().write({'state': 'to_verify'})
            
            msg = "Requesting Verification from Manager."
            
            # Notify all users in the Manager group directly
            manager_users = self.env['res.users']
            manager_group = self.env.ref('price_adjustment_TNW.group_raw_material_manager', raise_if_not_found=False).sudo()
            director_group = self.env.ref('price_adjustment_TNW.group_raw_material_director', raise_if_not_found=False).sudo()
            if manager_group and manager_group.users:
                # Filter by Allowed Companies first
                company_managers = manager_group.users
                if record.company_id:
                    company_managers = company_managers.filtered(lambda u: record.company_id.id in u.company_ids.ids)
                    
                # Filter: Only Managers who are NOT Directors (Directors get notified at Approval stage)
                if director_group:
                    manager_users = company_managers - director_group.users
                else:
                    manager_users = company_managers
                
                if manager_users:
                    msg += " (Notification sent to All Managers)"
                else:
                    msg += " (No dedicated Managers found, checking for fallback)"
            if not manager_users and not self.env.user.has_group('base.group_system'):
                raise UserError(_("No Managers found in the system to verify this request. Please contact Administrator."))
            elif not manager_users:
                msg += " (Admin Bypass: No Manager Set)"

            if manager_users:
                partner_ids = manager_users.mapped('partner_id').ids
                record.sudo()._send_adjustment_notification('price_adjustment_TNW.email_template_verification_request', partner_ids=partner_ids)
            else:
                # Fallback if no specific managers...
                msg += " (No dedicated Managers found to notify)"
            
            record.sudo().message_post(body=msg)

            # ── Line OA & Telegram ──────────────────────────────────────────────
            record.sudo()._send_chat_notification('to_verify', odoo_users=manager_users)
            # ───────────────────────────────────────────────────────────────────
            
            # Return Notification
            # Return Notification (Reload to update status)
            return {
                'type': 'ir.actions.client',
                'tag': 'reload',
            }

    # 2. Manager Action
    # 2. Manager Action: Verify -> Auto Request Approval
    def action_verify(self):
        # Strict group check: Only Manager (Verifier) or System Admin can verify
        if not self.env.user.has_group('price_adjustment_TNW.group_raw_material_manager') and not self.env.user.has_group('base.group_system') and not self.env.is_superuser():
            raise UserError(_("ขออภัย! เฉพาะกลุ่ม Manager (Verifier) หรือผู้ดูแลระบบเท่านั้นที่มีสิทธิ์ตรวจสอบรายการนี้"))
            
        for record in self:
            record.sudo().write({
                'state': 'to_approve',
                'verified_by': self.env.user.id,
                'verified_date': fields.Datetime.now()
            })
            
            msg = "Verified by Manager and forwarded for Director Approval."
            
            # Notify all users in the Director group (Approvers) directly
            director_users = self.env['res.users']
            director_group = self.env.ref('price_adjustment_TNW.group_raw_material_director', raise_if_not_found=False).sudo()
            
            if director_group and director_group.users:
                # Filter by Allowed Companies
                director_users = director_group.users
                if record.company_id:
                    director_users = director_users.filtered(lambda u: record.company_id.id in u.company_ids.ids)
                    
                msg += " (Notification sent to All Directors)"
            elif not self.env.user.has_group('base.group_system'):
                raise UserError(_("No Directors found in the system to approve this request. Please contact Administrator."))
            else:
                msg += " (Admin Bypass: No Director Set)"

            if director_users:
                partner_ids = director_users.mapped('partner_id').ids
                record.sudo()._send_adjustment_notification('price_adjustment_TNW.email_template_approval_request', partner_ids=partner_ids)
            else:
                msg += " (No dedicated Directors found to notify)"

            record.sudo().message_post(body=msg)

            # ── Line OA & Telegram (ส่งตรงถึง Director แต่ละคน) ─────────────
            record.sudo()._send_chat_notification('to_approve', odoo_users=director_users)
            # ───────────────────────────────────────────────────────────────────


    def _notify_rejection(self, reason):
        self.ensure_one()
        # Recipients: Creator + Verifier (if set)
        requester = self.create_uid
        verifier = self.verified_by
        
        # Determine Email Recipients
        partner_ids = [requester.partner_id.id]
        if verifier and verifier.partner_id:
            partner_ids.append(verifier.partner_id.id)
            
        # Determine LINE Recipients (for Direct Message)
        line_users = requester
        if verifier:
            line_users |= verifier

        subject = f"Rejected: {self.name}"
        url = self._get_share_url()
        
        # ── Email Notification ───────────────────────────────────────────────
        if requester.partner_id:
            template = self.env.ref('price_adjustment_TNW.email_template_rejection_notification', raise_if_not_found=False)
            if template:
                # Use centralized mail tool that now supports Admin-Requester bypass
                self.sudo()._send_adjustment_notification(
                    'price_adjustment_TNW.email_template_rejection_notification', 
                    partner_ids=partner_ids
                )
            else:
                body_html = Markup(f"""
                    <div style="font-family: 'Lucica Grande', Ubuntu, Arial, Verdana, sans-serif; font-size: 13px; color: rgb(34, 34, 34); background-color: #FFF; ">
                        <p><strong>Price Adjustment Rejected</strong></p>
                        <p><strong>Document:</strong> {self.name}<br/>
                           <strong>Rejected By:</strong> {self.env.user.name}<br/>
                           <strong>Reason:</strong> <span style="color: red; font-weight: bold;">{reason}</span>
                        </p>
                        <p>You can view and edit the request by clicking the button below:</p>
                        <div style="margin: 16px 0px;">
                            <a href="{url}" style="background-color: #875A7B; padding: 8px 16px; text-decoration: none; color: #fff; border-radius: 5px;">View/Edit Request</a>
                        </div>
                    </div>
                """)
                
                # Post for the chatter and notify the recipients
                self.sudo().message_post(
                    body=body_html,
                    subject=subject,
                    partner_ids=partner_ids,
                    message_type='comment',
                    subtype_xmlid='mail.mt_comment'
                )
        else:
            # Fallback
            self.sudo().message_post(body=f"Rejected by {self.env.user.name}. Reason: {reason}")

        # ── LINE & Telegram Notification ─────────────────────────────────────
        # Send targeted DMs to both Creator and Verifier
        self.sudo()._send_chat_notification('rejected', extra=reason, odoo_users=line_users)
        # ───────────────────────────────────────────────────────────────────────


    # 3. Manager Request Approval (Merged into action_verify)
    def action_request_approve(self):
        return self.action_verify()

    # 4. Director Action
    def action_approve(self):
        # Strict group check: Only Director (Approver) or System Admin can approve
        if not self.env.user.has_group('price_adjustment_TNW.group_raw_material_director') and not self.env.user.has_group('base.group_system') and not self.env.is_superuser():
            raise UserError(_("ขออภัย! เฉพาะกลุ่ม Director (Approver) หรือผู้ดูแลระบบเท่านั้นที่มีสิทธิ์อนุมัติรายการนี้"))
            
        PriceTable = self.env['raw.material.price.table'].sudo()
        for record in self:
            record.sudo().write({
                'state': 'approved',
                'approved_by': self.env.user.id,
                'approved_date': fields.Datetime.now()
            })
            
            # Deactivate all existing price table records for this adjustment before creating new ones
            old_adj_tables = PriceTable.search([('adjustment_id', '=', record.id)])
            if old_adj_tables:
                old_adj_tables.write({'active': False})
            
            for line in record.line_ids:
                if line.target_type == 'individual' and not line.vendor_ids:
                    continue
                if line.target_type == 'group' and not line.vendor_group_ids:
                    continue
                    
                # Root Cause Fix: ค้นหาตารางราคาเดิมของสาขานี้ (ทุกประเภทสินค้า) ที่มีผู้ขายเหล่านี้อยู่ และถอนรายชื่อออก
                # เพื่อให้มั่นใจว่าผู้ขาย 1 ราย จะมีชื่ออยู่ในระบบราคาเพียง 1 ตารางเท่านั้นในแต่ละบริษัท
                if line.target_type == 'individual' and line.vendor_ids:
                    old_tables = PriceTable.search([
                        ('subsidiary', '=', record.subsidiary),
                        ('vendor_ids', 'in', line.vendor_ids.ids)
                    ])
                    for old in old_tables:
                        old.vendor_ids = [(3, v_id) for v_id in line.vendor_ids.ids]
                
                elif line.target_type == 'group' and line.vendor_group_ids:
                    old_tables = PriceTable.search([
                        ('subsidiary', '=', record.subsidiary),
                        ('vendor_group_ids', 'in', line.vendor_group_ids.ids)
                    ])
                    for old in old_tables:
                        old.vendor_group_ids = [(3, g_id) for g_id in line.vendor_group_ids.ids]

                # บันทึกราคาลงตาราง ถึงแม้นจะเป็น 0.0 (ถ้าเป็น 0 หมายถึงยกเลิกการประกาศราคา/หยุดรับซื้อของประเภทนั้น)
                rows = self._get_price_table_rows(line)
                # rows are sorted 30 down to 12
                for i, row in enumerate(rows):
                    percent = float(row['percent'])
                    price = row['price']
                    
                    # Logic for max_starch:
                    # If it's the first row (highest percent), go to 100
                    # Otherwise, it goes up to just below the next higher percent
                    if i == 0:
                        max_starch = 100.0
                    else:
                        max_starch = percent + 0.99

                    PriceTable.create({
                        'subsidiary': record.subsidiary,
                        'type_id': line.type_id.id,
                        'min_starch': percent,
                        'max_starch': max_starch, 
                        'price': price,
                        'date_start': line.effective_datetime,
                        'adjustment_id': record.id,
                        'target_type': line.target_type,
                        'vendor_ids': [(6, 0, line.vendor_ids.ids)] if line.target_type == 'individual' else False,
                        'vendor_group_ids': [(6, 0, line.vendor_group_ids.ids)] if line.target_type == 'group' else False,
                    })
            
            # State was already set to 'approved' securely at the beginning of the action

            # Notify Creator, Verifier, and Viewers (Filter by Company Access)
            partner_set = set()
            if record.sudo().create_uid and record.sudo().create_uid.partner_id:
                partner_set.add(record.sudo().create_uid.partner_id.id)
            if record.sudo().verified_by and record.sudo().verified_by.partner_id:
                partner_set.add(record.sudo().verified_by.partner_id.id)
                
            viewers_group = self.env.ref('price_adjustment_TNW.group_raw_material_viewer', raise_if_not_found=False).sudo()
            if viewers_group and viewers_group.users:
                # Filter viewers based on company access
                target_viewers = viewers_group.users.filtered(
                    lambda u: record.company_id.id in u.company_ids.ids or not record.company_id
                )
                partner_set.update(target_viewers.mapped('partner_id').ids)
                
            partner_ids = list(partner_set)
            
            if partner_ids:
                template = self.env.ref('price_adjustment_TNW.email_template_approved_notification', raise_if_not_found=False)
                if template:
                    record.sudo()._send_adjustment_notification('price_adjustment_TNW.email_template_approved_notification', partner_ids=partner_ids)
                else:
                         msg_body = Markup(f"""
                            <div style="font-family: 'Lucica Grande', Ubuntu, Arial, Verdana, sans-serif; font-size: 13px; color: rgb(34, 34, 34); background-color: #FFF; ">
                                <p><strong>Price Adjustment Approved</strong></p>
                                <p><strong>Document:</strong> {record.name}<br/>
                                   <strong>Subsidiary:</strong> {record.subsidiary}
                                </p>
                                <p style="color: green; font-weight: bold;">Prices are now effective.</p>
                                <div style="margin: 16px 0px;">
                                    <a href="{record._get_share_url()}" style="background-color: #875A7B; padding: 8px 16px; text-decoration: none; color: #fff; border-radius: 5px;">View Approved Adjustment</a>
                                </div>
                            </div>
                         """)
                         record.sudo().message_post(
                             body=msg_body,
                             subject=f"Price Adjustment Approved: {record.name}",
                             partner_ids=partner_ids,
                             message_type='comment',
                             subtype_xmlid='mail.mt_comment'
                         )

            record.sudo().message_post(body="Approved by Director. New prices active.")

            # ── LINE & Telegram (แจ้งทุกคนที่มีส่วนเกี่ยวข้อง) ───────────────────
            # รวบรวมรายชื่อเพื่อส่ง DM หาแต่ละคน (เลียนแบบ Logic ของ Email ด้านบน)
            line_users = record.sudo().create_uid
            if record.sudo().verified_by:
                line_users |= record.sudo().verified_by
            
            # เพิ่มกลุ่ม Viewer เข้าไปด้วย (ถ้ามีสิทธิ์เข้าถึงบริษัทนี้)
            if viewers_group and viewers_group.users:
                target_viewers = viewers_group.users.filtered(
                    lambda u: record.company_id.id in u.company_ids.ids or not record.company_id
                )
                line_users |= target_viewers
                
            record.sudo()._send_chat_notification('approved', odoo_users=line_users)
            # ───────────────────────────────────────────────────────────────────

            return {
                'type': 'ir.actions.client',
                'tag': 'reload',
            }

    def action_reject(self):
        self.ensure_one()
        return {
            'name': 'Reject Price Adjustment',
            'type': 'ir.actions.act_window',
            'res_model': 'raw.material.price.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_adjustment_id': self.id}
        }

    def action_draft(self):
        for record in self:
            record.sudo().write({'state': 'draft'})
            # We don't wipe verified_by/approved_by so the history stays in the fields
            # but usually you might want to. For now just state change is enough.

    def action_cancel(self):
        for record in self:
            record.sudo().write({'state': 'cancel'})

    def action_print_price_table(self):
        return self.env.ref('price_adjustment_TNW.action_report_price_table').report_action(self)

    def _get_report_active_lines(self):
        """
        Returns a RecordSet of raw.material.price.adjustment.line records representing
        ALL active material types for the given subsidiary as of the document's effective datetime.
        """
        self.ensure_one()
        all_lines = self.env['raw.material.price.adjustment.line'].sudo()
        
        # Determine the reference date-time from this document (using the max linedate)
        if self.line_ids:
            try:
                ref_datetime = max([line.effective_datetime for line in self.line_ids if line.effective_datetime])
            except ValueError:
                ref_datetime = fields.Datetime.now()
        else:
            ref_datetime = fields.Datetime.now()
            
        subsidiary = self.subsidiary
        
        # Get all active material types, ordered by ID or Name
        all_types = self.env['raw.material.type'].search([('active', '=', True)], order='id asc')
        
        latest_lines_by_type = {}
        
        # 1. Include lines from THIS document (current changes)
        for line in self.line_ids:
            latest_lines_by_type[line.type_id.id] = line
            
        # 2. For remaining types, fetch the latest APPROVED line conceptually active at `ref_datetime`
        for mat_type in all_types:
            if mat_type.id not in latest_lines_by_type:
                domain = [
                    ('type_id', '=', mat_type.id),
                    ('subsidiary', '=', subsidiary),
                    ('adjustment_id.state', '=', 'approved'),
                    ('effective_datetime', '<=', ref_datetime)
                ]
                latest_line = self.env['raw.material.price.adjustment.line'].search(
                    domain, order='effective_datetime desc, create_date desc', limit=1
                )
                if latest_line:
                    latest_lines_by_type[mat_type.id] = latest_line
                    
        # 3. รวมเฉพาะรายการที่มีราคาประกาศใช้อยู่ (ถ้าเป็น 0.00 หรือถูกยกเลิก จะไม่แสดง)
        for mat_type in all_types:
            if mat_type.id in latest_lines_by_type:
                line = latest_lines_by_type[mat_type.id]
                
                # Check price for display based on category
                valid_price = False
                is_inactive = False
                
                if line.target_type == 'individual' and not line.vendor_ids:
                    is_inactive = True
                elif line.target_type == 'group' and not line.vendor_group_ids:
                    is_inactive = True
                    
                if not is_inactive:
                    if line.table_category == 'total':
                        valid_price = line.price_25 > 0.001
                    else:
                        valid_price = line.price_25 > 0.001 or line.price_30 > 0.001
                    
                if valid_price:
                    all_lines |= line
                
        return all_lines

    def _get_price_table_rows(self, line):
        rows = []
        price_25 = line.price_25
        price_30 = line.price_30
        overrides = line.price_overrides or {}
        
        if line.table_category == 'total':
            # ราคาเหมา ราคาเดียว (ใช้ฐานราคา 25%)
            p_str = '0'
            price = float(overrides[p_str]) if p_str in overrides else price_25
            price = max(0.0, price)
            rows.append({
                'percent': 0,
                'price': price,
                'is_highlight_orange': False,
                'is_highlight_blue': False,
                'is_anchor': True
            })
            return rows

        # กำหนดจุดเริ่มต้นและสิ้นสุดของตัวเลขเปอร์เซ็นต์แป้ง
        start_percent = 15 if line.major_group == 'lan' else 12
        end_percent = 30 if line.major_group == 'lan' else 34

        for percent in range(end_percent, start_percent - 1, -1):
            p_str = str(percent)
            if p_str in overrides:
                price = float(overrides[p_str])
            else:
                if percent == 30:
                     price = price_30
                else:
                     # การคำนวณมาตรฐานอิงจากฐานที่ 25% โดยเพิ่มลดทีละ 0.05 ต่อ 1%
                     diff = percent - 25
                     price = price_25 + (diff * 0.05)
                     
            # ตรวจสอบว่าถ้าหากราคานั้นยังคงเป็นบวก (ในกรณีที่ยกเลิกการประกาศราคาเป็น 0.0 ราคาที่คำนวณได้ไม่ควรติดลบ)
            price = max(0.0, price)
                 
            rows.append({
                'percent': percent,
                'price': price,
                'is_highlight_orange': False,
                'is_highlight_blue': False,
                'is_anchor': percent in [25, 30]
            })
        return rows

class PriceAdjustmentLine(models.Model):
    _name = 'raw.material.price.adjustment.line'
    _description = 'Price Adjustment Line'

    adjustment_id = fields.Many2one('raw.material.price.adjustment', string='Adjustment Reference', required=True, ondelete='cascade', index=True, copy=False)
    subsidiary = fields.Char(related='adjustment_id.subsidiary', string='บริษัท', store=True, readonly=True)
    
    type_id = fields.Many2one('raw.material.type', string='ประเภท', required=True, 
                             domain="[('major_group', '=', major_group), ('table_category', '=', table_category), ('sub_condition', '=', sub_condition or 'none')]")

    major_group = fields.Selection([
        ('rai', 'ชาวไร่'),
        ('lan', 'ลานมัน')
    ], string='ตาราง (Table Category)', required=True, default='rai')

    table_category = fields.Selection([
        ('normal', 'ปกติ'),
        ('special', 'พิเศษ'),
        ('total', 'รวม')
    ], string='ประเภทตาราง', default='normal', required=True)

    sub_condition = fields.Selection([
        ('none', 'ปกติ'),
        ('qty', 'ปริมาณ'),
        ('quality', 'คุณภาพ'),
        ('qty_quality', 'ปริมาณและคุณภาพ'),
        ('distance', 'ทางไกล'),
        ('adhoc', 'เฉพาะกิจ')
    ], string='เงื่อนไขย่อย (Subtype)', default='none')

    target_type = fields.Selection([
        ('all', 'ผู้ขายทั้งหมด (All)'),
        ('individual', 'ระบุชื่อผู้ขาย (Specific Vendors)'),
        ('group', 'ระบุกลุ่มผู้ขาย (Vendor Groups)')
    ], string='เป้าหมาย', default='all', required=True)

    vendor_ids = fields.Many2many('raw.material.vendor', string='ผู้ขาย (Vendor)')
    vendor_group_ids = fields.Many2many('res.partner.category', string='กลุ่มผู้ขาย (Tags)')

    @api.onchange('table_category')
    def _onchange_table_category(self):
        if self.table_category in ['special', 'total']:
            self.target_type = 'individual'
        else:
            self.target_type = 'all'
            self.sub_condition = False

    _sql_constraints = [
        ('unique_type_per_adjustment', 'unique(adjustment_id, type_id)', 'Error: Duplicate Raw Material Type in the same adjustment request.')
    ]

    # Dates at Line Level
    def _get_hour_selection(self):
        return [(f"{h:02d}:00", f"{h:02d}:00") for h in range(24)]

    effective_date = fields.Date(string='วันที่ที่มีผล', required=True)
    
    effective_hour = fields.Selection(selection=_get_hour_selection, string='เวลา', required=True, default='08:00')
    
    effective_time = fields.Char(string='เวลาที่มีผล', compute='_compute_effective_time', store=True, readonly=True)
    
    effective_datetime = fields.Datetime(string='วันและเวลาที่มีผล', compute='_compute_effective_datetime', store=True, readonly=False)

    @api.depends('effective_hour')
    def _compute_effective_time(self):
        for line in self:
            line.effective_time = line.effective_hour or "08:00"



    @api.depends('effective_date', 'effective_hour')
    def _compute_effective_datetime(self):
        for line in self:
            if line.effective_date and line.effective_hour:
                try:
                    # effective_hour is now "HH:00"
                    hour_str = line.effective_hour.split(':')[0]
                    hours = int(hour_str)
                    minutes = 0
                    seconds = 0
                except (ValueError, IndexError):
                    hours = 0
                    minutes = 0
                    seconds = 0
                
                # Create naive datetime
                dt_naive = datetime.datetime.combine(line.effective_date, datetime.time(hours, minutes, seconds))
                
                # Localize to User's Timezone (Assume Asia/Bangkok if not set to be safe for this user)
                user_tz = pytz.timezone(self.env.user.tz or 'Asia/Bangkok')
                dt_user = user_tz.localize(dt_naive)
                
                # Convert to UTC for storage and make naive
                line.effective_datetime = dt_user.astimezone(pytz.utc).replace(tzinfo=None)
            else:
                line.effective_datetime = False

    date_start = fields.Date(string='Effective Start Date', related='effective_date', store=True, readonly=True)

    # 25% Columns
    current_price_25 = fields.Float(string='ราคาเดิม 25%')
    price_25 = fields.Float(string='ราคาใหม่ 25%')

    # 30% Columns
    current_price_30 = fields.Float(string='ราคาเดิม 30%')
    price_30 = fields.Float(string='ราคาใหม่ 30%')
    
    remark = fields.Text(string='เหตุผล')
    price_overrides = fields.Json(string='Price Overrides')
    
    direction_25 = fields.Selection([
        ('up', '↑'),
        ('down', '↓'),
        ('unchanged', '-')
    ], string='ทิศทาง (25%)', compute='_compute_direction', store=True)

    direction_30 = fields.Selection([
        ('up', '↑'),
        ('down', '↓'),
        ('unchanged', '-')
    ], string='ทิศทาง (30%)', compute='_compute_direction', store=True)
    
    computed_price_table_html = fields.Html(
        string='Standard Pricing',
        compute='_compute_price_table_html',
        sanitize=False
    )

    @api.depends('price_25', 'price_30', 'major_group', 'table_category', 'price_overrides')
    def _compute_price_table_html(self):
        for line in self:
            rows = self.env['raw.material.price.adjustment']._get_price_table_rows(line)
            
            html = """
                <table style="width: 100%; text-align: right; background-color: #fff; border-collapse: collapse; font-family: sans-serif; font-size: 11px;">
                    <thead style="background-color: #f1f3f4; color: #555; text-align: center;">
                        <tr>
                            <th style="padding: 8px; border: 1px solid #ddd; width: 40%; text-align: right; padding-right:15px;">PERCENT PRICING</th>
                            <th style="padding: 8px; border: 1px solid #ddd; width: 40%; text-align: right; padding-right:15px;">PURCHASING PRICE (BAHT)</th>
                            <th style="padding: 8px; border: 1px solid #ddd; width: 20%; text-align: left; padding-left:15px;">REMOVE (Flag)</th>
                        </tr>
                    </thead>
                    <tbody>
            """
            for idx, r in enumerate(rows):
                # Omit percentages outside of NetSuite convention if needed, or simply render what we have.
                pct = r.get('percent', 0)
                if pct == 0:
                    ptxt = "เหมา (Total)"
                else:
                    ptxt = f"{int(pct)}" if pct % 1 == 0 else f"{pct:.2f}"
                
                price_txt = f"{r.get('price', 0.0):.3f}"
                
                html += f"""
                    <tr>
                        <td style="padding: 6px; border: 1px solid #eee; text-align: right; padding-right: 15px;">{ptxt}</td>
                        <td style="padding: 6px; border: 1px solid #eee; text-align: right; padding-right: 15px;">{price_txt}</td>
                        <td style="padding: 6px; border: 1px solid #eee; text-align: left; padding-left: 15px;">No</td>
                    </tr>
                """
            html += "</tbody></table>"
            line.computed_price_table_html = Markup(html)
    
    # @api.constrains('price_25', 'price_30')
    # def _check_prices(self):
    #     for line in self:
    #         if line.price_25 <= 0.0:
    #              raise ValidationError(_("New Price 25% must be greater than 0."))
    #         if line.price_30 <= 0.0:
    #              raise ValidationError(_("New Price 30% must be greater than 0."))
    # หมายเหตุ: ปรับให้สามารถใส่เป็น 0.0 ได้ (เพื่อการยกเลิกการประกาศราคา)

    @api.depends('price_25', 'current_price_25', 'price_30', 'current_price_30')
    def _compute_direction(self):
        for line in self:
            # 25% Direction
            if line.price_25 > line.current_price_25 and line.price_25 > 0:
                line.direction_25 = 'up'
            elif line.price_25 < line.current_price_25 and line.price_25 > 0:
                line.direction_25 = 'down'
            else:
                line.direction_25 = 'unchanged'

            # 30% Direction
            if line.price_30 > line.current_price_30 and line.price_30 > 0:
                line.direction_30 = 'up'
            elif line.price_30 < line.current_price_30 and line.price_30 > 0:
                line.direction_30 = 'down'
            else:
                line.direction_30 = 'unchanged'

    @api.model
    def create(self, vals):
        # Fallback: if current_price is missing or 0, fetch from DB
        # This handles the case where UI force_save might fail or created via code
        if not vals.get('current_price_25') or not vals.get('current_price_30'):
            # We need type_id and adjustment_id information
            type_id = vals.get('type_id')
            adj_id = vals.get('adjustment_id')
            
            if type_id and adj_id:
                adjustment = self.env['raw.material.price.adjustment'].browse(adj_id)
                subsidiary = adjustment.subsidiary
                if subsidiary:
                    if not vals.get('current_price_25'):
                         curr_25 = self._get_current_price(subsidiary, type_id, 25.0)
                         vals['current_price_25'] = curr_25
                         
                    if not vals.get('current_price_30'):
                         curr_30 = self._get_current_price(subsidiary, type_id, 30.0)
                         vals['current_price_30'] = curr_30

        if vals.get('table_category') == 'total' or (not vals.get('table_category') and self.table_category == 'total'):
            if 'price_25' in vals:
                vals['price_30'] = vals['price_25']
            if 'current_price_25' in vals:
                vals['current_price_30'] = vals['current_price_25']

        return super(PriceAdjustmentLine, self).create(vals)

    def write(self, vals):
        if vals.get('table_category') == 'total' or (not vals.get('table_category') and any(r.table_category == 'total' for r in self)):
            if 'price_25' in vals:
                vals['price_30'] = vals['price_25']
            if 'current_price_25' in vals:
                vals['current_price_30'] = vals['current_price_25']
        return super(PriceAdjustmentLine, self).write(vals)

    def _get_current_price(self, subsidiary, type_id, starch_percent):
         if not subsidiary:
             return 0.0
         record = self.env['raw.material.price.table'].search([
             ('subsidiary', '=', subsidiary),
             ('type_id', '=', type_id),
             ('min_starch', '<=', starch_percent),
             ('max_starch', '>=', starch_percent)
         ], limit=1, order='date_start desc, create_date desc, id desc')
         return record.price if record else 0.0

    @api.onchange('type_id')
    def _onchange_type(self):
        if self.type_id:
             # Use self.subsidiary (related) or fallback to adjustment_id.subsidiary
             # In new record form, self.subsidiary should be populated if in view
             target_subsidiary = self.subsidiary or self.adjustment_id.subsidiary
             if target_subsidiary:
                 self.current_price_25 = self._get_current_price(target_subsidiary, self.type_id.id, 25.0)
                 self.current_price_30 = self._get_current_price(target_subsidiary, self.type_id.id, 30.0)

    @api.onchange('effective_date')
    def _onchange_effective_date(self):
        if self.effective_date:
            self.date_start = self.effective_date


class ResCompany(models.Model):
    _inherit = 'res.company'
    
    raw_material_code = fields.Char(string='รหัสย่อ (Raw Material)', help="Short code for running numbers e.g. TPS, TKN")
    raw_material_form_code = fields.Char(string='รหัสแบบฟอร์ม (Form Code)', help="e.g. FM-RM-001")



class RawMaterialPriceDashboard(models.Model):
    _name = "raw.material.price.dashboard"
    _description = "Price Dashboard Analysis"
    _auto = False
    _order = 'effective_date desc'

    effective_date = fields.Date(string='Effective Date', readonly=True)
    subsidiary = fields.Char(string='Subsidiary', readonly=True)
    type_id = fields.Many2one('raw.material.type', string='Material Type', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    type_display_name = fields.Char(string='Type (Company)', readonly=True)
    price_25 = fields.Float(string='Price 25%', readonly=True, group_operator='avg')
    price_30 = fields.Float(string='Price 30%', readonly=True, group_operator='avg')
    
    # Extra Measures
    price_spread = fields.Float(string='Price Spread (30-25)', readonly=True, group_operator='avg')
    
    adjustment_count = fields.Integer(string='Adjustment Count', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW raw_material_price_dashboard AS (
                WITH base AS (
                    SELECT
                        gs.effective_date,
                        c.raw_material_code AS subsidiary_code,
                        s.subsidiary AS subsidiary_name,
                        t.id AS type_id,
                        t.name AS type_name,
                        c.id AS company_id,
                        pe.price_25,
                        pe.price_30,
                        COALESCE(pe.adjustment_count, 0) AS adjustment_count
                    FROM
                        (SELECT generate_series(
                            COALESCE((SELECT MIN(effective_date) FROM raw_material_price_adjustment_line), CURRENT_DATE),
                            GREATEST((SELECT MAX(effective_date) FROM raw_material_price_adjustment_line), CURRENT_DATE),
                            '1 day'::interval
                        )::date AS effective_date) gs
                    CROSS JOIN raw_material_type t
                    CROSS JOIN (SELECT DISTINCT subsidiary FROM raw_material_price_adjustment WHERE subsidiary IS NOT NULL) s
                    LEFT JOIN res_company c ON (
                        -- ตรวจสอบและจัดการชนิดข้อมูลชื่อบริษัทให้รองรับทั้ง VARCHAR และ JSONB (Odoo 18)
                        (CASE WHEN pg_typeof(c.name) = 'jsonb'::regtype THEN (c.name::text::jsonb)->>'th_TH' ELSE c.name::text END = s.subsidiary)
                        OR (CASE WHEN pg_typeof(c.name) = 'jsonb'::regtype THEN (c.name::text::jsonb)->>'en_US' ELSE c.name::text END = s.subsidiary)
                    )
                    LEFT JOIN (
                        -- Pre-aggregate changes per day/company/type
                        SELECT 
                            l.effective_date,
                            a.subsidiary,
                            l.type_id,
                            -- Take the latest price from the same day
                            (ARRAY_AGG(l.price_25 ORDER BY l.effective_time DESC, l.id DESC))[1] as price_25,
                            (ARRAY_AGG(l.price_30 ORDER BY l.effective_time DESC, l.id DESC))[1] as price_30,
                            COUNT(*) as adjustment_count
                        FROM raw_material_price_adjustment_line l
                        JOIN raw_material_price_adjustment a ON l.adjustment_id = a.id
                        WHERE a.state = 'approved'
                        GROUP BY l.effective_date, a.subsidiary, l.type_id
                    ) pe ON (pe.effective_date = gs.effective_date AND pe.subsidiary = s.subsidiary AND pe.type_id = t.id)
                ),
                groups AS (
                    SELECT 
                        *,
                        COUNT(price_25) OVER (PARTITION BY subsidiary_name, type_id ORDER BY effective_date) as grp_25,
                        COUNT(price_30) OVER (PARTITION BY subsidiary_name, type_id ORDER BY effective_date) as grp_30
                    FROM base
                )
                SELECT
                    ROW_NUMBER() OVER () AS id,
                    effective_date,
                    subsidiary_code AS subsidiary,
                    type_id,
                    company_id,
                    CONCAT(type_name, ' (', COALESCE(subsidiary_code, subsidiary_name), ')') AS type_display_name,
                    -- Carry forward logic using grouping
                    FIRST_VALUE(price_25) OVER (PARTITION BY subsidiary_name, type_id, grp_25 ORDER BY effective_date) AS price_25,
                    FIRST_VALUE(price_30) OVER (PARTITION BY subsidiary_name, type_id, grp_30 ORDER BY effective_date) AS price_30,
                    FIRST_VALUE(price_30) OVER (PARTITION BY subsidiary_name, type_id, grp_30 ORDER BY effective_date) - 
                    FIRST_VALUE(price_25) OVER (PARTITION BY subsidiary_name, type_id, grp_25 ORDER BY effective_date) AS price_spread,
                    adjustment_count
                FROM groups
            )
        """)
