# -*- coding: utf-8 -*-
from odoo import models, fields

class ITAssetCategory(models.Model):
    _name = 'it.asset.category'
    _description = 'IT Asset Category'
    # หมวดหมู่ของสินทรัพย์ IT

    name = fields.Char(string='Name', required=True)
    # ชื่อหมวดหมู่

    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    # บริษัทที่จัดทำรายการหมวดหมู่

class ITSMProblemCategory(models.Model):
    _name = 'itsm.problem.category'
    _description = 'ITSM Problem Category'
    _order = 'sequence, id'

    name = fields.Char(string='หมวดหมู่ปัญหา', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(default=True)

class ITSMIssueDetail(models.Model):
    _name = 'itsm.issue.detail'
    _description = 'ITSM Issue Detail Options'
    _order = 'sequence, id'

    name = fields.Char(string='Problem Details / รายละเอียดปัญหา', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(default=True)
    
    problem_type = fields.Selection([
        ('hardware', 'Hardware (อุปกรณ์)'),
        ('software', 'Software (โปรแกรม)'),
        ('network', 'Network (เครือข่าย)'),
        ('printer', 'Printer (เครื่องพิมพ์)'),
        ('other', 'Other (อื่นๆ)'),
    ], string='ประเภทปัญหา (Legacy)', default='other', required=False)
    
    problem_category_id = fields.Many2one('itsm.problem.category', string='หมวดหมู่ปัญหา')
