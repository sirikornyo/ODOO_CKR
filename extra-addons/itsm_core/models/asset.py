import base64
from odoo import models, fields, api
from datetime import date
from dateutil.relativedelta import relativedelta

class ITAssetHistory(models.Model):
    _name = 'it.asset.history'
    _description = 'IT Asset History'
    _order = 'create_date desc'

    asset_id = fields.Many2one('it.asset', string='Asset', required=True, ondelete='cascade')
    date = fields.Datetime(string='Date', default=fields.Datetime.now)
    user_id = fields.Many2one('res.users', string='Changed By', default=lambda self: self.env.user)
    
    old_location_id = fields.Many2one('it.asset.location', string='Old Location')
    new_location_id = fields.Many2one('it.asset.location', string='New Location')
    
    old_user_id = fields.Many2one('res.users', string='Old Assigned User')
    new_user_id = fields.Many2one('res.users', string='New Assigned User')
    
    note = fields.Char(string='Change Note')
    


class ITAsset(models.Model):
    _name = 'it.asset'
    _description = 'IT Asset'
    _inherit = ['mail.thread']
    # สินทรัพย์ IT มีการติดตามประวัติ (mail.thread) ตามที่ระบุ

    name = fields.Char(string='Name', required=True, tracking=True)
    # ชื่อของสินทรัพย์ IT
    asset_code = fields.Char(string='Asset Code', tracking=True)
    # รหัสของสินทรัพย์
    serial_number = fields.Char(string='Serial Number', tracking=True)
    # หมายเลขซีเรียลจากผู้ผลิต
    device_code = fields.Char(string='Device Code', tracking=True)
    # รหัสอุปกรณ์
    category_id = fields.Many2one('it.asset.category', string='Category', tracking=True)
    # หมวดหมู่ของสินทรัพย์
    location_id = fields.Many2one('it.asset.location', string='Location', tracking=True)
    # สถานที่ตั้งของสินทรัพย์

    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    # บริษัทที่ครอบครองสินทรัพย์

    user_id = fields.Many2one('res.users', string='Assigned User', tracking=True, 
                             domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    # ผู้ใช้งานที่รับชอบสินทรัพย์ชิ้นนี้ (กรองตามบริษัท)

    department_id = fields.Many2one('hr.department', string='Department', tracking=True,
                                   domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    # แผนกที่สินทรัพย์นี้สังกัด (กรองตามบริษัท)

    purchase_date = fields.Date(string='Purchase Date', tracking=True)
    # วันที่จัดซื้อ
    warranty_expire = fields.Date(string='Warranty Expire', tracking=True)
    # วันที่หมดอายุการรับประกัน
    status = fields.Selection([
        ('in_use', 'In Use'),
        ('spare', 'Spare'),
        ('repair', 'Repair'),
        ('retired', 'Retired'),
    ], string='Status', default='in_use', tracking=True)
    # สถานะของสินทรัพย์ (In Use: ใช้งานอยู่, Spare: สำรอง, Repair: ส่งซ่อม, Retired: ปลดระวาง)
    image_1920 = fields.Image(string='Image', max_width=1920, max_height=1920)
    # รูปภาพของสินทรัพย์
    
    ticket_ids = fields.One2many('helpdesk.ticket', 'asset_id', string='Repair History')
    # ประวัติการแจ้งซ่อม (ความสัมพันธ์กับ Ticket)

    # 1. Asset Management Additions
    
    # Financial Details (ข้อมูลการจัดซื้อ)
    vendor_id = fields.Many2one('res.partner', string='Vendor (ผู้ขาย)')
    purchase_price = fields.Float(string='Purchase Price (ราคาทุน)', tracking=True)
    invoice_ref = fields.Char(string='Invoice Reference (เลขอ้างอิงใบเสร็จ)', tracking=True)
    warranty_document = fields.Binary(string='Warranty Document (เอกสารรับประกัน)')
    
    # Software License Tracking (ติดตามลิขสิทธิ์ซอฟต์แวร์)
    asset_type = fields.Selection([
        ('hardware', 'Hardware (ฮาร์ดแวร์)'),
        ('software', 'Software (ซอฟต์แวร์)')
    ], string='Asset Type (ประเภท)', default='hardware', tracking=True)
    license_seats = fields.Integer(string='License Seats (จำนวนสิทธิ์อ้างอิง)', default=1)
    license_key = fields.Char(string='License Key (รหัสลิขสิทธิ์)', tracking=True)
    
    # Reporting: Asset Depreciation (การเสื่อมสภาพของอุปกรณ์)
    depreciation_method = fields.Selection([
        ('straight_line', 'Straight Line (เส้นตรง)'),
    ], string='Depreciation Method', default='straight_line')
    salvage_value = fields.Float(string='Salvage Value (ซากมูลค่าคงเหลือ)', default=0.0)
    useful_life_years = fields.Integer(string='Useful Life (อายุการใช้งาน/ปี)', default=3)
    current_value = fields.Float(string='Current Value (มูลค่าปัจจุบัน)', compute='_compute_current_value', store=False)
    
    # Asset History Logic (ประวัติการเปลี่ยนแปลง)
    history_ids = fields.One2many('it.asset.history', 'asset_id', string='Movement History')
    
    note = fields.Text(string='Note')
    # หมายเหตุเพิ่มเติม

    portal_url = fields.Char(string='Portal URL', compute='_compute_portal_url')
    # URL สำหรับเปิดหน้าพอร์ทัลของสินทรัพย์ชิ้นนี้ (ใช้สำหรับสร้าง QR Code)
    
    qr_code_image = fields.Binary(string='QR Code Image', compute='_compute_qr_code_image')
    # รูปภาพ QR Code สำหรับติดตัวทรัพย์สิน

    def _compute_portal_url(self):
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        for record in self:
            record.portal_url = f"{base_url}/it/asset/{record.id}"

    def _compute_qr_code_image(self):
        for record in self:
            if record.portal_url:
                # ใช้ Odoo barcode generator ในตัวเพื่อสร้าง QR Code
                # Use standard Odoo barcode generation API
                barcode_bytes = self.env['ir.actions.report'].barcode('QR', record.portal_url, width=256, height=256)
                record.qr_code_image = base64.b64encode(barcode_bytes)
            else:
                record.qr_code_image = False

    @api.depends('purchase_price', 'salvage_value', 'useful_life_years', 'purchase_date')
    def _compute_current_value(self):
        # คำนวณมูลค่าปัจจบันแบบเส้นตรง (Straight Line)
        today = date.today()
        for record in self:
            if record.purchase_price and record.useful_life_years > 0 and record.purchase_date:
                months_used = (today.year - record.purchase_date.year) * 12 + today.month - record.purchase_date.month
                total_months = record.useful_life_years * 12
                
                if months_used >= total_months:
                    record.current_value = record.salvage_value
                elif months_used <= 0:
                    record.current_value = record.purchase_price
                else:
                    depreciation_per_month = (record.purchase_price - record.salvage_value) / total_months
                    record.current_value = max(record.salvage_value, record.purchase_price - (depreciation_per_month * months_used))
            else:
                record.current_value = record.purchase_price

    def write(self, vals):
        # สร้าง Audit Trail ก่อนที่จะแก้ไขค่า Location หรือ User
        # Create history record before location or user change
        for record in self:
            history_vals = {}
            create_history = False
            
            if 'location_id' in vals and vals['location_id'] != record.location_id.id:
                history_vals['old_location_id'] = record.location_id.id
                history_vals['new_location_id'] = vals['location_id']
                history_vals['note'] = 'Location Changed'
                create_history = True
                
            if 'user_id' in vals and vals['user_id'] != record.user_id.id:
                history_vals['old_user_id'] = record.user_id.id
                history_vals['new_user_id'] = vals['user_id']
                history_vals['note'] = 'User Assigned Changed' if not history_vals.get('note') else 'Location and User Changed'
                create_history = True
                
            if create_history:
                history_vals['asset_id'] = record.id
                self.env['it.asset.history'].create(history_vals)
                
        return super().write(vals)

