
from odoo import models, fields, api
from odoo.exceptions import UserError
from datetime import date
from odoo.exceptions import ValidationError
import base64



class HrAdvance(models.Model):
    _name = 'hr.advance'
    _description = 'Advance Request'

    name = fields.Char(
        string="Advance No.",
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default="New"
    )

    employee_id = fields.Many2one(
        'hr.employee',
        string="Employee",
        store=True,
        readonly=False
    )

    department_id = fields.Many2one(
        'hr.department',
        string="Department",
        related='employee_id.department_id',
        store=True)
    advance_category = fields.Selection([
        ('temporary', 'Temporary/Emergency'),
        ('recurring', 'Recurring/Long-term')
    ], string="Category", required=True)
    advance_duration = fields.Selection([
        ('short_term', 'Short-term'),
        ('long_term', 'Long-term')
    ], string="Duration", required=True)
    payment_method = fields.Selection([
        ('bank', 'Bank'),
        ('cash', 'Cash')
    ], string="Payment Method", required=True)
    amount = fields.Float(string="Requested Amount", required=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('to_approve', 'To Approve'),
        ('approved', 'Approved'),
        ('paid', 'Paid'),
        ('settled', 'Settled'),
        ('closed', 'Closed')
    ], string="Status", default='draft')
    settlement_ids = fields.One2many('hr.advance.settlement', 'advance_id', string="Settlements")
    remaining_amount = fields.Float(string="Remaining Amount", compute="_compute_remaining_amount", store=True)
    all_settlements_done = fields.Boolean(
        string="All Settlements Done",
        compute="_compute_all_settlements_done",
        store=True)
    payment_account_id = fields.Many2one('account.account', string="Payment Account", compute='_compute_payment_accounts', store=True)
    payment_journal_id = fields.Many2one('account.journal', string="Payment Journal", compute='_compute_payment_accounts', store=True)

    due_date = fields.Date(string="Payment completion date")  # هذا الحقل لتاريخ الاستحقاق

    is_overdue = fields.Boolean(
        string="Late",
        compute='_compute_is_overdue',
        store=True
    )
    days_since_create = fields.Integer(
        compute="_compute_days_since_create",
        string="Days Since Created"
    )

    def _compute_days_since_create(self):
        today = fields.Date.today()
        for rec in self:
            rec.days_since_create = (today - rec.create_date.date()).days if rec.create_date else 0

    @api.depends('due_date', 'remaining_amount', 'state')
    def _compute_is_overdue(self):
        today = date.today()
        for rec in self:
            rec.is_overdue = rec.due_date and rec.due_date < today and rec.remaining_amount > 0 and rec.state not in [
                'closed']

    @api.depends('settlement_ids.state')
    def _compute_all_settlements_done(self):
        for rec in self:
            rec.all_settlements_done = all(s.state == 'done' for s in rec.settlement_ids)


    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('hr.advance') or 'New'
        return super(HrAdvance, self).create(vals)

    @api.depends('payment_method')
    def _compute_payment_accounts(self):
        params = self.env['ir.config_parameter'].sudo()
        cash_account = int(params.get_param('hr_advance.cash_account_id', 0))
        bank_account = int(params.get_param('hr_advance.bank_account_id', 0))
        cash_journal = int(params.get_param('hr_advance.cash_journal_id', 0))
        bank_journal = int(params.get_param('hr_advance.bank_journal_id', 0))

        for rec in self:
            if rec.payment_method == 'cash':
                rec.payment_account_id = cash_account
                rec.payment_journal_id = cash_journal
            elif rec.payment_method == 'bank':
                rec.payment_account_id = bank_account
                rec.payment_journal_id = bank_journal
            else:
                rec.payment_account_id = False
                rec.payment_journal_id = False

    @api.depends('settlement_ids.amount', 'settlement_ids.state')
    def _compute_remaining_amount(self):
        for advance in self:
            total_settled = sum(
                advance.settlement_ids.filtered(lambda s: s.state in ['approved', 'done']).mapped('amount')
            )
            advance.remaining_amount = advance.amount - total_settled
            advance._update_state()

    def _update_state(self):
        for rec in self:
            if 0 < rec.remaining_amount < rec.amount and rec.state in ['paid', 'approved']:
                rec.state = 'settled'
            elif rec.remaining_amount == rec.amount and rec.state == 'approved':
                rec.state = 'paid'

    def action_to_approve(self):
        if not self.env.user.has_group('advance.group_hr_advance_financial'):
            raise UserError("You do not have the authority to transfer the advance to To Approve status.")
        self.state = 'to_approve'

    def action_approve(self):
        if not self.env.user.has_group('advance.group_hr_advance_manager'):
            raise UserError("You do not have the authority to approve the advance.")
        self.state = 'approved'

    def action_paid(self):
        if not self.env.user.has_group('advance.group_hr_advance_financial'):
            raise UserError("You do not have the authority to execute the payment.")
        self._create_account_move_payment()
        self.state = 'paid'
        self._compute_remaining_amount()

    def action_closed(self):
        if self.remaining_amount == 0:
            self.state = 'closed'

    def action_close_with_refund(self):
        for rec in self:
            if rec.state not in ['paid', 'settled']:
                raise UserError("You can only make a refund after the advance is paid or settled..")

            if not rec.all_settlements_done:
                raise UserError("You cannot make a refund until all settlements are done.")

            params = self.env['ir.config_parameter'].sudo()
            bank_account = int(params.get_param('hr_advance.bank_account_id', 0))
            advance_account = int(params.get_param('hr_advance.advance_account_id', 0))
            journal_id = int(params.get_param('hr_advance.advance_journal_id', 0))

            if not (bank_account and advance_account and journal_id):
                raise UserError("Please adjust your accounts and journal settings first.")

            total_settled = sum(rec.settlement_ids.mapped('amount'))
            difference = total_settled - rec.amount

            if difference < 0:
                refund_amount = abs(difference)
                move_vals = {
                    'journal_id': journal_id,
                    'date': fields.Date.today(),
                    'line_ids': [
                        (0, 0, {
                            'account_id': bank_account,
                            'debit': refund_amount,
                            'credit': 0,
                            'name': f'Refund of {rec.name}'
                        }),
                        (0, 0, {
                            'account_id': advance_account,
                            'debit': 0,
                            'credit': refund_amount,
                            'name': f'Refund of {rec.name}'
                        })
                    ]
                }
                move = self.env['account.move'].create(move_vals)
                move.action_post()
                rec.remaining_amount = 0
                rec.state = 'closed'

            elif difference > 0:
                move_vals = {
                    'journal_id': journal_id,
                    'date': fields.Date.today(),
                    'line_ids': [
                        (0, 0, {
                            'account_id': advance_account,
                            'debit': difference,
                            'credit': 0,
                            'name': f'Over Settlement Adjustment {rec.name}'
                        }),
                        (0, 0, {
                            'account_id': bank_account,
                            'debit': 0,
                            'credit': difference,
                            'name': f'Over Settlement Adjustment {rec.name}'
                        })
                    ]
                }
                move = self.env['account.move'].create(move_vals)
                move.action_post()
                rec.remaining_amount = 0
                rec.state = 'closed'

            else:
                rec.remaining_amount = 0
                rec.state = 'closed'

    def _create_account_move_payment(self):
        params = self.env['ir.config_parameter'].sudo()

        advance_account = params.get_param('hr_advance.advance_account_id')
        bank_account = params.get_param('hr_advance.bank_account_id')
        journal_id = params.get_param('hr_advance.advance_journal_id')

        if not all([advance_account, bank_account, journal_id]):
            raise UserError("Please adjust your account and journal settings first. One of the values is missing!")

        advance_account = int(advance_account)
        bank_account = int(bank_account)
        journal_id = int(journal_id)

        move_vals = {
            'journal_id': journal_id,
            'date': fields.Date.today(),
            'line_ids': [
                (0, 0, {
                    'account_id': advance_account,
                    'debit': self.amount,
                    'credit': 0,
                    'name': f'Advance to {self.employee_id.name}'
                }),
                (0, 0, {
                    'account_id': bank_account,
                    'debit': 0,
                    'credit': self.amount,
                    'name': 'Advance Payment'
                }),
            ]
        }
        move = self.env['account.move'].create(move_vals)
        move.action_post()




