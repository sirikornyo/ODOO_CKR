# -*- coding: utf-8 -*-
# ไฟล์สำหรับสร้างรายงาน Excel (.xlsx) ของรายการแจ้งซ่อม
# ใช้ openpyxl สำหรับสร้างไฟล์ Excel พร้อมจัดรูปแบบให้สวยงาม

import io
import base64
from datetime import datetime

from odoo import models, fields, api
from odoo.exceptions import UserError

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    Workbook = None


class HelpdeskTicketXlsx(models.TransientModel):
    """Wizard สำหรับ export รายการแจ้งซ่อมเป็นไฟล์ Excel (.xlsx)
    สามารถเลือกกรองตามสถานะและประเภทปัญหาได้"""
    _name = 'helpdesk.ticket.xlsx.wizard'
    _description = 'Export รายการแจ้งซ่อมเป็น Excel'

    # ฟิลด์สำหรับเลือกกรองข้อมูล
    date_from = fields.Date(string='จากวันที่', default=lambda self: fields.Date.today().replace(day=1))
    date_to = fields.Date(string='ถึงวันที่', default=fields.Date.today)
    state_filter = fields.Selection([
        ('all', 'ทั้งหมด'),
        ('new', 'ใหม่'),
        ('in_progress', 'กำลังดำเนินการ'),
        ('solved', 'แก้ไขแล้ว'),
        ('cancelled', 'ยกเลิก'),
    ], string='สถานะ', default='all')
    problem_type_filter = fields.Selection([
        ('all', 'ทั้งหมด'),
        ('hardware', 'Hardware'),
        ('software', 'Software'),
        ('network', 'Network'),
        ('printer', 'Printer'),
        ('other', 'Other'),
    ], string='ประเภทปัญหา', default='all')

    # ฟิลด์สำหรับเก็บไฟล์ Excel ที่สร้างแล้ว
    xlsx_file = fields.Binary(string='ไฟล์ Excel', readonly=True)
    xlsx_filename = fields.Char(string='ชื่อไฟล์', readonly=True)

    def _get_ticket_domain(self):
        """สร้าง domain สำหรับค้นหา ticket ตามเงื่อนไขที่เลือก"""
        domain = []
        # กรองตามวันที่สร้าง
        if self.date_from:
            domain.append(('create_date', '>=', self.date_from))
        if self.date_to:
            domain.append(('create_date', '<=', self.date_to))
        # กรองตามสถานะ
        if self.state_filter and self.state_filter != 'all':
            domain.append(('state', '=', self.state_filter))
        # กรองตามประเภทปัญหา
        if self.problem_type_filter and self.problem_type_filter != 'all':
            domain.append(('problem_type', '=', self.problem_type_filter))
        return domain

    def _get_state_label(self, state):
        """แปลงค่า state เป็นข้อความภาษาไทย"""
        state_map = {
            'new': 'ใหม่',
            'in_progress': 'กำลังดำเนินการ',
            'solved': 'แก้ไขแล้ว',
            'cancelled': 'ยกเลิก',
        }
        return state_map.get(state, state or '')

    def _get_problem_type_label(self, problem_type):
        """แปลงค่า problem_type เป็นข้อความ"""
        type_map = {
            'hardware': 'Hardware',
            'software': 'Software',
            'network': 'Network',
            'printer': 'Printer',
            'other': 'อื่นๆ',
        }
        return type_map.get(problem_type, problem_type or '')

    def _get_priority_label(self, priority):
        """แปลงค่า priority เป็นข้อความภาษาไทย"""
        priority_map = {
            'low': 'ต่ำ',
            'medium': 'ปานกลาง',
            'high': 'สูง',
            'critical': 'วิกฤต',
        }
        return priority_map.get(priority, priority or '')

    def action_export_xlsx(self):
        """สร้างไฟล์ Excel และส่งกลับให้ดาวน์โหลด"""
        if Workbook is None:
            raise UserError('กรุณาติดตั้ง openpyxl: pip install openpyxl')

        # ค้นหา ticket ตามเงื่อนไข
        domain = self._get_ticket_domain()
        tickets = self.env['helpdesk.ticket'].search(domain, order='create_date desc')

        # สร้าง Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = 'รายการแจ้งซ่อม'

        # === กำหนดสไตล์ ===
        # สีหัวเรื่อง (น้ำเงินเข้ม)
        header_fill = PatternFill(start_color='1B4F72', end_color='1B4F72', fill_type='solid')
        header_font = Font(name='Tahoma', size=12, bold=True, color='FFFFFF')
        # สีหัวตาราง (ฟ้าอมเขียว)
        col_header_fill = PatternFill(start_color='2E86C1', end_color='2E86C1', fill_type='solid')
        col_header_font = Font(name='Tahoma', size=10, bold=True, color='FFFFFF')
        # สีข้อมูล (สลับสีแถว)
        data_font = Font(name='Tahoma', size=10)
        alt_fill_1 = PatternFill(start_color='FFFFFF', end_color='FFFFFF', fill_type='solid')
        alt_fill_2 = PatternFill(start_color='EBF5FB', end_color='EBF5FB', fill_type='solid')
        # สีสรุป (เขียวเข้ม)
        summary_fill = PatternFill(start_color='1E8449', end_color='1E8449', fill_type='solid')
        summary_font = Font(name='Tahoma', size=11, bold=True, color='FFFFFF')
        # เส้นขอบ
        thin_border = Border(
            left=Side(style='thin', color='BDC3C7'),
            right=Side(style='thin', color='BDC3C7'),
            top=Side(style='thin', color='BDC3C7'),
            bottom=Side(style='thin', color='BDC3C7'),
        )
        center_align = Alignment(horizontal='center', vertical='center', wrap_text=True)
        left_align = Alignment(horizontal='left', vertical='center', wrap_text=True)
        right_align = Alignment(horizontal='right', vertical='center')

        # === ส่วนหัวรายงาน ===
        ws.merge_cells('A1:I1')
        title_cell = ws['A1']
        title_cell.value = '📋 รายงานรายการแจ้งซ่อม / IT Service Report'
        title_cell.font = Font(name='Tahoma', size=16, bold=True, color='FFFFFF')
        title_cell.fill = header_fill
        title_cell.alignment = center_align

        # ข้อมูลตัวกรอง
        ws.merge_cells('A2:I2')
        filter_cell = ws['A2']
        date_from_str = self.date_from.strftime('%d/%m/%Y') if self.date_from else '-'
        date_to_str = self.date_to.strftime('%d/%m/%Y') if self.date_to else '-'
        state_label = 'ทั้งหมด' if self.state_filter == 'all' else self._get_state_label(self.state_filter)
        type_label = 'ทั้งหมด' if self.problem_type_filter == 'all' else self._get_problem_type_label(self.problem_type_filter)
        filter_cell.value = f'ช่วงวันที่: {date_from_str} - {date_to_str}  |  สถานะ: {state_label}  |  ประเภท: {type_label}'
        filter_cell.font = Font(name='Tahoma', size=10, italic=True, color='2C3E50')
        filter_cell.fill = PatternFill(start_color='D6EAF8', end_color='D6EAF8', fill_type='solid')
        filter_cell.alignment = center_align

        # วันที่สร้างรายงาน
        ws.merge_cells('A3:I3')
        date_cell = ws['A3']
        date_cell.value = f'สร้างเมื่อ: {datetime.now().strftime("%d/%m/%Y %H:%M:%S")}  |  จำนวนทั้งหมด: {len(tickets)} รายการ'
        date_cell.font = Font(name='Tahoma', size=9, italic=True, color='7F8C8D')
        date_cell.alignment = center_align

        # === หัวตาราง (แถวที่ 5) ===
        columns = [
            ('ลำดับ', 8),
            ('วันที่แจ้ง', 16),
            ('หัวข้อแจ้งซ่อม', 35),
            ('ผู้แจ้ง', 20),
            ('ทรัพย์สินไอที', 25),
            ('ประเภทปัญหา', 15),
            ('ระดับความสำคัญ', 15),
            ('สถานะ', 18),
            ('ค่าใช้จ่าย (บาท)', 18),
        ]

        for col_idx, (col_name, col_width) in enumerate(columns, 1):
            cell = ws.cell(row=5, column=col_idx)
            cell.value = col_name
            cell.font = col_header_font
            cell.fill = col_header_fill
            cell.alignment = center_align
            cell.border = thin_border
            ws.column_dimensions[get_column_letter(col_idx)].width = col_width

        # === ข้อมูลรายการ ===
        total_cost = 0
        for row_idx, ticket in enumerate(tickets, 1):
            row_num = row_idx + 5  # เริ่มจากแถวที่ 6
            fill = alt_fill_1 if row_idx % 2 == 1 else alt_fill_2

            # ลำดับ
            cell = ws.cell(row=row_num, column=1, value=row_idx)
            cell.font = data_font
            cell.fill = fill
            cell.alignment = center_align
            cell.border = thin_border

            # วันที่แจ้ง
            create_date = ticket.create_date.strftime('%d/%m/%Y %H:%M') if ticket.create_date else ''
            cell = ws.cell(row=row_num, column=2, value=create_date)
            cell.font = data_font
            cell.fill = fill
            cell.alignment = center_align
            cell.border = thin_border

            # หัวข้อ
            cell = ws.cell(row=row_num, column=3, value=ticket.name or '')
            cell.font = data_font
            cell.fill = fill
            cell.alignment = left_align
            cell.border = thin_border

            # ผู้แจ้ง
            cell = ws.cell(row=row_num, column=4, value=ticket.partner_id.name if ticket.partner_id else '')
            cell.font = data_font
            cell.fill = fill
            cell.alignment = left_align
            cell.border = thin_border

            # ทรัพย์สินไอที
            cell = ws.cell(row=row_num, column=5, value=ticket.asset_id.name if ticket.asset_id else '-')
            cell.font = data_font
            cell.fill = fill
            cell.alignment = left_align
            cell.border = thin_border

            # ประเภทปัญหา
            cell = ws.cell(row=row_num, column=6, value=self._get_problem_type_label(ticket.problem_type))
            cell.font = data_font
            cell.fill = fill
            cell.alignment = center_align
            cell.border = thin_border

            # ระดับความสำคัญ
            cell = ws.cell(row=row_num, column=7, value=self._get_priority_label(ticket.priority_level))
            cell.font = data_font
            cell.fill = fill
            cell.alignment = center_align
            cell.border = thin_border

            # สถานะ
            cell = ws.cell(row=row_num, column=8, value=self._get_state_label(ticket.state))
            cell.font = data_font
            cell.fill = fill
            cell.alignment = center_align
            cell.border = thin_border

            # ค่าใช้จ่าย
            cost = ticket.repair_cost or 0
            total_cost += cost
            cell = ws.cell(row=row_num, column=9, value=cost)
            cell.font = data_font
            cell.fill = fill
            cell.alignment = right_align
            cell.border = thin_border
            cell.number_format = '#,##0.00'

        # === แถวสรุป ===
        summary_row = len(tickets) + 6
        ws.merge_cells(f'A{summary_row}:H{summary_row}')
        cell = ws.cell(row=summary_row, column=1, value='🔢 รวมค่าใช้จ่ายทั้งหมด')
        cell.font = summary_font
        cell.fill = summary_fill
        cell.alignment = Alignment(horizontal='right', vertical='center')
        cell.border = thin_border

        cell = ws.cell(row=summary_row, column=9, value=total_cost)
        cell.font = summary_font
        cell.fill = summary_fill
        cell.alignment = right_align
        cell.border = thin_border
        cell.number_format = '#,##0.00'

        # === สถิติสรุปท้ายรายงาน ===
        stat_start = summary_row + 2
        ws.merge_cells(f'A{stat_start}:D{stat_start}')
        cell = ws.cell(row=stat_start, column=1, value='📊 สรุปสถิติ')
        cell.font = Font(name='Tahoma', size=12, bold=True, color='1B4F72')

        # สถิติตามสถานะ
        stat_row = stat_start + 1
        states = ['new', 'in_progress', 'solved', 'cancelled']
        ws.cell(row=stat_row, column=1, value='สถานะ').font = Font(name='Tahoma', size=10, bold=True)
        ws.cell(row=stat_row, column=2, value='จำนวน').font = Font(name='Tahoma', size=10, bold=True)
        for state in states:
            stat_row += 1
            count = len([t for t in tickets if t.state == state])
            ws.cell(row=stat_row, column=1, value=self._get_state_label(state)).font = data_font
            ws.cell(row=stat_row, column=2, value=count).font = data_font

        # สถิติตามประเภทปัญหา
        stat_row += 2
        ws.cell(row=stat_row, column=1, value='ประเภทปัญหา').font = Font(name='Tahoma', size=10, bold=True)
        ws.cell(row=stat_row, column=2, value='จำนวน').font = Font(name='Tahoma', size=10, bold=True)
        types = ['hardware', 'software', 'network', 'printer', 'other']
        for ptype in types:
            stat_row += 1
            count = len([t for t in tickets if t.problem_type == ptype])
            if count > 0:
                ws.cell(row=stat_row, column=1, value=self._get_problem_type_label(ptype)).font = data_font
                ws.cell(row=stat_row, column=2, value=count).font = data_font

        # === บันทึกลง Binary ===
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        xlsx_data = base64.b64encode(output.read())
        output.close()

        # อัปเดตชื่อไฟล์และข้อมูล
        filename = f'รายการแจ้งซ่อม_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
        self.write({
            'xlsx_file': xlsx_data,
            'xlsx_filename': filename,
        })

        # ส่งกลับ action ดาวน์โหลดไฟล์
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/?model=helpdesk.ticket.xlsx.wizard&id={self.id}&field=xlsx_file&filename_field=xlsx_filename&download=true',
            'target': 'new',
        }
