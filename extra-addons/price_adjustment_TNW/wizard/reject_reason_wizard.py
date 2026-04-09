from odoo import models, fields, api
from markupsafe import Markup

class RawMaterialPriceRejectWizard(models.TransientModel):
    _name = 'raw.material.price.reject.wizard'
    _description = 'Price Adjustment Reject Wizard'

    adjustment_id = fields.Many2one('raw.material.price.adjustment', required=True)
    reason = fields.Text('Reason', required=True)

    def action_confirm(self):
        self.ensure_one()
        record = self.adjustment_id
        record.sudo().write({
            'state': 'cancel',
            'reject_reason': self.reason
        })
        
        # Notify Requester via central method
        record._notify_rejection(self.reason)

        return {'type': 'ir.actions.act_window_close'}
