from odoo import models, fields, api, _
from odoo.exceptions import UserError

class RawMaterialVendorType(models.Model):
    _name = 'raw.material.vendor.type'
    _description = 'Raw Material Vendor Type'
    _order = 'name'

    name = fields.Char(string='Name', required=True, translate=True)
    active = fields.Boolean(default=True)

class RawMaterialVendorCondition(models.Model):
    _name = 'raw.material.vendor.condition'
    _description = 'Raw Material Vendor Condition'
    _order = 'name'

    name = fields.Char(string='Name', required=True, translate=True)
    code = fields.Char(string='Technical Code', help="Used for highlighting logic (e.g. normal, distance, quality)")
    active = fields.Boolean(default=True)

class RawMaterialVendorTarget(models.Model):
    _name = 'raw.material.vendor.target'
    _description = 'Vendor Targets per Company'
    _order = 'company_id'

    vendor_id = fields.Many2one('raw.material.vendor', string='ผู้ขาย', required=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', string='บริษัท', required=True, default=lambda self: self.env.company)
    target_monthly_quantity = fields.Float(string='เป้าหมายปริมาณ (ตัน/เดือน)', help="เป้าหมายที่ตั้งไว้ต่อเดือนสำหรับบริษัทนี้")
    target_starch_percent = fields.Float(string='เป้าหมายเชื้อแป้ง (%)', default=30.0, help="เป้าหมายเกณฑ์คุณภาพสำหรับบริษัทนี้")

    _sql_constraints = [
        ('vendor_company_unique', 'unique(vendor_id, company_id)', 'ต้องมีเป้าหมายเพียงรายการเดียวต่อผู้ขายและบริษัท!')
    ]

class RawMaterialVendor(models.Model):
    _name = 'raw.material.vendor'
    _description = 'Raw Material Vendor'
    _order = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', required=True, index=True, tracking=True)
    vendor_code = fields.Char(string='รหัสผู้ขาย', help="รหัสผู้ขายขึ้นต้นด้วย V-", tracking=True)
    
    type_id = fields.Many2one('raw.material.vendor.type', string='ประเภทผู้ขาย', tracking=True)
    condition_id = fields.Many2one('raw.material.vendor.condition', string='กลุ่มเงื่อนไขข้อมูล (Group)', tracking=True)
    category_id = fields.Many2many('res.partner.category', string='Tags', tracking=True)

    # ฟิลด์สำหรับตั้งเป้าหมายรายเดือน (Monthly Targets)
    target_ids = fields.One2many('raw.material.vendor.target', 'vendor_id', string='เป้าหมายแยกตามบริษัท')
    
    # Deprecated fields: maintain for safety but use target_ids instead
    target_monthly_quantity = fields.Float(string='เป้าหมายปริมาณรวม (ตัน/เดือน)', help="เป้าหมายรวมทุกบริษัท (ใช้เป็นค่าเริ่มต้น)")
    target_starch_percent = fields.Float(string='เป้าหมายเชื้อแป้งรวม (%)', default=30.0)

    phone = fields.Char(string='Phone')
    mobile = fields.Char(string='Mobile')
    email = fields.Char(string='Email')
    street = fields.Char(string='Street')
    active = fields.Boolean(default=True)

    average_score = fields.Float(string='คะแนนเฉลี่ย', compute='_compute_average_evaluation', store=True)
    average_grade = fields.Char(string='เกรดเฉลี่ย', compute='_compute_average_evaluation', store=True)

    @api.depends('name') # Temporary depend for migration/test
    def _compute_average_evaluation(self):
        for vendor in self:
            evaluations = self.env['raw.material.vendor.evaluation'].search([('vendor_id', '=', vendor.id)])
            if evaluations:
                valid_scores = [e.total_score for e in evaluations if e.total_max_score > 0]
                if valid_scores:
                    avg_score = sum(valid_scores) / len(valid_scores)
                    vendor.average_score = avg_score
                    if avg_score >= 95: vendor.average_grade = 'A+'
                    elif avg_score >= 85: vendor.average_grade = 'A-'
                    elif avg_score >= 80: vendor.average_grade = 'B+'
                    elif avg_score >= 70: vendor.average_grade = 'B-'
                    elif avg_score >= 65: vendor.average_grade = 'C+'
                    elif avg_score >= 60: vendor.average_grade = 'C-'
                    elif avg_score >= 55: vendor.average_grade = 'D+'
                    elif avg_score >= 50: vendor.average_grade = 'D-'
                    else: vendor.average_grade = 'F'
                else:
                    vendor.average_score = 0.0
                    vendor.average_grade = '-'
            else:
                vendor.average_score = 0.0
                vendor.average_grade = '-'

    @api.model
    def create(self, vals):
        # สร้าง Vendor Code อัตโนมัติถ้าไม่มีรหัส
        if not vals.get('vendor_code'):
            sequence = self.env['ir.sequence'].next_by_code('res.partner.vendor.code')
            if sequence:
                vals['vendor_code'] = sequence
        
        # ตรวจสอบว่าถ้ากรอกเองต้องขึ้นต้นด้วย V-
        if vals.get('vendor_code') and not vals.get('vendor_code').startswith('V-'):
            vals['vendor_code'] = 'V-' + vals.get('vendor_code')
            
        return super(RawMaterialVendor, self).create(vals)

    def write(self, vals):
        # ตรวจสอบรหัสถ้ามีการแก้ไข
        if vals.get('vendor_code') and not vals.get('vendor_code').startswith('V-'):
            vals['vendor_code'] = 'V-' + vals.get('vendor_code')
        return super(RawMaterialVendor, self).write(vals)

    _sql_constraints = [
        ('vendor_code_uniq', 'unique(vendor_code)', 'The Vendor Code must be unique!')
    ]
