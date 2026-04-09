# -*- coding: utf-8 -*-
from odoo import models, fields, api

class ITSpareItemMovement(models.Model):
    _name = 'it.spare.item.movement'
    _description = 'Spare Item Movement Log'
    _inherit = ['mail.thread']
    _order = 'create_date desc'

    spare_id = fields.Many2one('it.spare.item', string='Spare Item', required=True, ondelete='cascade')
    ticket_id = fields.Many2one('helpdesk.ticket', string='Related Ticket', ondelete='set null')
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    movement_type = fields.Selection([
        ('in', 'IN (รับเข้า)'),
        ('out', 'OUT (จ่ายออก)'),
        ('adj', 'ADJUST (ปรับปรุง)')
    ], string='Type', required=True, tracking=True)
    qty = fields.Float(string='Quantity', required=True)
    note = fields.Char(string='Note')
    date = fields.Datetime(string='Date', default=fields.Datetime.now)
    user_id = fields.Many2one('res.users', string='Executed By', default=lambda self: self.env.user)
    state = fields.Selection([
        ('draft', 'Draft (แบบร่าง)'),
        ('pending', 'Waiting Approval (รออนุมัติ)'),
        ('approved', 'Approved (อนุมัติแล้ว)'),
        ('done', 'Done (เสร็จสิ้น)'),
        ('rejected', 'Rejected (ปฏิเสธ)')
    ], string='Status', default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        return records

    def action_request_approval(self):
        self.write({'state': 'pending'})

    def action_approve(self):
        self.write({'state': 'approved'})

    def action_done(self):
        self.write({'state': 'done'})

    def action_reject(self):
        self.write({'state': 'rejected'})

    def action_draft(self):
        self.write({'state': 'draft'})


class ITSpareItem(models.Model):
    _name = 'it.spare.item'
    _description = 'IT Spare Item Stock'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(string='Item Name', required=True, tracking=True)
    # ชื่อรายการอะไหล่ / อุปกรณ์
    
    code = fields.Char(string='Part Number / SKU', tracking=True)
    # รหัสสินค้า หรือ Part Number
    
    vendor_id = fields.Many2one('res.partner', string='Vendor (ผู้จำหน่าย)')
    # ผู้จำหน่าย (เชื่อมโยงเพื่อความสะดวกในการสั่งซื้อ)
    
    category_id = fields.Many2one('it.asset.category', string='Category')
    # หมวดหมู่ (เชื่อมกับหมวดหมู่สินทรัพย์ที่มีอยู่)

    qty_available = fields.Float(string='Available Quantity', compute='_compute_qty_available', store=True, tracking=True)
    # จำนวนที่พร้อมใช้งานในสต็อก (คำนวณอัตโนมัติจากรายการเคลื่อนไหว)

    @api.depends('movement_ids', 'movement_ids.qty', 'movement_ids.movement_type', 'movement_ids.state')
    def _compute_qty_available(self):
        for record in self:
            total = 0.0
            # นับเฉพาะรายการเคลื่อนไหวที่ 'เสร็จสิ้น' แล้ว (Workflow Approval)
            for move in record.movement_ids.filtered(lambda m: m.state == 'done'):
                if move.movement_type == 'in':
                    total += move.qty
                elif move.movement_type in ['out', 'adj']:
                    total -= move.qty
            record.qty_available = total
    
    qty_min = fields.Float(string='Minimum Quantity', default=1.0)
    # จำนวนขั้นต่ำที่ต้องแจ้งซื้อ
    
    unit_price = fields.Float(string='Unit Price', default=0.0)
    # ราคาต่อหน่วย

    inventory_value = fields.Float(string='Inventory Value', compute='_compute_inventory_value', store=True)
    # มูลค่าสต็อกรวม (คำนวณจาก จำนวน x ราคาต่อหน่วย)

    @api.depends('qty_available', 'unit_price')
    def _compute_inventory_value(self):
        for record in self:
            record.inventory_value = record.qty_available * record.unit_price

    movement_ids = fields.One2many('it.spare.item.movement', 'spare_id', string='Stock Movements')
    # ประวัติการเข้า-ออกสต็อก

    description = fields.Text(string='Description')
    # รายละเอียดเพิ่มเติม

    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    # บริษัท

    def _compute_display_name(self):
        # ปรับการแสดงผลชื่อตามสไตล์ Odoo 18 โดยแสดงจำนวนคงเหลือประกอบด้วย
        # Adjust name display in Odoo 18 style to show available quantity
        for record in self:
            name = f"[{record.code}] {record.name} (คงเหลือ: {record.qty_available})" if record.code else f"{record.name} (คงเหลือ: {record.qty_available})"
            record.display_name = name
