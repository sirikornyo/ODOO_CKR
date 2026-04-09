# -*- coding: utf-8 -*-
from odoo import models, fields

class ITAssetLocation(models.Model):
    _name = 'it.asset.location'
    _description = 'IT Asset Location'
    # สถานที่ตั้งของสินทรัพย์ IT

    name = fields.Char(string='Name', required=True)
    # ชื่อสถานที่

    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    # บริษัทที่จัดทำรายการสถานที่
