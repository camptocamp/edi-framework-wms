# Copyright 2026 Camptocamp SA
# @author Simone Orsi <simahawk@gmail.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl)
from odoo import fields, models
from odoo.exceptions import UserError
from odoo.osv import expression


class StockPicking(models.Model):
    _inherit = "stock.picking"

    wms_batch_id = fields.Many2one(
        "stock.picking.batch",
        string="Transfer Exported in Batch",
        check_company=True,
        help="Batch associated to this transfer",
        index=True,
        copy=False,
    )

    def _edi_wms_keep_batch_context(self):
        """Return the context keeping cancelled transfers in their batch.

        Used when the WMS cancels transfers of an exported batch, which keeps
        showing what was sent. Empty by default: override it when a module
        detaches cancelled transfers from their batch.
        """
        return {}

    def _edi_wms_pre_export_hook(self):
        # OVERRIDE: a transfer of a batch is exported with its batch only.
        if any(pick.batch_id for pick in self):
            raise UserError(self.env._("Cannot export single picking part of a batch"))
        return super()._edi_wms_pre_export_hook()

    def _get_possible_batches_domain(self):
        # An exported batch is never exported again: a transfer added to it
        # would never reach the WMS.
        domain = super()._get_possible_batches_domain()
        return expression.AND([domain, [("edi_exported_on", "=", False)]])

    def _get_possible_pickings_domain(self):
        # A transfer already exported must not join a new batch: the batch
        # would send it to the WMS a second time.
        domain = super()._get_possible_pickings_domain()
        return expression.AND([domain, [("edi_exported_on", "=", False)]])
