from odoo import models, fields, api
import pytz

class PriceTable(models.Model):
    _name = 'raw.material.price.table'
    _description = 'Cassava Price Table'
    # เรียงลำดับตามวันที่เริ่มมีผลล่าสุดขึ้นก่อน เพื่อให้ดูย้อนหลังได้ง่าย
    _order = 'date_start desc, min_starch asc'

    name = fields.Char(string='Name', compute='_compute_name')
    min_starch = fields.Float(string='Min Starch %', required=True)
    max_starch = fields.Float(string='Max Starch %', required=True)
    
    @api.model
    def _default_subsidiary(self):
        return self.env.company.name

    subsidiary = fields.Char(string='Subsidiary', required=True, default=_default_subsidiary, readonly=True)
    
    type_id = fields.Many2one('raw.material.type', string='Type', required=True)
    
    adjustment_id = fields.Many2one('raw.material.price.adjustment', string='Document', ondelete='cascade')
    company_id = fields.Many2one('res.company', string='Company', related='adjustment_id.company_id', store=True, index=True)

    target_type = fields.Selection([
        ('all', 'ผู้ขายทั้งหมด (All)'),
        ('individual', 'ระบุชื่อผู้ขาย (Specific Vendors)'),
        ('group', 'ระบุกลุ่มผู้ขาย (Vendor Groups)')
    ], string='เป้าหมาย', default='all')
    vendor_ids = fields.Many2many('raw.material.vendor', 'price_table_rm_vendor_rel', 'price_id', 'vendor_id', string='เฉพาะผู้ขาย')
    vendor_group_ids = fields.Many2many('res.partner.category', 'price_table_category_rel', 'price_id', 'category_id', string='เฉพาะกลุ่มผู้ขาย')

    price = fields.Float(string='Price (Baht/kg)', required=True)
    date_start = fields.Datetime(string='Start Date', default=fields.Datetime.now)
    date_end = fields.Date(string='End Date')
    active = fields.Boolean(default=True)

    start_time = fields.Char(string='Time', compute='_compute_start_time')

    @api.depends('date_start')
    def _compute_start_time(self):
        for record in self:
            if record.date_start:
                # Force conversion to Asia/Bangkok or user's timezone
                tz_name = self.env.user.tz or 'Asia/Bangkok'
                user_tz = pytz.timezone(tz_name)
                # Ensure date_start is UTC (it should be from DB)
                date_start_utc = pytz.utc.localize(record.date_start)
                # Convert to Target TZ
                date_start_tz = date_start_utc.astimezone(user_tz)
                record.start_time = date_start_tz.strftime('%H:%M:%S')
            else:
                record.start_time = ''
    
    def _compute_name(self):
        for record in self:
            record.name = f"{record.min_starch}% - {record.max_starch}% : {record.price} Baht"

    @api.model
    def get_vendor_price(self, subsidiary, vendor_id, starch_percent=0.0, target_datetime=None):
        """
        Central logic for NetSuite/Scale to resolve correct price:
        Rules:
        1. Default to 'normal' table based on Vendor Category (Rai/Lan).
        2. Check for matching active 'special' or 'total' tables where vendor is targeted.
        3. Fallback to latest INTERNAL ID (date_start desc, id desc) of the resolved table.
        """
        if not target_datetime:
            target_datetime = fields.Datetime.now()
            
        vendor = self.env['raw.material.vendor'].browse(vendor_id)
        if not vendor.exists():
            return 0.0
            
        # 1. Determine Major Group based on vendor type
        major_group = 'rai' # default
        v_type_code = vendor.type_id.name or ''
        if 'ลาน' in v_type_code:
            major_group = 'lan'
            
        # Get all relevant Types for this major group
        types = self.env['raw.material.type'].search([
            ('active', '=', True),
            ('major_group', '=', major_group)
        ])
        
        normal_type = types.filtered(lambda t: t.table_category == 'normal')[:1]
        special_types = types.filtered(lambda t: t.table_category in ['special', 'total'])
        
        chosen_type_id = None
        
        # 2. Check Special/Total tables for this vendor
        for stype in special_types:
            domain = [
                ('subsidiary', '=', subsidiary),
                ('type_id', '=', stype.id),
                ('active', '=', True),
                ('date_start', '<=', target_datetime)
            ]
            latest_rec = self.search(domain, order='date_start desc, id desc', limit=1)
            
            if latest_rec:
                # Does this record target the vendor?
                domain_exact = [
                    ('subsidiary', '=', subsidiary),
                    ('type_id', '=', stype.id),
                    ('active', '=', True),
                    ('date_start', '=', latest_rec.date_start)
                ]
                exact_recs = self.search(domain_exact)
                if exact_recs:
                    first_exact = exact_recs[0]
                    # Check vendor inclusion
                    if first_exact.target_type == 'individual' and vendor.id in first_exact.vendor_ids.ids:
                        chosen_type_id = stype.id
                        break
                    elif first_exact.target_type == 'group' and vendor.category_id.ids: # Ensure intersection with group_ids
                        vendor_cat_ids = vendor.category_id.ids
                        if any(gid in vendor_cat_ids for gid in first_exact.vendor_group_ids.ids):
                            chosen_type_id = stype.id
                            break
                            
        # 3. Fallback to normal table if no special/total found
        if not chosen_type_id and normal_type:
            chosen_type_id = normal_type.id
            
        if not chosen_type_id:
            return 0.0

        # Query final price from the chosen table type using latest ID logic
        final_domain = [
            ('subsidiary', '=', subsidiary),
            ('type_id', '=', chosen_type_id),
            ('active', '=', True),
            ('date_start', '<=', target_datetime),
            ('min_starch', '<=', starch_percent),
            ('max_starch', '>=', starch_percent)
        ]
        
        final_rec = self.search(final_domain, order='date_start desc, create_date desc, id desc', limit=1)
        return final_rec.price if final_rec else 0.0
