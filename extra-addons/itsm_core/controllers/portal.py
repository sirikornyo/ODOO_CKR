import base64
import io
import pytz
import json
import requests
import logging
from datetime import datetime, time
from odoo import http, _, tools, fields
from odoo.http import request
from odoo.addons.website.controllers.main import Website
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager

_logger = logging.getLogger(__name__)

class WebsiteRedirect(Website):

    @http.route(['/', '/home', '/Home'], type='http', auth="public", website=True, sitemap=True)
    def index(self, **kw):
        """ปรับปรุงหน้าแรกของเว็บไซต์ให้แสดงหน้า Landing Page ของ ITSM โดยตรง 
        รองรับทั้ง /, /home และ /Home เพื่อป้องกันความสับสน
        """
        return request.render("itsm_core.it_homepage", {})

class CustomerPortalITSM(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        """เตรียมค่า counter สำหรับ Portal Home
        สำคัญมาก: ต้องเช็ค 'counters' parameter ก่อนคืนค่า
        เพราะ Odoo JS จะเรียกผ่าน /it/counters แล้วเอา key ทุกตัวที่ return 
        ไปหา DOM element — ถ้า return key ที่ไม่มี element จะเกิด JS Error
        """
        values = super()._prepare_home_portal_values(counters)
        Asset = request.env['it.asset']
        Ticket = request.env['helpdesk.ticket']
        partner = request.env.user.partner_id
        user = request.env.user

        ticket_domain = [('partner_id', '=', partner.id)]
        asset_domain = [('user_id', '=', user.id)]

        # คืนค่าเฉพาะ counter ที่ถูกร้องขอจาก JS (ผ่าน data-placeholder_count)
        if 'ticket_count' in counters:
            values['ticket_count'] = Ticket.search_count(ticket_domain)
        if 'asset_count' in counters:
            values['asset_count'] = Asset.search_count(asset_domain)
        # ตัวนับจำนวนรายการค่าใช้จ่ายการซ่อม (นับเฉพาะใบแจ้งซ่อมที่มีการระบุค่าซ่อม > 0)
        if 'expense_count' in counters:
            values['expense_count'] = Ticket.search_count(ticket_domain + [('repair_cost', '>', 0)])

        return values

    def _prepare_home_portal_dashboard(self, branch_id=None):
        """เตรียมข้อมูล Dashboard ทั้งหมดสำหรับหน้าแรก Portal
        รองรับระบบ Multi-Branch (Multi-Company) โดยใช้ Session ในการจดจำสาขาที่เลือก
        """
        Asset = request.env['it.asset'].sudo()
        Ticket = request.env['helpdesk.ticket'].sudo()
        partner = request.env.user.partner_id
        user = request.env.user
        available_companies = user.company_ids

        # กรณีไม่ได้ส่ง branch_id มา (เช่น ย้อนกลับมาจากหน้าอื่น) ให้ดึงจาก Session
        if branch_id is None:
            branch_id = request.session.get('it_active_branch_id')

        # กำหนดเป้าหมายสาขาที่ต้องการดูข้อมูล
        target_branch_id = None
        if branch_id == 'all':
            target_branch_id = 'all'
        elif branch_id and str(branch_id).isdigit():
            # ตรวจสอบว่าสาขาที่ระบุอยู่ในรายชื่อที่ User มีสิทธิ์เข้าถึงหรือไม่
            branch_id_int = int(branch_id)
            if branch_id_int in available_companies.ids:
                target_branch_id = branch_id_int
        
        # บันทึกค่าลงใน Session เพื่อให้หน้าอื่นๆ นำไปใช้งานต่อได้
        request.session['it_active_branch_id'] = target_branch_id or 'default'

        # ข้อมูลพื้นฐานที่ต้องมีในทุกหน้า
        values = {
            'available_branches': available_companies,
            'current_branch_id': target_branch_id if isinstance(target_branch_id, int) else user.company_id.id if target_branch_id != 'all' else 'all',
            'is_all_branches': target_branch_id == 'all',
        }

        # กำหนด Domain พื้นฐานตามสาขา
        branch_domain = []
        if target_branch_id == 'all':
            branch_domain = [('company_id', 'in', available_companies.ids)]
        elif target_branch_id:
            branch_domain = [('company_id', '=', target_branch_id)]
        else:
            branch_domain = [('company_id', '=', user.company_id.id)]

        # 1. ข้อมูลส่วนตัว (สำหรับทุก User - จะไม่อิงตาม Branch_id ที่เลือก เพื่อให้เห็นงานตัวเองเสมอ)
        personal_ticket_domain = [('partner_id', '=', partner.id)]
        personal_asset_domain = [('user_id', '=', user.id)]
        
        # เพิ่มข้อมูลส่วนตัวลงใน values
        personal_tickets = Ticket.search(personal_ticket_domain)
        values.update({
            'ticket_count': Ticket.search_count(personal_ticket_domain),
            'in_prog_count': Ticket.search_count(personal_ticket_domain + [('state', 'in', ['new', 'in_progress'])]),
            'asset_count': Asset.search_count(personal_asset_domain),
            'total_cost': sum(personal_tickets.mapped('repair_cost')),
        })

        # 2. ข้อมูลทีม/บริษัท (สำหรับ Manager เท่านั้น)
        is_manager = user.has_group('itsm_core.group_itsm_manager') or user.has_group('base.group_system')
        values['is_manager'] = is_manager
        
        if is_manager:
            # สถิติภาพรวมอิงตามสาขาที่เลือก (Branch Search Domain)
            values['global_ticket_count'] = Ticket.search_count(branch_domain)
            values['global_solved_count'] = Ticket.search_count(branch_domain + [('state', 'in', ['solved', 'closed'])])
            values['global_asset_count'] = Asset.search_count(branch_domain)
            
            # คะแนนความพึงพอใจอิงตามสาขา
            global_rated_domain = branch_domain + [('rating', 'in', ['1', '2', '3', '4', '5'])]
            global_rated = Ticket.search(global_rated_domain)
            values['global_avg_rating'] = sum(int(r) for r in global_rated.mapped('rating') if str(r).isdigit()) / len(global_rated) if global_rated else 0
            values['global_rating_count'] = len(global_rated)
            
            # Breakdown คะแนนดาว
            rating_breakdown = []
            for star in range(5, 0, -1):
                count = Ticket.search_count(branch_domain + [('rating', '=', str(star))])
                rating_breakdown.append({
                    'stars': star,
                    'count': count,
                    'percent': (count / values['global_rating_count'] * 100) if values['global_rating_count'] else 0
                })
            values['rating_breakdown'] = rating_breakdown

            # --- เปรียบเทียบข้อมูลแต่ละสาขา (Branch Comparison) ---
            branch_comparison = []
            for comp in available_companies:
                branch_comp_domain = [('company_id', '=', comp.id)]
                branch_comparison.append({
                    'id': comp.id,
                    'name': comp.name,
                    'tickets': Ticket.search_count(branch_comp_domain),
                    'solved': Ticket.search_count(branch_comp_domain + [('state', 'in', ['solved', 'closed'])]),
                    'assets': Asset.search_count(branch_comp_domain),
                    'satisfaction': sum(int(r) for r in Ticket.search(branch_comp_domain + [('rating', 'in', ['1', '2', '3', '4', '5'])]).mapped('rating') if str(r).isdigit()) / Ticket.search_count(branch_comp_domain + [('rating', 'in', ['1', '2', '3', '4', '5'])]) if Ticket.search_count(branch_comp_domain + [('rating', 'in', ['1', '2', '3', '4', '5'])]) > 0 else 0
                })
            values['branch_comparison'] = sorted(branch_comparison, key=lambda x: x['tickets'], reverse=True)

            # --- สถิติคลังอะไหล่อิงตามสาขา ---
            Spare = request.env['it.spare.item'].sudo()
            Movement = request.env['it.spare.item.movement'].sudo()
            
            all_all_spares = Spare.search(branch_domain)
            values['stock_count'] = len(all_all_spares)
            values['low_stock_count'] = len(all_all_spares.filtered(lambda s: s.qty_available <= s.qty_min))
            
            # ข้อมูลพาร์ทแบบละเอียดสำหรับแสดงใน Dashboard
            stock_data = []
            for s in all_all_spares:
                # คำนวณจำนวนที่ถูกใช้ไปทั้งหมด (movement_type = 'out')
                consumed = sum(Movement.search([('spare_id', '=', s.id), ('movement_type', '=', 'out')]).mapped('qty'))
                stock_data.append({
                    'id': s.id,
                    'name': s.name,
                    'code': s.code,
                    'qty_available': s.qty_available,
                    'consumed': consumed,
                    'movements': Movement.search([('spare_id', '=', s.id)], limit=5, order='create_date desc')
                })
            values['stock_data'] = stock_data
            # ตรวจสอบว่าฟิลด์ company_id ถูกสร้างใน DB หรือยัง (ป้องกัน Error ระหว่าง Upgrade)
            movement_search_domain = branch_domain if 'company_id' in Movement._fields else []
            values['recent_movements'] = Movement.search(movement_search_domain, limit=10, order='create_date desc')
        else:
            # คะแนนของ User เอง
            user_rated_domain = personal_ticket_domain + [('rating', 'in', ['1', '2', '3', '4', '5'])]
            user_rated = Ticket.search(user_rated_domain)
            values['avg_rating'] = sum(int(r) for r in user_rated.mapped('rating') if str(r).isdigit()) / len(user_rated) if user_rated else 0
            values['rating_count'] = len(user_rated)
            
            # Breakdown สำหรับ User เอง
            rating_breakdown = []
            for star in range(5, 0, -1):
                count = Ticket.search_count(personal_ticket_domain + [('rating', '=', str(star))])
                rating_breakdown.append({
                    'stars': star,
                    'count': count,
                    'percent': (count / values['rating_count'] * 100) if values['rating_count'] else 0
                })
            values['rating_breakdown'] = rating_breakdown

        # 3. ข้อมูลย่อยเพิ่มเติม (แยกตามสิทธิ์)
        # รายการแจ้งซ่อมล่าสุด 5 รายการ
        values['recent_tickets'] = Ticket.search(personal_ticket_domain if not is_manager else [], limit=5, order='create_date desc')
        # สถิติแยกตามประเภทปัญหา
        ticket_stats_raw = Ticket.read_group(personal_ticket_domain if not is_manager else [], ['problem_type'], ['problem_type'])
        values['ticket_stats'] = ticket_stats_raw


        # 4. ลำดับ 1-5 ทรัพย์สินที่ส่งซ่อมบ่อยที่สุด
        top_assets_raw = Ticket.read_group(
            [('asset_id', '!=', False)] if is_manager else personal_ticket_domain + [('asset_id', '!=', False)],
            ['asset_id'],
            ['asset_id'],
            limit=5,
            orderby='asset_id_count desc'
        )
        values['top_assets'] = top_assets_raw

        # 5. สิทธิ์การเข้าใช้งาน (Software/Drives)
        user_access_records = request.env['it.user.access'].sudo().search([
            ('user_id', '=', user.id),
            ('status', '=', 'granted')
        ])
        values['user_access_types'] = user_access_records.mapped('access_line_ids.access_type_id')

        # กำหนด Timezone ใน Context ให้ตรงกับการกรองข้อมูล เพื่อการแสดงผลที่ถูกต้องบน Dashboard
        request.env.context = dict(request.env.context, tz=user.tz or 'Asia/Bangkok')
        return values

    @http.route(['/it/statistics'], type='http', auth='user', website=True)
    def portal_my_statistics(self, **kw):
        partner = request.env.user.partner_id
        user = request.env.user
        is_manager = user.has_group('itsm_core.group_itsm_manager') or user.has_group('base.group_system')

        Ticket = request.env['helpdesk.ticket'].sudo()
        domain = [] if is_manager else [('user_id', '=', user.id)]  # or 'create_uid' depending on access

        import json

        # Fetch tickets directly and group in Python to construct month correctly
        tickets = Ticket.search(domain, order="create_date desc")
        
        month_counts = {}
        type_counts = {}
        
        for t in tickets:
            # จัดกลุ่มตามเดือน (เช่น "03/2026")
            if t.create_date:
                m_str = t.create_date.strftime("%m/%Y")
                month_counts[m_str] = month_counts.get(m_str, 0) + 1
            
            # จัดกลุ่มตามหมวดหมู่ปัญหา (ใช้ problem_category_id แทน problem_type)
            if t.problem_category_id:
                cat_name = t.problem_category_id.name
            elif t.problem_type and t.problem_type != 'other':
                cat_name = t.problem_type
            else:
                cat_name = 'อื่นๆ'
            type_counts[cat_name] = type_counts.get(cat_name, 0) + 1

        # เรียงลำดับเดือน
        months = sorted(list(month_counts.keys()))
        m_vals = [month_counts[m] for m in months]

        types = list(type_counts.keys())
        t_vals = [type_counts[t] for t in types]

        # --- ส่วนที่เพิ่ม: เปรียบเทียบข้อมูลแต่ละสาขา (Branch Comparison) ---
        branch_comparison = []
        if is_manager:
            Asset = request.env['it.asset'].sudo()
            available_companies = user.company_ids
            for comp in available_companies:
                branch_comp_domain = [('company_id', '=', comp.id)]
                branch_comparison.append({
                    'id': comp.id,
                    'name': comp.name,
                    'tickets': Ticket.search_count(branch_comp_domain),
                    'solved': Ticket.search_count(branch_comp_domain + [('state', 'in', ['solved', 'closed'])]),
                    'assets': Asset.search_count(branch_comp_domain),
                    'satisfaction': sum(int(r) for r in Ticket.search(branch_comp_domain + [('rating', 'in', ['1', '2', '3', '4', '5'])]).mapped('rating') if str(r).isdigit()) / Ticket.search_count(branch_comp_domain + [('rating', 'in', ['1', '2', '3', '4', '5'])]) if Ticket.search_count(branch_comp_domain + [('rating', 'in', ['1', '2', '3', '4', '5'])]) > 0 else 0
                })
        branch_comparison = sorted(branch_comparison, key=lambda x: x['tickets'], reverse=True)

        values = {
            'months_json': json.dumps(months),
            'monthly_counts_json': json.dumps(m_vals),
            'types_json': json.dumps(types),
            'type_counts_json': json.dumps(t_vals),
            'tickets': tickets[:100],  # show latest 100 on page
            'page_name': 'statistics',
            'is_manager': is_manager,
            'branch_comparison': branch_comparison,
        }
        return request.render("itsm_core.portal_statistics_page", values)

    # =========================================================================
    # ระบบจัดการผู้ใช้งาน (Admin Only)
    # =========================================================================

    def _check_admin_access(self):
        """ตรวจสอบว่าผู้ใช้มีสิทธิ์ Admin หรือไม่"""
        user = request.env.user
        return user.has_group('itsm_core.group_itsm_manager') or user.has_group('base.group_system')

    @http.route(['/it/user-access'], type='http', auth='user', website=True)
    def portal_user_access_list(self, search='', **kw):
        """หน้ารายชื่อผู้ใช้งานทั้งหมด (Admin Only)"""
        if not self._check_admin_access():
            return request.redirect('/it')

        UserAccess = request.env['it.user.access'].sudo()
        domain = []
        if search:
            domain = [('user_id.name', 'ilike', search)]

        # ดึงรายการ Access ทั้งหมด และ Group ตาม User
        access_records = UserAccess.search(domain, order='user_id asc')

        # ดึงรายชื่อบริษัทสำหรับ Dropdown
        companies = request.env['res.company'].sudo().search([])
        # ดึงรายชื่อ User ทั้งหมดสำหรับ Dropdown สร้างใหม่
        users = request.env['res.users'].sudo().search([('share', '=', False)], order='name asc')

        values = {
            'access_records': access_records,
            'companies': companies,
            'users': users,
            'search': search,
            'page_name': 'user_access',
        }
        return request.render("itsm_core.portal_user_access_list", values)

    @http.route(['/it/user-access/<int:access_id>'], type='http', auth='user', website=True)
    def portal_user_access_detail(self, access_id, **kw):
        """หน้าดูรายละเอียดและแก้ไขสิทธิ์ของผู้ใช้คนนั้น"""
        if not self._check_admin_access():
            return request.redirect('/it')

        access = request.env['it.user.access'].sudo().browse(access_id)
        if not access.exists():
            return request.redirect('/it/user-access')

        # ดึง Asset ที่ผูกกับ User นี้
        user_assets = request.env['it.asset'].sudo().search([('user_id', '=', access.user_id.id)])
        # ดึง Access Types ทั้งหมดสำหรับ Dropdown เพิ่ม
        access_types = request.env['it.access.type'].sudo().search([])
        companies = request.env['res.company'].sudo().search([])

        values = {
            'access': access,
            'all_it_assets': request.env['it.asset'].sudo().search([]),
            'user_assets': user_assets,
            'access_types': access_types,
            'companies': companies,
            'users': request.env['res.users'].sudo().search([('share', '=', False)], order='name asc'),
            'page_name': 'user_access',
        }
        return request.render("itsm_core.portal_user_access_detail", values)

    @http.route(['/it/user-access/new'], type='http', auth='user', website=True)
    def portal_user_access_new(self, **kw):
        """หน้าสร้างสมาชิกใหม่และกำหนดสิทธิ์"""
        if not self._check_admin_access():
            return request.redirect('/it')

        access_types = request.env['it.access.type'].sudo().search([])
        companies = request.env['res.company'].sudo().search([])
        users = request.env['res.users'].sudo().search([('share', '=', False)], order='name asc')

        values = {
            'access_types': access_types,
            'all_it_assets': request.env['it.asset'].sudo().search([]),
            'companies': companies,
            'users': users,
            'page_name': 'user_access',
        }
        return request.render("itsm_core.portal_user_access_form", values)

    @http.route(['/it/user-access/save'], type='http', auth='user', website=True, methods=['POST'], csrf=False)
    def portal_user_access_save(self, **post):
        """บันทึกการสร้าง/แก้ไขสิทธิ์ผู้ใช้"""
        if not self._check_admin_access():
            return request.redirect('/it')

        user_id = int(post.get('user_id', 0))
        company_id = int(post.get('company_id', 0))
        status = post.get('status', 'granted')
        granted_date = post.get('granted_date') or None
        expiry_date = post.get('expiry_date') or None
        note = post.get('note', '')
        asset_id = int(post.get('asset_id', 0))
        access_id = int(post.get('access_id', 0))

        # เก็บลิสต์ access_type ที่เลือก (ส่งมาเป็น list ชื่อ access_type_ids)
        access_type_ids_raw = post.getlist('access_type_ids') if hasattr(post, 'getlist') else []
        if not access_type_ids_raw:
            # werkzeug form data
            access_type_ids_raw = request.httprequest.form.getlist('access_type_ids')
        access_type_ids = [int(x) for x in access_type_ids_raw if x]

        UserAccess = request.env['it.user.access'].sudo()

        vals = {
            'user_id': user_id,
            'status': status,
            'note': note,
            'asset_id': asset_id if asset_id else False,
        }
        if company_id:
            vals['company_id'] = company_id
        if granted_date:
            vals['granted_date'] = granted_date
        if expiry_date:
            vals['expiry_date'] = expiry_date

        if access_id:
            # แก้ไข record เดิม
            record = UserAccess.browse(access_id)
            if record.exists():
                record.write(vals)
                # ลบ lines เดิม แล้วสร้างใหม่
                record.access_line_ids.unlink()
                for at_id in access_type_ids:
                    record.access_line_ids.create({
                        'access_id': record.id,
                        'access_type_id': at_id,
                    })
        else:
            # สร้าง record ใหม่
            record = UserAccess.create(vals)
            for at_id in access_type_ids:
                request.env['it.user.access.line'].sudo().create({
                    'access_id': record.id,
                    'access_type_id': at_id,
                })

        return request.redirect('/it/user-access/%d' % record.id)

    @http.route(['/it/user-access/<int:access_id>/revoke'], type='http', auth='user', website=True, methods=['POST'], csrf=False)
    def portal_user_access_revoke(self, access_id, **kw):
        """ระงับสิทธิ์ผู้ใช้"""
        if not self._check_admin_access():
            return request.redirect('/it')
        record = request.env['it.user.access'].sudo().browse(access_id)
        if record.exists():
            record.write({'status': 'revoked'})
        return request.redirect('/it/user-access')

    @http.route(['/it/user-access/<int:access_id>/delete'], type='http', auth='user', website=True, methods=['POST'], csrf=False)
    def portal_user_access_delete(self, access_id, **kw):
        """ลบรายการสิทธิ์ (Permanent Delete)"""
        if not self._check_admin_access():
            return request.redirect('/it')
        record = request.env['it.user.access'].sudo().browse(access_id)
        if record.exists():
            record.unlink()
        return request.redirect('/it/user-access?success=ลบรายการสิทธิ์เรียบร้อยแล้ว')

    @http.route(['/it/create-user'], type='http', auth='user', website=True)
    def portal_create_user_form(self, **kw):
        """หน้าฟอร์มสร้าง User ใหม่ (Admin Only)"""
        if not self._check_admin_access():
            return request.redirect('/it')
        companies = request.env['res.company'].sudo().search([])
        values = {
            'companies': companies,
            'page_name': 'create_user',
            'error': kw.get('error'),
            'success': kw.get('success'),
        }
        return request.render("itsm_core.portal_create_user_page", values)

    @http.route(['/it/create-user/save'], type='http', auth='user', website=True, methods=['POST'], csrf=False)
    def portal_create_user_save(self, **post):
        """บันทึกการสร้าง User ใหม่"""
        if not self._check_admin_access():
            return request.redirect('/it')

        name = (post.get('name') or '').strip()
        login = (post.get('login') or '').strip()
        password = post.get('password') or ''
        confirm_password = post.get('confirm_password') or ''
        company_id = int(post.get('company_id') or 0)
        user_type = post.get('user_type') or 'portal'

        # --- Validation ---
        if not name or not login or not password:
            return request.redirect('/it/create-user?error=กรุณากรอกข้อมูลให้ครบถ้วน')
        if password != confirm_password:
            return request.redirect('/it/create-user?error=รหัสผ่านไม่ตรงกัน กรุณาตรวจสอบอีกครั้ง')
        if len(password) < 6:
            return request.redirect('/it/create-user?error=รหัสผ่านต้องมีอย่างน้อย 6 ตัวอักษร')

        # ตรวจสอบ login ซ้ำ
        existing = request.env['res.users'].sudo().search([('login', '=', login)], limit=1)
        if existing:
            return request.redirect('/it/create-user?error=Username/Email นี้ถูกใช้งานแล้ว (%s)' % login)

        try:
            # กำหนด Group ตาม user_type
            if user_type == 'internal':
                group_xml_id = 'base.group_user'
            else:
                group_xml_id = 'base.group_portal'

            group = request.env.ref(group_xml_id).sudo()

            # สร้าง User ใหม่
            vals = {
                'name': name,
                'login': login,
                'email': login,
                'sel_groups_1_10_11': group.id,  # Portal/Internal group selector
                'groups_id': [(6, 0, [group.id])],
                'password': password,
            }
            if company_id:
                # บริษัทหลักและ allowed companies
                vals['company_id'] = company_id
                vals['company_ids'] = [(4, company_id)]

            new_user = request.env['res.users'].sudo().create(vals)
            # กำหนดรหัสผ่าน (Odoo 18 รวมใน Create แล้ว)

            return request.redirect('/it/user-access?success=สร้างผู้ใช้งาน "%s" เรียบร้อยแล้ว' % name)

        except Exception as e:
            error_msg = str(e)
            return request.redirect('/it/create-user?error=เกิดข้อผิดพลาด: %s' % error_msg[:200])

    # =========================================================================
    # ระบบโอนงาน (Transfer Ticket)
    # =========================================================================

    @http.route(['/it/ticket/<int:ticket_id>/transfer'], type='http', auth='user', website=True, methods=['POST'], csrf=False)
    def portal_ticket_transfer(self, ticket_id, **post):
        """โอน Ticket ไปให้เจ้าหน้าที่คนอื่นในทีม"""
        ticket = request.env['helpdesk.ticket'].sudo().browse(ticket_id)
        if not ticket.exists():
            return request.redirect('/it/tickets')

        to_user_id = int(post.get('to_user_id') or 0)
        note = (post.get('note') or '').strip()

        if not to_user_id:
            return request.redirect('/it/ticket/%d?error=กรุณาเลือกผู้รับงาน' % ticket_id)

        try:
            # ใช้ sudo() เพื่อให้ Portal User มีสิทธิ์เขียน
            ticket.sudo().action_transfer(to_user_id=to_user_id, note=note)
            return request.redirect('/it/ticket/%d?success=โอนงานเรียบร้อยแล้ว' % ticket_id)
        except Exception as e:
            return request.redirect('/it/ticket/%d?error=%s' % (ticket_id, str(e)[:200]))

    @http.route(['/it', '/it/home'], type='http', auth='user', website=True)
    def it_redirect(self, **kw):
        """Redirect /it และ /it/home ไปยังหน้า IT Portal Dashboard (/It)
        เปลี่ยนชื่อจาก home → it_redirect เพื่อไม่ให้ทับ CustomerPortal.home()
        ของ Odoo มาตรฐาน ซึ่ง handle route /my และ /my/home ไว้อยู่แล้ว
        """
        # Redirect ไปยัง /It ซึ่งเป็น URL หลักของระบบไอที
        return request.redirect('/It', code=301)

    @http.route(['/it-service', '/It'], type='http', auth='user', website=True, multilang=False)
    def it_portal_home(self, branch_id=None, **kw):
        """หน้าหลัก IT Portal - แยกออกจาก Odoo Portal มาตรฐานอย่างสมบูรณ์
        Render template ของ IT เองโดยตรง ไม่เรียก super().home()
        เพื่อให้ /it ไม่ยุ่งเกี่ยวกับ /my ของ Odoo เลย
        รองรับ Parameter branch_id สำหรับสลับดูข้อมูลแต่ละสาขา
        """
        # ดึงข้อมูล Dashboard ทั้งหมดสำหรับหน้าแรกของ IT Portal
        values = self._prepare_home_portal_dashboard(branch_id=branch_id)
        # เพิ่มค่าพื้นฐานที่ template ต้องการ
        values['page_name'] = 'it_home'
        # Render template ของ IT Portal โดยตรง ไม่ผ่าน portal.portal_my_home
        return request.render("itsm_core.it_portal_home", values)


    @http.route(['/it/assets', '/it/assets/page/<int:page>'], type='http', auth="user", website=True)
    def portal_my_assets(self, page=1, **kw):
        values = self._prepare_portal_layout_values()
        Asset = request.env['it.asset']
        
        domain = [('user_id', '=', request.env.user.id)]
        
        # กรองตามสาขาสำหรับ Manager (ถ้ามีการเลือกสาขาไว้ใน Session)
        is_manager = request.env.user.has_group('itsm_core.group_itsm_manager') or request.env.user.has_group('base.group_system')
        if is_manager:
            active_branch = request.session.get('it_active_branch_id')
            if active_branch == 'all':
                domain = [('company_id', 'in', request.env.user.company_ids.ids)]
            elif isinstance(active_branch, int):
                domain = [('company_id', '=', active_branch)]
            else:
                domain = [('company_id', 'in', request.env.user.company_ids.ids)]

        asset_count = Asset.search_count(domain)
        pager = portal_pager(
            url="/it/assets",
            total=asset_count,
            page=page,
            step=self._items_per_page
        )
        
        assets = Asset.search(domain, limit=self._items_per_page, offset=pager['offset'])
        
        values.update({
            'assets': assets,
            'page_name': 'asset',
            'pager': pager,
            'default_url': '/it/assets',
        })
        return request.render("itsm_core.portal_my_assets", values)
        
    @http.route(['/it/asset/<int:asset_id>'], type='http', auth="user", website=True)
    def portal_my_asset_detail(self, asset_id, **kw):
        asset = request.env['it.asset'].browse(asset_id)
        if not asset.exists():
            return request.redirect('/it/assets')
        
        # ดึงประวัติการแจ้งซ่อมโดยใช้ sudo เพื่อให้เจ้าของเครื่องเห็นประวัติทั้งหมดของทรัพย์สินนี้ 
        # (แม้คนแจ้งในอดีตจะเป็นคนละคนกัน)
        history_tickets = request.env['helpdesk.ticket'].sudo().search([('asset_id', '=', asset.id)], order='create_date desc')
        
        values = self._prepare_portal_layout_values()
        values.update({
            'asset': asset,
            'history_tickets': history_tickets,
            'page_name': 'asset',
            'report_success': kw.get('report') == 'success'
        })
        return request.render("itsm_core.portal_asset_page", values)

    @http.route(['/it/asset/<int:asset_id>/report'], type='http', auth="user", website=True)
    def portal_my_asset_report(self, asset_id, **kw):
        asset = request.env['it.asset'].browse(asset_id)
        if not asset.exists():
            return request.redirect('/it/assets')
            
        history_tickets = request.env['helpdesk.ticket'].sudo().search([('asset_id', '=', asset.id)], order='create_date desc')
            
        values = self._prepare_portal_layout_values()
        # ดึงหัวข้อรายละเอียดปัญหา (Dropdown Options) ที่ Admin ตั้งค่าไว้
        issue_details = request.env['itsm.issue.detail'].sudo().search([])

        values.update({
            'asset': asset,
            'history_tickets': history_tickets,
            'page_name': 'asset_report',
            'issue_details': issue_details,
        })
        return request.render("itsm_core.portal_asset_report_form", values)

    @http.route(['/it/asset/submit_issue'], type='http', auth="user", website=True, methods=['POST'])
    def portal_submit_issue(self, **post):
        asset_id = int(post.get('asset_id', 0))
        # รับค่าจากรายละเอียดปัญหาที่เลือก (Dropdown)
        description = post.get('description_select', '')
        problem_type = post.get('problem_type', 'other')
        
        asset = request.env['it.asset'].browse(asset_id)
        if asset.exists() and description:
            user = request.env.user
            partner = user.partner_id
            
            ticket_vals = {
                'name': f"Report Issue: {asset.name}",
                'description': description,
                'asset_id': asset.id,
                'problem_type': problem_type,
                'priority_level': 'low', # กำหนดเป็นค่าเริ่มต้น
                'partner_id': partner.id,
                'partner_email': partner.email,
            }
            # เราใช้ sudo เพื่อให้ User ทุกคนที่ล็อกอินสามารถสร้าง Ticket ได้โดยไม่ติดข้อจำกัดด้านสิทธิ Create Helpdesk Ticket
            ticket = request.env['helpdesk.ticket'].sudo().create(ticket_vals)
            
            # จัดการไฟล์แนบ (ถ้ามี)
            if post.get('attachment'):
                attachments = request.httprequest.files.getlist('attachment')
                for attachment in attachments:
                    if attachment:
                        request.env['ir.attachment'].sudo().create({
                            'name': attachment.filename,
                            'type': 'binary',
                            'datas': base64.b64encode(attachment.read()),
                            'res_model': 'helpdesk.ticket',
                            'res_id': ticket.id,
                        })
            
        return request.redirect(f'/it/asset/{asset_id}?report=success')

    # === NEW: TICKETS ROUTE ===
    @http.route(['/it/tickets', '/it/tickets/page/<int:page>'], type='http', auth="user", website=True)
    def portal_my_tickets(self, page=1, problem_type=None, state=None, date_from=None, date_to=None, **kw):
        """ หน้าแสดงรายการแจ้งซ่อมของตนเอง พร้อมรองรับการกรองตามประเภท สถานะ และวันที่ """
        values = self._prepare_portal_layout_values()
        Ticket = request.env['helpdesk.ticket']
        user_tz = pytz.timezone(request.env.user.tz or 'Asia/Bangkok')
        
        domain = [('partner_id', '=', request.env.user.partner_id.id)]
        
        # กรองตามสาขาสำหรับ Manager (ถ้ามีการเลือกสาขาไว้ใน Session)
        is_manager = request.env.user.has_group('itsm_core.group_itsm_manager') or request.env.user.has_group('base.group_system')
        if is_manager:
            active_branch = request.session.get('it_active_branch_id')
            if active_branch == 'all':
                # ดูทุกสาขาที่ User มีสิทธิ์
                domain = [('company_id', 'in', request.env.user.company_ids.ids)]
            elif isinstance(active_branch, int):
                # ดูเฉพาะสาขาที่เลือก
                domain = [('company_id', '=', active_branch)]
            else:
                # กรณี Default ให้ดูทุกสาขาที่ Manager มีสิทธิ์ (หรือจะเอาแค่สาขาปัจจุบันก็ได้)
                domain = [('company_id', 'in', request.env.user.company_ids.ids)]
        
        # 1. จัดการตัวกรองพื้นฐาน
        if problem_type:
            domain.append(('problem_type', '=', problem_type))
        if state:
            if state == 'pending':
                domain.append(('state', 'in', ['new', 'in_progress']))
            else:
                domain.append(('state', '=', state))

        # 2. จัดการตัวกรองวันที่ (Date Range Filter)
        # ต้องจัดการเรื่อง Timezone เพื่อให้การค้นหาตรงกับสิ่งที่ผู้ใช้เห็นบนหน้าจอ
        if date_from:
            try:
                dt = datetime.strptime(date_from, '%Y-%m-%d')
                local_dt = user_tz.localize(datetime.combine(dt, time.min))
                utc_dt = local_dt.astimezone(pytz.utc)
                domain.append(('create_date', '>=', fields.Datetime.to_string(utc_dt)))
            except ValueError:
                pass
        
        if date_to:
            try:
                dt = datetime.strptime(date_to, '%Y-%m-%d')
                local_dt = user_tz.localize(datetime.combine(dt, time.max))
                utc_dt = local_dt.astimezone(pytz.utc)
                domain.append(('create_date', '<=', fields.Datetime.to_string(utc_dt)))
            except ValueError:
                pass
            
        # 3. เตรียมข้อมูลการแบ่งหน้า (Paging)
        ticket_count = Ticket.search_count(domain)
        
        # เตรียม URL arguments สำหรับ Pager เพื่อให้ตัวกรองยังอยู่เมื่อเปลี่ยนหน้า
        url_args = {
            'problem_type': problem_type,
            'state': state,
            'date_from': date_from,
            'date_to': date_to,
        }
        # ลบค่าที่เป็น None ออกจาก url_args
        url_args = {k: v for k, v in url_args.items() if v}

        pager = portal_pager(
            url="/it/tickets",
            url_args=url_args,
            total=ticket_count,
            page=page,
            step=self._items_per_page
        )
        
        # 4. ดึงข้อมูล Ticket ตาม Domain และ Paging
        # สำคัญ: ต้องใส่ tz ลงใน context เพื่อให้ t-field ใน XML แสดงวันที่ได้ถูกต้องตรงกับที่ใช้กรองข้อมูล
        request.env.context = dict(request.env.context, tz=user_tz.zone)
        tickets = Ticket.search(domain, limit=self._items_per_page, offset=pager['offset'], order='create_date desc')
        
        # 5. ส่งค่ากลับไปยังหน้าเว็บไซต์
        values.update({
            'tickets': tickets,
            'page_name': 'ticket',
            'pager': pager,
            'default_url': '/it/tickets',
            'date_from': date_from, # คืนค่าวันที่เพื่อให้ช่อง Input ไม่ว่างเปล่าหลังกดค้นหา
            'date_to': date_to,
            'report_success': kw.get('report') == 'success'
        })
        return request.render("itsm_core.portal_my_tickets", values)

    @http.route(['/it/expenses', '/it/expenses/page/<int:page>'], type='http', auth="user", website=True)
    def portal_my_expenses(self, page=1, **kw):
        """ หน้าแสดงรายการค่าใช้จ่ายจากการแจ้งซ่อมทั้งหมด """
        values = self._prepare_portal_layout_values()
        Ticket = request.env['helpdesk.ticket']
        
        domain = [
            ('partner_id', '=', request.env.user.partner_id.id),
            ('repair_cost', '>', 0)
        ]
        
        count = Ticket.search_count(domain)
        pager = portal_pager(
            url="/it/expenses",
            total=count,
            page=page,
            step=self._items_per_page
        )
        
        tickets = Ticket.search(domain, limit=self._items_per_page, offset=pager['offset'], order='create_date desc')
        
        values.update({
            'tickets': tickets,
            'page_name': 'expense',
            'pager': pager,
            'default_url': '/it/expenses',
        })
        return request.render("itsm_core.portal_my_expenses", values)

    @http.route(['/it/ticket/<int:ticket_id>'], type='http', auth="user", website=True)
    def portal_my_ticket_detail(self, ticket_id, **kw):
        ticket = request.env['helpdesk.ticket'].sudo().browse(ticket_id)
        # อนุญาตให้ดูได้ทั้ง: เจ้าของ ticket, เจ้าหน้าที่ IT, และ manager
        cu = request.env.user
        is_it_staff = cu.has_group('itsm_core.group_itsm_user') or cu.has_group('itsm_core.group_itsm_manager')
        is_owner = ticket.partner_id.id == cu.partner_id.id
        if not ticket.exists() or (not is_owner and not is_it_staff):
            return request.redirect('/it/tickets')

        values = self._prepare_portal_layout_values()
        attachments = request.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'helpdesk.ticket'),
            ('res_id', '=', ticket.id)
        ])

        # ดึงรายชื่อเจ้าหน้าที่ IT ทั้งหมด สำหรับ Modal โอนงาน
        it_group = request.env.ref('itsm_core.group_itsm_user').sudo()
        it_manager_group = request.env.ref('itsm_core.group_itsm_manager').sudo()
        it_staff_ids = (it_group.users | it_manager_group.users).ids
        it_staff = request.env['res.users'].sudo().browse(it_staff_ids)

        # รายการอะไหล่ที่คงเหลือสำหรับเลือกใน Modal
        available_spares = request.env['it.spare.item'].sudo().search([('qty_available', '>', 0)])

        values.update({
            'ticket': ticket,
            'attachments': attachments,
            'page_name': 'ticket',
            'it_staff': it_staff,
            'available_spares': available_spares,
            'success': kw.get('success'),
            'error': kw.get('error'),
        })
        return request.render("itsm_core.portal_ticket_page", values)

    @http.route(['/it/ticket/<int:ticket_id>/rate'], type='http', auth="user", website=True, methods=['POST'], csrf=False)
    def portal_rate_ticket(self, ticket_id, **post):
        ticket = request.env['helpdesk.ticket'].browse(ticket_id)
        if not ticket.exists() or ticket.partner_id.id != request.env.user.partner_id.id:
            return request.redirect('/it/tickets')
        
        if ticket.state == 'solved' and not ticket.rating:
            rating = post.get('rating')
            comment = post.get('rating_comment')
            if rating:
                ticket.sudo().action_close()
                ticket.sudo().write({
                    'rating': rating,
                    'rating_comment': comment,
                })
                # เพิ่มข้อความใน Chatter ว่ามีการประเมินแล้ว
                ticket.sudo().message_post(body=f"ระดับความพึงพอใจจากลูกค้า: {rating} ดาว\nความเห็น: {comment or '-'}")
                
        return request.redirect(f'/it/ticket/{ticket_id}')

    @http.route(['/it/ticket/select'], type='http', auth="user", website=True)
    def portal_ticket_type_select(self, **kw):
        """หน้าเลือกประเภทการแจ้ง: แจ้งซ่อม หรือ ร้องขอบริการ"""
        values = self._prepare_portal_layout_values()
        values['page_name'] = 'new_ticket'
        return request.render("itsm_core.portal_ticket_type_select", values)

    @http.route(['/it/ticket/new'], type='http', auth="user", website=True)
    def portal_new_ticket(self, ticket_type='incident', **kw):
        # รับ ticket_type จาก query string เช่น /it/ticket/new?ticket_type=request
        values = self._prepare_portal_layout_values()
        assets = request.env['it.asset'].sudo().search([])

        # ดึงรายชื่อเจ้าหน้าที่ IT ทั้งหมด (group_itsm_user + group_itsm_manager)
        it_group = request.env.ref('itsm_core.group_itsm_user').sudo()
        it_manager_group = request.env.ref('itsm_core.group_itsm_manager').sudo()
        it_staff = (it_group.users | it_manager_group.users)

        # ดึงหัวข้อรายละเอียดปัญหา (Dropdown Options) ที่ Admin ตั้งค่าไว้
        issue_details = request.env['itsm.issue.detail'].sudo().search([])
        
        problem_categories = request.env['itsm.problem.category'].sudo().search([('active', '=', True)])
        ticket_types = request.env['helpdesk.ticket'].fields_get(['ticket_type'])['ticket_type']['selection']

        # จัดกลุ่ม Issue Details ตามหมวดหมู่ปัญหา (problem_category_id)
        grouped_issues = []
        for cat in problem_categories:
            details = issue_details.filtered(lambda d: d.problem_category_id.id == cat.id)
            if details:
                grouped_issues.append({
                    'label': cat.name,
                    'details': details
                })
        
        # สำหรับรายละเอียดปัญหาที่ไม่มีหมวดหมู่
        other_details = issue_details.filtered(lambda d: not d.problem_category_id)
        if other_details:
            grouped_issues.append({
                'label': 'อื่นๆ (ไม่ระบุหมวดหมู่)',
                'details': other_details
            })

        values.update({
            'page_name': 'new_ticket',
            'assets': assets,
            'it_staff': it_staff,
            'grouped_issues': grouped_issues,
            'problem_categories': problem_categories,
            'ticket_types': ticket_types,
            'selected_ticket_type': ticket_type,  # pre-select ประเภทตั๋วจาก URL param
        })
        return request.render("itsm_core.portal_new_ticket_form", values)

    @http.route(['/it/ticket/submit'], type='http', auth="user", website=True, methods=['POST'], csrf=False)
    def portal_submit_ticket(self, **post):
        subject = post.get('subject', 'General IT Issue')
        
        description_select_id = post.get('description_select')
        description_other = post.get('description_other', '').strip()
        problem_type = 'other'
        
        if description_select_id == 'other':
            description = description_other
        else:
            try:
                detail_id = int(description_select_id)
                issue = request.env['itsm.issue.detail'].sudo().browse(detail_id)
                if issue.exists():
                    description = issue.name
                    problem_type = issue.problem_type
                else:
                    description = ''
            except ValueError:
                description = str(description_select_id or '')

        priority_level = 'low' # ถอดตัวเลือกออกจากหน้าเว็บแล้ว จึงตั้งเป็น low เป็นค่าเริ่มต้น
        asset_id = post.get('asset_id')
        ticket_type = post.get('ticket_type', 'incident')
        problem_category_id = post.get('problem_category_id')

        if description:
            user = request.env.user
            partner = user.partner_id
            
            # 1. ค้นหาเจ้าหน้าที่ไอที (อัตโนมัติ) ที่ประจำสาขา/บริษัทเดียวก้บผู้แจ้ง
            company_id = user.company_id.id or request.env.company.id
            it_group = request.env.ref('itsm_core.group_itsm_user').sudo()
            it_manager_group = request.env.ref('itsm_core.group_itsm_manager').sudo()
            domain = [('id', 'in', (it_group.users | it_manager_group.users).ids)]
            if company_id:
                domain.append(('company_id', '=', company_id))
            local_it = request.env['res.users'].sudo().search(domain, limit=1)
            assigned_user_id = local_it.id if local_it else False

            ticket_vals = {
                'name': subject,
                'description': description,
                'problem_type': problem_type,
                'problem_category_id': int(problem_category_id) if problem_category_id else False,
                'ticket_type': ticket_type,
                'priority_level': priority_level,
                'partner_id': partner.id,
                'partner_email': partner.email,
            }
            if asset_id:
                ticket_vals['asset_id'] = int(asset_id)
                
            # ถ้าหาเจ้าหน้าที่พบ ให้บันทึกและเปลี่ยน state เป็น in_progress อัตโนมัติเลย
            if assigned_user_id:
                ticket_vals['user_id'] = assigned_user_id
                ticket_vals['state'] = 'in_progress'

            ticket = request.env['helpdesk.ticket'].sudo().create(ticket_vals)

            # จัดการไฟล์แนบ (ถ้ามี)
            if post.get('attachment'):
                attachments = request.httprequest.files.getlist('attachment')
                for attachment in attachments:
                    if attachment:
                        request.env['ir.attachment'].sudo().create({
                            'name': attachment.filename,
                            'type': 'binary',
                            'datas': base64.b64encode(attachment.read()),
                            'res_model': 'helpdesk.ticket',
                            'res_id': ticket.id,
                        })

        return request.redirect('/it/tickets?report=success')

    @http.route(['/it/ticket/<int:ticket_id>/action'], type='http', auth='user', website=True, methods=['POST'], csrf=False)
    def portal_ticket_action(self, ticket_id, **post):
        """
        Route ดำเนินการ Ticket จาก Frontend โดยเจ้าหน้าที่ IT
        Action: start, solve, cancel
        """
        ticket = request.env['helpdesk.ticket'].sudo().browse(ticket_id)
        cu = request.env.user
        is_it_staff = cu.has_group('itsm_core.group_itsm_user') or cu.has_group('itsm_core.group_itsm_manager')
        if not ticket.exists() or not is_it_staff:
            return request.redirect('/it/tickets')

        action = post.get('action')
        try:
            if action == 'start':
                # เริ่มดำเนินการ + มอบหมายตัวเองถ้ายังไม่มีผู้รับแล้ว
                vals = {'state': 'in_progress'}
                if not ticket.user_id:
                    vals['user_id'] = cu.id
                
                # รับรายละเอียดตอนกดปุ่มเริ่มด้วย (ถ้ามี)
                repair_details = (post.get('repair_details') or '').strip()
                if repair_details:
                    vals['repair_details'] = repair_details
                
                ticket.write(vals)
                msg = '🟢 ผู้ดำเนินการ <b>%s</b> เริ่มดำเนินการคือนเคสนี้แล้ว' % cu.name
                if repair_details:
                    msg += '<br/><b>รายละเอียดเบื้องต้น:</b> %s' % repair_details
                ticket.message_post(body=msg)

            elif action == 'solve':
                # แกไขเสร็จ ต้องกรอกรายละเอียดการแก้ไข
                repair_details = (post.get('repair_details') or '').strip()
                root_cause = (post.get('root_cause_details') or '').strip()
                if not repair_details:
                    return request.redirect('/it/ticket/%d?error=กรุณาระบุรายละเอียดการแก้ไขก่อนบันทึก' % ticket_id)
                if not root_cause:
                    return request.redirect('/it/ticket/%d?error=กรุณาระบุสาเหตุที่แท้จริง (RCA) ก่อนบันทึก' % ticket_id)
                
                # รับค่าใช้จ่ายอื่นๆ (ถ้ามี)
                other_repair_cost = float(post.get('other_repair_cost') or 0.0)

                # รับค่ารายการอะไหล่แบบ Dynamic
                spare_ids = request.httprequest.form.getlist('spare_ids[]')
                spare_qtys = request.httprequest.form.getlist('spare_qtys[]')
                
                spare_lines = [(5, 0, 0)] # ลบรายการเดิมทิ้งก่อน (ถ้าพึ่งเพิ่มจากหน้าเว็บ)
                for s_id, s_qty in zip(spare_ids, spare_qtys):
                    if s_id and s_qty:
                        spare = request.env['it.spare.item'].sudo().browse(int(s_id))
                        # ระวัง: สินค้าต่องมีจำนวนเพียงพอ แต่ในที่นี้ frontend กรองมาแล้ว
                        spare_lines.append((0, 0, {
                            'spare_id': int(s_id),
                            'qty': float(s_qty),
                            'unit_price': spare.unit_price,
                        }))

                # อัปเดตข้อมูลให้ครบก่อน (แต่ยังไม่ solved) เพื่อให้ action_solve ทำงานได้สมบูรณ์
                ticket.write({
                    'repair_details': repair_details,
                    'root_cause_details': root_cause,
                    'other_repair_cost': other_repair_cost,
                    'spare_line_ids': spare_lines
                })
                
                # เรียกใช้ method action_solve จาก backend เพื่อให้ระบบไปจัดการหักสต็อกอัตโนมัติ
                ticket.action_solve()
                
                ticket.message_post(body='✅ <b>%s</b> บันทึกว่าแก้ไขเสร็จแล้ว พร้อมระบุอะไหล่และค่าใช้จ่ายเรียบร้อย' % cu.name)

            elif action == 'cancel':
                ticket.write({'state': 'cancelled'})
                ticket.message_post(body='❌ <b>%s</b> ยกเลิกเคสนี้แล้ว' % cu.name)

            return request.redirect('/it/ticket/%d?success=ดำเนินการเรียบร้อยแล้ว' % ticket_id)
        except Exception as e:
            return request.redirect('/it/ticket/%d?error=%s' % (ticket_id, str(e)[:200]))


    # === REPORT ROUTES FOR PORTAL ===
    @http.route(['/it/tickets/print/pdf'], type='http', auth="user", website=True)
    def portal_print_tickets_pdf(self, date_from=None, date_to=None, **kw):
        """ สั่งพิมพ์ PDF รายการแจ้งซ่อมของผู้ใช้งานปัจจุบัน (พร้อมกรองวันที่ตามโซนเวลา) """
        user_tz = pytz.timezone(request.env.user.tz or 'Asia/Bangkok')
        domain = [('partner_id', '=', request.env.user.partner_id.id)]
        
        if date_from:
            dt = datetime.strptime(date_from, '%Y-%m-%d')
            local_dt = user_tz.localize(datetime.combine(dt, time.min))
            utc_dt = local_dt.astimezone(pytz.utc)
            domain.append(('create_date', '>=', fields.Datetime.to_string(utc_dt)))
        if date_to:
            dt = datetime.strptime(date_to, '%Y-%m-%d')
            local_dt = user_tz.localize(datetime.combine(dt, time.max))
            utc_dt = local_dt.astimezone(pytz.utc)
            domain.append(('create_date', '<=', fields.Datetime.to_string(utc_dt)))

        tickets = request.env['helpdesk.ticket'].search(domain)
        if not tickets:
            return request.redirect('/it/tickets')
            
        pdf, _ = request.env['ir.actions.report'].sudo()._render_qweb_pdf(
            'itsm_core.report_helpdesk_ticket_list_document', 
            tickets.ids
        )
        
        pdfhttpheaders = [
            ('Content-Type', 'application/pdf'),
            ('Content-Length', len(pdf)),
            ('Content-Disposition', 'inline; filename="My_Tickets_Report.pdf"')
        ]
        return request.make_response(pdf, headers=pdfhttpheaders)

    @http.route(['/it/tickets/export/excel'], type='http', auth="user", website=True)
    def portal_export_tickets_excel(self, date_from=None, date_to=None, **kw):
        """ Export รายการแจ้งซ่อมของผู้ใช้งานสู่ Excel (พร้อมกรองวันที่และแปลงเวลาเป็นไทย) """
        user_tz = pytz.timezone(request.env.user.tz or 'Asia/Bangkok')
        domain = [('partner_id', '=', request.env.user.partner_id.id)]
        
        if date_from:
            dt = datetime.strptime(date_from, '%Y-%m-%d')
            local_dt = user_tz.localize(datetime.combine(dt, time.min))
            utc_dt = local_dt.astimezone(pytz.utc)
            domain.append(('create_date', '>=', fields.Datetime.to_string(utc_dt)))
        if date_to:
            dt = datetime.strptime(date_to, '%Y-%m-%d')
            local_dt = user_tz.localize(datetime.combine(dt, time.max))
            utc_dt = local_dt.astimezone(pytz.utc)
            domain.append(('create_date', '<=', fields.Datetime.to_string(utc_dt)))

        tickets = request.env['helpdesk.ticket'].search(domain, order='create_date desc')
        if not tickets:
            return request.redirect('/it/tickets')

        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill, Alignment
        except ImportError:
            return "Please install openpyxl: pip install openpyxl"

        wb = Workbook()
        ws = wb.active
        ws.title = "My Tickets"
        
        # Header และ Styling
        headers = ['วันที่แจ้ง', 'หัวข้อปัญหา', 'ประเภท', 'ความสำคัญ', 'สถานะ', 'ราคาค่าซ่อม']
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1B4F72", end_color="1B4F72", fill_type="solid")
        
        for col, head in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=head)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center', vertical='center')
            ws.column_dimensions[chr(64+col)].width = 25

        # ข้อมูล Ticket (แปลงเวลา UTC เป็น Local Time)
        for row, t in enumerate(tickets, 2):
            local_time = t.create_date.replace(tzinfo=pytz.utc).astimezone(user_tz)
            ws.cell(row=row, column=1, value=local_time.strftime('%d/%m/%Y %H:%M'))
            ws.cell(row=row, column=2, value=t.name or '')
            
            problem_type = dict(t._fields['problem_type'].selection).get(t.problem_type, t.problem_type or '')
            priority = dict(t._fields['priority_level'].selection).get(t.priority_level, t.priority_level or '')
            state = dict(t._fields['state'].selection).get(t.state, t.state or '')
            
            ws.cell(row=row, column=3, value=problem_type)
            ws.cell(row=row, column=4, value=priority)
            ws.cell(row=row, column=5, value=state)
            
            cost_cell = ws.cell(row=row, column=6, value=t.repair_cost or 0)
            cost_cell.number_format = '#,##0.00'

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        file_data = output.read()
        output.close()
        
        response = request.make_response(file_data, [
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', 'attachment; filename="My_IT_Service_Report.xlsx"')
        ])
        return response

    # =========================================================================
    # Knowledge Base & Help FAQ Bot
    # =========================================================================

    def _prepare_knowledge_values(self, search='', category=None, page=1):
        """เตรียมข้อมูลสำหรับหน้ารายการบทความ Knowledge Base"""
        KB = request.env['itsm.knowledge.base'].sudo()
        domain = [('active', '=', True)]
        if search:
            domain += ['|', ('name', 'ilike', search), ('content', 'ilike', search)]
        if category:
            domain.append(('category', '=', category))

        kb_count = KB.search_count(domain)
        pager = portal_pager(
            url="/it/knowledge",
            url_args={'search': search, 'category': category},
            total=kb_count,
            page=page,
            step=12
        )
        articles = KB.search(domain, limit=12, offset=pager['offset'], order='sequence, create_date desc')
        
        return {
            'articles': articles,
            'pager': pager,
            'search': search,
            'category': category,
            'page_name': 'knowledge',
        }

    @http.route(['/it/knowledge', '/it/knowledge/page/<int:page>'], type='http', auth="user", website=True)
    def portal_my_knowledge(self, page=1, search='', category=None, **kw):
        """หน้าหลักรวมบทความ Knowledge Base (FAQ)"""
        values = self._prepare_portal_layout_values()
        kb_values = self._prepare_knowledge_values(search=search, category=category, page=page)
        values.update(kb_values)
        return request.render("itsm_core.portal_knowledge_list", values)

    @http.route(['/it/knowledge/<int:kb_id>'], type='http', auth="user", website=True)
    def portal_my_knowledge_detail(self, kb_id, **kw):
        """หน้ารายละเอียดบทความแต่ละหัวข้อ"""
        article = request.env['itsm.knowledge.base'].sudo().browse(kb_id)
        if not article.exists():
            return request.redirect('/it/knowledge')
        
        values = self._prepare_portal_layout_values()
        values.update({
            'article': article,
            'page_name': 'knowledge',
        })
        return request.render("itsm_core.portal_knowledge_detail", values)

    @http.route('/it/knowledge/search', type='json', auth="user", methods=['POST'])
    def portal_knowledge_search(self, query='', limit=5, **post):
        """API สำหรับ Bot ค้นหาบทความ Knowledge Base และประมวลผลผ่าน AI (Gemini)"""
        if not query or len(query) < 2:
            return {'results': [], 'smart_answer': False}
        
        history = post.get('history', [])

        KB = request.env['itsm.knowledge.base'].sudo()
        domain = [
            ('active', '=', True),
            '|', ('name', 'ilike', query), ('content', 'ilike', query)
        ]
        articles = KB.search(domain, limit=limit, order='sequence, create_date desc')
        
        results = []
        kb_context = ""
        for art in articles:
            plain_text = tools.html2plaintext(art.content or '')
            preview = plain_text[:150] + '...' if len(plain_text) > 150 else plain_text
            kb_context += f"Title: {art.name}\nContent: {plain_text[:500]}\n---\n"
            
            results.append({
                'id': art.id,
                'title': art.name,
                'category': dict(art._fields['category'].selection).get(art.category, 'General'),
                'url': f'/it/knowledge/{art.id}',
                'preview': preview
            })
            
        # --- AI Smart Answer (Gemini) ---
        smart_answer = False
        params = request.env['ir.config_parameter'].sudo()
        api_key = params.get_param('itsm_core.gemini_api_key')
        raw_model = params.get_param('itsm_core.gemini_model')
        
        # ป้องกันต่าในฐานข้อมูลผิดพลาด เช่น บันทึกชื่อ Label เข้ามาแทนรหัส Model ทำให้เวลาเรียก API ติด 404 Not Found
        valid_models = ['gemini-2.5-flash', 'gemini-2.0-flash', 'gemini-1.5-flash', 'gemini-1.5-pro']
        if str(raw_model).strip() in valid_models:
            model_name = str(raw_model).strip()
        else:
            model_name = 'gemini-1.5-flash'

        if api_key and query:
            try:
                # สร้าง Prompt สำหรับส่งให้ Gemini แบบ General Assistant
                system_prompt = (
                    "You are a highly intelligent IT Support and General Assistant. "
                    "Provide helpful, accurate, and professional answers in THAI. "
                    "If the user asks about IT issues, provide step-by-step solutions. "
                    "You can answer general questions as well. "
                )
                if kb_context:
                    system_prompt += f"Here are some internal company articles for reference (use them if relevant to the user's company context):\n{kb_context}\n"
                
                system_prompt += "If the answer is not in the internal articles, use your general vast knowledge to answer the user directly."

                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
                headers = {'Content-Type': 'application/json'}
                
                # นำ System Prompt แทรกเข้าไปในประโยคแรกของผู้ใช้ เพื่อความเข้ากันได้กับทุกโมเดล (ไม่ต้องใช้ systemInstruction)
                contents = []
                system_injected = False

                for msg in history:
                    # ป้องกันบทสนทนาที่ไม่มีข้อความ
                    text_content = msg.get('text', '').strip()
                    if not text_content: continue

                    role = msg.get('role', 'user')
                    # แทรก System Prompt เข้าไปในคำถามแรกของผู้ใช้ (Turn 1)
                    if role == 'user' and not system_injected:
                        text_content = f"Instruction: {system_prompt}\n\nUser: {text_content}"
                        system_injected = True
                        
                    contents.append({
                        "role": role,
                        "parts": [{"text": text_content}]
                    })
                
                # หาก history ว่าง หรือยังไม่ได้แทรก (แสดงว่าเป็นคำถามแรก หรือ turn แรก)
                final_query = f"Instruction: {system_prompt}\n\nUser: {query}" if not system_injected else query
                
                contents.append({
                    "role": "user",
                    "parts": [{"text": final_query}]
                })

                payload = {
                    "contents": contents,
                    "generationConfig": {
                        "temperature": 0.7,
                        "maxOutputTokens": 1000,
                    }
                }
                
                response = requests.post(url, headers=headers, json=payload, timeout=15)
                
                if response.status_code == 200:
                    res_data = response.json()
                    if 'candidates' in res_data and res_data['candidates']:
                        smart_answer = res_data['candidates'][0]['content']['parts'][0]['text']
                    else:
                        smart_answer = "API ส่งผลลัพธ์สำเร็จ แต่ไม่มีข้อความตอบกลับจาก Gemini (โครงสร้างผิดปกติ)"
                else:
                    _logger.error(f"Gemini AI API Error: {response.text}")
                    smart_answer = f"เกิดข้อผิดพลาดจาก Gemini API (รหัส {response.status_code}): ลองตรวจสอบความถูกต้องของ API Key ครับ"
            except Exception as e:
                _logger.exception("Gemini API Exception")
                smart_answer = f"เกิดข้อผิดพลาดในระบบเชื่อมต่อ (System Error): {str(e)}"
        
        return {
            'results': results,
            'smart_answer': smart_answer
        }

    @http.route(['/it/stock'], type='http', auth="user", website=True)
    def portal_it_stock(self, **kw):
        """หน้าสรุปรายการพาร์ทและประวัติสต็อก (เฉพาะ Manager)"""
        if not request.env.user.has_group('itsm_core.group_itsm_manager') and not request.env.user.has_group('base.group_system'):
            return request.render('website.403')

        values = self._prepare_portal_layout_values()
        Spare = request.env['it.spare.item'].sudo()
        Movement = request.env['it.spare.item.movement'].sudo()
        Category = request.env['it.asset.category'].sudo()
        
        all_spares = Spare.search([], order='name')
        movements = Movement.search([], order='create_date desc')
        categories = Category.search([], order='name')
        
        values.update({
            'spares': all_spares,
            'movements': movements,
            'categories': categories,
            'page_name': 'it_stock',
        })
        return request.render("itsm_core.portal_stock_management", values)

    @http.route(['/it/stock/movement'], type='http', auth="user", methods=['POST'], website=True)
    def portal_it_stock_movement(self, **post):
        """รับค่าจากฟอร์มเพื่อบันทึกการ รับเข้า/จ่ายออก สต็อกหน้า Portal"""
        if not request.env.user.has_group('itsm_core.group_itsm_manager') and not request.env.user.has_group('base.group_system'):
            return request.render('website.403')
            
        spare_id = int(post.get('spare_id', 0))
        movement_type = post.get('movement_type')
        qty = float(post.get('qty', 0))
        note = post.get('note', '')
        
        if spare_id and movement_type and qty > 0:
            spare = request.env['it.spare.item'].sudo().browse(spare_id)
            request.env['it.spare.item.movement'].sudo().create({
                'spare_id': spare_id,
                'movement_type': movement_type,
                'qty': qty,
                'note': note,
                'user_id': request.env.user.id,
                'company_id': spare.company_id.id
            })
            return request.redirect('/it/stock?success=บันทึกรายการเรียบร้อยแล้ว')
            
        return request.redirect('/it/stock?error=ข้อมูลไม่ครบถ้วนหรือไม่ถูกต้อง')

    @http.route(['/it/stock/item/create'], type='http', auth="user", methods=['POST'], website=True)
    def portal_it_stock_item_create(self, **post):
        """รับค่าจากฟอร์มเพื่อสร้าง ITEM (พาร์ท) ใหม่ผ่าน Portal"""
        if not request.env.user.has_group('itsm_core.group_itsm_manager') and not request.env.user.has_group('base.group_system'):
            return request.render('website.403')
            
        name = post.get('name')
        code = post.get('code')
        category_id = int(post.get('category_id', 0)) or False
        qty_min = float(post.get('qty_min', 0))
        unit_price = float(post.get('unit_price', 0))
        description = post.get('description', '')
        
        if name:
            request.env['it.spare.item'].sudo().create({
                'name': name,
                'code': code,
                'category_id': category_id,
                'qty_min': qty_min,
                'unit_price': unit_price,
                'description': description,
                'company_id': request.env.company.id
            })
            return request.redirect('/it/stock?success=สร้างรายการพาร์ทใหม่สำเร็จ')
            
        return request.redirect('/it/stock?error=กรุณาระบุชื่อพาร์ท')
