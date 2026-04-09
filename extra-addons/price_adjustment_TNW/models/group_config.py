# -*- coding: utf-8 -*-
from odoo import models, fields, api

class RawMaterialMajorGroup(models.Model):
    """กลุ่มหลัก เช่น ชาวไร่, ลานมัน - จัดการจาก Configuration"""
    _name = 'raw.material.major.group'
    _description = 'กลุ่มหลักวัตถุดิบ'
    _order = 'sequence, name'

    name = fields.Char(string='ชื่อกลุ่ม', required=True, help='ชื่อที่แสดงบนหน้าเว็บ เช่น ชาวไร่, ลานมัน')
    code = fields.Char(string='รหัส', required=True, help='รหัสสำหรับใช้ในระบบ เช่น rai, lan')
    sequence = fields.Integer(string='ลำดับ', default=10, help='ลำดับการแสดงผลใน dropdown')
    active = fields.Boolean(string='ใช้งาน', default=True)

    # One2many เพื่อให้เห็นว่ากลุ่มนี้มีประเภทอะไรบ้าง
    table_category_ids = fields.One2many(
        'raw.material.table.category', 'major_group_id',
        string='ประเภทตารางที่เชื่อมกัน')


    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'รหัสกลุ่มหลักต้องไม่ซ้ำกัน!'),
    ]

class RawMaterialTableCategory(models.Model):
    """ประเภทตาราง เช่น ปกติ, พิเศษ, รวม - เชื่อมกับกลุ่มหลัก"""
    _name = 'raw.material.table.category'
    _description = 'ประเภทตารางราคา'
    _order = 'major_group_id, sequence, name'

    name = fields.Char(string='ชื่อประเภท', required=True, help='เช่น ปกติ, พิเศษ, รวม')
    code = fields.Char(string='รหัส', required=True, help='เช่น normal, special, total')
    sequence = fields.Integer(string='ลำดับ', default=10)
    active = fields.Boolean(string='ใช้งาน', default=True)

    # เชื่อมกับกลุ่มหลัก - ทำให้สามารถตั้งค่าว่ากลุ่มไหนมีประเภทอะไร
    major_group_id = fields.Many2one(
        'raw.material.major.group', string='กลุ่มหลัก',
        required=True, ondelete='cascade',
        help='กลุ่มหลักที่ประเภทตารางนี้อยู่ภายใต้')

    _sql_constraints = [
        ('code_group_unique', 'UNIQUE(code, major_group_id)',
         'รหัสประเภทตารางต้องไม่ซ้ำในกลุ่มหลักเดียวกัน!'),
    ]

class RawMaterialSubCondition(models.Model):
    """เงื่อนไขย่อย เช่น ปริมาณ, คุณภาพ - จัดการจาก Configuration"""
    _name = 'raw.material.sub.condition'
    _description = 'เงื่อนไขย่อยวัตถุดิบ'
    _order = 'sequence, name'

    name = fields.Char(string='ชื่อเงื่อนไข', required=True, help='เช่น ปกติ, ปริมาณ, คุณภาพ')
    code = fields.Char(string='รหัส', required=True, help='เช่น none, qty, quality')
    sequence = fields.Integer(string='ลำดับ', default=10)
    active = fields.Boolean(string='ใช้งาน', default=True)

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'รหัสเงื่อนไขย่อยต้องไม่ซ้ำกัน!'),
    ]
