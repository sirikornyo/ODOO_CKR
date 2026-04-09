from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class RawMaterialVendorEvaluationCriteria(models.Model):
    _name = 'raw.material.vendor.evaluation.criteria'
    _description = 'หัวข้อการให้คะแนนแบบประเมิน'
    _order = 'sequence, id'

    name = fields.Char(string='หัวข้อการประเมิน', required=True, translate=True)
    sequence = fields.Integer(string='ลำดับ', default=10)
    max_score = fields.Integer(string='คะแนนเต็ม', default=5)
    weight = fields.Float(string='น้ำหนัก (%)', default=10.0, help="น้ำหนักความสำคัญของหัวข้อนี้")
    calculation_method = fields.Selection([
        ('manual', 'กรอกคะแนนเอง (Manual)'),
        ('quantity', 'คำนวณจากปริมาณ (Quantity)'),
        ('quality', 'คำนวณจากคุณภาพ (Starch %)'),
        ('impurity', 'คำนวณจากสิ่งเจือปน (Impurity)')
    ], string='วิธีคำนวณ', default='manual', required=True)
    active = fields.Boolean(default=True)

class RawMaterialVendorEvaluationLine(models.Model):
    _name = 'raw.material.vendor.evaluation.line'
    _description = 'รายละเอียดคะแนนประเมิน'

    evaluation_id = fields.Many2one('raw.material.vendor.evaluation', ondelete='cascade')
    criteria_id = fields.Many2one('raw.material.vendor.evaluation.criteria', string='หัวข้อ', required=True)
    max_score = fields.Integer(related='criteria_id.max_score', readonly=True)
    weight = fields.Float(related='criteria_id.weight', readonly=True)
    score = fields.Integer(string='คะแนนที่ได้', default=0)
    weighted_score = fields.Float(string='คะแนนถ่วงน้ำหนัก', compute='_compute_weighted_score', store=True)

    @api.depends('score', 'weight', 'max_score')
    def _compute_weighted_score(self):
        for rec in self:
            # คำนวณ: (คะแนนที่ได้ / คะแนนเต็ม) * น้ำหนัก
            if rec.max_score > 0:
                # ตัวอย่าง: (4 / 5) * 40 = 32 คะแนน
                rec.weighted_score = (rec.score / rec.max_score) * rec.weight
            else:
                rec.weighted_score = 0.0

    @api.constrains('score')
    def _check_score(self):
        for rec in self:
            # ดึงค่าคะแนนเต็มจาก criteria
            if rec.score > rec.max_score:
                raise ValidationError(f"หัวข้อ '{rec.criteria_id.name}' ให้คะแนนได้ไม่เกิน {rec.max_score} (คุณกรอกมา {rec.score})")
            if rec.score < 0:
                raise ValidationError("คะแนนต้องไม่ติดลบ")

