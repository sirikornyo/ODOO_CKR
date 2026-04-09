# -*- coding: utf-8 -*-
from odoo import models, fields, api

class ITSMKnowledgeBase(models.Model):
    _name = 'itsm.knowledge.base'
    _description = 'Knowledge Base (FAQ)'
    _order = 'sequence, id'

    name = fields.Char(string='Title (หัวข้อ)', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    category = fields.Selection([
        ('hardware', 'Hardware'),
        ('software', 'Software'),
        ('network', 'Network'),
        ('general', 'General / Other')
    ], string='Category', default='general', required=True)
    
    content = fields.Html(string='Content (เนื้อหา/วิธีแก้ปัญหา)', required=True)
    
    attachment_ids = fields.Many2many('ir.attachment', string='Attachments (เอกสารแนบ)')
    active = fields.Boolean(default=True)