class HrAdvanceSettlement(models.Model):
    _name = 'hr.advance.settlement'
    _description = 'Advance Settlement'

    name = fields.Char(string="Settlement No.", readonly=True, copy=False, default="New")
    advance_id = fields.Many2one('hr.advance', string="Advance", required=True, ondelete='cascade')
    amount = fields.Float(string="Settled Amount", required=True)
    attachment_ids = fields.Many2many('ir.attachment', string="Attachments", required=True)
    date = fields.Date(string="Settlement Date", default=fields.Date.context_today, required=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('to_approve', 'To Approve'),
        ('approved', 'Approved'),
        ('done', 'Done')
    ], string="Status", default='draft')

    @api.model
    def create(self, vals):
        if 'advance_id' in vals:
            advance = self.env['hr.advance'].browse(vals['advance_id'])
            if advance.state == 'closed':
                raise UserError("Settlements cannot be added to a closed advance or the remainder has been refunded.")

            seq_number = self.env['hr.advance.settlement'].search_count([('advance_id', '=', advance.id)]) + 1
            vals['name'] = f"{advance.name}-SET{seq_number:02d}"

        rec = super(HrAdvanceSettlement, self).create(vals)
        return rec

    def write(self, vals):
        return super(HrAdvanceSettlement, self).write(vals)

    def action_reload_and_close(self):
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_to_approve(self):
        if not self.env.user.has_group('advance.group_hr_advance_financial'):
            raise UserError("You do not have the authority to transfer the settlement to To Approve status.")
        self.state = 'to_approve'
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_approve(self):
        if not self.env.user.has_group('advance.group_hr_advance_manager'):
            raise UserError("You do not have the authority to approve the settlement.")
        self._create_account_move()
        self.state = 'approved'
        self.advance_id._compute_remaining_amount()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_done(self):
        if not self.env.user.has_group('advance.group_hr_advance_financial'):
            raise UserError("You do not have the authority to convert the settlement to Done status.")
        self.state = 'done'
        self.advance_id._compute_remaining_amount()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def _create_account_move(self):
        params = self.env['ir.config_parameter'].sudo()
        expense_account = int(params.get_param('hr_advance.expense_account_id', 0))
        advance_account = int(params.get_param('hr_advance.advance_account_id', 0))
        journal_id = int(params.get_param('hr_advance.advance_journal_id', 0))

        if not (expense_account and advance_account and journal_id):
            raise UserError("Please adjust your account and journal settings first.")

        move_vals = {
            'journal_id': journal_id,
            'date': self.date or fields.Date.today(),
            'line_ids': [
                (0, 0, {
                    'account_id': expense_account,
                    'debit': self.amount,
                    'credit': 0,
                    'name': f'Settlement of {self.advance_id.name}'
                }),
                (0, 0, {
                    'account_id': advance_account,
                    'debit': 0,
                    'credit': self.amount,
                    'name': f'Settlement of {self.advance_id.name}'
                }),
            ]
        }
        move = self.env['account.move'].create(move_vals)
        move.action_post()

    def unlink(self):
        for rec in self:
            if rec.state in ['approved', 'done']:
                raise UserError("An approved or executed settlement cannot be deleted.")
        return super(HrAdvanceSettlement, self).unlink()

    @api.constrains('amount', 'date', 'attachment_ids')
    def _check_required_fields(self):
        for rec in self:
            if not rec.amount or not rec.date or not rec.attachment_ids:
                raise ValidationError("All fields in the settlement are mandatory!")

class HrAdvanceAgingReport(models.Model):
    _name = 'hr.advance.aging.report'
    _description = 'Scheduled Aging Reports'

    name = fields.Char(string='Report Name', required=True)
    report_date = fields.Date(string='Report Date', default=fields.Date.today)
    attachment_id = fields.Many2one('ir.attachment', string='Attachment', required=True)


    def _cron_generate_aging_report(self):
        advances = self.env['hr.advance'].search([('state', '!=', 'closed')])
        if not advances:
            return

        pdf_content, _ = self.env['ir.actions.report']._render_qweb_pdf(
            'advance.action_report_hr_advance_aging',
            advances.ids
        )

        attachment = self.env['ir.attachment'].create({
            'name': f"Aging_Report_{fields.Date.today()}.pdf",
            'type': 'binary',
            'datas': base64.b64encode(pdf_content),
            'mimetype': 'application/pdf',
        })

        self.create({
            'name': f"Aging Report {fields.Date.today()}",
            'report_date': fields.Date.today(),
            'attachment_id': attachment.id,
        })


