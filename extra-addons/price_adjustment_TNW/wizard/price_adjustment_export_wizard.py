import io
import csv
import base64
from odoo import models, fields, api, _
from odoo.exceptions import UserError

class PriceAdjustmentExportNetsuiteWizard(models.TransientModel):
    _name = 'price.adjustment.export.netsuite.wizard'
    _description = 'Export Price Adjustments for NetSuite'

    def _get_default_adjustment_ids(self):
        return self.env.context.get('active_ids', [])

    adjustment_ids = fields.Many2many('raw.material.price.adjustment', 'adj_export_netsuite_rel', 'wizard_id', 'adj_id',
                                     string='Adjustments', default=_get_default_adjustment_ids)
    
    file_data = fields.Binary('Download File', readonly=True)
    file_name = fields.Char('File Name', readonly=True)

    def action_export(self):
        if not self.adjustment_ids:
            raise UserError(_("Please select at least one record to export."))

        output = io.StringIO()
        writer = csv.writer(output, quoting=csv.QUOTE_ALL)

        # Header Definition
        headers = [
            'ID', 
            'Subsidiary', 
            'Major Group',
            'Effective Start Date', 
            'Effective Time', 
            'Subtype', 
            'Percent Pricing', 
            'Purchasing Price (BAHT)', 
            'Vendor Pricing',
            'REMOVE'
        ]
        writer.writerow(headers)

        for adj in self.adjustment_ids:
            if adj.state != 'approved':
                continue
                
            for line in adj.line_ids:
                rows = adj._get_price_table_rows(line)
                
                # Combined Major Group string for NetSuite (e.g., "ชาวไร่พิเศษ")
                mg_display = dict(line._fields['major_group'].selection).get(line.major_group) or ""
                tc_val = line.table_category
                if tc_val == 'special':
                    major_group_export = f"{mg_display}พิเศษ"
                elif tc_val == 'total':
                    major_group_export = f"{mg_display}รวม"
                else:
                    major_group_export = mg_display
                
                # Subtype display (Matched red text in screenshot)
                subtype_display = dict(line._fields['sub_condition'].selection).get(line.sub_condition) if line.sub_condition and line.sub_condition != 'none' else ''
                
                # Vendor string: refs and names
                vendors = []
                if line.target_type == 'individual':
                    for v in line.vendor_ids:
                        v_str = f"[{v.vendor_code}] {v.name}" if v.vendor_code else v.name
                        vendors.append(v_str)
                elif line.target_type == 'group':
                    for g in line.vendor_group_ids:
                        vendors.append(f"Group: {g.name}")
                elif line.target_type == 'all':
                    vendors.append("All Vendors")
                
                vendor_str = ", ".join(vendors)
                
                # Format Date/Time (Asia/Bangkok)
                date_str = line.effective_date.strftime('%d/%m/%Y') if line.effective_date else ''
                time_str = line.effective_hour if line.effective_hour else '08:00'

                for r in rows:
                    pct = r.get('percent', 0)
                    if pct == 0 and line.table_category == 'total':
                        pct_str = "เหมา (Total)"
                    else:
                        pct_str = str(int(pct)) if pct % 1 == 0 else f"{pct:.2f}"
                    
                    price = r.get('price', 0.0)
                    
                    writer.writerow([
                        adj.name,
                        adj.subsidiary,
                        major_group_export,
                        date_str,
                        time_str,
                        subtype_display,
                        pct_str,
                        f"{price:.4f}",
                        vendor_str,
                        'No'
                    ])

        # Prepare attachment
        csv_data = output.getvalue().encode('utf-8-sig') # UTF-8 with BOM for Excel compatibility
        self.write({
            'file_data': base64.b64encode(csv_data),
            'file_name': f"NetSuite_Export_{fields.Date.today()}.csv"
        })
        
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'price.adjustment.export.netsuite.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
