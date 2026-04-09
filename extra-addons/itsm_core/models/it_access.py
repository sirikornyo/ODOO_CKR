# -*- coding: utf-8 -*-
from odoo import models, fields, api

class ITAccessCategory(models.Model):
    _name = 'it.access.category'
    _description = 'IT Access Category'
    _order = 'sequence, name'

    name = fields.Char(string='Category Name', required=True, translate=True)
    code = fields.Char(string='Code', help="Internal code used for reference")
    sequence = fields.Integer(string='Sequence', default=10)
    note = fields.Text(string='Note')

    _sql_constraints = [
        ('name_unique', 'unique(name)', 'Category name must be unique!')
    ]

class ITAccessType(models.Model):
    _name = 'it.access.type'
    _description = 'IT Access Type'
    _order = 'name'

    name = fields.Char(string='Name', required=True)
    category_id = fields.Many2one('it.access.category', string='Category', required=True)
    note = fields.Text(string='Note')

class ITUserAccess(models.Model):
    _name = 'it.user.access'
    _description = 'IT User Access Permission'
    _inherit = ['mail.thread']
    _order = 'create_date desc'

    user_id = fields.Many2one('res.users', string='Employee/User', required=True, tracking=True)
    access_line_ids = fields.One2many('it.user.access.line', 'access_id', string='Access Items')
    
    status = fields.Selection([
        ('granted', 'Granted (อนุญาตแล้ว)'),
        ('pending', 'Pending (รอการจัดสรร)'),
        ('revoked', 'Revoked (ระงับสิทธิ์)'),
    ], string='Status', default='granted', tracking=True)
    
    granted_date = fields.Date(string='Granted Date', default=fields.Date.today, tracking=True)
    expiry_date = fields.Date(string='Expiry Date', tracking=True)
    
    asset_id = fields.Many2one('it.asset', string='Related Hardware (Hardware ที่ระบุสิทธิ์)', 
                              help="กรณีเป็นโปรแกรมที่ลงเฉพาะเครื่อง หรือไดร์ที่แมปเฉพาะเครื่อง")
    
    note = fields.Text(string='Note/Reference')
    
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('user_id', 'access_line_ids.access_type_id')
    def _compute_display_name(self):
        for record in self:
            if record.user_id and record.access_line_ids:
                names = ', '.join(record.access_line_ids.mapped('access_type_id.name'))
                record.display_name = f"{record.user_id.name} - {names[:50]}{'...' if len(names) > 50 else ''}"
            else:
                record.display_name = record.user_id.name or "New"

class ITUserAccessLine(models.Model):
    _name = 'it.user.access.line'
    _description = 'IT User Access Line item'

    access_id = fields.Many2one('it.user.access', string='Access Reference', ondelete='cascade')
    access_type_id = fields.Many2one('it.access.type', string='Access / Software', required=True)
    category_id = fields.Many2one('it.access.category', related='access_type_id.category_id', string='Category', store=True)
    note = fields.Char(string='Note/Remark')
