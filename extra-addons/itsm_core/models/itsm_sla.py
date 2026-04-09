# -*- coding: utf-8 -*-
from odoo import models, fields, api
from datetime import timedelta
import logging

_logger = logging.getLogger(__name__)


class ItsmSlaPolicy(models.Model):
    """
    กำหนดนโยบาย SLA (Service Level Agreement) สำหรับแต่ละระดับ Priority
    เช่น Critical ต้องแก้ไขภายใน 2 ชั่วโมง, High ภายใน 4 ชั่วโมง เป็นต้น
    """
    _name = 'itsm.sla.policy'
    _description = 'SLA Policy'
    _order = 'priority_level'

    name = fields.Char(string='ชื่อนโยบาย SLA', required=True)
    # ชื่อที่ใช้อ้างอิงในระบบ

    priority_level = fields.Selection([
        ('low', 'Low (ทั่วไป)'),
        ('medium', 'Medium (ปานกลาง)'),
        ('high', 'High (สำคัญ)'),
        ('critical', 'Critical (วิกฤต)'),
    ], string='ระดับ Priority', required=True)
    # ระดับความสำคัญที่นโยบายนี้ใช้กับ

    response_hours = fields.Float(string='เวลาตอบสนอง (ชั่วโมง)', default=1.0,
                                  help='เวลาที่ต้องรับงานหลังจากสร้าง Ticket')
    # เวลาที่เจ้าหน้าที่ต้องรับงาน (ชั่วโมง)

    resolution_hours = fields.Float(string='เวลาแก้ไข (ชั่วโมง)', default=4.0,
                                    help='เวลาที่ต้องแก้ไขปัญหาให้เสร็จสิ้น')
    # เวลาที่ต้องแก้ไขปัญหาให้เสร็จ (ชั่วโมง)

    warning_percent = fields.Float(string='เตือนเมื่อเหลือ (%)', default=80.0,
                                   help='แสดง Warning เมื่อเวลาผ่านไปถึง % นี้')
    # เตือนเมื่อเวลาผ่านไปเท่าไหร่ (% ของ resolution_hours)

    active = fields.Boolean(string='ใช้งาน', default=True)
    # เปิด/ปิดการใช้งานนโยบายนี้

    _sql_constraints = [
        ('unique_priority', 'UNIQUE(priority_level)',
         'แต่ละระดับ Priority ต้องมีนโยบาย SLA เพียงนโยบายเดียว')
    ]


class ItsmSlaChecklistTemplate(models.Model):
    """
    Template ขั้นตอนการซ่อม (Checklist) แบ่งตามประเภทปัญหา
    ช่าง IT สามารถสร้าง Template แล้วนำไปใช้กับ Ticket อัตโนมัติ
    """
    _name = 'itsm.checklist.template'
    _description = 'Repair Checklist Template'
    _order = 'problem_type, sequence'

    name = fields.Char(string='ชื่อ Template', required=True)
    # ชื่อ Template เช่น "ขั้นตอนซ่อม Hardware"

    problem_type = fields.Selection([
        ('hardware', 'Hardware'),
        ('software', 'Software'),
        ('network', 'Network'),
        ('printer', 'Printer'),
        ('other', 'Other'),
    ], string='ประเภทปัญหา')
    # ใช้กับ Ticket ประเภทปัญหาอะไร (ถ้าว่างหมายถึงทุกประเภท)

    active = fields.Boolean(string='ใช้งาน', default=True)
    sequence = fields.Integer(string='ลำดับ', default=10)
    item_ids = fields.One2many('itsm.checklist.template.item', 'template_id', string='รายการขั้นตอน')
    # รายการขั้นตอนย่อยทั้งหมดใน Template นี้


class ItsmChecklistTemplateItem(models.Model):
    """
    รายการขั้นตอนย่อยใน Template (แต่ละขั้นตอนที่ต้องทำ)
    """
    _name = 'itsm.checklist.template.item'
    _description = 'Checklist Template Item'
    _order = 'sequence'

    template_id = fields.Many2one('itsm.checklist.template', string='Template', ondelete='cascade', required=True)
    sequence = fields.Integer(string='ลำดับ', default=10)
    # ลำดับการแสดงผล

    name = fields.Char(string='รายการที่ต้องทำ', required=True)
    # คำอธิบายขั้นตอน เช่น "ตรวจสอบสาย Power"

    is_required = fields.Boolean(string='จำเป็นต้องทำ', default=True)
    # ต้องทำก่อนปิด Ticket หรือไม่


class HelpdeskTicketChecklist(models.Model):
    """
    รายการ Checklist ที่แนบกับ Ticket จริงๆ
    สร้างจาก Template อัตโนมัติเมื่อสร้าง Ticket หรือเพิ่มเองก็ได้
    """
    _name = 'helpdesk.ticket.checklist'
    _description = 'Ticket Repair Checklist'
    _order = 'sequence, id'

    ticket_id = fields.Many2one('helpdesk.ticket', string='Ticket', ondelete='cascade', required=True)
    sequence = fields.Integer(string='ลำดับ', default=10)
    # ลำดับการแสดงผล

    name = fields.Char(string='รายการที่ต้องทำ', required=True)
    # คำอธิบายขั้นตอน

    is_required = fields.Boolean(string='จำเป็น', default=True)
    # ต้องทำก่อนปิด Ticket

    is_done = fields.Boolean(string='ทำแล้ว', default=False)
    # ช่างไอทีติ๊กว่าทำเสร็จแล้ว

    done_date = fields.Datetime(string='วันที่/เวลาที่ทำ', readonly=True)
    # วันเวลาที่ติ๊กว่าทำเสร็จ

    done_by = fields.Many2one('res.users', string='ทำโดย', readonly=True)
    # ผู้ที่ติ๊กว่าทำเสร็จ

    note = fields.Char(string='หมายเหตุ')
    # บันทึกเพิ่มเติม

    @api.onchange('is_done')
    def _onchange_is_done(self):
        """บันทึกเวลาและผู้ดำเนินการเมื่อติ๊กว่าทำเสร็จ"""
        if self.is_done:
            self.done_date = fields.Datetime.now()
            self.done_by = self.env.user
        else:
            self.done_date = False
            self.done_by = False
