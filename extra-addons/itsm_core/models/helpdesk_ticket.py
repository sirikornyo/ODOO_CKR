# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError
from datetime import datetime, timedelta
import logging

_logger = logging.getLogger(__name__)


class HelpdeskTicketTransfer(models.Model):
    """
    บันทึกประวัติการโอน/มอบหมายงาน Ticket ระหว่างเจ้าหน้าที่
    ใช้เพื่อตรวจสอบว่าใครโอนให้ใคร เมื่อไหร่ และด้วยเหตุผลอะไร
    """
    _name = 'helpdesk.ticket.transfer'
    _description = 'Ticket Transfer Log'
    _order = 'create_date desc'

    ticket_id = fields.Many2one('helpdesk.ticket', string='Ticket', ondelete='cascade', required=True)
    from_user_id = fields.Many2one('res.users', string='โอนจาก', required=True)
    to_user_id = fields.Many2one('res.users', string='โอนให้', required=True)
    transfer_date = fields.Datetime(string='วันที่/เวลาโอน', default=fields.Datetime.now, readonly=True)
    note = fields.Text(string='เหตุผลการโอน')


class HelpdeskTag(models.Model):
    _name = 'helpdesk.tag'
    _description = 'Helpdesk Tag'
    name = fields.Char('Name', required=True)
    color = fields.Integer('Color')


class HelpdeskTicketSpareLine(models.Model):
    _name = 'helpdesk.ticket.spare.line'
    _description = 'Helpdesk Ticket Spare Line'

    ticket_id = fields.Many2one('helpdesk.ticket', string='Ticket', ondelete='cascade')
    spare_id = fields.Many2one('it.spare.item', string='Spare Item', required=True)
    qty = fields.Float(string='Quantity', default=1.0)
    unit_price = fields.Float(string='Unit Price')
    total_price = fields.Float(string='Total Price', compute='_compute_total_price', store=True)

    @api.onchange('spare_id')
    def _onchange_spare_id(self):
        # เมื่อเลือกพาร์ท ให้ดึงราคาล่าสุดมาเลย
        if self.spare_id:
            self.unit_price = self.spare_id.unit_price

    @api.depends('qty', 'unit_price')
    def _compute_total_price(self):
        for record in self:
            record.total_price = record.qty * (record.unit_price or 0.0)


