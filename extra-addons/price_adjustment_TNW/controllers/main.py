import base64
import json
import logging
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import pytz

from odoo import http, fields, _, osv
from odoo.http import request
from odoo.osv import expression

_logger = logging.getLogger(__name__)

class PriceAdjustmentController(http.Controller):

    @http.route(['/price_adjustment'], type='http', auth='user', website=True)
    def price_adjustment_home(self, **kwargs):
        """ Render the Landing/Home page with pending task reminders """
        PriceAdjustment = request.env['raw.material.price.adjustment'].sudo()
        user = request.env.user
        company_ids = user.company_ids.ids
        is_admin = user.has_group('base.group_system')

        # 1. รายการรอส่งตรวจสอบ (Draft) - Requesters see their own
        draft_domain = [('state', '=', 'draft')]
        if not is_admin:
            draft_domain += [('create_uid', '=', user.id)]
        count_draft = PriceAdjustment.search_count(draft_domain)

        # 2. รายการรอตรวจสอบ (Pending Verification) - Managers/Admin
        count_to_verify = 0
        if user.has_group('price_adjustment_TNW.group_raw_material_manager') or is_admin:
            verify_domain = [('state', '=', 'to_verify')]
            if not is_admin:
                verify_domain += [('company_id', 'in', company_ids)]
            count_to_verify = PriceAdjustment.search_count(verify_domain)

        # 3. รายการรออนุมัติ (Pending Approval) - Directors/Admin
        count_to_approve = 0
        if user.has_group('price_adjustment_TNW.group_raw_material_director') or is_admin:
            approve_domain = [('state', '=', 'to_approve')]
            if not is_admin:
                approve_domain += [('company_id', 'in', company_ids)]
            count_to_approve = PriceAdjustment.search_count(approve_domain)

        return request.render('price_adjustment_TNW.price_adjustment_home_template', {
            'count_draft': count_draft,
            'count_to_verify': count_to_verify,
            'count_to_approve': count_to_approve,
        })

    @http.route(['/price_adjustment/records', '/price_adjustment/records/page/<int:page>'], type='http', auth='user', website=True)
    def price_adjustment_list(self, company_name=None, month=None, state=None, **kwargs):
        try:
            # Standard users (Requesters) can see their own requests OR any Approved ones
            domain = ['|', ('create_uid', '=', request.env.user.id), ('state', '=', 'approved')]
            
            # Managers can see more (to_verify, etc.)
            states = ['approved']
            if request.env.user.has_group('price_adjustment_TNW.group_raw_material_manager'):
                states += ['to_verify', 'to_approve', 'approved', 'cancel']
                
            # Directors can see more (to_approve, etc.)
            if request.env.user.has_group('price_adjustment_TNW.group_raw_material_director'):
                states += ['to_approve', 'approved', 'cancel']
                
            domain = ['|', ('create_uid', '=', request.env.user.id), ('state', 'in', list(set(states)))]
                
            # Viewers can ONLY see approved items
            if request.env.user.has_group('price_adjustment_TNW.group_raw_material_viewer') and not (
                request.env.user.has_group('price_adjustment_TNW.group_raw_material_manager') or 
                request.env.user.has_group('price_adjustment_TNW.group_raw_material_user')
            ):
                domain = [('state', '=', 'approved')]

            # Admin can see everything
            if request.env.user.has_group('base.group_system'):
                domain = []
            elif not request.env.user.has_group('price_adjustment_TNW.group_raw_material_viewer'):
                # For non-viewer groups (Managers, Requesters), also enforce company filtering
                domain = expression.AND([domain, ['|', ('company_id', '=', False), ('company_id', 'in', request.env.user.company_ids.ids)]])

            # Apply Filters
            if company_name and company_name != 'all':
                domain = expression.AND([domain, [('subsidiary', '=', company_name)]])

            if month:
                # month format: YYYY-MM
                try:
                    start_date = datetime.strptime(month + "-01", '%Y-%m-%d')
                    end_date = start_date + relativedelta(months=1)
                    domain = expression.AND([domain, [('create_date', '>=', start_date), ('create_date', '<', end_date)]])
                except Exception as e:
                    _logger.warning("Invalid month filter: %s", month)

            if state:
                domain = expression.AND([domain, [('state', '=', state)]])
            
            adjustments = request.env['raw.material.price.adjustment'].sudo().search(
                domain, 
                order='create_date desc'
            )

            # Get available companies for filter
            available_companies_names = request.env['raw.material.price.adjustment'].sudo().read_group([], ['subsidiary'], ['subsidiary'])
            comp_names = [c['subsidiary'] for c in available_companies_names if c['subsidiary']]
            
            companies_records = request.env['res.company'].sudo().search([('name', 'in', comp_names)])
            
            # Available months
            months = []
            now = datetime.now()
            for i in range(12):
                d = now - relativedelta(months=i)
                months.append({
                    'id': d.strftime('%Y-%m'),
                    'name': d.strftime('%B %Y')
                })

            selected_company_rec = None
            if company_name and company_name != 'all':
                 selected_company_rec = request.env['res.company'].sudo().search([('name', '=', company_name)], limit=1)

            # Check create permission
            can_manage_prices = request.env.user.has_group('price_adjustment_TNW.group_raw_material_user') or \
                                request.env.user.has_group('price_adjustment_TNW.group_raw_material_admin') or \
                                request.env.user.id == 1

            return request.render('price_adjustment_TNW.price_adjustment_list_template', {
                'adjustments': adjustments,
                'companies': companies_records,
                'available_months': months,
                'selected_company': company_name or 'all',
                'selected_company_rec': selected_company_rec,
                'selected_month': month or '',
                'can_manage_prices': can_manage_prices,
            })
        except Exception as e:
            _logger.error("Price Adjustment List Error: %s", str(e), exc_info=True)
            return request.render('http_routing.http_error', {
                        'status_code': 400,
                        'status_message': "พบข้อผิดพลาด กรุณาลองใหม่อีกครั้ง"
                    })

    @http.route('/price_adjustment/view/<model("raw.material.price.adjustment"):adjustment>', type='http', auth='user', website=True)
    def price_adjustment_detail(self, adjustment, **kwargs):
        is_creator = adjustment.create_uid.id == request.env.user.id
        is_manager = request.env.user.has_group('price_adjustment_TNW.group_raw_material_manager')
        is_director = request.env.user.has_group('price_adjustment_TNW.group_raw_material_director')
        is_admin = request.env.user.has_group('base.group_system')

        can_view = is_creator or is_admin
        if adjustment.state == 'approved':
            can_view = True
        elif is_manager and adjustment.state in ['to_verify', 'to_approve', 'cancel']:
            can_view = True
        elif is_director and adjustment.state in ['to_approve', 'cancel']:
            can_view = True

        if not can_view:
             return request.redirect('/price_adjustment')

        company = request.env['res.company'].sudo().search([('name', '=', adjustment.subsidiary)], limit=1)

        return request.render('price_adjustment_TNW.price_adjustment_detail_template', {
            'adjustment': adjustment,
            'company': company,
        })

    @http.route(['/price_adjustment/new'], type='http', auth='user', website=True)
    def price_adjustment_form(self, subsidiary=None, type_id=None, **kwargs):
        is_admin = request.env.user.has_group('price_adjustment_TNW.group_raw_material_admin') or request.env.user.id == 1 or request.env.user.has_group('base.group_system')
        is_requester = request.env.user.has_group('price_adjustment_TNW.group_raw_material_user')
        is_approver = request.env.user.has_group('price_adjustment_TNW.group_raw_material_manager') or request.env.user.has_group('price_adjustment_TNW.group_raw_material_director')
        
        if not is_admin and (not is_requester or is_approver):
            return request.render('http_routing.http_error', {'status_code': 403, 'status_message': 'Managers and Directors cannot create adjustments.'})

        Type = request.env['raw.material.type']
        Company = request.env['res.company']
        
        types = Type.search_read([], ['id', 'name', 'major_group', 'table_category', 'sub_condition'])
        companies = Company.sudo().search_read([], ['id', 'name'])
        
        # Standalone Vendor Model
        vendor_recs = request.env['raw.material.vendor'].sudo().search([('active', '=', True)])
        vendors = []
        for v in vendor_recs:
            vendors.append({
                'id': v.id,
                'name': v.name,
                'type_display': v.type_id.name or '',
                'categories': [c.name for c in v.category_id],
                'sub_condition_display': v.condition_id.name or '',
                'sub_condition_val': v.condition_id.code or ''
            })

        vendor_groups = request.env['res.partner.category'].sudo().search_read([], ['id', 'name'])
        
        price_records = request.env['raw.material.price.table'].sudo().search_read(
            [('active', '=', True)],
            ['subsidiary', 'type_id', 'min_starch', 'max_starch', 'price', 'date_start'],
            order='date_start desc'
        )
        
        price_map = {}
        for comp in companies:
            comp_name = comp['name']
            price_map[comp_name] = {t['id']: {'p25': 0.0, 'p30': 0.0} for t in types}

        for rec in price_records:
            comp_name = rec['subsidiary']
            if comp_name not in price_map: continue
            type_id_rec = rec['type_id'][0]
            if type_id_rec not in price_map[comp_name]: continue
            if rec['min_starch'] <= 25.0 <= rec['max_starch'] and price_map[comp_name][type_id_rec]['p25'] == 0.0:
                price_map[comp_name][type_id_rec]['p25'] = rec['price']
            if rec['min_starch'] <= 30.0 <= rec['max_starch'] and price_map[comp_name][type_id_rec]['p30'] == 0.0:
                price_map[comp_name][type_id_rec]['p30'] = rec['price']

        existing_lines = []
        if type_id:
            try:
                type_id_int = int(type_id)
                effective_date = fields.Date.today()
                target_subsidiary = subsidiary or request.env.company.name
                p25 = price_map.get(target_subsidiary, {}).get(type_id_int, {}).get('p25', 0.0)
                p30 = price_map.get(target_subsidiary, {}).get(type_id_int, {}).get('p30', 0.0)
                
                # Fetch vendor_ids from query string if available
                v_ids_str = request.params.get('vendor_ids', '')
                line_v_ids = [int(v) for v in v_ids_str.split(',') if v.strip().isdigit()]
                
                # Get type details for proper UI initialization
                mat_type = request.env['raw.material.type'].sudo().browse(type_id_int)
                _logger.warning(f"PRESET VALUES FOR TYPE {type_id_int}: MG={mat_type.major_group}, TC={mat_type.table_category}, SC={mat_type.sub_condition}")
                
                existing_lines.append({
                    'type_id': type_id_int,
                    'major_group': mat_type.major_group if mat_type.exists() else 'rai',
                    'table_category': mat_type.table_category if mat_type.exists() else 'normal',
                    'sub_condition': mat_type.sub_condition if mat_type.exists() else 'none',
                    'effective_date': str(effective_date),
                    'effective_hour': 8,
                    'price_25': p25,
                    'price_30': p30,
                    'remark': '',
                    'target_type': 'individual' if line_v_ids else 'all',
                    'vendor_ids': line_v_ids
                })
            except Exception: pass

        return request.render('price_adjustment_TNW.price_adjustment_form_template', {
            'types': types,
            'companies': companies,
            'price_map_json': json.dumps(price_map),
            'types_json': json.dumps(types),
            'default_subsidiary': subsidiary or request.env.company.name,
            'existing_adjustment': False,
            'existing_lines_json': json.dumps(existing_lines),
            'vendors': vendors,
            'vendors_json': json.dumps(vendors),
            'vendor_groups': vendor_groups,
            'groups_json': json.dumps(vendor_groups),
            'major_groups': [('rai', 'มันไร่'), ('lan', 'มันลาน')],
            'table_categories': [('normal', 'ปกติ'), ('special', 'พิเศษ'), ('total', 'รวม')],
            'sub_conditions': [
                ('qty', 'ปริมาณ'),
                ('quality', 'คุณภาพ'),
                ('qty_quality', 'ปริมาณ และคุณภาพ'),
                ('distance', 'ทางไกล'),
                ('adhoc', 'เฉพาะกิจ')
            ],
            'target_types': [('all', 'ผู้ขายทั้งหมด (All)'), ('individual', 'ระบุชื่อผู้ขาย (Specific Vendors)'), ('group', 'ระบุกลุ่มผู้ขาย (Vendor Groups)')],
        })

    @http.route('/price_adjustment/get_reference_price', type='json', auth='user', methods=['POST'], website=True)
    def get_reference_price(self, subsidiary, type_id, effective_datetime):
        PriceTable = request.env['raw.material.price.table']
        try:
            tz_name = request.env.user.tz or 'Asia/Bangkok'
            user_tz = pytz.timezone(tz_name)
            naive_dt = datetime.strptime(effective_datetime, '%Y-%m-%d %H:%M:%S')
            local_dt = user_tz.localize(naive_dt)
            target_dt = local_dt.astimezone(pytz.utc).replace(tzinfo=None)
            
            domain = [
                ('subsidiary', '=', subsidiary),
                ('type_id', '=', int(type_id)),
                ('active', '=', True),
                ('date_start', '<=', target_dt)
            ]
            latest_rec = PriceTable.sudo().search(domain, order='date_start desc', limit=1)
            
            if not latest_rec:
                mat_type = request.env['raw.material.type'].sudo().browse(int(type_id))
                target_type = 'all' if mat_type.table_category == 'normal' else 'individual'
                return {'p25': 0.0, 'p30': 0.0, 'target_type': target_type, 'vendor_ids': [], 'vendor_group_ids': []}
            
            latest_set = PriceTable.sudo().search([
                ('subsidiary', '=', subsidiary),
                ('type_id', '=', int(type_id)),
                ('active', '=', True),
                ('date_start', '=', latest_rec.date_start)
            ])
            
            prices = {'p25': 0.0, 'p30': 0.0, 'vendor_ids': latest_rec.vendor_ids.ids, 'vendor_group_ids': latest_rec.vendor_group_ids.ids, 'target_type': latest_rec.target_type}
            for rec in latest_set:
                if rec.min_starch <= 25.0 <= rec.max_starch: prices['p25'] = rec.price
                if rec.min_starch <= 30.0 <= rec.max_starch: prices['p30'] = rec.price
            return prices
        except Exception as e:
            _logger.error(f"Error fetching reference price: {str(e)}")
            return {'error': str(e)}

    @http.route('/price_adjustment/edit/<int:id>', type='http', auth='user', website=True)
    def price_adjustment_edit(self, id, **kwargs):
        if not (request.env.user.has_group('price_adjustment_TNW.group_raw_material_user') or request.env.user.id == 1):
            return request.render('http_routing.http_error', {'status_code': 403, 'status_message': 'Access Denied'})
        adjustment = request.env['raw.material.price.adjustment'].sudo().browse(id)
        if not adjustment.exists() or adjustment.state not in ['draft', 'cancel', 'approved']:
            return request.redirect('/price_adjustment')
            
        Type = request.env['raw.material.type']
        Company = request.env['res.company']
        types = Type.search_read([], ['id', 'name', 'major_group', 'table_category', 'sub_condition'])
        companies = Company.sudo().search_read([], ['id', 'name'])
        
        vendor_recs = request.env['raw.material.vendor'].sudo().search([('active', '=', True)])
        vendors = []
        for v in vendor_recs:
            vendors.append({
                'id': v.id, 'name': v.name, 'type_display': v.type_id.name or '',
                'categories': [c.name for c in v.category_id],
                'sub_condition_display': v.condition_id.name or ''
            })

        vendor_groups = request.env['res.partner.category'].sudo().search_read([], ['id', 'name'])
        
        price_records = request.env['raw.material.price.table'].sudo().search_read([('active', '=', True)], ['subsidiary', 'type_id', 'min_starch', 'max_starch', 'price', 'date_start'], order='date_start desc')
        price_map = {}
        for comp in companies:
            comp_name = comp['name']
            price_map[comp_name] = {t['id']: {'p25': 0.0, 'p30': 0.0} for t in types}

        for rec in price_records:
            comp_name = rec['subsidiary']
            if comp_name not in price_map: continue
            type_id_rec = rec['type_id'][0]
            if type_id_rec not in price_map[comp_name]: continue
            if rec['min_starch'] <= 25.0 <= rec['max_starch'] and price_map[comp_name][type_id_rec]['p25'] == 0.0: price_map[comp_name][type_id_rec]['p25'] = rec['price']
            if rec['min_starch'] <= 30.0 <= rec['max_starch'] and price_map[comp_name][type_id_rec]['p30'] == 0.0: price_map[comp_name][type_id_rec]['p30'] = rec['price']
                
        existing_lines = []
        for line in adjustment.line_ids:
            existing_lines.append({
                'type_id': line.type_id.id, 'major_group': line.major_group, 'table_category': line.table_category, 'sub_condition': line.sub_condition,
                'target_type': line.target_type, 'vendor_ids': ','.join(map(str, line.vendor_ids.ids)), 'vendor_group_ids': ','.join(map(str, line.vendor_group_ids.ids)),
                'effective_date': str(line.effective_date), 'effective_hour': line.effective_hour, 'price_25': line.price_25, 'price_30': line.price_30,
                'current_price_25': line.current_price_25, 'current_price_30': line.current_price_30, 'remark': line.remark or ''
            })

        return request.render('price_adjustment_TNW.price_adjustment_form_template', {
            'types': types, 'companies': companies, 'price_map_json': json.dumps(price_map), 'types_json': json.dumps(types),
            'default_subsidiary': adjustment.subsidiary, 'existing_adjustment': adjustment, 'existing_lines_json': json.dumps(existing_lines),
            'vendors': vendors, 'vendors_json': json.dumps(vendors), 'vendor_groups': vendor_groups, 'groups_json': json.dumps(vendor_groups),
            'major_groups': [('rai', 'มันไร่'), ('lan', 'มันลาน')],
            'target_types': [('all', 'ผู้ขายทั้งหมด (All)'), ('individual', 'ระบุชื่อผู้ขาย (Specific Vendors)'), ('group', 'ระบุกลุ่มผู้ขาย (Vendor Groups)')],
        })

    @http.route(['/vendor_price_table'], type='http', auth='user', website=True)
    def vendor_price_table_view(self, search=None, **kwargs):
        """ หน้าใหม่: ค้นหาราคาสำหรับผู้ขายรายบุคคล พร้อมกรองกลุ่มสินค้า (ไร่/ลาน) """
        search_vendor = None
        if search:
            search_vendor = request.env['raw.material.vendor'].sudo().search([
                '|', ('name', 'ilike', search), ('vendor_code', 'ilike', search)
            ], limit=1)

        company_results = []
        if search_vendor:
            target_group = 'rai'
            v_type_name = search_vendor.type_id.name or ''
            if 'ลาน' in v_type_name:
                target_group = 'lan'

            all_companies = request.env['res.company'].sudo().search([])
            for comp_rec in all_companies:
                vendor_lines = self._get_vendor_active_lines(search_vendor, comp_rec.name, major_group=target_group)
                if vendor_lines:
                    company_results.append({'company_rec': comp_rec, 'lines': vendor_lines})

        return request.render('price_adjustment_TNW.vendor_price_table_dashboard_template', {
            'company_results': company_results,
            'search_vendor': search_vendor,
            'search_query': search,
            'can_manage_prices': request.env.user.has_group('price_adjustment_TNW.group_raw_material_user') or request.env.user.id == 1
        })

    def _get_vendor_active_lines(self, vendor, company_name, major_group=None):
        domain_base = [('subsidiary', '=', company_name), ('adjustment_id.state', '=', 'approved'), ('effective_datetime', '<=', fields.Datetime.now())]
        if major_group: domain_base.append(('major_group', '=', major_group))

        # Priority 1: Individual assignments (Specific Vendors)
        specific_lines = request.env['raw.material.price.adjustment.line'].sudo().search(
            domain_base + [('target_type', '=', 'individual'), ('vendor_ids', 'in', [vendor.id])], 
            order='effective_datetime desc, create_date desc', limit=1
        )
        if specific_lines: return specific_lines

        # Priority 2: Group assignments (Vendor Groups)
        if vendor.category_id:
            group_lines = request.env['raw.material.price.adjustment.line'].sudo().search(
                domain_base + [('target_type', '=', 'group'), ('vendor_group_ids', 'in', vendor.category_id.ids)], 
                order='effective_datetime desc, create_date desc', limit=1
            )
            if group_lines: return group_lines

        # Priority 3: All Vendors
        all_lines = request.env['raw.material.price.adjustment.line'].sudo().search(
            domain_base + [('target_type', '=', 'all')], 
            order='effective_datetime desc, create_date desc', limit=1
        )
        return all_lines

    def _filter_latest_per_type(self, lines):
        latest = request.env['raw.material.price.adjustment.line'].sudo()
        seen_types = set()
        for line in lines:
            if line.type_id.id not in seen_types:
                if line.table_category == 'total' and line.price_25 > 0.001: latest |= line
                elif line.price_25 > 0.001 or line.price_30 > 0.001: latest |= line
                seen_types.add(line.type_id.id)
        return latest

    @http.route('/vendor/autocomplete', type='http', auth='user', website=True)
    def vendor_autocomplete(self, q=None, **kwargs):
        if not q or len(q) < 2: return request.make_response(json.dumps([]), headers=[('Content-Type', 'application/json')])
        vendors = request.env['raw.material.vendor'].sudo().search(['|', ('name', 'ilike', q), ('vendor_code', 'ilike', q)], limit=15)
        results = [{'name': v.name, 'code': v.vendor_code} for v in vendors]
        return request.make_response(json.dumps(results), headers=[('Content-Type', 'application/json')])

    @http.route(['/price_table'], type='http', auth='user', website=True)
    def price_table_view(self, subsidiary=None, adjustment_id=None, **kwargs):
        view_adjustment = None
        if adjustment_id:
            adj = request.env['raw.material.price.adjustment'].sudo().browse(int(adjustment_id))
            if adj.exists(): view_adjustment = adj; subsidiary = adj.subsidiary

        target_subs = (subsidiary or request.env.company.name).strip()
        comp = request.env['res.company'].sudo().search(['|', ('name', '=', target_subs), ('name', 'ilike', target_subs.replace(' ', '%'))], limit=1)
        actual_subsidiary_name = comp.name if comp else target_subs

        latest_prices = request.env['raw.material.price.adjustment.line'].sudo()
        if view_adjustment:
            latest_prices = view_adjustment.sudo()._get_report_active_lines()
        else:
            all_types = request.env['raw.material.type'].sudo().search([('active', '=', True)], order='id asc')
            for mat_type in all_types:
                domain = [('type_id', '=', mat_type.id), ('subsidiary', '=', actual_subsidiary_name), ('adjustment_id.state', '=', 'approved'), ('effective_datetime', '<=', fields.Datetime.now())]
                latest_line = request.env['raw.material.price.adjustment.line'].sudo().search(domain, order='effective_datetime desc, create_date desc', limit=1)
                if latest_line:
                    if (latest_line.table_category == 'total' and latest_line.price_25 > 0.001) or (latest_line.price_25 > 0.001 or latest_line.price_30 > 0.001):
                        latest_prices |= latest_line

        available_subsidiaries = request.env['res.company'].sudo().search_read([], ['name', 'logo'])
        return request.render('price_adjustment_TNW.price_table_dashboard_template', {
            'selected_subsidiary': subsidiary, 'lines': latest_prices, 'companies': available_subsidiaries, 'view_adjustment': view_adjustment,
            'can_manage_prices': request.env.user.has_group('price_adjustment_TNW.group_raw_material_user') or request.env.user.id == 1
        })

    @http.route('/price_adjustment/submit', type='http', auth='user', website=True, methods=['POST'])
    def price_adjustment_submit(self, **post):
        is_admin = request.env.user.has_group('price_adjustment_TNW.group_raw_material_admin') or request.env.user.id == 1 or request.env.user.has_group('base.group_system')
        is_requester = request.env.user.has_group('price_adjustment_TNW.group_raw_material_user')
        is_approver = request.env.user.has_group('price_adjustment_TNW.group_raw_material_manager') or request.env.user.has_group('price_adjustment_TNW.group_raw_material_director')
        
        if not is_admin and (not is_requester or is_approver):
             return request.render('http_routing.http_error', {'status_code': 403, 'status_message': 'Access Denied: Managers and Directors cannot submit price adjustments.'})

        lines_data = {}
        for key, value in post.items():
            if key.startswith('type_id_') and value:
                suffix = key.split('type_id_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['type_id'] = int(value)
            elif key.startswith('price_25_') and value:
                suffix = key.split('price_25_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['price_25'] = float(value)
            elif key.startswith('price_30_') and value:
                suffix = key.split('price_30_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['price_30'] = float(value)
            elif key.startswith('current_price_25_') and value:
                suffix = key.split('current_price_25_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['current_price_25'] = float(value)
            elif key.startswith('current_price_30_') and value:
                suffix = key.split('current_price_30_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['current_price_30'] = float(value)
            elif key.startswith('remark_') and value:
                suffix = key.split('remark_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['remark'] = value
            elif key.startswith('effective_date_') and value:
                suffix = key.split('effective_date_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['effective_date'] = value
            elif key.startswith('effective_hour_') and value:
                suffix = key.split('effective_hour_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['effective_hour'] = value
            elif key.startswith('major_group_') and value:
                suffix = key.split('major_group_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['major_group'] = value
            elif key.startswith('table_category_') and value:
                suffix = key.split('table_category_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['table_category'] = value
            elif key.startswith('sub_condition_') and value:
                suffix = key.split('sub_condition_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['sub_condition'] = value
            elif key.startswith('target_type_') and value:
                suffix = key.split('target_type_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['target_type'] = value
            elif key.startswith('vendor_ids_') and value:
                suffix = key.split('vendor_ids_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['vendor_ids'] = value
            elif key.startswith('vendor_group_ids_') and value:
                suffix = key.split('vendor_group_ids_')[1]
                if suffix not in lines_data: lines_data[suffix] = {}
                lines_data[suffix]['vendor_group_ids'] = value

        # Validate for Duplicates
        seen_types = set()
        for suffix, data in lines_data.items():
            if 'type_id' in data:
                if data['type_id'] in seen_types:
                    return request.render('http_routing.http_error', {
                        'status_code': 400,
                        'status_message': "พบข้อผิดพลาด: คุณไม่สามารถเลือกประเภทมันสำปะหลัง (ตารางราคา) ซ้ำกันในใบปรับราคาเดียวกันได้ กรุณากลับไปตรวจสอบและแก้ไขอีกครั้ง"
                    })
                seen_types.add(data['type_id'])

        # Create lines
        line_commands = []
        for suffix, data in lines_data.items():
            if 'type_id' in data and 'price_25' in data and 'price_30' in data:
                 v_ids = data.get('vendor_ids', '').split(',')
                 v_ids = [int(i) for i in v_ids if i.strip()]
                 vg_ids = data.get('vendor_group_ids', '').split(',')
                 vg_ids = [int(i) for i in vg_ids if i.strip()]
                 
                 tt = data.get('target_type')
                 if not tt:
                     if v_ids: tt = 'individual'
                     elif vg_ids: tt = 'group'
                     else: tt = 'all'

                 line_commands.append((0, 0, {
                    'type_id': data['type_id'],
                    'major_group': data.get('major_group', 'rai'),
                    'table_category': data.get('table_category', 'normal'),
                    'sub_condition': data.get('sub_condition', 'none'),
                    'target_type': tt,
                    'vendor_ids': [(6, 0, v_ids)],
                    'vendor_group_ids': [(6, 0, vg_ids)],
                    'price_25': data['price_25'],
                    'price_30': data['price_30'],
                    'current_price_25': data.get('current_price_25', 0.0),
                    'current_price_30': data.get('current_price_30', 0.0),
                    'remark': data.get('remark', ''),
                    'effective_date': data.get('effective_date'),
                    'effective_hour': data.get('effective_hour', 8),
                }))
        
        if not line_commands:
            return request.render('http_routing.http_error', {
                        'status_code': 400,
                        'status_message': "พบข้อผิดพลาด: คุณไม่สามารถเลือกประเภทมันสำปะหลัง (ตารางราคา) ซ้ำกันในใบปรับราคาเดียวกันได้ กรุณากลับไปตรวจสอบและแก้ไขอีกครั้ง"
                    })
        
        existing_id = post.get('existing_id')
        if existing_id:
            adjustment = request.env['raw.material.price.adjustment'].sudo().browse(int(existing_id))
            if adjustment.state not in ['draft', 'cancel', 'approved'] or adjustment.create_uid.id != request.env.user.id:
                 return request.redirect('/price_adjustment')
            
            adjustment.line_ids.unlink()
            vals = {
                'subsidiary': post.get('subsidiary'),
                'reason': post.get('reason'),
                'line_ids': line_commands,
                'state': 'draft'
            }
                
            adjustment.sudo().write(vals)
            adjustment.sudo().message_post(body="**⚠️ เอกสารมีการแก้ไขข้อมูล (Revised)**<br/>ผู้ใช้งานทำการกดแก้ไข (Edit) รายการ, ราคา หรือเป้าหมายผู้ขาย เรียบร้อยแล้ว", subtype_xmlid='mail.mt_note')
        else:
            vals = {
                'subsidiary': post.get('subsidiary'),
                'reason': post.get('reason'),
                'line_ids': line_commands
            }
            adjustment = request.env['raw.material.price.adjustment'].sudo().create(vals)
        
        is_draft = post.get('action') == 'draft'
        
        if not is_draft:
            try:
                adjustment.with_user(request.env.user).action_request_verify()
            except Exception as e:
                import logging
                _logger = logging.getLogger(__name__)
                _logger.error("Error submitting price adjustment for verification: %s", str(e))
                return request.make_response(
                    f"<html><body style='padding:2em;font-family:sans-serif;'><h2>Error Submitting Verification</h2><p style='color:red;'>{str(e)}</p><button onclick='window.history.back()'>Go Back</button></body></html>"
                )
                
        return request.redirect('/price_table?subsidiary=%s&adjustment_id=%s' % (adjustment.subsidiary, adjustment.id))

    @http.route('/price_adjustment/action/<string:action_name>/<int:id>', type='http', auth='user', website=True)
    def price_adjustment_action(self, action_name, id, **kwargs):
        adjustment = request.env['raw.material.price.adjustment'].sudo().browse(id)
        if not adjustment.exists():
            return request.redirect('/price_adjustment')

        try:
            if action_name == 'request_verify' and adjustment.create_uid.id == request.env.user.id and adjustment.state == 'draft':
                adjustment.with_user(request.env.user).action_request_verify()
            
            elif action_name == 'verify' and request.env.user.has_group('price_adjustment_TNW.group_raw_material_manager') and adjustment.state == 'to_verify':
                adjustment.with_user(request.env.user).action_verify()
                
            elif action_name == 'approve' and request.env.user.has_group('price_adjustment_TNW.group_raw_material_director') and adjustment.state == 'to_approve':
                adjustment.with_user(request.env.user).action_approve()
                
        except Exception as e:
            from odoo.exceptions import UserError
            import logging
            _logger = logging.getLogger(__name__)
            _logger.error("Error performing workflow action %s: %s", action_name, str(e))
            error_msg = str(e) if isinstance(e, UserError) else "An unexpected error occurred."
            return request.make_response(
                f"<html><body style='padding:2em;font-family:sans-serif;'><h2>Error Executing Action</h2><p style='color:red;'>{error_msg}</p><button onclick='window.history.back()'>Go Back</button></body></html>"
            )
            
        return request.redirect('/price_adjustment/view/%s' % adjustment.id)

    @http.route('/price_adjustment/print/<int:id>', type='http', auth='user', website=True)
    def price_adjustment_print(self, id, **kwargs):
        adjustment = request.env['raw.material.price.adjustment'].sudo().browse(id)
        if not adjustment.exists():
            return request.redirect('/price_adjustment')
        
        # Use existing report action
        report = request.env.ref('price_adjustment_TNW.action_report_price_table').sudo()
        pdf_content, content_type = report._render_qweb_pdf(report, res_ids=[adjustment.id])
        
        pdf_http_headers = [
            ('Content-Type', 'application/pdf'),
            ('Content-Length', len(pdf_content)),
            ('Content-Disposition', f'inline; filename="Price_Table_{adjustment.name}.pdf"'),
        ]
        return request.make_response(pdf_content, headers=pdf_http_headers)

    @http.route('/price_table/print', type='http', auth='user', website=True)
    def price_table_print(self, subsidiary=None, **kwargs):
        if not subsidiary:
            subsidiary = request.env.company.name

        target_subs = subsidiary.strip()
        comp = request.env['res.company'].sudo().search(['|', ('name', '=', target_subs), ('name', 'ilike', target_subs.replace(' ', '%'))], limit=1)
        if not comp and len(target_subs) > 5:
            comp = request.env['res.company'].sudo().search([('name', 'ilike', target_subs[:10] + '%')], limit=1)
        
        actual_subsidiary_name = comp.name if comp else target_subs

        # Create a temporary/dummy adjustment record to hold the state for printing
        dummy_adj = request.env['raw.material.price.adjustment'].sudo().create({
            'subsidiary': actual_subsidiary_name, # Normalized
            'state': 'approved',
            'reason': f'Current Price List for {actual_subsidiary_name}',
            'name': 'LATEST',
        })
        
        # Manually populate dummy lines from current active prices
        all_types = request.env['raw.material.type'].sudo().search([('active', '=', True)], order='id asc')
        for mat_type in all_types:
            domain = [
                ('type_id', '=', mat_type.id),
                ('subsidiary', '=', actual_subsidiary_name),
                ('adjustment_id.state', '=', 'approved'),
                ('effective_datetime', '<=', fields.Datetime.now())
            ]
            latest_line = request.env['raw.material.price.adjustment.line'].sudo().search(
                domain, order='effective_datetime desc, create_date desc', limit=1
            )
            if latest_line:
                valid_price = False
                if latest_line.table_category == 'total':
                    valid_price = latest_line.price_25 > 0.001
                else:
                    valid_price = latest_line.price_25 > 0.001 or latest_line.price_30 > 0.001
                    
                if valid_price:
                    # Copy relevant fields to new line on dummy doc
                    request.env['raw.material.price.adjustment.line'].sudo().create({
                        'adjustment_id': dummy_adj.id,
                        'type_id': latest_line.type_id.id,
                        'major_group': latest_line.major_group,
                        'table_category': latest_line.table_category,
                        'sub_condition': latest_line.sub_condition,
                        'price_25': latest_line.price_25,
                        'price_30': latest_line.price_30,
                        'effective_date': latest_line.effective_date,
                        'effective_hour': latest_line.effective_hour,
                        'effective_datetime': latest_line.effective_datetime,
                        'target_type': latest_line.target_type,
                        'vendor_ids': [(6, 0, latest_line.vendor_ids.ids)],
                        'vendor_group_ids': [(6, 0, latest_line.vendor_group_ids.ids)],
                    })
        
        # Render PDF
        report = request.env.ref('price_adjustment_TNW.action_report_price_table').sudo()
        try:
            pdf_content, content_type = report._render_qweb_pdf(report, res_ids=[dummy_adj.id])
        finally:
            # Clean up dummy record immediately, even if rendering fails
            dummy_adj.unlink()
        
        pdf_http_headers = [
            ('Content-Type', 'application/pdf'),
            ('Content-Length', len(pdf_content)),
            ('Content-Disposition', 'inline; filename="Current_Price_Table.pdf"'),
        ]
        return request.make_response(pdf_content, headers=pdf_http_headers)

    @http.route('/price_adjustment/save_override', type='json', auth='user', methods=['POST'], website=True)
    def save_price_override(self, line_id, percent, price, **kwargs):
        line = request.env['raw.material.price.adjustment.line'].sudo().browse(int(line_id))
        if not line.exists():
            return {'status': 'error', 'message': 'Line not found'}
        
        # Check permissions: can only edit if in draft state
        if line.adjustment_id.state != 'draft':
             return {'status': 'error', 'message': 'Cannot edit record unless in DRAFT state.'}
             
        # Check if it's an anchor percent - user said lock 25/30 in review page
        if int(percent) in [25, 30]:
             return {'status': 'error', 'message': 'Cannot edit 25% or 30% here. Use the main adjustment form.'}
             
        overrides = line.price_overrides or {}
        overrides[str(percent)] = float(price)
        line.write({'price_overrides': overrides})
        return {'status': 'success'}

    @http.route('/price_adjustment/reject/<int:id>', type='http', auth='user', website=True, methods=['POST'])
    def price_adjustment_reject(self, id, **post):
        adjustment = request.env['raw.material.price.adjustment'].sudo().browse(id)
        if not adjustment.exists():
            return request.redirect('/price_adjustment')
            
        is_manager = request.env.user.has_group('price_adjustment_TNW.group_raw_material_manager') and adjustment.state == 'to_verify'
        is_director = request.env.user.has_group('price_adjustment_TNW.group_raw_material_director') and adjustment.state == 'to_approve'
        
        if is_manager or is_director:
            reason = post.get('reject_reason', 'No reason provided.')
            adjustment.reject_reason = reason
            adjustment.action_cancel()
            
            # Notify Requester
            adjustment.with_user(request.env.user)._notify_rejection(reason)
            
        return request.redirect('/price_adjustment/view/%s' % adjustment.id)

    @http.route('/vendor', type='http', auth='user', website=True)
    def vendor_list(self, search='', **kwargs):
        domain = []
        if search: domain += [('name', 'ilike', search)]
        vendors = request.env['raw.material.vendor'].sudo().search(domain, order='name asc')
        type_land = request.env.ref('price_adjustment_TNW.vendor_type_land', False)
        type_farmer = request.env.ref('price_adjustment_TNW.vendor_type_farmer', False)
        land_vendors = vendors.filtered(lambda v: v.type_id == type_land)
        farmer_vendors = vendors.filtered(lambda v: v.type_id == type_farmer)
        get_grade = lambda v: v.average_grade or '-'
        can_manage_vendors = request.env.user.has_group('price_adjustment_TNW.group_raw_material_user') or request.env.user.id == 1
        return request.render('price_adjustment_TNW.vendor_list_template', {
            'land_vendors': land_vendors, 'farmer_vendors': farmer_vendors, 'search': search, 'get_grade': get_grade,
            'can_manage_vendors': can_manage_vendors, 'is_admin': request.env.user.id == 1
        })

    @http.route('/vendor/save', type='http', auth='user', website=True, methods=['POST'], csrf=False)
    def vendor_save(self, **post):
        try:
            vendor_id = post.get('vendor_id')
            vals = {
                'name': post.get('name'), 'vendor_code': post.get('vendor_code'), 'phone': post.get('phone'), 'mobile': post.get('mobile'),
                'email': post.get('email'), 'street': post.get('street'), 'type_id': int(post.get('type_id')) if post.get('type_id') else False,
                'condition_id': int(post.get('condition_id')) if post.get('condition_id') else False,
                'target_monthly_quantity': float(post.get('target_monthly_quantity')) if post.get('target_monthly_quantity') else 0.0,
                'target_starch_percent': float(post.get('target_starch_percent')) if post.get('target_starch_percent') else 30.0,
            }
            if vendor_id:
                request.env['raw.material.vendor'].sudo().browse(int(vendor_id)).write(vals)
            else:
                request.env['raw.material.vendor'].sudo().create(vals)
            return request.redirect('/vendor?status=success')
        except Exception as e:
            _logger.error("Vendor Save Error: %s", str(e))
            return request.render('http_routing.http_error', {'status_code': 500, 'status_message': str(e)})

    @http.route('/vendor/evaluation', type='http', auth='user', website=True)
    def evaluation_list(self, vendor_id=None, company_id=None, **kwargs):
        if not (request.env.user.has_group('price_adjustment_TNW.group_raw_material_manager') or 
                request.env.user.has_group('price_adjustment_TNW.group_raw_material_director') or
                request.env.user.has_group('price_adjustment_TNW.group_raw_material_user')):
            return request.render('http_routing.http_error', {'status_code': 403, 'status_message': 'Access Denied'})

        domain = []
        if vendor_id:
            domain.append(('vendor_id', '=', int(vendor_id)))
        if company_id:
            domain.append(('company_id', '=', int(company_id)))

        evaluations = request.env['raw.material.vendor.evaluation'].sudo().search(domain, order='evaluation_date desc')
        vendors = request.env['raw.material.vendor'].sudo().search([], order='name')
        companies = request.env['res.company'].sudo().search([])

        type_land = request.env.ref('price_adjustment_TNW.vendor_type_land', False)
        type_farmer = request.env.ref('price_adjustment_TNW.vendor_type_farmer', False)

        return request.render('price_adjustment_TNW.evaluation_dashboard_template', {
            'evaluations': evaluations,
            'vendors': vendors,
            'companies': companies,
            'type_land': type_land,
            'type_farmer': type_farmer,
            'filter_vendor_id': int(vendor_id) if vendor_id else None,
            'filter_company_id': int(company_id) if company_id else None,
            'can_manage_vendors': request.env.user.has_group('price_adjustment_TNW.group_raw_material_user') or request.env.user.id == 1
        })

    @http.route('/vendor/evaluation/<int:eval_id>', type='http', auth='user', website=True)
    def evaluation_detail(self, eval_id, **kwargs):
        if not (request.env.user.has_group('price_adjustment_TNW.group_raw_material_manager') or 
                request.env.user.has_group('price_adjustment_TNW.group_raw_material_director') or
                request.env.user.has_group('price_adjustment_TNW.group_raw_material_user')):
            return request.render('http_routing.http_error', {'status_code': 403, 'status_message': 'Access Denied'})
            
        evaluation = request.env['raw.material.vendor.evaluation'].sudo().browse(eval_id)
        if not evaluation.exists():
            return request.not_found()
            
        return request.render('price_adjustment_TNW.evaluation_detail_template', {
            'evaluation': evaluation,
            'can_manage_vendors': request.env.user.has_group('price_adjustment_TNW.group_raw_material_user') or request.env.user.id == 1
        })

    @http.route('/vendor/evaluation/add', type='http', auth='user', website=True)
    def evaluation_add(self, vendor_id=None, **kwargs):
        if not (request.env.user.has_group('price_adjustment_TNW.group_raw_material_user') or request.env.user.id == 1):
            return request.render('http_routing.http_error', {'status_code': 403, 'status_message': 'Access Denied'})
            
        vendors = request.env['raw.material.vendor'].sudo().search([('active', '=', True)], order='name asc')
        type_land = request.env.ref('price_adjustment_TNW.vendor_type_land', False)
        type_farmer = request.env.ref('price_adjustment_TNW.vendor_type_farmer', False)
        
        land_vendors = vendors.filtered(lambda v: v.type_id == type_land)
        farmer_vendors = vendors.filtered(lambda v: v.type_id == type_farmer)
        
        companies = request.env['res.company'].sudo().search([])
        criteria = request.env['raw.material.vendor.evaluation.criteria'].sudo().search([('active', '=', True)])
        
        selected_vendor = False
        if vendor_id:
            selected_vendor = request.env['raw.material.vendor'].sudo().browse(int(vendor_id))
            if not selected_vendor.exists():
                selected_vendor = False

        # Build Multi-Company Target JSON
        target_map = {}
        target_recs = request.env['raw.material.vendor.target'].sudo().search([])
        for v in (land_vendors | farmer_vendors | (selected_vendor or request.env['raw.material.vendor'])):
            v_targets = {
                'default': {
                    'target_quantity': v.target_monthly_quantity or 0,
                    'target_starch': v.target_starch_percent or 30
                }
            }
            v_recs = target_recs.filtered(lambda r: r.vendor_id.id == v.id)
            for r in v_recs:
                v_targets[str(r.company_id.id)] = {
                    'target_quantity': r.target_monthly_quantity,
                    'target_starch': r.target_starch_percent
                }
            target_map[str(v.id)] = v_targets

        return request.render('price_adjustment_TNW.evaluation_form_template', {
            'land_vendors': land_vendors,
            'farmer_vendors': farmer_vendors,
            'companies': companies,
            'default_company_id': request.env.company.id,
            'criteria': criteria,
            'criteria_json': json.dumps([{
                'id': c.id,
                'name': c.name,
                'weight': c.weight,
                'max_score': c.max_score,
                'method': c.calculation_method
            } for c in criteria]),
            'selected_vendor': selected_vendor,
            'current_date': fields.Date.today(),
            'vendor_targets_json': json.dumps(target_map)
        })

    @http.route('/vendor/evaluation/save', type='http', auth='user', website=True, methods=['POST'], csrf=False)
    def evaluation_save(self, **post):
        if not (request.env.user.has_group('price_adjustment_TNW.group_raw_material_user') or request.env.user.id == 1):
            return request.render('http_routing.http_error', {'status_code': 403, 'status_message': 'Access Denied'})
        try:
            vendor_id = int(post.get('vendor_id'))
            company_id = int(post.get('company_id'))
            remark = post.get('remark')
            
            company = request.env['res.company'].sudo().browse(company_id)
            vendor = request.env['raw.material.vendor'].sudo().browse(vendor_id)
            
            target_rec = request.env['raw.material.vendor.target'].sudo().search([
                ('vendor_id', '=', vendor.id),
                ('company_id', '=', company.id)
            ], limit=1)
            
            t_qty = target_rec.target_monthly_quantity if target_rec else vendor.target_monthly_quantity
            t_starch = target_rec.target_starch_percent if target_rec else vendor.target_starch_percent

            eval_rec = request.env['raw.material.vendor.evaluation'].sudo().create({
                'vendor_id': vendor_id,
                'company_id': company_id,
                'subsidiary': company.name,
                'remark': remark,
                'evaluator_id': request.env.user.id,
                'actual_quantity': float(post.get('actual_quantity', 0)),
                'actual_starch_percent': float(post.get('actual_starch_percent', 0)),
                'impurity_weight': float(post.get('impurity_weight', 0)),
                'target_quantity': t_qty,
                'target_starch_percent': t_starch,
            })
            
            criteria = request.env['raw.material.vendor.evaluation.criteria'].sudo().search([('active', '=', True)])
            for c in criteria:
                line_vals = {
                    'evaluation_id': eval_rec.id,
                    'criteria_id': c.id,
                }
                if c.calculation_method == 'manual':
                    score_key = f'score_{c.id}'
                    if score_key in post:
                        line_vals['score'] = int(post[score_key])
                
                request.env['raw.material.vendor.evaluation.line'].sudo().create(line_vals)
            
            eval_rec._compute_total_score()
            return request.redirect('/vendor/evaluation?status=success')
        except Exception as e:
            _logger.error("Evaluation Save Error: %s", str(e))
            return request.render('http_routing.http_error', {'status_code': 500, 'status_message': str(e)})

    @http.route('/vendor/dashboard', type='http', auth='user', website=True)
    def vendor_dashboard(self, company_id=None, **kwargs):
        if not (request.env.user.has_group('price_adjustment_TNW.group_raw_material_manager') or 
                request.env.user.has_group('price_adjustment_TNW.group_raw_material_director') or
                request.env.user.has_group('price_adjustment_TNW.group_raw_material_user')):
            return request.render('http_routing.http_error', {'status_code': 403, 'status_message': 'Access Denied'})

        domain = [('active', '=', True)]
        eval_domain = []
        if company_id:
            eval_domain = [('company_id', '=', int(company_id))]
            
        total_vendors = request.env['raw.material.vendor'].sudo().search_count(domain)
        grade_counts = {'A': 0, 'B': 0, 'C': 0, 'D': 0, '-': 0}
        
        all_vendors = request.env['raw.material.vendor'].sudo().search(domain)
        for v in all_vendors:
            if company_id:
                evals = request.env['raw.material.vendor.evaluation'].sudo().search([
                    ('vendor_id', '=', v.id),
                    ('company_id', '=', int(company_id))
                ])
                if evals:
                    avg = sum(evals.mapped('total_score')) / len(evals)
                    if avg >= 85: g = 'A'
                    elif avg >= 70: g = 'B'
                    elif avg >= 60: g = 'C'
                    elif avg >= 50: g = 'D'
                    else: g = 'F'
                else:
                    g = '-'
            else:
                g = v.average_grade
                
            if not g or g == '-': 
                grade_counts['-'] += 1
                continue
            if g in ('A+', 'A-', 'A'): grade_counts['A'] += 1
            elif g in ('B+', 'B-', 'B'): grade_counts['B'] += 1
            elif g in ('C+', 'C-', 'C'): grade_counts['C'] += 1
            elif g in ('D+', 'D-', 'D', 'F', 'เกรด F'): grade_counts['D'] += 1
        
        recent_evaluations = request.env['raw.material.vendor.evaluation'].sudo().search(eval_domain, limit=10, order='evaluation_date desc')

        criteria_stats = []
        all_criteria = request.env['raw.material.vendor.evaluation.criteria'].sudo().search([('active', '=', True)])
        for c in all_criteria:
            line_domain = [('criteria_id', '=', c.id)]
            if company_id:
                line_domain += [('evaluation_id.company_id', '=', int(company_id))]
            lines = request.env['raw.material.vendor.evaluation.line'].sudo().search(line_domain)
            avg = sum(lines.mapped('score')) / len(lines) if lines else 0
            criteria_stats.append({'name': c.name, 'avg': round(avg, 2), 'max': c.max_score})

        companies = request.env['res.company'].sudo().search([])

        return request.render('price_adjustment_TNW.vendor_dashboard_template', {
            'total_vendors': total_vendors,
            'grade_counts': grade_counts,
            'recent_evaluations': recent_evaluations,
            'criteria_stats': criteria_stats,
            'companies': companies,
            'selected_company_id': int(company_id) if company_id else None,
        })

