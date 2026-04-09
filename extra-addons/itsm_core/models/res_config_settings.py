# -*- coding: utf-8 -*-
from odoo import models, fields, api

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    gemini_api_key = fields.Char(
        string='Gemini API Key',
        config_parameter='itsm_core.gemini_api_key',
        help="Google Gemini API Key for Smart KB Bot"
    )

    gemini_model = fields.Selection([
        ('gemini-2.5-flash', 'Gemini 2.5 Flash (Newest Stable)'),
        ('gemini-2.0-flash', 'Gemini 2.0 Flash (Fast)'),
        ('gemini-1.5-flash', 'Gemini 1.5 Flash (Standard)'),
        ('gemini-1.5-pro', 'Gemini 1.5 Pro (Powerful)'),
    ], string='Gemini Model', default='gemini-2.5-flash', config_parameter='itsm_core.gemini_model')
