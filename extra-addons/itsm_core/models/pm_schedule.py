# -*- coding: utf-8 -*-
from odoo import models, fields, api
from datetime import date
from dateutil.relativedelta import relativedelta

class PMSchedule(models.Model):
    _name = 'pm.schedule'
    _description = 'Preventive Maintenance Schedule'
    # ตารางการบำรุงรักษาเชิงป้องกัน (PM)

    name = fields.Char(string='Description', required=True)
    # ชื่อหรือคำอธิบายงานบำรุงรักษา
    
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    # บริษัทที่จัดทำรายการ

    asset_id = fields.Many2one('it.asset', string='Asset', required=True,
                              domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    # สินทรัพย์ IT ที่ต้องทำ PM (กรองตามบริษัท)
    
    category_id = fields.Many2one('it.asset.category', related='asset_id.category_id', store=True, string='Category')
    # หมวดหมู่ของสินทรัพย์
    
    asset_ids = fields.Many2many('it.asset', string='Assets')
    # เพื่อแก้ปัญหา View ของผู้ใช้ที่ค้างในฐานข้อมูล
    
    technician_id = fields.Many2one('res.users', string='Technician',
                                   domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    # ช่างเทคนิคที่รับผิดชอบทำ PM (กรองตามบริษัท)
    
    frequency = fields.Selection([
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('yearly', 'Yearly'),
    ], string='Frequency', required=True, default='monthly')
    # ความถี่ในการทำ PM
    last_pm_date = fields.Date(string='Last PM Date')
    # วันที่ทำ PM ครั้งล่าสุด
    next_pm_date = fields.Date(string='Next PM Date', required=True)
    # วันที่ครบกำหนดทำ PM ครั้งถัดไป
    note = fields.Text(string='Note')
    # บันทึกเพิ่มเติม

    @api.model
    def _cron_generate_pm_tickets(self):
        # ฟังก์ชันตรวจสอบ PM schedules ที่ครบกำหนด สร้างตั๋วซ่อมตาม schedule และปรับ next_pm_date ไปยังรอบถัดไป
        today = date.today()
        # ค้นหา schedule ที่วันที่ next_pm_date เป็นของวันนี้หรือผ่านมาแล้ว
        schedules = self.search([('next_pm_date', '=', today)])
        
        for schedule in schedules:
            # ตรวจสอบว่ามี Helpdesk Tag สำหรับ PM หรือไม่
            # สร้าง Ticket โดยระบุบริษัทให้ตรงกับ schedule
            ticket_vals = {
                'name': f"Preventive Maintenance - {schedule.asset_id.name}",
                'asset_id': schedule.asset_id.id,
                'company_id': schedule.company_id.id,
                'description': f"Automated PM task for asset {schedule.asset_id.name}.\n\n{schedule.note or ''}",
            }
            if schedule.technician_id:
                ticket_vals['user_id'] = schedule.technician_id.id

            self.env['helpdesk.ticket'].create(ticket_vals)
            
            # คำนวณวันที่ PM รอบถัดไปตาม frequency (ความถี่) ที่ตั้งไว้
            if schedule.frequency == 'monthly':
                next_date = schedule.next_pm_date + relativedelta(months=1)
            elif schedule.frequency == 'quarterly':
                next_date = schedule.next_pm_date + relativedelta(months=3)
            elif schedule.frequency == 'yearly':
                next_date = schedule.next_pm_date + relativedelta(years=1)
            else:
                next_date = False
                
            # อัปเดตตารางเวลา PM โดยเลื่อนวันที่ทำ PM ล่าสุด และวันที่ถัดไป
            if next_date:
                schedule.write({
                    'last_pm_date': schedule.next_pm_date,
                    'next_pm_date': next_date
                })
