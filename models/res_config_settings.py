from odoo import models, fields, api


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    advance_account_id = fields.Many2one(
        'account.account',
        string="Advance Account",
        config_parameter="advance.advance_account_id"
    )
    bank_account_id = fields.Many2one(
        'account.account',
        string="Bank/Cash Account",
        domain=[('deprecated', '=', False)],
        help="The account from which the payment is made (fund or bank)."
    )
    expense_account_id = fields.Many2one(
        'account.account',
        string="Expense Account",
        domain=[('deprecated', '=', False)],
        help="The account to which expenses are recorded upon liquidation."
    )
    advance_journal_id = fields.Many2one(
        'account.journal',
        string="Advance Journal",
        domain=[('type', 'in', ('bank', 'cash', 'general'))],
        help="The journal used to create predecessor and filter constraints."
    )

    def set_values(self):
        super(ResConfigSettings, self).set_values()
        param = self.env['ir.config_parameter'].sudo()
        param.set_param('hr_advance.advance_account_id', self.advance_account_id.id or False)
        param.set_param('hr_advance.bank_account_id', self.bank_account_id.id or False)
        param.set_param('hr_advance.expense_account_id', self.expense_account_id.id or False)
        param.set_param('hr_advance.advance_journal_id', self.advance_journal_id.id or False)

    @api.model
    def get_values(self):
        res = super(ResConfigSettings, self).get_values()
        param = self.env['ir.config_parameter'].sudo()
        res.update(
            advance_account_id=int(param.get_param('hr_advance.advance_account_id', 0)) or False,
            bank_account_id=int(param.get_param('hr_advance.bank_account_id', 0)) or False,
            expense_account_id=int(param.get_param('hr_advance.expense_account_id', 0)) or False,
            advance_journal_id=int(param.get_param('hr_advance.advance_journal_id', 0)) or False,
        )
        return res