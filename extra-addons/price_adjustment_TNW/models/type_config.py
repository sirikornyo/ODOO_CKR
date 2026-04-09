from odoo import models, fields, api

class RawMaterialType(models.Model):
    _name = 'raw.material.type'
    _description = 'Raw Material Type'
    _order = 'name'

    name = fields.Char(string='Type Name', required=True)
    code = fields.Char(string='Code', required=True, help="Short code for internal reference/sequences")
    description = fields.Text(string='Description')
    active = fields.Boolean(string='Active', default=True)

    major_group = fields.Selection([
        ('rai', 'มันไร่'),
        ('lan', 'มันลาน')
    ], string='กลุ่มหลัก', default='rai')

    table_category = fields.Selection([
        ('normal', 'ตารางราคาปกติ'),
        ('special', 'ตารางราคาพิเศษ'),
        ('total', 'ตารางราคารวม')
    ], string='ประเภทตาราง', default='normal')

    sub_condition = fields.Selection([
        ('none', 'ปกติ'),
        ('qty', 'ปริมาณ'),
        ('quality', 'คุณภาพ'),
        ('qty_quality', 'ปริมาณ และคุณภาพ'),
        ('distance', 'ทางไกล'),
        ('adhoc', 'เฉพาะกิจ')
    ], string='เงื่อนไขย่อย', default='none')

    @api.model
    def _fix_thai_names(self):
        # Map code -> New Thai Name
        mapping = {
            'farmer': 'เกษตรกร',
            'special_farmer': 'เกษตรกรพิเศษ',
            'cassava_field': 'ลานมัน',
            'special_field': 'ลานมันพิเศษ',
        }
        for code, name in mapping.items():
            t = self.search([('code', '=', code)], limit=1)
            if t:
                t.name = name