class HelpdeskTicket(models.Model):
    _name = 'helpdesk.ticket'
    _description = 'Helpdesk Ticket'
    _inherit = ['mail.thread']

    name = fields.Char('Subject', required=True, tracking=True)
    description = fields.Text('Description', tracking=True)

    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    user_id = fields.Many2one('res.users', string='Assigned to', tracking=True,
                             domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    partner_id = fields.Many2one('res.partner', string='Customer', tracking=True,
                                domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    partner_email = fields.Char(string='Customer Email')
    tag_ids = fields.Many2many('helpdesk.tag', string='Tags')
    asset_id = fields.Many2one('it.asset', string='IT Asset', tracking=True,
                              domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    ticket_type = fields.Selection([
        ('incident', 'Incident (แจ้งเหตุขัดข้อง)'),
        ('request', 'Service Request (แจ้งขอรับบริการ)')
    ], string='Ticket Type', default='incident', tracking=True)
    problem_type = fields.Selection([
        ('hardware', 'Hardware'),
        ('software', 'Software'),
        ('network', 'Network'),
        ('printer', 'Printer'),
        ('other', 'Other'),
    ], string='Problem Type (Legacy)', tracking=True)
    problem_category_id = fields.Many2one('itsm.problem.category', string='หมวดหมู่ปัญหา', tracking=True)
    priority_level = fields.Selection([
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ], string='Priority Level', default='low', tracking=True)
    state = fields.Selection([
        ('new', 'ใหม่'),
        ('in_progress', 'กำลังดำเนินการ'),
        ('waiting_approval', 'รออนุมัติ'),
        ('waiting_part', 'รออะไหล่ / พักงาน'),
        ('solved', 'แก้ไขแล้ว (รอผู้ใช้ยืนยัน)'),
        ('closed', 'ปิดงานสมบูรณ์'),
        ('cancelled', 'ยกเลิก'),
    ], string='Status', default='new', tracking=True)
    # ===== SLA Timer Fields =====
    # deadline: เวลาสุดท้ายที่กำหนดตาม SLA Policy ของแต่ละ Priority
    deadline = fields.Datetime(
        string='SLA Deadline',
        compute='_compute_deadline',
        store=True,
        help='กำหนดเวลาสุดท้ายที่ต้องแก้ไข Ticket ให้เสร็จตาม SLA Policy'
    )
    # sla_status: สถานะ SLA ปัจจุบัน (เขียว/เหลือง/แดง/เสร็จ)
    sla_status = fields.Selection([
        ('on_time', '🟢 ทันเวลา'),
        ('warning', '🟡 ใกล้ครบกำหนด'),
        ('breach', '🔴 เกินกำหนดแล้ว'),
        ('done', '✅ เสร็จสิ้น'),
    ], string='SLA Status', compute='_compute_sla_status', store=True)
    # sla_elapsed_hours: เวลาที่ผ่านไปนับตั้งแต่สร้าง Ticket (ชั่วโมง)
    sla_elapsed_hours = fields.Float(string='เวลาที่ผ่านไป (ชม.)', compute='_compute_sla_status', store=True)
    # sla_progress: % เวลาที่ใช้ไปจากทั้งหมดที่ SLA กำหนด (>100% = เกิน SLA)
    sla_progress = fields.Float(string='SLA Progress (%)', compute='_compute_sla_status', store=True)
    is_warning_sent = fields.Boolean(string='ส่งแจ้งเตือน SLA แล้ว', default=False)
    pause_time = fields.Datetime(string='เวลาเริ่มพัก SLA', readonly=True)
    accumulated_pause = fields.Float(string='เวลาที่พักรวมไปแล้ว (ชม.)', default=0.0)
    @api.depends('create_date', 'priority_level')
    def _compute_deadline(self):
        """คำนวณ Deadline จาก SLA Policy ที่ตั้งค่าไว้ ถ้าไม่มีใช้ค่า default ตาม Priority"""
        for record in self:
            if not record.create_date or not record.priority_level:
                record.deadline = False
                continue

            # ค้นหา SLA Policy สำหรับ Priority นี้ (ถ้ามีกำหนดไว้)
            policy = self.env['itsm.sla.policy'].search([
                ('priority_level', '=', record.priority_level),
                ('active', '=', True),
            ], limit=1)

            if policy:
                hours = policy.resolution_hours
            else:
                # ค่า Default เมื่อไม่มี SLA Policy กำหนด (ใช้ 1 ชั่วโมงเป็นมาตรฐาน ยกเว้นมีระบุอื่น)
                hours = 1.0

            record.deadline = record.create_date + timedelta(hours=hours)

    @api.depends('create_date', 'deadline', 'state', 'solved_date', 'pause_time', 'accumulated_pause')
    def _compute_sla_status(self):
        """คำนวณ SLA Status, เวลาที่ผ่านไป และ % ของ SLA ที่ใช้ไป"""
        now = fields.Datetime.now()
        for record in self:
            if not record.create_date or not record.deadline:
                record.sla_status = 'on_time'
                record.sla_elapsed_hours = 0.0
                record.sla_progress = 0.0
                continue

            # ถ้าปิด Ticket แล้ว ใช้เวลาปิดแทนเวลาปัจจุบัน
            end_time = record.solved_date if (
                record.state in ('solved', 'closed', 'cancelled') and record.solved_date
            ) else now

            # กรณีพัก SLA (waiting_part) ให้หักลบเวลา pause_time (ใช้เวลาตั้งต้นจาก now)
            if record.state == 'waiting_part' and record.pause_time:
                # เวลาที่ผ่านไปตั้งแต่เริ่มพัก จนถึงปัจจุบัน จะไม่นับใน SLA
                current_pause = (end_time - record.pause_time).total_seconds() / 3600.0
            else:
                current_pause = 0.0

            # ข้ามการคำนวณถ้าเวลายังติดลบ
            elapsed = (end_time - record.create_date).total_seconds() / 3600.0 - record.accumulated_pause - current_pause
            record.sla_elapsed_hours = round(max(elapsed, 0.0), 2)

            total_sla = (record.deadline - record.create_date).total_seconds() / 3600.0
            record.sla_progress = round((record.sla_elapsed_hours / total_sla * 100) if total_sla > 0 else 0.0, 1)

            # กำหนดสถานะ SLA
            if record.state in ('solved', 'closed', 'cancelled'):
                record.sla_status = 'done'
            elif record.state == 'waiting_part':
                record.sla_status = 'on_time' # ตอนรออะไหล่ หรือพักงาน SLA ให้เขียวไปก่อน
            elif end_time > record.deadline:
                record.sla_status = 'breach'
            else:
                # ดึง Warning Threshold จาก SLA Policy
                policy = self.env['itsm.sla.policy'].search([
                    ('priority_level', '=', record.priority_level),
                    ('active', '=', True),
                ], limit=1)
                warn_pct = policy.warning_percent if policy else 80.0
                record.sla_status = 'warning' if record.sla_progress >= warn_pct else 'on_time'

    @api.model
    def _cron_check_sla(self):
        """
        Cron Job รันทุก 15 นาที: คำนวณ SLA Status ใหม่ทุก Ticket ที่ยังเปิดอยู่
        และ Log รายการที่เกิน SLA เพื่อให้ Manager ตรวจสอบ
        """
        tickets = self.search([
            ('state', 'not in', ['solved', 'closed', 'cancelled']),
            ('deadline', '!=', False),
        ])
        tickets._compute_sla_status()
        
        # ค้นหา Ticket ที่เตือน 80% แล้วและยังไม่ได้ส่งแจ้งเตือน
        warning_tickets = tickets.filtered(lambda t: t.sla_status == 'warning' and not t.is_warning_sent)
        for ticket in warning_tickets:
            assigned_to = ticket.user_id.partner_id.id if ticket.user_id else False
            ticket.message_post(
                body="<div class='alert alert-warning'>⚠️ <b>SLA Warning!</b> เวลาในการดำเนินงานเกิน 80% แล้ว (ใช้ไป %s%%) กรุณาเร่งติดตามงานนี้ด่วนครับ</div>" % ticket.sla_progress,
                subject="SLA Warning",
                subtype_xmlid="mail.mt_note",
                partner_ids=[assigned_to] if assigned_to else []
            )
            ticket.is_warning_sent = True

        breach_count = len(tickets.filtered(lambda t: t.sla_status == 'breach'))
        warning_count = len(tickets.filtered(lambda t: t.sla_status == 'warning'))
        _logger.info('SLA Cron: ตรวจสอบ %d Ticket(s) | Breach: %d | Warning: %d',
                     len(tickets), breach_count, warning_count)
    # ===== Checklist Fields =====
    # checklist_ids: รายการขั้นตอนการซ่อมที่แนบกับ Ticket นี้
    checklist_ids = fields.One2many('helpdesk.ticket.checklist', 'ticket_id', string='ขั้นตอนการซ่อม (Checklist)')
    # checklist_count: จำนวนรายการทั้งหมด
    checklist_count = fields.Integer(string='รายการทั้งหมด', compute='_compute_checklist_progress', store=True)
    # checklist_done_count: จำนวนรายการที่ทำเสร็จแล้ว
    checklist_done_count = fields.Integer(string='ทำแล้ว', compute='_compute_checklist_progress', store=True)
    # checklist_progress: % ของรายการที่ทำเสร็จแล้ว
    checklist_progress = fields.Float(string='ความคืบหน้า Checklist (%)', compute='_compute_checklist_progress', store=True)

    @api.depends('checklist_ids', 'checklist_ids.is_done')
    def _compute_checklist_progress(self):
        """คำนวณ % ความคืบหน้าของ Checklist"""
        for record in self:
            total = len(record.checklist_ids)
            done = len(record.checklist_ids.filtered(lambda c: c.is_done))
            record.checklist_count = total
            record.checklist_done_count = done
            record.checklist_progress = round((done / total * 100) if total > 0 else 0.0, 1)

    def action_apply_checklist_template(self, template_id=None):
        """
        นำ Checklist Template มาใช้กับ Ticket นี้
        ถ้าไม่ระบุ template_id ระบบจะค้นหา Template ที่ตรงกับ problem_type อัตโนมัติ
        """
        for record in self:
            if template_id:
                template = self.env['itsm.checklist.template'].browse(template_id)
            else:
                # ค้นหา Template ที่ตรงกับ problem_type ก่อน ถ้าไม่มีใช้ Generic
                template = self.env['itsm.checklist.template'].search([
                    '|',
                    ('problem_type', '=', record.problem_type),
                    ('problem_type', '=', False),
                    ('active', '=', True),
                ], limit=1, order='problem_type desc')

            if template:
                # ลบ Checklist ที่ยังไม่ได้ทำก่อน (ถ้ามี)
                record.checklist_ids.filtered(lambda c: not c.is_done).unlink()
                # สร้างรายการ Checklist ใหม่จาก Template
                for item in template.item_ids:
                    self.env['helpdesk.ticket.checklist'].create({
                        'ticket_id': record.id,
                        'sequence': item.sequence,
                        'name': item.name,
                        'is_required': item.is_required,
                    })
        return True

    # ===== ฟิลด์ส่วนที่เหลือ (คงเดิม) =====
    repair_cost = fields.Float(string='Total Repair Cost', compute='_compute_total_repair_cost', store=True, tracking=True)
    spare_line_ids = fields.One2many('helpdesk.ticket.spare.line', 'ticket_id', string='Used Spare Items')
    other_repair_cost = fields.Float(string='Other Service Cost', default=0.0)

    @api.depends('spare_line_ids.total_price', 'other_repair_cost')
    def _compute_total_repair_cost(self):
        for record in self:
            total_spares = sum(record.spare_line_ids.mapped('total_price'))
            record.repair_cost = total_spares + record.other_repair_cost

    repair_details = fields.Text('Repair Details', tracking=True)
    root_cause_details = fields.Text(string='Root Cause Analysis (RCA)', tracking=True)
    solved_date = fields.Datetime(string='Solved Date', readonly=True)
    time_to_repair = fields.Float(string='MTTR (Hours)', compute='_compute_time_to_repair', store=True)
    approver_id = fields.Many2one('res.users', string='Approver', tracking=True)
    requires_approval = fields.Boolean(string='Requires Approval', compute='_compute_requires_approval', store=True)

    @api.depends('repair_cost')
    def _compute_requires_approval(self):
        for record in self:
            record.requires_approval = record.repair_cost > 1000

    @api.depends('create_date', 'solved_date')
    def _compute_time_to_repair(self):
        for record in self:
            if record.create_date and record.solved_date:
                diff = record.solved_date - record.create_date
                record.time_to_repair = diff.total_seconds() / 3600.0
            else:
                record.time_to_repair = 0.0

    rating = fields.Selection([
        ('1', '1 ดาว'), ('2', '2 ดาว'), ('3', '3 ดาว'), ('4', '4 ดาว'), ('5', '5 ดาว'),
    ], string='Satisfaction Rating', tracking=True)
    rating_comment = fields.Text('Rating Comment', tracking=True)
    attachment_ids = fields.One2many('ir.attachment', 'res_id',
                                    domain=[('res_model', '=', 'helpdesk.ticket')],
                                    string='Attachments')
    transfer_log_ids = fields.One2many('helpdesk.ticket.transfer', 'ticket_id', string='ประวัติการโอนงาน')
    transfer_count = fields.Integer(string='จำนวนครั้งที่โอน', compute='_compute_transfer_count', store=True)

    @api.depends('transfer_log_ids')
    def _compute_transfer_count(self):
        for record in self:
            record.transfer_count = len(record.transfer_log_ids)

    def action_transfer(self, to_user_id, note=''):
        """โอนงานไปยังเจ้าหน้าที่คนใหม่ และบันทึกประวัติ"""
        for record in self:
            from_user = record.user_id
            to_user = self.env['res.users'].browse(to_user_id)
            if not to_user.exists():
                raise UserError('ไม่พบเจ้าหน้าที่ที่ระบุ')
            if to_user.id == from_user.id:
                raise UserError('ไม่สามารถโอนให้ตัวเองได้')
            self.env['helpdesk.ticket.transfer'].create({
                'ticket_id': record.id,
                'from_user_id': from_user.id or self.env.user.id,
                'to_user_id': to_user.id,
                'note': note,
            })
            record.write({'user_id': to_user.id})
            record.message_post(
                body='🔁 <b>โอนงาน</b>: %s → %s<br/>💬 เหตุผล: %s' % (
                    from_user.name or 'ไม่ระบุ', to_user.name, note or 'ไม่ระบุเหตุผล'
                )
            )

    def action_start(self):
        """รับงาน: เปลี่ยนเป็น In Progress และโหลด Checklist Template อัตโนมัติ"""
        for record in self:
            vals = {'state': 'in_progress'}
            if not record.user_id:
                vals['user_id'] = self.env.user.id
            record.write(vals)
            # โหลด Checklist Template อัตโนมัติถ้ายังไม่มีรายการ
            if not record.checklist_ids:
                record.action_apply_checklist_template()

    def action_request_approval(self):
        self.write({'state': 'waiting_approval'})

    def action_approve(self):
        self.write({'state': 'in_progress', 'approver_id': self.env.user.id})

    def action_reject(self):
        self.write({'state': 'in_progress'})

    def action_solve(self):
        """ปิด Ticket: ตรวจสอบ Repair Details, RCA และ Checklist จำเป็นให้ครบก่อน"""
        for record in self:
            if not record.repair_details:
                raise UserError("กรุณาระบุ 'รายละเอียดการซ่อม/แก้ไข' ก่อนบันทึกว่าแก้ไขเสร็จสิ้น")
            if not record.root_cause_details:
                raise UserError("กรุณาระบุ 'สาเหตุที่แท้จริง (RCA)' ก่อนบันทึกว่าแก้ไขเสร็จสิ้น")

            # ตรวจสอบ Checklist ที่จำเป็นต้องทำให้ครบก่อนปิด
            required_pending = record.checklist_ids.filtered(lambda c: c.is_required and not c.is_done)
            if required_pending:
                items = ', '.join(required_pending.mapped('name'))
                raise UserError("กรุณาติ๊ก Checklist จำเป็นให้ครบก่อน:\n• %s" % items.replace(', ', '\n• '))

            # บันทึกการตัดสต็อกเมื่อซ่อมเสร็จ
            for line in record.spare_line_ids:
                if line.spare_id:
                    self.env['it.spare.item.movement'].create({
                        'spare_id': line.spare_id.id,
                        'ticket_id': record.id,
                        'movement_type': 'out',
                        'qty': line.qty,
                        'note': f'Used in Ticket: {record.name}',
                        'state': 'done'  # Auto approve since ticket is solved
                    })
            record.write({'state': 'solved', 'solved_date': fields.Datetime.now()})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset(self):
        self.write({'state': 'new', 'solved_date': False, 'time_to_repair': 0.0})

    def action_waiting_part(self):
        """พักงานเมื่อต้องรออะไหล่ และหยุดนับ SLA"""
        for record in self:
            record.write({
                'state': 'waiting_part',
                'pause_time': fields.Datetime.now()
            })
            record.message_post(body="⏸️ <b>รออะไหล่ / ติดปัจจัยภายนอก</b>: ระบบหยุดพักเวลานับ SLA (KPI) แล้ว")

    def action_resume(self):
        """ดำเนินการงานต่อ และบันทึกเวลาที่ถูกพักเอาไว้เพื่อไปลบออกตอนคำนวณ SLA"""
        for record in self:
            if record.pause_time and record.state == 'waiting_part':
                pause_hours = (fields.Datetime.now() - record.pause_time).total_seconds() / 3600.0
                record.accumulated_pause += pause_hours
            record.write({
                'state': 'in_progress',
                'pause_time': False
            })
            record.message_post(body="▶️ <b>ดำเนินการต่อ</b>: เริ่มการนับเวลา SLA (KPI) อีกครั้ง")

    def action_close(self):
        """ให้สิทธิ์กรณี User หรือ Admin กดยืนยันปิดงานเรียบร้อย"""
        for record in self:
            record.write({'state': 'closed'})
            record.message_post(body="✅ <b>ปิดงานสมบูรณ์</b>: ผู้ใช้งานได้รับการแก้ไขปัญหาเสร็จสมบูรณ์เรียบร้อยแล้ว")