class RawMaterialVendorEvaluation(models.Model):
    _name = 'raw.material.vendor.evaluation'
    _description = 'Vendor Evaluation & Scoring'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'evaluation_date desc'

    name = fields.Char(string='เลขที่แบบประเมิน', readonly=True, copy=False, default='New')
    vendor_id = fields.Many2one('raw.material.vendor', string='ผู้ขาย/Vendor', required=True, tracking=True)
    evaluation_date = fields.Date(string='วันที่ประเมิน', default=fields.Date.context_today, required=True, tracking=True)
    evaluator_id = fields.Many2one('res.users', string='ผู้ประเมิน', default=lambda self: self.env.user)
    
    @api.model
    def _default_subsidiary(self):
        return self.env.company.name

    subsidiary = fields.Char(string='บริษัท', required=True, tracking=True, default=_default_subsidiary)
    company_id = fields.Many2one('res.company', string='Company', required=False, index=True, default=lambda self: self.env.company)

    # ปรับปรุงให้รองรับการเพิ่ม/ลดหัวข้อได้เองผ่าน One2many
    line_ids = fields.One2many('raw.material.vendor.evaluation.line', 'evaluation_id', string='คะแนนการประเมิน', copy=True)
    
    # ข้อมูลดิบสำหรับการคำนวณอัตโนมัติ (Raw Metrics)
    actual_quantity = fields.Float(string='ปริมาณที่มาขายจริง (ตัน)', help="จำนวนที่มาขายจริงใน 1 เดือน")
    actual_starch_percent = fields.Float(string='เฉลี่ยเปอร์เซ็นต์แป้ง (%)')
    impurity_weight = fields.Float(string='น้ำหนักสิ่งเจือปนที่ถูกหัก (ตัน)')

    # ข้อมูลเป้าหมาย (Snapshots of Targets at time of evaluation)
    target_quantity = fields.Float(string='เป้าหมายปริมาณ (ตัน/เดือน)')
    target_starch_percent = fields.Float(string='เป้าหมายเปอร์เซ็นต์แป้ง (%)')

    total_score = fields.Integer(string='คะแนนรวมล่าสุด (เต็ม 100)', compute='_compute_total_score', store=True)
    total_max_score = fields.Integer(string='คะแนนเต็มรวมที่กำหนด', compute='_compute_total_score', store=True)
    
    grade = fields.Selection([
        ('A+', 'ยอดเยี่ยมมาก (A+)'),
        ('A-', 'ยอดเยี่ยม (A-)'),
        ('B+', 'ดีมาก (B+)'),
        ('B-', 'ดี (B-)'),
        ('C+', 'พอใช้ได้ (C+)'),
        ('C-', 'พอใช้ (C-)'),
        ('D+', 'ควรปรับปรุง (D+)'),
        ('D-', 'ควรปรับปรุง (D-)'),
        ('F', 'ต้องปรับปรุงเร่งด่วน (F)'),
        ('D', 'ควรปรับปรุง (D)')
    ], string='เกรด', compute='_compute_grade', store=True, tracking=True)

    remark = fields.Text(string='ความเห็นเพิ่มเติม')

    @api.onchange('vendor_id', 'company_id')
    def _onchange_vendor_populate_lines(self):
        if not self.vendor_id:
            return

        # 1. Populate Evaluation Criteria Lines
        if not self.line_ids:
            criteria = self.env['raw.material.vendor.evaluation.criteria'].search([('active', '=', True)])
            lines = []
            for c in criteria:
                lines.append((0, 0, {'criteria_id': c.id, 'score': 0}))
            self.line_ids = lines

        # 2. Update Targets based on Company
        if self.company_id:
            self.subsidiary = self.company_id.name
            target_rec = self.env['raw.material.vendor.target'].search([
                ('vendor_id', '=', self.vendor_id.id),
                ('company_id', '=', self.company_id.id)
            ], limit=1)
            
            if target_rec:
                self.target_quantity = target_rec.target_monthly_quantity
                self.target_starch_percent = target_rec.target_starch_percent
            else:
                # Fallback to global targets if exists
                self.target_quantity = self.vendor_id.target_monthly_quantity
                self.target_starch_percent = self.vendor_id.target_starch_percent

    @api.depends('line_ids.score', 'line_ids.max_score', 'line_ids.weight', 'actual_quantity', 'actual_starch_percent', 'impurity_weight', 'target_quantity', 'target_starch_percent')
    def _compute_total_score(self):
        for rec in self:
            # รวมคะแนนถ่วงน้ำหนักทั้งหมด (เป้าหมายคือ 100)
            # เราจะทำการอัปเดตคะแนนใน line_ids ให้สอดคล้องกับค่า Metrics ก่อน
            if rec.actual_quantity <= 0:
                for line in rec.line_ids:
                    line.score = 0
                rec.total_score = 0
                continue

            for line in rec.line_ids:
                method = line.criteria_id.calculation_method
                if method == 'quantity':
                    # ปริมาณ: (Actual / Target) * Max Score
                    target = rec.target_quantity or 1.0
                    max_s = line.criteria_id.max_score or 5
                    line.score = min(max_s, round((rec.actual_quantity / target) * max_s)) if target > 0 else 0
                elif method == 'quality':
                    # คุณภาพ: ต่ำกว่า 15% คือ 1, 30% ขึ้นไปคือ Max Score
                    starch = rec.actual_starch_percent
                    max_s = line.criteria_id.max_score or 5
                    if starch >= 30: line.score = max_s
                    elif starch < 15: line.score = 1
                    else:
                        # สูตร: 1 + ((X - 15) / 15) * (Max - 1)
                        line.score = round(1 + ((starch - 15) / 15) * (max_s - 1))
                elif method == 'impurity':
                    # สิ่งเจือปน: เทียบสัดส่วนสิ่งเจือปนกี่ % ของจำนวนที่ขายจริง
                    # < 1% = Max, 1-2% = Max-1, ...
                    actual = rec.actual_quantity or 1.0
                    imp_percent = (rec.impurity_weight / actual) * 100 if actual > 0 else 0
                    max_s = line.criteria_id.max_score or 5
                    
                    if imp_percent <= 1.0: line.score = max_s
                    elif imp_percent <= 2.0: line.score = max(1, max_s - 1)
                    elif imp_percent <= 3.0: line.score = max(1, max_s - 2)
                    elif imp_percent <= 4.0: line.score = max(1, max_s - 3)
                    else: line.score = 1

            rec.total_score = sum(rec.line_ids.mapped('weighted_score'))
            rec.total_max_score = sum(rec.line_ids.mapped('weight'))

    @api.depends('total_score', 'total_max_score')
    def _compute_grade(self):
        for rec in self:
            if not rec.total_max_score:
                rec.grade = 'D-'
                continue
            
            # คะแนนรวมถ่วงน้ำหนัก (เต็ม 100)
            percentage = (rec.total_score / rec.total_max_score) * 100 if rec.total_max_score > 0 else 0
            
            # ตัดเกรดใหม่แบบละเอียด: A+(95+), A-(85-94), B+(80-84), B-(70-79), C+(65-69), C-(60-64), D+(55-59), D-(50-54), F(<50)
            if percentage >= 95: rec.grade = 'A+'
            elif percentage >= 85: rec.grade = 'A-'
            elif percentage >= 80: rec.grade = 'B+'
            elif percentage >= 70: rec.grade = 'B-'
            elif percentage >= 65: rec.grade = 'C+'
            elif percentage >= 60: rec.grade = 'C-'
            elif percentage >= 55: rec.grade = 'D+'
            elif percentage >= 50: rec.grade = 'D-'
            else: rec.grade = 'F'

    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('raw.material.vendor.evaluation') or 'New'
        return super().create(vals)
